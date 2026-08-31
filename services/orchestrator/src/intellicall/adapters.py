from __future__ import annotations

import os
from typing import Protocol

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from .state import CallState

SYSTEM_PROMPT = (
    "你是一名电话客服坐席。根据客户的话给出简洁、自然、口语化的中文回复。"
    "回复控制在 1-3 句，不要复述问题，直接给答案。"
)


class ASR(Protocol):
    """Streaming speech-to-text. One adapter per engine (FunASR first)."""

    async def transcribe_stream(self, audio: bytes) -> str: ...

    async def finalize(self) -> str: ...


class TTS(Protocol):
    """Streaming text-to-speech. Returns 16k PCM bytes. (CosyVoice first.)"""

    async def synthesize(self, text: str) -> bytes: ...


class LLM(Protocol):
    """Reply generation. Swappable via the LangChain model abstraction."""

    async def generate(self, state: CallState) -> str: ...


class ClaudeLLM:
    """Claude via langchain-anthropic.

    Reads ANTHROPIC_API_KEY / ANTHROPIC_BASE_URL from the environment
    (populated by the user's cc-switch config when running in their shell).
    """

    def __init__(self, model: str | None = None):
        model = model or os.environ.get("INTELLICALL_LLM_MODEL", "claude-opus-4-7-cc")
        self._chat = ChatAnthropic(
            model=model,
            temperature=0.7,
            max_tokens=256,
            thinking={"type": "disabled"},
        )

    async def generate(self, state: CallState) -> str:
        msgs: list = [SystemMessage(content=SYSTEM_PROMPT)]
        for turn in state.get("history", []):
            if turn["role"] == "user":
                msgs.append(HumanMessage(content=turn["content"]))
            else:
                msgs.append(AIMessage(content=turn["content"]))
        msgs.append(HumanMessage(content=state["transcript"]))
        resp = await self._chat.ainvoke(msgs)
        return _text_of(resp.content)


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
