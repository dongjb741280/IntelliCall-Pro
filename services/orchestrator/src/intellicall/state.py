from __future__ import annotations

from typing import TypedDict


class CallState(TypedDict, total=False):
    """Per-call state threaded through the LangGraph turn brain.

    In the voice path this is keyed by Call-ID (the LangGraph thread_id); the
    MVP text CLI uses a synthetic call_id.
    """

    call_id: str
    stage: str  # greeting / listening / thinking / speaking / transfer / ended
    transcript: str  # latest user utterance (ASR result)
    intent: str  # answer / transfer / hangup
    reply: str  # text to speak (TTS input)
    history: list[dict]  # [{"role": "user"|"assistant", "content": str}]
    transfer: bool
    hangup: bool
