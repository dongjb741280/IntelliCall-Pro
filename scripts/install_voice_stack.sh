#!/usr/bin/env bash
set -euo pipefail

# Install the local voice stack into the project's single .venv (Python 3.10).
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ORCHESTRATOR_DIR="${PROJECT_ROOT}/services/orchestrator"
VOICE_ENV="${VOICE_ENV:-${ORCHESTRATOR_DIR}/.venv}"
COSYVOICE_DIR="${COSYVOICE_DIR:-${PROJECT_ROOT}/third_party/CosyVoice}"
COSYVOICE_REF="${COSYVOICE_REF:-main}"

case "$(uname -s):$(uname -m)" in
  Darwin:arm64|Darwin:x86_64) ;;
  *)
    echo "This installer targets macOS. For Linux, use the official CosyVoice Docker image." >&2
    exit 2
    ;;
esac

command -v uv >/dev/null || { echo "uv is required: https://docs.astral.sh/uv/" >&2; exit 1; }
command -v git >/dev/null || { echo "git is required" >&2; exit 1; }

echo "Ensuring core environment at ${VOICE_ENV} (uv sync)"
(cd "$ORCHESTRATOR_DIR" && uv sync)

if [[ ! -d "${COSYVOICE_DIR}/.git" ]]; then
  mkdir -p "$(dirname "${COSYVOICE_DIR}")"
  git clone --recursive --branch "${COSYVOICE_REF}" \
    https://github.com/FunAudioLLM/CosyVoice.git "${COSYVOICE_DIR}"
else
  git -C "${COSYVOICE_DIR}" fetch --tags origin "${COSYVOICE_REF}"
  git -C "${COSYVOICE_DIR}" checkout "${COSYVOICE_REF}"
  git -C "${COSYVOICE_DIR}" submodule update --init --recursive
fi

# The upstream file contains CUDA/DeepSpeed/TensorRT and an old Whisper sdist.
# CosyVoice still imports Whisper's tokenizer/features, so install a current
# compatible Whisper release explicitly below.
filtered_requirements="$(mktemp "${TMPDIR:-/tmp}/cosyvoice-requirements.XXXXXX")"
trap 'rm -f "${filtered_requirements}"' EXIT
sed \
  -e '/^--extra-index-url/d' \
  -e '/^deepspeed/d' \
  -e '/^onnxruntime-gpu/d' \
  -e '/^tensorrt-/d' \
  -e '/^openai-whisper/d' \
  -e '/^torch==/d' \
  -e '/^torchaudio==/d' \
  "${COSYVOICE_DIR}/requirements.txt" > "${filtered_requirements}"

echo "Installing FunASR and CosyVoice runtime dependencies"
uv pip install --python "${VOICE_ENV}/bin/python" \
  --index-url https://pypi.org/simple \
  torch==2.3.1 torchaudio==2.3.1 funasr==1.4.7 \
  'openai-whisper>=20250625' \
  -r "${filtered_requirements}"

echo
echo "Voice stack installed. Verify imports with:"
echo "  ${VOICE_ENV}/bin/python ${PROJECT_ROOT}/scripts/check_voice_stack.py"
echo "CosyVoice source: ${COSYVOICE_DIR}"
echo "Voice environment: ${VOICE_ENV}"
