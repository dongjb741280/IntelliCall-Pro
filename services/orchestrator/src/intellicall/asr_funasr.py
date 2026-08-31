from __future__ import annotations

import os

import numpy as np


def pcm_to_float32(pcm: bytes) -> np.ndarray:
    """16-bit little-endian PCM -> float32 in [-1, 1] (mono)."""
    arr = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    return arr / 32768.0


def _hotwords_from_env() -> list[str]:
    raw = os.environ.get("INTELLICALL_HOTWORDS", "")
    return [w.strip() for w in raw.split(",") if w.strip()]


class FunASR:
    """Blocking FunASR recognizer (paraformer-zh + fsmn-vad + ct-punc).

    The model downloads on first use (ModelScope). `transcribe` runs one
    recognition pass over float32 samples and returns the recognized text
    (or "" if no speech was detected).
    """

    def __init__(
        self,
        model: str = "paraformer-zh",
        device: str = "cpu",
        hotwords: list[str] | None = None,
    ):
        self._model_name = model
        self._device = device
        self._hotwords = hotwords if hotwords is not None else _hotwords_from_env()
        self._model = None

    def _ensure_model(self):
        if self._model is None:
            from funasr import AutoModel  # imported lazily (heavy)

            self._model = AutoModel(
                model=self._model_name,
                vad_model="fsmn-vad",
                punc_model="ct-punc",
                device=self._device,
            )
        return self._model

    def transcribe(self, samples: np.ndarray) -> str:
        model = self._ensure_model()
        kwargs = {"input": samples, "cache": {}, "language": "zh", "use_itn": True}
        if self._hotwords:
            kwargs["hotword"] = " ".join(self._hotwords)
        result = model.generate(**kwargs)
        if result and len(result) > 0:
            return result[0].get("text", "").strip()
        return ""
