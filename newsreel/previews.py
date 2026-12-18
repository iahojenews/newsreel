"""Previews for the local UI, built with the same code as production but never on a real edition.

- `brand()` (#49): copies the demo episode (examples/demo) to data/ui-preview/brand/ and draws its A/B/C
  thumbnails with art.thumbs(), so the saved palette and fonts show up without producing anything.
  Today's episode is never read or written.
- `voice()` (#50): synthesizes one sentence with the saved voice settings, through the same TTS module
  (which caches each sentence by its parameters, so an unchanged setting returns at once). It runs only
  when the voice model is already on disk (HF_HUB_OFFLINE=1: nothing is downloaded) and takes the
  voice lock, so it never runs at the same time as the routine's voice step.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

from .util import MODELS, ROOT, cfg, data_dir, read, venv_python, write

VOICE_LOCK_WAIT = 30 * 60


def preview_dir(name: str) -> Path:
    return data_dir() / 'ui-preview' / name


# ------------------------------------------------------------------ brand
def brand(source: Path | None = None):
    from . import art
    src = source or ROOT / 'examples' / 'demo'
    if not (src / 'episode.json').exists():
        raise SystemExit(f'Demo episode not found in {src}.')
    dst = preview_dir('brand') / 'demo'
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns('*.mp4', 'video'))
    rows = art.thumbs(dst / 'episode.json')
    files = sorted(p for p in (dst / 'deliverables').glob('*-thumb-*.png'))
    return {'ok': True, 'brand': {'colors': cfg('brand.colors'), 'fonts': cfg('brand.fonts')},
            'thumbnails': [_rel(p) for p in files], 'variants': rows, 'folder': _rel(dst)}


def _rel(p: Path):
    try:
        return p.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return str(p)


# ------------------------------------------------------------------ voice
def _hf_cache(repo: str) -> Path:
    return MODELS / 'hf' / 'hub' / ('models--' + repo.replace('/', '--'))


def _size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob('*') if f.is_file()) if path.exists() else 0


def remote_size(repo: str, timeout=10):
    """Total size of the model files on Hugging Face (a metadata request; nothing is downloaded)."""
    try:
        with urllib.request.urlopen(f'https://huggingface.co/api/models/{repo}?blobs=true', timeout=timeout) as r:
            info = json.loads(r.read())
        return sum(s.get('size') or 0 for s in info.get('siblings', [])) or None
    except Exception:  # noqa: BLE001 - offline or blocked: say unknown
        return None


def voice_model(check_remote=False):
    repo = cfg('voice.model') or ''
    local, cache = MODELS / 'voxcpm', _hf_cache(repo) if repo else None
    if (local / 'config.json').exists():
        return {'available': True, 'where': str(local), 'bytes': _size(local)}
    if cache and any(cache.glob('snapshots/*/config.json')):
        return {'available': True, 'where': str(cache), 'bytes': _size(cache)}
    return {'available': False, 'repo': repo, 'bytes': remote_size(repo) if check_remote and repo else None,
            'how': 'Run the installer with the voice (install/install.ps1 or install.sh without -SkipTts), or the first '
                   '"newsreel tts" of a real edition downloads it. The preview never downloads it.'}


def _stale(f: Path) -> bool:
    try:
        pid = int(f.read_text().strip() or 0)
    except (OSError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == 'nt':  # os.kill(pid, 0) is CTRL_C_EVENT on Windows: it would interrupt the console group, not probe
        try:
            out = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True).stdout
        except OSError:
            return False
        return str(pid) not in out
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except OSError:
        return False
    return False


@contextmanager
def voice_lock(wait: float = 0, poll: float = 2.0):
    """One voice job at a time on this machine (preview or the routine's tts step)."""
    f = data_dir() / 'voice.lock'; f.parent.mkdir(parents=True, exist_ok=True)
    end = time.monotonic() + wait
    while True:
        try:
            fd = os.open(f, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode()); os.close(fd)
            break
        except FileExistsError:
            if _stale(f):  # left by a run that was killed or cancelled: its process is gone
                f.unlink(missing_ok=True); continue
            if time.monotonic() >= end:
                raise SystemExit(f'The voice is busy (another synthesis is running; {f}). Try again after it finishes.') from None
            time.sleep(poll)
    try:
        yield
    finally:
        f.unlink(missing_ok=True)


def sample_text():
    name = cfg('channel.name') or ''
    promise = re.split(r'(?<=[.!?])\s', (cfg('channel.promise') or '').strip(), maxsplit=1)[0]  # first sentence only
    return f'{name}. {promise}.'.strip(' .') + '.'


def voice(text: str | None = None, runner=subprocess.run):
    m = voice_model(check_remote=True)
    if not m['available']:
        size = f'{m["bytes"] / 1e9:.1f} GB' if m.get('bytes') else 'size unknown (offline)'
        return {'ok': False, 'reason': 'model not downloaded', 'model': m['repo'], 'size': size, 'how': m['how']}
    py = venv_python('.venv-tts')
    if not py:
        return {'ok': False, 'reason': 'the voice environment (.venv-tts) is not installed', 'how': m.get('how')}
    text = (text or sample_text()).strip()[:300]
    folder = preview_dir('voice'); folder.mkdir(parents=True, exist_ok=True)
    unit = folder / 'short.json'
    write(unit, {'schema_version': 1, 'format': 'short', 'language': cfg('channel.language'),
                 'script_turns': [{'id': 'v1', 'text': text, 'voice_text': text, 'emotion': 'neutral', 'pause_after_ms': 0}]})
    envv = {**os.environ, 'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1'}
    t0 = time.monotonic()
    with voice_lock():
        from .llm import unload_local
        unload_local()  # the language model leaves memory before the voice loads, as in a real edition
        r = runner([py, '-m', 'newsreel.tts', '--unit', str(unit)], cwd=ROOT, env=envv, capture_output=True, text=True)
    if r.returncode:
        return {'ok': False, 'reason': 'synthesis failed', 'log': (r.stderr or r.stdout)[-2000:]}
    cached = time.monotonic() - t0 < 5  # every sentence came from the TTS cache
    return {'ok': True, 'text': text, 'audio': _rel(folder / 'audio' / 'final.wav'), 'seconds': read(unit).get('duration_seconds'),
            'settings': {k: cfg(f'voice.{k}') for k in ('speed', 'cfg', 'steps')}, 'fast': cached}
