"""Which environment this copy of newsreel runs in: production or staging.

Staging is a separate checkout (usually of the `release-beta` branch) used to try changes before they reach
the channel. It runs the same pipeline on the same machine, with three guarantees enforced in code:

- nothing is published: every publisher refuses a real send and only dry runs work;
- its channel data (episodes/, data/) must live inside its own folder, never in production's;
- its tokens and state live in their own home (`~/.newsreel-staging/` unless NEWSREEL_HOME says otherwise).

The environment comes from the NEWSREEL_ENV variable or, when unset, `environment` in
config/channel.json. Anything missing means production, so an existing channel keeps working as is.
See docs/staging.md.
"""
from __future__ import annotations

import os
from pathlib import Path

from .util import ROOT, cfg, data_dir, episodes_dir

ENVIRONMENTS = ('production', 'staging')


def current():
    name = (os.environ.get('NEWSREEL_ENV') or cfg('environment') or 'production').strip().lower()
    if name not in ENVIRONMENTS:
        raise SystemExit(f'Unknown environment {name!r}: use one of {ENVIRONMENTS} (NEWSREEL_ENV or "environment" in config/channel.json).')
    return name


def is_staging():
    return current() == 'staging'


def home():
    """Folder for tokens and local state outside the repository."""
    env = os.environ.get('NEWSREEL_HOME')
    if env:
        return Path(env).expanduser()
    return Path.home() / ('.newsreel-staging' if is_staging() else '.newsreel')


def expand(path):
    """Expands ~; in staging the default ~/.newsreel/ paths move to the staging home, and a channel other
    than the default keeps its tokens in <home>/channels/<name>/ (each channel has its own accounts)."""
    from . import util
    p = str(path)
    if p.startswith('~/.newsreel/') and (is_staging() or os.environ.get('NEWSREEL_HOME') or util.CHANNEL):
        rest = p[len('~/.newsreel/'):]
        return home() / 'channels' / util.CHANNEL / rest if util.CHANNEL else home() / rest
    return Path(p).expanduser()


def publish_blocked(platform, dry_run):
    """None when the call may go ahead; otherwise the result a publisher returns instead of sending."""
    if dry_run or not is_staging():
        return None
    return {'ok': False, 'stage': 'environment', 'environment': 'staging',
            'errors': [f'Staging never publishes to {platform}. Use the dry run here; publish from the production folder.']}


def _inside(path: Path, root: Path):
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def isolation_problems():
    """In staging, channel data must stay inside this checkout so production files are never touched."""
    if not is_staging():
        return []
    out = []
    for name, p in (('paths.episodes', episodes_dir()), ('paths.data', data_dir())):
        if not _inside(p, ROOT):
            out.append(f'{name} points outside the staging folder ({p}); keep staging data inside {ROOT}.')
    return out


def describe():
    problems = isolation_problems()
    return {'environment': current(), 'root': str(ROOT), 'episodes': str(episodes_dir()), 'data': str(data_dir()),
            'home': str(home()), 'publishing': 'blocked (dry run only)' if is_staging() else 'allowed when the owner authorizes it',
            'isolated': not problems, 'problems': problems}
