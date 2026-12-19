"""First-run setup driven from the browser (the setup wizard of `newsreel serve`).

The installer only puts Python, the .venv and the `ui` extra in place and opens the wizard. Everything else
is a step here, each one a local command the wizard runs as a job with live output:

    newsreel setup-install engine        HyperFrames, its Chrome and the icons (npm ci in engine/)
    newsreel setup-install fonts         the free display and body fonts (OFL) into brand/fonts
    newsreel setup-install voice [--cuda]  .venv-tts with VoxCPM2 and its model (~8 GB)
    newsreel setup-install captions      Whisper in .venv (captions and the voice check)
    newsreel setup-install ollama        Ollama itself (Homebrew or the official app on macOS, winget on Windows)
    newsreel setup-install ollama-model --model <tag>   `ollama pull <tag>` of a model from the catalog
    newsreel setup-install local --model <tag>          both: Ollama if missing, then the model
    newsreel setup-install vision [--dry-run]  the visual pack: face, cutout, depth and shot models (sizes said first;
                                         skipped on the low-disk profile; newsreel/catalog/vision.json)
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
from pathlib import Path

from .util import ENGINE, ROOT, data_dir, read, write

STEPS = ('machine', 'template', 'channel', 'llm', 'voice', 'brand', 'accounts', 'schedule', 'test')
# Free (OFL) families the visual-identity step offers, as paths in github.com/google/fonts. Each one lands in
# brand/fonts/<Family>.ttf (the engine finds a family by a file name that starts with it) plus its licence.
FONT_CATALOG = {
    'Sora': 'ofl/sora/Sora%5Bwght%5D.ttf', 'Manrope': 'ofl/manrope/Manrope%5Bwght%5D.ttf',
    'Space Grotesk': 'ofl/spacegrotesk/SpaceGrotesk%5Bwght%5D.ttf', 'Inter': 'ofl/inter/Inter%5Bopsz,wght%5D.ttf',
    'Bricolage Grotesque': 'ofl/bricolagegrotesque/BricolageGrotesque%5Bopsz,wdth,wght%5D.ttf', 'DM Sans': 'ofl/dmsans/DMSans%5Bopsz,wght%5D.ttf',
    'Fraunces': 'ofl/fraunces/Fraunces%5BSOFT,WONK,opsz,wght%5D.ttf', 'Source Sans 3': 'ofl/sourcesans3/SourceSans3%5Bwght%5D.ttf',
    'Outfit': 'ofl/outfit/Outfit%5Bwght%5D.ttf', 'Work Sans': 'ofl/worksans/WorkSans%5Bwght%5D.ttf',
}
# (key, label, display family, body family)
FONT_PAIRS = (('modern', 'Modern', 'Sora', 'Manrope'), ('technical', 'Technical', 'Space Grotesk', 'Inter'),
              ('bold', 'Expressive', 'Bricolage Grotesque', 'DM Sans'), ('editorial', 'Editorial', 'Fraunces', 'Source Sans 3'),
              ('friendly', 'Friendly', 'Outfit', 'Work Sans'))
_C = ('background', 'surface', 'primary', 'accent', 'highlight', 'good', 'bad', 'ink', 'soft')
PALETTES = {  # key -> (label, the nine brand colors)
    'night': ('Night', dict(zip(_C, ('#0E1116', '#1F3B4D', '#2EC4B6', '#FF9F1C', '#FFD166', '#8AC926', '#EF476F', '#F8F9FA', '#B8C4CC')))),
    'ocean': ('Ocean', dict(zip(_C, ('#0B1320', '#1C2E4A', '#4CC9F0', '#F72585', '#FFD60A', '#80ED99', '#FF5D73', '#F5F7FA', '#A9B4C2')))),
    'ember': ('Ember', dict(zip(_C, ('#140F0D', '#3A2018', '#FF6B35', '#F7C59F', '#FFE066', '#7BD389', '#E63946', '#FFF8F0', '#CDB8A8')))),
    'forest': ('Forest', dict(zip(_C, ('#0D1512', '#1E3A2F', '#52B788', '#F4A261', '#E9C46A', '#95D5B2', '#E76F51', '#F1F7F3', '#A7BDB2')))),
    'graphite': ('Graphite', dict(zip(_C, ('#0A0A0C', '#1A1B1F', '#3FB6C9', '#F26B4F', '#F2C66D', '#7FC8A9', '#F26B4F', '#EDEBE6', '#8C9099')))),
    'paper': ('Paper', dict(zip(_C, ('#F7F4EE', '#E8E1D5', '#1D3557', '#E63946', '#F4A261', '#2A9D8F', '#C1121F', '#14213D', '#5C677D')))),
}


def font_url(family: str) -> str:
    return f'https://github.com/google/fonts/raw/main/{FONT_CATALOG[family]}'


BUNDLED_FONTS = Path(__file__).resolve().parent / 'fonts'  # every catalog family ships with the app (OFL)


def bundled_font(family: str):
    p = BUNDLED_FONTS / f'{family}.ttf'
    return p if p.exists() else None


def font_installed(family: str) -> bool:
    return any((ROOT / 'brand' / 'fonts').glob(f'{family}*.ttf'))


TEMPLATES = {
    'daily-news': {'label': 'Daily news', 'about': 'A daily episode (16:9) with the day\'s stories and vertical Shorts.',
                   'config': {'content': {'type': 'news-episode'}}},
    'long-form': {'label': 'Long-form video', 'about': 'One longer video on a topic, chaptered, without daily Shorts.',
                  'config': {'content': {'type': 'long-form'}}},
    'podcast': {'label': 'Audio podcast', 'about': 'An audio-first episode (the podcast feed), with a simple cover video.',
                'config': {'content': {'type': 'podcast'}}},
    'blank': {'label': 'Blank', 'about': 'Defaults only; set everything yourself.', 'config': {'content': {'type': 'news-episode'}}},
}


# What the welcome screen offers to install after the three questions: (key, action in serve.ACTIONS,
# CLI after "newsreel", label, about). Each one is also a step of the full wizard.
PARTS = (
    ('engine', 'install-engine', 'setup-install engine', 'Video engine', 'Draws the scenes and thumbnails (Node and a headless Chrome).'),
    ('fonts', 'install-fonts', 'setup-install fonts', 'Fonts', 'The display and body fonts chosen for the brand.'),
    ('voice', 'install-voice', 'setup-install voice', 'Voice', 'Narration made on this computer (about 8 GB).'),
    ('captions', 'install-captions', 'setup-install captions', 'Captions', 'Word-timed captions and the voice check (Whisper).'),
)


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


def note(key: str):
    """Records a first-run event outside the wizard steps: 'welcome' (the three questions were answered)
    or 'skipped' (the owner went straight to the dashboard). Either one stops the first-run redirect."""
    if key not in ('welcome', 'skipped'):
        raise ValueError(f'unknown event {key!r}')
    s = state()
    s[key] = datetime.now(timezone.utc).isoformat(timespec='seconds')
    write(state_file(), s)
    return s


DRAFT_KEYS = ('step', 'template', 'writer', 'name', 'language', 'timezone', 'promise', 'audience', 'palette', 'fonts',
              'color_primary', 'color_accent', 'color_background', 'host_name', 'host_role', 'host_tone', 'voice_mode', 'voice_speed',
              'produce_at', 'publish_episode_at', 'weekly_edition_day', 'shorts_none', 'produce_mode', 'hours_before', 'batch_ahead',
              'days_shown', 'approve')


def draft_file():
    return data_dir() / 'welcome-draft.json'


def draft():
    """The welcome answers typed so far (not yet saved to config/channel.json)."""
    f = draft_file()
    return read(f) if f.exists() else {}


def save_draft(fields: dict):
    keep = {k: str(v)[:2000] for k, v in fields.items()
            if k in DRAFT_KEYS or (k.startswith(('handle_', 'short_', 'day_')) and len(k) <= 30)}
    write(draft_file(), keep)
    return keep


def clear_draft():
    draft_file().unlink(missing_ok=True)


def first_run(s=None):
    """True until the owner answers the welcome questions, skips them or completes any wizard step."""
    s = s or state()
    return not (s['done'] or s.get('welcome') or s.get('skipped'))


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


NODE_DIST = 'https://nodejs.org/dist/latest-v22.x/'


def portable_node(opener=urllib.request.urlopen) -> Path:
    """Node.js LTS from nodejs.org into tools/node (checked against the release's SHASUMS256), for a machine
    without Node: the installed app needs no administrator rights for it."""
    import hashlib
    import io
    import platform
    import tarfile
    import zipfile
    arch = {'arm64': 'arm64', 'aarch64': 'arm64', 'x86_64': 'x64', 'amd64': 'x64'}.get(platform.machine().lower(), 'x64')
    osn = {'darwin': 'darwin', 'win32': 'win'}.get(sys.platform, 'linux')
    ext = 'zip' if osn == 'win' else 'tar.gz'
    with opener(NODE_DIST + 'SHASUMS256.txt', timeout=60) as r:
        sums = r.read().decode()
    line = next(x for x in sums.splitlines() if x.endswith(f'-{osn}-{arch}.{ext}'))
    digest, name = line.split()
    print('downloading', name, flush=True)
    with opener(NODE_DIST + name, timeout=600) as r:
        blob = r.read()
    if hashlib.sha256(blob).hexdigest() != digest:
        raise SystemExit(f'{name}: checksum mismatch, not installed.')
    dest = ROOT / 'tools'; dest.mkdir(exist_ok=True)
    top = name.rsplit('.' + ext, 1)[0]
    if ext == 'zip':
        zipfile.ZipFile(io.BytesIO(blob)).extractall(dest)
    else:
        with tarfile.open(fileobj=io.BytesIO(blob)) as tf:
            tf.extractall(dest, filter='tar') if hasattr(tarfile, 'data_filter') else tf.extractall(dest)  # noqa: S202 - checked archive
    target = dest / 'node'
    if target.exists():
        shutil.rmtree(target)
    (dest / top).rename(target)
    return target if osn == 'win' else target / 'bin'


def install_engine():
    npm = shutil.which('npm') or shutil.which('npm.cmd')
    node = shutil.which('node')
    if not npm or not node:  # no Node.js on this machine: the app's own copy under tools/node
        bindir = portable_node()
        os.environ['PATH'] = os.pathsep.join([str(bindir), os.environ.get('PATH', '')])
        npm = shutil.which('npm', path=str(bindir)) or shutil.which('npm.cmd', path=str(bindir))
        node = shutil.which('node', path=str(bindir))
    if not npm or not node:
        raise SystemExit('Node.js is missing: install the current LTS (https://nodejs.org) and run this step again.')
    _run([npm, 'ci', '--no-audit', '--no-fund'], cwd=ENGINE)
    _run([node, str(ENGINE / 'node_modules/hyperframes/bin/hyperframes.mjs'), 'browser', 'ensure'], cwd=ENGINE,
         env={'HYPERFRAMES_NO_TELEMETRY': '1'})
    return {'ok': True, 'step': 'engine'}


def install_fonts():
    """Downloads the display and body families chosen for the brand (brand.fonts), with their OFL licence."""
    from .util import cfg
    d = ROOT / 'brand' / 'fonts'; d.mkdir(parents=True, exist_ok=True)
    got = []
    for family in dict.fromkeys((cfg('brand.fonts.display') or 'Sora', cfg('brand.fonts.body') or 'Manrope')):
        if font_installed(family):
            print('already here:', family, flush=True)
            continue
        if bundled_font(family):  # shipped with the app: no download
            shutil.copy2(bundled_font(family), d / f'{family}.ttf')
            lic = BUNDLED_FONTS / f'{family}-OFL.txt'
            if lic.exists():
                shutil.copy2(lic, d / f'{family}-OFL.txt')
            print('copied from the app:', family, flush=True); got.append(family)
            continue
        if family not in FONT_CATALOG:
            raise SystemExit(f'{family} is not in the font catalog: put {family}*.ttf in brand/fonts/ yourself.')
        print('downloading', family, flush=True)
        with urllib.request.urlopen(font_url(family), timeout=120) as r:
            (d / f'{family}.ttf').write_bytes(r.read())
        folder = FONT_CATALOG[family].rsplit('/', 1)[0]
        try:
            with urllib.request.urlopen(f'https://github.com/google/fonts/raw/main/{folder}/OFL.txt', timeout=60) as r:
                (d / f'{family}-OFL.txt').write_bytes(r.read())
        except OSError:
            print('licence not downloaded (OFL):', family, flush=True)
        got.append(family)
    return {'ok': True, 'step': 'fonts', 'downloaded': got}


def install_captions():
    """Whisper in the main environment: captions with word timings and the voice check."""
    _run([sys.executable, '-m', 'pip', 'install', '-r', str(ROOT / 'install' / 'requirements.txt')])
    return {'ok': True, 'step': 'captions'}


def _torch_of(py) -> tuple[str, str, str] | None:
    """(torch version, torchaudio version, its build: cuda, rocm or cpu) in the voice environment, or None without torch."""
    code = ('import torch, torchaudio; print(torch.__version__, torchaudio.__version__, '
            '"rocm" if getattr(torch.version, "hip", None) else "cuda" if torch.version.cuda else "cpu")')
    p = subprocess.run([str(py), '-c', code], capture_output=True, text=True)
    if p.returncode:
        return None
    t, a, build = p.stdout.split()[-3:]
    return t, a, build


def install_voice(cuda=None, run=None, torch_of=None, accel=None):
    """.venv-tts with VoxCPM2 and its model, with the PyTorch build that runs it best on this machine
    (hardware.accelerator): CUDA on NVIDIA (~20 s a turn instead of ~5 min on the processor, and PyPI's torch for
    Windows is CPU only), ROCm on AMD under Linux, PyPI's own on a Mac (Apple's GPU) or without a graphics card."""
    from . import hardware
    run = run or _run; torch_of = torch_of or _torch_of
    accel = accel or ('cuda' if cuda else hardware.accelerator())
    venv = ROOT / '.venv-tts'
    py = venv / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if not py.exists():
        run([sys.executable, '-m', 'venv', str(venv)])
    run([str(py), '-m', 'pip', 'install', '--upgrade', 'pip'])
    run([str(py), '-m', 'pip', 'install', '-r', str(ROOT / 'install' / 'requirements-tts.txt')])
    got = torch_of(py); index = hardware.TORCH_INDEX.get(accel)
    if index and got and got[2] != accel:
        # The newest torch and torchaudio that index builds for this card, a matched pair. Not the same version as PyPI's:
        # PyPI moves first (2.15.0 on PyPI when the CUDA indexes stopped at 2.14.1), and the pinned install failed.
        run([str(py), '-m', 'pip', 'install', '--force-reinstall', '--no-deps', 'torch', 'torchaudio', '--index-url', index])
    code = ("from huggingface_hub import snapshot_download; "
            f"snapshot_download('openbmb/VoxCPM2', local_dir={str(ROOT / 'models' / 'voxcpm')!r})")
    run([str(py), '-c', code], env={'HF_HOME': str(ROOT / 'models' / 'hf')})
    return {'ok': True, 'step': 'voice', 'accelerator': accel}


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


OLLAMA_MAC_ZIP = 'https://ollama.com/download/Ollama-darwin.zip'


def ollama_exe():
    """The ollama command: on PATH, or inside an Ollama.app this wizard (or the owner) put in Applications."""
    exe = shutil.which('ollama')
    if exe:
        return exe
    for app in (os.path.expanduser('~/Applications/Ollama.app'), '/Applications/Ollama.app'):
        f = os.path.join(app, 'Contents', 'Resources', 'ollama')
        if os.path.exists(f):
            return f
    return None


def install_ollama():
    """Installs Ollama (the local model runner) from a button, then starts its server. On macOS: Homebrew when
    present, else the official app from ollama.com into ~/Applications (no password needed)."""
    exe = ollama_exe()
    if exe:
        print('Ollama is already installed:', exe, flush=True)
    elif sys.platform == 'darwin':
        brew = shutil.which('brew')
        if brew:
            _run([brew, 'install', 'ollama'])
        else:
            import tempfile
            dest = os.path.expanduser('~/Applications'); os.makedirs(dest, exist_ok=True)
            print('downloading', OLLAMA_MAC_ZIP, flush=True)
            with tempfile.TemporaryDirectory() as tmp:
                z = os.path.join(tmp, 'ollama.zip')
                with urllib.request.urlopen(OLLAMA_MAC_ZIP, timeout=600) as r, open(z, 'wb') as f:
                    shutil.copyfileobj(r, f)
                _run(['ditto', '-x', '-k', z, dest])  # keeps the app's signature and permissions
        exe = ollama_exe()
    elif os.name == 'nt' and shutil.which('winget'):
        _run([shutil.which('winget'), 'install', '--id', 'Ollama.Ollama', '-e'])
        exe = ollama_exe()
    if not exe:
        raise SystemExit('Could not install Ollama here: get it at https://ollama.com/download, then run this step again.')
    ensure_ollama(exe)
    return {'ok': True, 'step': 'ollama', 'exe': exe}


def install_local_ai(tag: str):
    """One button for the local path: Ollama if missing, then the recommended model."""
    install_ollama()
    return {**pull_model(tag), 'step': 'local'}


def pull_model(tag: str):
    from . import hardware
    tags = {m['tag'] for m in hardware.catalog()['models']}
    if tag not in tags:
        raise SystemExit(f'{tag} is not in the catalog ({", ".join(sorted(tags))})')
    exe = ollama_exe()
    if not exe:
        raise SystemExit('Ollama is not installed: get it at https://ollama.com/download, then run this step again.')
    ensure_ollama(exe)
    _run([exe, 'pull', tag])
    return {'ok': True, 'step': 'ollama-model', 'model': tag}
