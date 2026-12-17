#!/usr/bin/env bash
# newsreel installer for macOS and Linux.
# Usage, from the repository root:   bash install/install.sh [--full] [--skip-tts] [--no-open]
# By default it installs the minimum (.venv with the local UI) and opens the setup wizard in the browser,
# which installs the rest (video engine, fonts, voice, captions, a local LLM) step by step.
# --full: everything here, no wizard (agents, servers); --skip-tts implies --full without the voice.
# Prerequisites: python3 (3.10–3.12), node 22.19+, ffmpeg, git. On macOS: brew install python@3.12 node ffmpeg
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
SKIP_TTS=0; FULL=0; OPEN=1
for a in "$@"; do case "$a" in --skip-tts) SKIP_TTS=1; FULL=1;; --full) FULL=1;; --no-open) OPEN=0;; esac; done
command -v python3 >/dev/null || { echo "Missing python3 (3.10-3.12) on PATH"; exit 1; }

[ -d .venv ] || python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e ".[ui]"
if [ "$FULL" = 0 ]; then
  if [ "$OPEN" = 0 ]; then echo "Done. Start the setup wizard with: .venv/bin/python -m newsreel serve --open"; exit 0; fi
  echo "Opening the setup wizard in your browser (Ctrl+C here stops it)..."
  exec .venv/bin/python -m newsreel serve --open
fi
for c in node npm ffmpeg ffprobe; do command -v "$c" >/dev/null || { echo "Missing $c on PATH"; exit 1; }; done
.venv/bin/python -m pip install -r install/requirements.txt   # Whisper: captions and voice check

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
