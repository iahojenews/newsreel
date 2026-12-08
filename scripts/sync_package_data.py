"""Copy the files setup-engine and init-project ship into the package.

The engine files and the project template live at the repository root,
where they are edited. This script copies them into newsreel/engine and
newsreel/templates so they ship inside the wheel as package data. Run it
after changing any of the sources, and commit the copies.
"""

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / 'newsreel'


def _copy(src, dst):
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)


def main():
    _copy(ROOT / 'engine' / 'package.json', PKG / 'engine' / 'package.json')
    _copy(ROOT / 'engine' / 'package-lock.json', PKG / 'engine' / 'package-lock.json')
    _copy(ROOT / 'AGENTS.md', PKG / 'templates' / 'AGENTS.md')
    _copy(ROOT / 'config' / 'channel.example.json', PKG / 'templates' / 'channel.example.json')
    _copy(ROOT / '.claude' / 'skills' / 'newsreel', PKG / 'templates' / 'skills' / 'newsreel')


if __name__ == '__main__':
    main()
