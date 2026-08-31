from __future__ import annotations

import asyncio
import time

import numpy as np

from .adapters import ClaudeLLM
from .asr_funasr import FunASR, pcm_to_float32
from .config import load_dotenv
from .esl import ESL
from .graph import build_graph
from .media import MediaServer
from .state import CallState
from .tts_cosyvoice import CosyVoice

GREETING = "您好，请问有什么可以帮您？"
SAMPLE_RATE = 16000
SILENCE_SECS = 0.8  # caller stopped speaking
MAX_UTTERANCE_SECS = 8.0
SPEECH_THRESHOLD = 500  # int16 RMS


class VoiceCallCenter:
    """Wires ESL control plane + media WebSocket + ASR + LangGraph + TTS."""

    def __init__(
        self,
        esl: ESL | None = None,
        asr: FunASR | None = None,
        tts: CosyVoice | None = None,
    ):
        self.esl = esl or ESL()
        self._esl_api = ESL()  # separate connection for commands (avoid frame races)
        self.asr = asr or FunASR()
        self.tts = tts or CosyVoice()
        self.graph = build_graph(ClaudeLLM())
        self.media = MediaServer(on_audio=self._on_audio)
        self._buffers: dict[str, list[bytes]] = {}
        self._tasks: dict[str, asyncio.Task] = {}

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
        await self.esl.connect()
        await self._esl_api.connect()
        await self.esl.subscribe("CHANNEL_ANSWER", "CHANNEL_HANGUP_COMPLETE")
        print("[voice] 服务已启动，监听呼入（拨 5000）", flush=True)
        async for event in self.esl.events():
            name = event.get("Event-Name")
            uuid = event.get("Unique-ID")
            if name == "CHANNEL_ANSWER" and uuid:
                self._tasks[uuid] = asyncio.create_task(self._handle_call(uuid))
            elif name == "CHANNEL_HANGUP_COMPLETE" and uuid:
                self._buffers.pop(uuid, None)
                task = self._tasks.pop(uuid, None)
                if task:
                    task.cancel()

    async def _handle_call(self, call_id: str) -> None:
        print(f"[voice] 通话 {call_id} 接通，fork 音频", flush=True)
        await self._esl_api.api(
            f'earshot {call_id} start ws://127.0.0.1:8087/{call_id} '
            f'codec=l16 rate={SAMPLE_RATE} proto=native vad=on vad_barge=on'
        )
        await self._speak(call_id, GREETING)
        state: CallState = {"call_id": call_id, "history": []}

        while True:
            transcript = await self._listen(call_id)
            if not transcript:
                continue
            print(f"[voice] 转写: {transcript!r}", flush=True)
            state["transcript"] = transcript
            state = await self.graph.ainvoke(state)
            if state.get("transfer") or state.get("hangup"):
                print(f"[voice] 结束: transfer={state.get('transfer')} hangup={state.get('hangup')}", flush=True)
                break
            state.setdefault("history", []).append({"role": "user", "content": transcript})
            await self._speak(call_id, state["reply"])
            state["history"].append({"role": "assistant", "content": state["reply"]})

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
