"""Project setup for a pip-installed engine: setup-engine and init-project.

When the engine is installed from PyPI there is no repository checkout
to copy from, so the files these commands need ship with the package
(newsreel/engine/ and newsreel/templates/; see scripts/sync_package_data.py,
which keeps those copies identical to engine/, .claude/skills/newsreel/,
config/channel.example.json and AGENTS.md). When run from a checkout,
the same files are read from the checkout instead.
"""

import shutil
import subprocess
import urllib.request
import zipfile
from pathlib import Path

from .util import PKG, ROOT

RELEASE_ASSET = 'demo-media.zip'
RELEASE_URL = 'https://github.com/iahojenews/newsreel/releases/latest/download/demo-media.zip'


def _copy(src, dst):
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)


def engine_source():
    """Where the render engine files (package.json, package-lock.json) live."""
    packaged = PKG / 'engine'
    if (packaged / 'package.json').exists():
        return packaged
    return ROOT / 'engine'


def template_source():
    """Where the project template (skill, example config, AGENTS.md) lives."""
    packaged = PKG / 'templates'
    if (packaged / 'AGENTS.md').exists():
        return packaged
    return ROOT


def setup_engine(folder='engine', install=True, run=subprocess.run):
    """Copy the render engine into folder and install its dependencies.

    Copies package.json and package-lock.json from the packaged engine
    (or the checkout) and runs 'npm ci' there, unless install is False.
    Without a lockfile the install falls back to 'npm install', which
    writes one. Returns a summary dict.
    """
    folder = Path(folder)
    src = engine_source()
    for name in ('package.json', 'package-lock.json'):
        f = src / name
        if f.exists():
            _copy(f, folder / name)
    if not (folder / 'package.json').exists():
        raise SystemExit(f'engine package.json not found in {src}')
    installed = False
    if install:
        cmd = ['npm', 'ci' if (folder / 'package-lock.json').exists() else 'install']
        try:
            run(cmd, cwd=folder, check=True)
        except subprocess.CalledProcessError as e:
            raise SystemExit(f'{" ".join(cmd)} failed in {folder}: {e}')
        installed = True
    return {'engine': str(folder), 'installed': installed}


def _template_file(root, *names):
    """First existing path among names, relative to root."""
    for name in names:
        p = root / name
        if p.exists():
            return p
    return None


def init_project(folder, template_root=None):
    """Start a new channel project from the bundled template.

    Copies the skill (.claude/skills/newsreel), the example channel
    config (as config/channel.json, ready to edit) and AGENTS.md into
    folder. Refuses to overwrite an existing channel.json.
    """
    folder = Path(folder)
    root = Path(template_root) if template_root is not None else template_source()
    skill = _template_file(root, '.claude/skills/newsreel', 'skills/newsreel')
    example = _template_file(root, 'config/channel.example.json', 'channel.example.json')
    agents = _template_file(root, 'AGENTS.md')
    missing = [n for n, p in (('skill', skill), ('channel example', example), ('AGENTS.md', agents)) if p is None]
    if missing:
        raise SystemExit(f'project template is missing {", ".join(missing)} in {root}')
    dest_config = folder / 'config' / 'channel.json'
    if dest_config.exists():
        raise SystemExit(f'{dest_config} already exists; refusing to overwrite it')
    _copy(skill, folder / '.claude' / 'skills' / 'newsreel')
    _copy(example, dest_config)
    _copy(agents, folder / 'AGENTS.md')
    return {'project': str(folder), 'files': [str(folder / '.claude' / 'skills' / 'newsreel'), str(dest_config), str(folder / 'AGENTS.md')]}


def download_demo_media(dest=None, url=RELEASE_URL, opener=urllib.request.urlopen):
    """Download the demo material (demo-media.zip, latest GitHub release).

    The zip holds examples/openui (the real Short's manifest, script and
    narration) that `newsreel demo` renders. The wheel does not ship it; this
    fetches it on demand from the release asset published by
    .github/workflows/release.yml. By default it lands where demo reads it.
    """
    dest = Path(dest) if dest is not None else ROOT / 'examples' / 'openui'
    dest.mkdir(parents=True, exist_ok=True)
    try:
        with opener(url) as r:
            data = r.read()
    except Exception as e:
        raise SystemExit(f'could not download the demo material from {url}: {e}')
    tmp = dest / RELEASE_ASSET
    tmp.write_bytes(data)
    try:
        with zipfile.ZipFile(tmp) as z:
            names = z.namelist()
            z.extractall(dest)
    except zipfile.BadZipFile as e:
        raise SystemExit(f'{RELEASE_ASSET} from {url} is not a zip file: {e}')
    finally:
        tmp.unlink(missing_ok=True)
    return {'dest': str(dest), 'files': names}
