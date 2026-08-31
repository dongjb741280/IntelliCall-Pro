from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    cosyvoice_dir = Path(os.environ.get("COSYVOICE_DIR", project_root / "third_party/CosyVoice"))
    matcha_dir = cosyvoice_dir / "third_party/Matcha-TTS"
    sys.path[:0] = [str(cosyvoice_dir), str(matcha_dir)]

    failures: list[str] = []
    for module_name in ("torch", "torchaudio", "funasr", "cosyvoice.cli.cosyvoice"):
        try:
            module = importlib.import_module(module_name)
            version = getattr(module, "__version__", "loaded")
            print(f"{module_name}: {version}")
        except Exception as exc:  # pragma: no cover - diagnostic CLI
            failures.append(f"{module_name}: {exc}")

    if failures:
        print("Voice stack check failed:", file=sys.stderr)
        for failure in failures:
            print(f"  {failure}", file=sys.stderr)
        return 1
    print("Voice stack imports OK (model weights are not downloaded by this check).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
