"""Writes packaging/requirements.lock: every package the installed app needs, pinned with its SHA-256 hashes.

The Windows and Mac installers and the in-place update install from this file with --require-hashes, so a new user
gets exactly the versions this release was tested with, and a package changed on PyPI after the release is refused.
Run it after a change to the dependencies in pyproject.toml (tests/test_packaging.py checks that every one is here):

    python scripts/lock_requirements.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / 'packaging' / 'requirements.lock'
EXTRAS = ('ui', 'research', 'desktop', 'gui', 'api')  # the same as the installers and newsreel/delta.py
PYTHON = '3.12'


def main() -> int:
    uv = shutil.which('uv')
    if not uv:
        print('Needs uv (https://docs.astral.sh/uv/).'); return 1
    cmd = [uv, 'pip', 'compile', 'pyproject.toml', *(a for e in EXTRAS for a in ('--extra', e)), '--universal',
           '--python-version', PYTHON, '--generate-hashes', '--no-header', '-o', str(LOCK.relative_to(ROOT))]
    return subprocess.call(cmd, cwd=ROOT)


if __name__ == '__main__':
    sys.exit(main())
