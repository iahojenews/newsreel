#!/usr/bin/env bash
# Instalador do newsreel no macOS e no Linux.
# Uso, na raiz do repositório:   bash install/install.sh [--skip-tts]
# Pré-requisitos: python3 (3.10–3.12), node 20+, ffmpeg, git. No macOS: brew install python@3.12 node ffmpeg
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
SKIP_TTS=0; [ "${1:-}" = "--skip-tts" ] && SKIP_TTS=1
for c in python3 node npm ffmpeg ffprobe; do command -v "$c" >/dev/null || { echo "Falta $c no PATH"; exit 1; }; done

python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r install/requirements.txt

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
[ -f config/channel.json ] || { cp config/channel.example.json config/channel.json; echo "Criado config/channel.json: edite com os dados do seu canal."; }

.venv/bin/python -m newsreel doctor || true
echo "Pronto. Edite config/channel.json e grave brand/voice/reference.wav (ver .claude/skills/newsreel/references/01-instalacao.md)."
