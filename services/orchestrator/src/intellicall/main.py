from __future__ import annotations

import asyncio
import os
import time

import numpy as np

from .adapters import ClaudeLLM
from .asr_funasr import pcm_to_float32
from .config import load_dotenv
from .fs_pool import FSPool, parse_nodes
from .graph import build_graph
from .media import MediaServer
from .pii import redact
from .qa import run_qa_and_report
from .rag import RAG
from .recording import audit, encrypt_recording, purge_expired, start_recording
from .speech_clients import build_asr, build_tts
from .state import CallState

GREETING = "您好，请问有什么可以帮您？"
SAMPLE_RATE = 16000
SILENCE_SECS = 0.8  # caller stopped speaking
MAX_UTTERANCE_SECS = 8.0
SPEECH_THRESHOLD = 500  # int16 RMS
SILENCE_POLL_SECS = 1.0  # 完全静默轮询周期
PROMPT_SILENCE_SECS = 6.0  # 静默 6s 提示「还在吗」
MAX_SILENCE_SECS = 30.0  # 累计静默 30s 挂断
PROMPT_TEXT = "还在吗"


class VoiceCallCenter:
    """Wires ESL control plane + media WebSocket + ASR + LangGraph + TTS."""

    def __init__(
        self,
        fs: FSPool | None = None,
        asr=None,
        tts=None,
        agent_extension: str | None = None,
    ):
        self.fs = fs or FSPool(
            parse_nodes(os.environ.get("INTELLICALL_FS_NODES", "127.0.0.1:8022")),
            password=os.environ.get("INTELLICALL_FS_PASSWORD", "ClueCon"),
        )
        self.asr = asr or build_asr()
        self.tts = tts or build_tts()
        self.graph = build_graph(ClaudeLLM(rag=RAG()))
        self.media = MediaServer(on_audio=self._on_audio)
        self.agent_extension = agent_extension or os.environ.get(
            "INTELLICALL_AGENT_EXTENSION", "1005"
        )
        self.media_host = os.environ.get("INTELLICALL_MEDIA_HOST", "127.0.0.1")
        self._buffers: dict[str, list[bytes]] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._qa_transcripts: dict[str, list[dict]] = {}

    # -- audio buffering -------------------------------------------------

    async def _on_audio(self, call_id: str, pcm: bytes) -> None:
        self._buffers.setdefault(call_id, []).append(pcm)

    def _drain(self, call_id: str) -> bytes:
        chunks = self._buffers.get(call_id, [])
        data = b"".join(chunks)
        chunks.clear()
        return data

    # -- server lifecycle ------------------------------------------------

    async def start(self) -> None:
        await self.media.start()
        await self.fs.connect()
        purge_expired()
        print("[voice] 服务已启动，监听呼入（拨 5000）", flush=True)
        async for event in self.fs.events():
            name = event.get("Event-Name")
            uuid = event.get("Unique-ID")
            if name == "CHANNEL_ANSWER" and uuid:
                self._tasks[uuid] = asyncio.create_task(self._handle_call(uuid))
            elif name == "CHANNEL_HANGUP_COMPLETE" and uuid:
                self._buffers.pop(uuid, None)
                task = self._tasks.pop(uuid, None)
                if task:
                    task.cancel()
                await asyncio.to_thread(encrypt_recording, uuid)
                turns = self._qa_transcripts.pop(uuid, None)
                if turns:
                    await asyncio.to_thread(run_qa_and_report, uuid, turns)

    async def _handle_call(self, call_id: str) -> None:
        print(f"[voice] 通话 {call_id} 接通，fork 音频", flush=True)
        await self.fs.api(
            call_id,
            f'earshot {call_id} start ws://{self.media_host}:8087/{call_id} '
            f'codec=l16 rate={SAMPLE_RATE} proto=native vad=on vad_barge=on',
        )
        await start_recording(self.fs.api, call_id)
        state: CallState = {"call_id": call_id, "history": [], "stage": "greeting"}
        silent_seconds = 0.0
        silence_prompted = False

        while True:
            stage = state.get("stage")
            if stage == "greeting":
                await self._speak(call_id, GREETING)
                state["stage"] = "listening"
            elif stage == "listening":
                transcript = await self._listen(call_id)
                if not transcript:
                    silent_seconds += SILENCE_POLL_SECS
                    if silent_seconds >= MAX_SILENCE_SECS:
                        print("[voice] 静默超时，挂断", flush=True)
                        state["stage"] = "ended"
                    elif silent_seconds >= PROMPT_SILENCE_SECS and not silence_prompted:
                        await self._speak(call_id, PROMPT_TEXT)
                        silence_prompted = True
                    continue
                silent_seconds = 0.0
                silence_prompted = False
                masked = redact(transcript)
                if masked != transcript:
                    audit("PII_REDACTED", call_id)
                print(f"[voice] 转写: {masked!r}", flush=True)
                state["transcript"] = masked
                state["stage"] = "understanding"
            elif stage == "understanding":
                state = await self.graph.ainvoke(
                    state,
                    config={"configurable": {"thread_id": call_id}},
                )
            elif stage == "speaking":
                state.setdefault("history", []).append({"role": "user", "content": state["transcript"]})
                await self._speak(call_id, state["reply"])
                state["history"].append({"role": "assistant", "content": state["reply"]})
                self._qa_transcripts.setdefault(call_id, []).extend(
                    [
                        {"role": "user", "content": state["transcript"]},
                        {"role": "assistant", "content": state["reply"]},
                    ]
                )
                state["stage"] = "listening"
            elif stage == "transfer":
                await self.fs.api(
                    call_id, f"uuid_transfer {call_id} {self.agent_extension}"
                )
                self._buffers.pop(call_id, None)
                print(f"[voice] → 已转人工（分机 {self.agent_extension}）", flush=True)
                break
            elif stage == "ended":
                print("[voice] → 挂断", flush=True)
                break
            else:
                break

    # -- turn primitives -------------------------------------------------

    async def _listen(self, call_id: str) -> str:
        buf = bytearray()
        last_speech = time.monotonic()
        start = time.monotonic()
        while True:
            await asyncio.sleep(0.1)
            chunk = self._drain(call_id)
            if chunk:
                buf.extend(chunk)
                if _is_speech(chunk):
                    last_speech = time.monotonic()
            now = time.monotonic()
            if buf and (now - last_speech > SILENCE_SECS or now - start > MAX_UTTERANCE_SECS):
                break
            if not buf and now - start > SILENCE_POLL_SECS:
                return ""
        if len(buf) < SAMPLE_RATE * 0.3:
            return ""
        samples = pcm_to_float32(bytes(buf))
        return await asyncio.to_thread(self.asr.transcribe, samples)

    async def _speak(self, call_id: str, text: str) -> None:
        # barge-in is handled by mod_earshot's vad_barge=on
        print(f"[voice] 合成并播放: {text}", flush=True)
        pcm = await asyncio.to_thread(self.tts.synthesize, text)
        await self.media.send_audio(call_id, pcm)


def _is_speech(pcm: bytes, threshold: int = SPEECH_THRESHOLD) -> bool:
    arr = np.frombuffer(pcm, dtype=np.int16)
    if arr.size == 0:
        return False
    return float(np.sqrt(np.mean(arr.astype(np.float32) ** 2))) > threshold


def main() -> None:
    load_dotenv()
    asyncio.run(VoiceCallCenter().start())


if __name__ == "__main__":
    main()
