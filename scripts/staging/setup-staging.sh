#!/usr/bin/env bash
# Sets up a staging (homologation) copy of newsreel on macOS/Linux, apart from production.
# Usage: scripts/staging/setup-staging.sh [--dest DIR] [--branch release-beta] [--production DIR] [--with-tts]
# Same steps as setup-staging.ps1; see docs/staging.md.
set -euo pipefail
DEST="$HOME/newsreel-beta"; BRANCH=release-beta; REPO=https://github.com/iahojenews/newsreel.git; PROD=""; TTS=0
while [ $# -gt 0 ]; do
  case "$1" in
    --dest) DEST="$2"; shift 2;;
    --branch) BRANCH="$2"; shift 2;;
    --repo) REPO="$2"; shift 2;;
    --production) PROD="$2"; shift 2;;
    --with-tts) TTS=1; shift;;
    *) echo "unknown option $1" >&2; exit 2;;
  esac
done
if [ -n "$PROD" ] && [ "$(cd "$PROD" && pwd -P)" = "$(mkdir -p "$DEST" && cd "$DEST" && pwd -P)" ]; then
  echo 'The staging folder cannot be the production folder.' >&2; exit 1
fi

if [ -d "$DEST/.git" ]; then
  git -C "$DEST" fetch origin "$BRANCH" && git -C "$DEST" checkout "$BRANCH" && git -C "$DEST" pull --ff-only origin "$BRANCH"
else
  git clone --branch "$BRANCH" "$REPO" "$DEST"
fi
cd "$DEST"

if [ "$TTS" = 1 ]; then bash install/install.sh --full; else bash install/install.sh --skip-tts; fi

SRC=config/channel.example.json
[ -n "$PROD" ] && [ -f "$PROD/config/channel.json" ] && SRC="$PROD/config/channel.json"
.venv/bin/python - "$SRC" <<'EOF'
import json, sys
c = json.load(open(sys.argv[1], encoding='utf-8-sig'))
c['environment'] = 'staging'
c['paths'] = {'episodes': 'episodes', 'data': 'data'}
json.dump(c, open('config/channel.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print('config/channel.json written from', sys.argv[1], '(environment: staging)')
EOF

if [ -n "$PROD" ]; then
  [ -d "$PROD/brand" ] && cp -R "$PROD/brand" . && echo 'brand/ copied from production.'
  if [ "$TTS" = 0 ]; then
    for d in models .venv-tts; do
      [ -e "$PROD/$d" ] && [ ! -e "$d" ] && ln -s "$PROD/$d" "$d" && echo "$d linked to production (read-only use)."
    done
  fi
fi

cat > nr-staging <<'EOF'
#!/usr/bin/env bash
HERE="$(cd "$(dirname "$0")" && pwd)"
NEWSREEL_ENV=staging NEWSREEL_ROOT="$HERE" exec "$HERE/.venv/bin/python" -m newsreel "$@"
EOF
chmod +x nr-staging
./nr-staging env
./nr-staging doctor || true
echo "Staging ready in $DEST. Run commands with ./nr-staging <command> (e.g. ./nr-staging demo)."
