#!/usr/bin/env bash
# newsreel installer for macOS and Linux.
# Usage, from the repository root:   bash install/install.sh [--skip-tts]
# Prerequisites: python3 (3.10–3.12), node 22.19+, ffmpeg, git. On macOS: brew install python@3.12 node ffmpeg
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
SKIP_TTS=0; [ "${1:-}" = "--skip-tts" ] && SKIP_TTS=1
for c in python3 node npm ffmpeg ffprobe; do command -v "$c" >/dev/null || { echo "Missing $c on PATH"; exit 1; }; done

python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r install/requirements.txt
.venv/bin/python -m pip install -e .

if [ "$SKIP_TTS" = 0 ]; then
  python3 -m venv .venv-tts
  .venv-tts/bin/python -m pip install --upgrade pip
  .venv-tts/bin/python -m pip install -r install/requirements-tts.txt
  HF_HOME="$ROOT/models/hf" .venv-tts/bin/python -c "from huggingface_hub import snapshot_download; snapshot_download('openbmb/VoxCPM2', local_dir='$ROOT/models/voxcpm')"
fi

(cd engine && npm ci --no-audit --no-fund && HYPERFRAMES_NO_TELEMETRY=1 node node_modules/hyperframes/bin/hyperframes.mjs browser ensure)

mkdir -p brand/fonts
get() { [ -f "brand/fonts/$1" ] || curl -fsSL "https://github.com/google/fonts/raw/main/$2" -o "brand/fonts/$1"; }
get Sora.ttf 'ofl/sora/Sora%5Bwght%5D.ttf'; get Manrope.ttf 'ofl/manrope/Manrope%5Bwght%5D.ttf'
get Sora-OFL.txt ofl/sora/OFL.txt; get Manrope-OFL.txt ofl/manrope/OFL.txt
[ -f config/channel.json ] || { cp config/channel.example.json config/channel.json; echo "Created config/channel.json: edit it with your channel data, including channel.language."; }

.venv/bin/python -m newsreel doctor || true
echo "Done. Edit config/channel.json and record brand/voice/reference.wav (see docs/quickstart.md)."
