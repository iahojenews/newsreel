"""Paths, configuration and shared helpers."""
from __future__ import annotations

import copy
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from functools import lru_cache
from pathlib import Path

PKG = Path(__file__).resolve().parent
ROOT = Path(os.environ.get('NEWSREEL_ROOT', PKG.parent)).resolve()
CONFIG = ROOT / 'config' / 'channel.json'
EXAMPLE = ROOT / 'config' / 'channel.example.json'
ENGINE = ROOT / 'engine'               # node_modules for HyperFrames, GSAP and icons
MODELS = ROOT / 'models'               # Whisper and VoxCPM weights
FONTS = ROOT / 'brand' / 'fonts'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def _stamp(p: Path):
    try:
        st = p.stat()
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


@lru_cache(4)
def _config(stamps):
    base = read(EXAMPLE)
    return _merge(base, read(CONFIG)) if CONFIG.exists() else base


def config():
    """Channel configuration: config/channel.json on top of the example defaults.
    Re-read whenever either file changes on disk (a save from `newsreel serve` is seen at once)."""
    return _config((_stamp(EXAMPLE), _stamp(CONFIG)))


def reload_config():
    _config.cache_clear()


config.cache_clear = reload_config  # kept for callers of the old lru_cache API


def cfg(path, default=None):
    cur = config()
    for part in path.split('.'):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


def project_path(rel):
    p = Path(rel)
    return p if p.is_absolute() else ROOT / p


def episodes_dir():
    return project_path(cfg('paths.episodes', 'episodes'))


def data_dir():
    return project_path(cfg('paths.data', 'data'))


def venv_python(name):
    """Python of a project environment (.venv or .venv-tts), on Windows or Unix."""
    base = ROOT / name
    for rel in ('Scripts/python.exe', 'bin/python'):
        if (base / rel).exists():
            return str(base / rel)
    return None


@lru_cache(None)
def tool(name):
    """Path to ffmpeg/ffprobe/node/npx. Honors NEWSREEL_<NAME>."""
    env = os.environ.get('NEWSREEL_' + name.upper())
    if env:
        return env
    found = shutil.which(name) or (shutil.which(name + '.cmd') if os.name == 'nt' else None)
    if found:
        return found
    if os.name == 'nt' and name in ('ffmpeg', 'ffprobe'):
        winget = Path(os.environ.get('LOCALAPPDATA', '')) / 'Microsoft/WinGet/Packages'
        hits = sorted(winget.glob(f'*FFmpeg*/**/bin/{name}.exe'))
        if hits:
            return str(hits[-1])
    raise FileNotFoundError(f'{name} not found on PATH. Run the installer (install/) or set NEWSREEL_{name.upper()}.')


def run(cmd, **kw):
    kw.setdefault('check', True)
    return subprocess.run([str(c) for c in cmd], **kw)


def probe(path):
    r = run([tool('ffprobe'), '-v', 'error', '-show_entries', 'format=duration:stream=codec_type,codec_name,width,height,avg_frame_rate',
             '-of', 'json', path], capture_output=True, text=True)
    return json.loads(r.stdout)


def duration(path):
    return float(probe(path)['format']['duration'])


def norm_words(s):
    """Lowercase words without accents or punctuation; "%" becomes the delivery language's word for it."""
    from .i18n import L
    s = unicodedata.normalize('NFKD', str(s).lower())
    s = ''.join(c for c in s if not unicodedata.combining(c)).replace('%', f' {L()["percent_words"]} ')
    return re.sub(r'[^a-z0-9 ]+', ' ', s).split()


def slug(s):
    return '-'.join(norm_words(s))[:60] or 'x'


def fail(msg, code=1):
    print(msg, file=sys.stderr)
    raise SystemExit(code)
