#!/bin/bash
# Newsreel for macOS: the app bundle runs this. The first run (and the first run after an update) copies the app
# into ~/Library/Application Support/Newsreel, keeping the channel's data, and installs its Python environment with
# uv; then it opens the app (newsreel app). Everything stays in the user's folder: no administrator rights.
set -u
UV_VERSION=0.14.0  # the uv installer comes from that GitHub release, never from a "latest" script (same in install.ps1)
UV_INSTALLER_SHA256=1cf969be5fcc047c827961e3d01261692caa370a456a3c422cdb1e8baed247f3  # of uv-installer.sh $UV_VERSION: run only if it matches
RES="$(cd "$(dirname "$0")/../Resources" && pwd)"
APP="$HOME/Library/Application Support/Newsreel"
mkdir -p "$APP"
exec >>"$APP/launcher.log" 2>&1
echo "--- $(date)"
say() { osascript -e "display notification \"$1\" with title \"Newsreel\"" >/dev/null 2>&1 || true; }
fail() { osascript -e "display alert \"Newsreel\" message \"$1 O registro está em ~/Library/Application Support/Newsreel/launcher.log\"" >/dev/null 2>&1; exit 1; }
NEW="$(cat "$RES/app/VERSION")"
OLD="$(cat "$APP/VERSION" 2>/dev/null || echo none)"
if [ "$NEW" != "$OLD" ] || [ ! -x "$APP/.venv/bin/python" ]; then
  say "Preparando o Newsreel $NEW (só na primeira vez, alguns minutos)…"
  rsync -a --delete --exclude-from="$RES/keep.txt" "$RES/app/" "$APP/" || fail "Não foi possível copiar o app."
  # a new icon under the same bundle: Finder and the Dock keep the old one until the bundle is touched and registered again
  BUNDLE="$(cd "$RES/../.." && pwd)"
  touch "$BUNDLE" 2>/dev/null || true
  /System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$BUNDLE" >/dev/null 2>&1 || true
  killall Dock >/dev/null 2>&1 || true  # the Dock caches the icon; an in-place update does the same (newsreel/delta.py mac_refresh)
  UV="$RES/uv"
  "$UV" --version >/dev/null 2>&1 || UV="$(command -v uv || true)"
  if [ -z "$UV" ]; then
    UVI="$(mktemp)"
    curl -LsSf -o "$UVI" "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-installer.sh" || fail "Não foi possível baixar o uv."
    [ "$(shasum -a 256 "$UVI" | cut -d' ' -f1)" = "$UV_INSTALLER_SHA256" ] || { rm -f "$UVI"; fail "O instalador do uv não confere com o esperado."; }
    env UV_NO_MODIFY_PATH=1 sh "$UVI" || fail "Não foi possível instalar o uv."
    rm -f "$UVI"
    UV="$HOME/.local/bin/uv"
  fi
  cd "$APP" || exit 1
  [ -x .venv/bin/python ] || "$UV" venv --seed --python 3.12 .venv || fail "Não foi possível criar o ambiente Python."
  # the exact versions this release was tested with, each checked against its hash (scripts/lock_requirements.py)
  "$UV" pip install --python .venv/bin/python --require-hashes -r packaging/requirements.lock \
    && SETUPTOOLS_SCM_PRETEND_VERSION="$NEW" "$UV" pip install --python .venv/bin/python --no-deps -e . \
    || fail "A instalação das dependências falhou."
fi
cd "$APP" || exit 1
export NEWSREEL_BUNDLE_APP="$RES/app"  # an in-place update keeps this copy current too (newsreel/delta.py)
exec .venv/bin/python -m newsreel app
