from __future__ import annotations

import numpy as np

# 参考音频对应的文本（CosyVoice 自带 asset/zero_shot_prompt.wav 的内容）
PROMPT_TEXT = "希望你以后能够做的比我还好呦。"


class CosyVoice:
    """CosyVoice2 TTS (CPU, zero-shot). Returns int16 PCM bytes at the
    model's native sample rate (24000 for CosyVoice2)."""

    def __init__(self, model_dir: str = "third_party/pretrained_models/CosyVoice2-0.5B"):
        self._model_dir = model_dir
        self._model = None
        self.sample_rate = 24000

    def _root(self):
        from pathlib import Path

        return Path(__file__).resolve().parents[4]  # -> repo root

    def synthesize(self, text: str, target_sr: int = 16000) -> bytes:
        if self._model is None:
            self._load()
        prompt_path = str(self._root() / "third_party/CosyVoice/asset/zero_shot_prompt.wav")
        chunks = []
        for out in self._model.inference_zero_shot(text, PROMPT_TEXT, prompt_path, stream=False):
            chunks.append(out["tts_speech"].numpy())
        audio = np.concatenate(chunks, axis=-1) if chunks else np.array([], dtype=np.float32)
        if target_sr and target_sr != self.sample_rate:
            audio = self._resample(audio, self.sample_rate, target_sr)
        return (audio * 32767.0).astype(np.int16).tobytes()

    def _resample(self, audio: np.ndarray, orig_sr: int, target_sr: int) -> np.ndarray:
        import torch
        import torchaudio.functional as F

        wave = torch.from_numpy(audio).float().unsqueeze(0)
        return F.resample(wave, orig_sr, target_sr).squeeze(0).numpy()

    def _load(self) -> None:
        import sys

        root = self._root()
        for p in (root / "third_party/CosyVoice", root / "third_party/CosyVoice/third_party/Matcha-TTS"):
            sys.path.insert(0, str(p))
        from cosyvoice.cli.cosyvoice import CosyVoice2  # type: ignore

        self._model = CosyVoice2(str(root / self._model_dir))
        self.sample_rate = self._model.sample_rate
