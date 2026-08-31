"""IntelliCall orchestrator: the call-turn brain.

Milestone 1 ships the LangGraph turn brain + swappable ASR/TTS/LLM adapters,
exercised via a text-mode CLI. Voice I/O (ESL, mod_audio_fork, FunASR,
CosyVoice) plugs in next.
"""

__all__ = ["adapters", "graph", "state"]
