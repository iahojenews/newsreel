"""First-run setup driven from the browser (the setup wizard of `newsreel serve`).

The installer only puts Python, the .venv and the `ui` extra in place and opens the wizard. Everything else
is a step here, each one a local command the wizard runs as a job with live output:

    newsreel setup-install engine        HyperFrames, its Chrome and the icons (npm ci in engine/)
    newsreel setup-install fonts         the free display and body fonts (OFL) into brand/fonts
    newsreel setup-install voice [--cuda]  .venv-tts with VoxCPM2 and its model (~8 GB)
    newsreel setup-install captions      Whisper in .venv (captions and the voice check)
    newsreel setup-install ollama-model --model <tag>   `ollama pull <tag>` of a model from the catalog
    newsreel hardware                    the machine and the best local LLM per task (newsreel/catalog/llm.json)

Progress lives in data/setup.json: which steps are done and when. Steps can be repeated.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

from .util import ENGINE, ROOT, data_dir, read, write

STEPS = ('machine', 'template', 'channel', 'llm', 'voice', 'brand', 'accounts', 'schedule', 'test')
FONTS = {'Sora.ttf': 'ofl/sora/Sora%5Bwght%5D.ttf', 'Manrope.ttf': 'ofl/manrope/Manrope%5Bwght%5D.ttf',
         'Sora-OFL.txt': 'ofl/sora/OFL.txt', 'Manrope-OFL.txt': 'ofl/manrope/OFL.txt'}
TEMPLATES = {
    'daily-news': {'label': 'Daily news', 'about': 'A daily episode (16:9) with the day\'s stories and vertical Shorts.',
                   'config': {'content': {'type': 'news-episode'}}},
    'long-form': {'label': 'Long-form video', 'about': 'One longer video on a topic, chaptered, without daily Shorts.',
                  'config': {'content': {'type': 'long-form'}}},
    'podcast': {'label': 'Audio podcast', 'about': 'An audio-first episode (the podcast feed), with a simple cover video.',
                'config': {'content': {'type': 'podcast'}}},
    'blank': {'label': 'Blank', 'about': 'Defaults only; set everything yourself.', 'config': {'content': {'type': 'news-episode'}}},
}


def state_file():
    return data_dir() / 'setup.json'


def state():
    f = state_file()
    s = read(f) if f.exists() else {}
    s.setdefault('done', {})
    return s


def mark(step: str, **info):
    if step not in STEPS:
        raise ValueError(f'unknown step {step!r}')
    s = state()
    s['done'][step] = {'at': datetime.now(timezone.utc).isoformat(timespec='seconds'), **info}
    write(state_file(), s)
    return s


def complete(s=None):
    s = s or state()
    return all(k in s['done'] for k in STEPS if k not in ('accounts', 'test'))  # accounts and the test video can wait


def next_step(s=None):
    s = s or state()
    return next((k for k in STEPS if k not in s['done']), None)


# ------------------------------------------------------------------ installs (run as jobs, print as they go)
def _run(cmd, cwd=ROOT, env=None):
    print('$', ' '.join(str(c) for c in cmd), flush=True)
    p = subprocess.run(cmd, cwd=cwd, env={**os.environ, **(env or {})})
    if p.returncode:
        raise SystemExit(f'failed ({p.returncode}): {" ".join(str(c) for c in cmd)}')


def install_engine():
    npm = shutil.which('npm') or shutil.which('npm.cmd')
    node = shutil.which('node')
    if not npm or not node:
        raise SystemExit('Node.js is missing: install the current LTS (https://nodejs.org) and run this step again.')
    _run([npm, 'ci', '--no-audit', '--no-fund'], cwd=ENGINE)
    _run([node, str(ENGINE / 'node_modules/hyperframes/bin/hyperframes.mjs'), 'browser', 'ensure'], cwd=ENGINE,
         env={'HYPERFRAMES_NO_TELEMETRY': '1'})
    return {'ok': True, 'step': 'engine'}


def install_fonts():
    d = ROOT / 'brand' / 'fonts'; d.mkdir(parents=True, exist_ok=True)
    got = []
    for name, path in FONTS.items():
        f = d / name
        if not f.exists():
            print('downloading', name, flush=True)
            with urllib.request.urlopen(f'https://github.com/google/fonts/raw/main/{path}', timeout=60) as r:
                f.write_bytes(r.read())
            got.append(name)
    return {'ok': True, 'step': 'fonts', 'downloaded': got}


def install_captions():
    """Whisper in the main environment: captions with word timings and the voice check."""
    _run([sys.executable, '-m', 'pip', 'install', '-r', str(ROOT / 'install' / 'requirements.txt')])
    return {'ok': True, 'step': 'captions'}


def install_voice(cuda=False):
    venv = ROOT / '.venv-tts'
    py = venv / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if not py.exists():
        _run([sys.executable, '-m', 'venv', str(venv)])
    _run([str(py), '-m', 'pip', 'install', '--upgrade', 'pip'])
    if cuda:
        _run([str(py), '-m', 'pip', 'install', 'torch', 'torchaudio', '--index-url', 'https://download.pytorch.org/whl/cu128'])
    _run([str(py), '-m', 'pip', 'install', '-r', str(ROOT / 'install' / 'requirements-tts.txt')])
    code = ("from huggingface_hub import snapshot_download; "
            f"snapshot_download('openbmb/VoxCPM2', local_dir={str(ROOT / 'models' / 'voxcpm')!r})")
    _run([str(py), '-c', code], env={'HF_HOME': str(ROOT / 'models' / 'hf')})
    return {'ok': True, 'step': 'voice'}


def ollama_base(env=None):
    """Where the Ollama server should answer. OLLAMA_HOST may name a bind address
    (0.0.0.0) that nothing can connect to, so it is read as this computer."""
    host = ((env if env is not None else os.environ).get('OLLAMA_HOST') or '').strip()
    if not host:
        return 'http://127.0.0.1:11434'
    if '://' not in host:
        host = 'http://' + host
    host = host.rstrip('/')
    for bind in ('0.0.0.0', '[::]', '::'):
        host = host.replace(f'://{bind}', '://127.0.0.1')
    return host


def ollama_running(base=None, opener=None):
    try:
        with (opener or urllib.request.urlopen)(f'{base or ollama_base()}/api/version', timeout=2) as r:
            return r.status == 200
    except (OSError, urllib.error.URLError):
        return False


def ensure_ollama(exe, base=None, popen=None, running=None, sleep=time.sleep, tries=60):
    """Start the Ollama server when it is installed but not running, so a download
    from the wizard never needs a terminal. Returns True when this call started it."""
    base = base or ollama_base()
    running = running or (lambda: ollama_running(base))
    if running():
        return False
    print('Ollama is installed but its server is not running; starting it...', flush=True)
    kwargs = {'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL, 'stdin': subprocess.DEVNULL}
    if os.name == 'nt':
        kwargs['creationflags'] = getattr(subprocess, 'CREATE_NO_WINDOW', 0) | getattr(subprocess, 'DETACHED_PROCESS', 0)
    else:
        kwargs['start_new_session'] = True
    (popen or subprocess.Popen)([exe, 'serve'], **kwargs)
    for _ in range(tries):
        sleep(0.5)
        if running():
            print('Ollama server is up.', flush=True)
            return True
    raise SystemExit('Ollama did not answer after starting it. Open the Ollama app once, then run this step again.')


def pull_model(tag: str):
    from . import hardware
    tags = {m['tag'] for m in hardware.catalog()['models']}
    if tag not in tags:
        raise SystemExit(f'{tag} is not in the catalog ({", ".join(sorted(tags))})')
    exe = shutil.which('ollama')
    if not exe:
        raise SystemExit('Ollama is not installed: get it at https://ollama.com/download, then run this step again.')
    ensure_ollama(exe)
    _run([exe, 'pull', tag])
    return {'ok': True, 'step': 'ollama-model', 'model': tag}
