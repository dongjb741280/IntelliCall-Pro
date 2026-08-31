from __future__ import annotations

from typing import TypedDict


class CallState(TypedDict, total=False):
    """Per-call state threaded through the LangGraph turn brain.

    Keyed by Call-ID (the LangGraph thread_id), persisted via checkpointer.
    """

    call_id: str
    stage: str  # greeting / listening / understanding / speaking / transfer / ended
    transcript: str  # latest user utterance (ASR result)
    reply: str  # text to speak (TTS input)
    history: list[dict]  # [{"role": "user"|"assistant", "content": str}]
    transfer: bool
    hangup: bool
