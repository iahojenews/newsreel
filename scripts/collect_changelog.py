"""Move changelog.d/ fragments into CHANGELOG.md under a new version.

Usage: python scripts/collect_changelog.py X.Y.Z [--date YYYY-MM-DD] [--dry-run]

Lines already under "## [Unreleased]" in CHANGELOG.md are kept and merged with the fragments.
"""
from __future__ import annotations

import argparse
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = ('added', 'changed', 'deprecated', 'removed', 'fixed', 'security')
FRAGMENT = re.compile(r'^(?P<name>[\w-]+)\.(?P<section>' + '|'.join(SECTIONS) + r')\.md$')


def fragments(folder: Path):
    out = {s: [] for s in SECTIONS}; files = []
    for f in sorted(folder.glob('*.md')):
        m = FRAGMENT.match(f.name)
        if not m:
            continue
        lines = []
        for ln in f.read_text(encoding='utf-8').splitlines():
            if not ln.strip():
                continue
            if lines and ln[:1].isspace() and not ln.lstrip().startswith('- '):
                lines[-1] += ' ' + ln.strip()  # a bullet wrapped over indented lines stays one bullet
            else:
                lines.append(ln.rstrip())
        out[m['section']] += [ln if ln.startswith('- ') else f'- {ln}' for ln in lines]
        files.append(f)
    return out, files


def unreleased(text: str):
    """(before, {section: [lines]}, after) around the [Unreleased] block."""
    m = re.search(r'^## \[Unreleased\]\s*$', text, re.M)
    if not m:
        raise SystemExit('CHANGELOG.md has no "## [Unreleased]" heading.')
    nxt = re.search(r'^## \[', text[m.end():], re.M)
    end = m.end() + (nxt.start() if nxt else len(text) - m.end())
    block, cur, found = text[m.end():end], None, {s: [] for s in SECTIONS}
    for ln in block.splitlines():
        h = re.match(r'^### (\w+)', ln)
        if h:
            cur = h[1].lower(); continue
        if cur in found and ln.strip():
            found[cur].append(ln.rstrip())
    return text[:m.end()], found, text[end:]


def render(version: str, day: str, entries):
    parts = [f'## [{version}] — {day}', '']
    for s in SECTIONS:
        if entries[s]:
            parts += [f'### {s.capitalize()}'] + entries[s] + ['']
    return '\n'.join(parts)


def collect(version: str, day: str, root: Path = ROOT, dry_run=False):
    log = root / 'CHANGELOG.md'
    frags, files = fragments(root / 'changelog.d')
    head, old, tail = unreleased(log.read_text(encoding='utf-8'))
    entries = {s: old[s] + frags[s] for s in SECTIONS}
    if not any(entries.values()):
        raise SystemExit('Nothing to release: no fragments and an empty [Unreleased] section.')
    text = head.rstrip() + '\n\n' + render(version, day, entries) + '\n' + tail.lstrip('\n')
    if not dry_run:
        log.write_text(text, encoding='utf-8')
        for f in files:
            f.unlink()
    return {'version': version, 'fragments': [f.name for f in files], 'entries': sum(len(v) for v in entries.values())}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('version'); p.add_argument('--date', default=date.today().isoformat()); p.add_argument('--dry-run', action='store_true')
    x = p.parse_args(argv)
    print(collect(x.version.lstrip('v'), x.date, dry_run=x.dry_run))


if __name__ == '__main__':
    main()
