from __future__ import annotations

import os
from typing import Protocol

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import tool

from .rag import RAG
from .state import CallState

SYSTEM_PROMPT = (
    "你是一名电话客服坐席。根据客户的话给出简洁、自然、口语化的中文回复。"
    "回复控制在 1-3 句，不要复述问题，直接给答案。"
    "当客户明确要求转人工（如「转人工」「找真人」「人工客服」）时，调用 transfer_to_agent 工具；"
    "当客户表示告别或要求挂断（如「再见」「挂了吧」）时，调用 hangup 工具；"
    "其他情况直接给出文本回复，不要调用工具。"
)


@tool
def transfer_to_agent() -> str:
    """把当前通话转接给人工坐席。"""
    return "transferring"


@tool
def hangup() -> str:
    """礼貌地结束通话并挂断。"""
    return "hanging up"


class ASR(Protocol):
    """Streaming speech-to-text. One adapter per engine (FunASR first)."""

    async def transcribe_stream(self, audio: bytes) -> str: ...

    async def finalize(self) -> str: ...


class TTS(Protocol):
    """Streaming text-to-speech. Returns 16k PCM bytes. (CosyVoice first.)"""

    async def synthesize(self, text: str) -> bytes: ...


class LLM(Protocol):
    """Reply generation + intent via tool call. Swappable via LangChain."""

    async def generate(self, state: CallState) -> tuple[str, str]: ...


class ClaudeLLM:
    """Claude via langchain-anthropic.

    Reads ANTHROPIC_API_KEY / ANTHROPIC_BASE_URL from the environment
    (populated by the user's cc-switch config when running in their shell).
    """

    def __init__(self, model: str | None = None, rag: RAG | None = None):
        model = model or os.environ.get("INTELLICALL_LLM_MODEL", "claude-opus-4-7-cc")
        self._chat = ChatAnthropic(
            model=model,
            temperature=0.7,
            max_tokens=256,
            thinking={"type": "disabled"},
        )
        self._chat_tools = self._chat.bind_tools([transfer_to_agent, hangup])
        self._rag = rag

    async def generate(self, state: CallState) -> tuple[str, str]:
        """Return (reply, action) where action ∈ {"answer", "transfer", "hangup"}."""
        transcript = state.get("transcript", "")
        msgs: list = [SystemMessage(content=self._build_system(transcript))]
        for turn in state.get("history", []):
            if turn["role"] == "user":
                msgs.append(HumanMessage(content=turn["content"]))
            else:
                msgs.append(AIMessage(content=turn["content"]))
        msgs.append(HumanMessage(content=transcript))
        resp = await self._chat_tools.ainvoke(msgs)
        for tc in resp.tool_calls or []:
            name = tc.get("name")
            if name == "transfer_to_agent":
                return "", "transfer"
            if name == "hangup":
                return "", "hangup"
        return _text_of(resp.content), "answer"

    def _build_system(self, transcript: str) -> str:
        if not self._rag:
            return SYSTEM_PROMPT
        hits = self._rag.retrieve(transcript, top_k=3)
        context = "\n".join(f"- {h['text']}（来源：{h['source']}）" for h in hits)
        return (
            SYSTEM_PROMPT
            + "\n\n参考知识（可能包含无关内容，自行判断相关性：相关则据此简洁回答，"
            "无关则忽略并正常回应，无把握时建议客户说「转人工」）：\n"
            + context
        )


def _text_of(content) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = [
            b.get("text", "") if isinstance(b, dict) and b.get("type") == "text" else str(b)
            for b in content
        ]
        return "".join(parts).strip()
    return str(content)
