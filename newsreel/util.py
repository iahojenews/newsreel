"""Paths, configuration and shared helpers."""
from __future__ import annotations

import copy
import json
import logging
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
CHANNEL = None                          # set by use_channel(): None is the default channel (config/channel.json)
CHANNEL_NAME = re.compile(r'^[a-z0-9][a-z0-9-]{0,39}$')
EXAMPLE = ROOT / 'config' / 'channel.example.json'
ENGINE = ROOT / 'engine'               # node_modules for HyperFrames, GSAP and icons


def engine_versions():
    """(pinned, installed) HyperFrames versions: engine/package.json against engine/node_modules. Installed is None
    when it is not there. An in-place app update replaces package.json but leaves node_modules (packaging/keep.txt),
    so the two differ until `npm ci` runs again."""
    import json
    def ver(path, pick):
        try: return pick(json.loads(path.read_text(encoding='utf-8')))
        except (OSError, ValueError, KeyError, TypeError): return None
    return (ver(ENGINE / 'package.json', lambda d: d['dependencies']['hyperframes']),
            ver(ENGINE / 'node_modules' / 'hyperframes' / 'package.json', lambda d: d['version']))


def engine_current():
    """True when the installed HyperFrames is the one engine/package.json pins."""
    pinned, installed = engine_versions()
    return installed is not None and installed == pinned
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


@lru_cache(8)
def _config(path, stamps):
    base = read(EXAMPLE)
    return _merge(base, read(path)) if path.exists() else base


def config():
    """Channel configuration: the channel's file (config/channel.json, or channels/<name>/channel.json)
    on top of the example defaults. Re-read whenever either file changes on disk.

    NEWSREEL_CONFIG_OVERRIDE (JSON) is merged on top for one process: the local UI uses it to preview a
    voice with answers that are not saved yet, without touching the file."""
    base = _config(CONFIG, (_stamp(EXAMPLE), _stamp(CONFIG)))
    over = os.environ.get('NEWSREEL_CONFIG_OVERRIDE')
    return _merge(base, json.loads(over)) if over else base


def channels_dir():
    return ROOT / 'channels'


def channel_dir():
    """Where this channel's own files live: the project folder for the default channel, channels/<name>/ otherwise."""
    return channels_dir() / CHANNEL if CHANNEL else ROOT


def use_channel(name):
    """Selects the channel for this process (multi-channel, #95): its configuration, episodes, data and tokens.

    `None` or '' is the default channel (config/channel.json, episodes/, data/), so a single-channel
    installation works as before. Another channel keeps everything under channels/<name>/."""
    global CONFIG, CHANNEL
    name = (name or '').strip().lower() or None
    if name and not CHANNEL_NAME.match(name):
        raise SystemExit(f'Channel name {name!r}: use lowercase letters, digits and hyphens (up to 40).')
    CHANNEL = name
    CONFIG = channels_dir() / name / 'channel.json' if name else ROOT / 'config' / 'channel.json'
    _config.cache_clear()
    return CONFIG


def list_channels():
    out = [{'name': None, 'label': 'default', 'config': str(ROOT / 'config' / 'channel.json'), 'exists': (ROOT / 'config' / 'channel.json').exists()}]
    if channels_dir().is_dir():
        out += [{'name': d.name, 'label': d.name, 'config': str(d / 'channel.json'), 'exists': (d / 'channel.json').exists()}
                for d in sorted(channels_dir().iterdir()) if d.is_dir() and CHANNEL_NAME.match(d.name)]
    return out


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


def brand_dir():
    """This channel's brand folder (logo, voice, own music): brand/ for the default channel, channels/<name>/brand/."""
    return channel_dir() / 'brand'


def brand_rel(*parts) -> str:
    """A file of the channel's brand folder as the config stores it: relative to the project folder."""
    return brand_dir().joinpath(*parts).relative_to(ROOT).as_posix()


def channel_path(rel):
    """Like project_path, but relative to the channel's own folder (episodes, data)."""
    p = Path(rel)
    return p if p.is_absolute() else channel_dir() / p


def episodes_dir():
    return channel_path(cfg('paths.episodes', 'episodes'))


def data_dir():
    return channel_path(cfg('paths.data', 'data'))


def venv_python(name):
    """Python of a project environment (.venv or .venv-tts), on Windows or Unix."""
    base = ROOT / name
    for rel in ('Scripts/python.exe', 'bin/python'):
        if (base / rel).exists():
            return str(base / rel)
    return None


def claude_exe(home=None, env=None):
    """The Claude Code command: on PATH, from its own installer (~/.local/bin, npm), or the copy the Claude desktop
    app keeps for itself (Windows: %LOCALAPPDATA%\\Claude-Data\\claude_*\\claude-code\\<version>\\...). None when absent."""
    import shutil
    env = os.environ if env is None else env
    exe = shutil.which('claude', path=env.get('PATH'))
    if exe:
        return exe
    home = Path(home or Path.home())
    local = Path(env.get('LOCALAPPDATA') or home / 'AppData' / 'Local')
    cands = [home / '.local' / 'bin' / 'claude.exe', home / '.local' / 'bin' / 'claude', home / '.claude' / 'local' / 'claude',
             Path(env.get('APPDATA') or home / 'AppData' / 'Roaming') / 'npm' / 'claude.cmd']
    bundled = sorted(local.glob('Claude-Data/claude_*/claude-code/*/*/claude.exe'), key=lambda p: p.stat().st_mtime, reverse=True)
    mac = sorted((home / 'Library' / 'Application Support' / 'Claude' / 'claude-code').glob('*/claude'), reverse=True)
    return next((str(p) for p in [*cands, *bundled, *mac] if p.is_file()), None)


def claude_ready(run=None) -> dict:
    """Whether Claude Code can write here: installed and signed in (`claude auth status`). {'ok', 'installed',
    'signed_in', 'error'}; signed_in is None when this version of Claude Code cannot say."""
    exe = claude_exe()
    if not exe:
        return {'ok': False, 'installed': False, 'signed_in': False, 'error': 'Claude Code is not installed on this computer.'}
    run = run or (lambda cmd: subprocess.run(cmd, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL,
                                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)))
    try:
        r = run([exe, 'auth', 'status'])
    except (OSError, subprocess.SubprocessError):
        # the details stay in the log: the message goes to the browser, and an exception's text is not for it
        logging.getLogger(__name__).warning('claude auth status failed', exc_info=True)
        return {'ok': True, 'installed': True, 'signed_in': None, 'error': None}
    text = (r.stdout or '') + (r.stderr or '')
    signed = None
    try:
        data = json.loads(r.stdout or '')
        signed = bool(data.get('loggedIn', data.get('logged_in')))
    except (ValueError, AttributeError):
        low = text.lower()
        if 'unknown command' in low or 'error: unknown' in low:
            signed = None  # an older Claude Code without the auth command: the production finds out
        elif r.returncode != 0 or 'not logged in' in low or 'not signed in' in low:
            signed = False
        else:
            signed = True
    if signed is False:
        return {'ok': False, 'installed': True, 'signed_in': False,
                'error': 'Claude Code is installed but not signed in. Open a terminal, run "claude" once and sign in.'}
    return {'ok': True, 'installed': True, 'signed_in': signed, 'error': None}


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


if os.environ.get('NEWSREEL_CHANNEL'):
    use_channel(os.environ['NEWSREEL_CHANNEL'])
