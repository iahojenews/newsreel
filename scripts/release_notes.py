"""Write the GitHub release notes of a version from CHANGELOG.md, grouped by kind of change.

Usage:
  python scripts/release_notes.py X.Y.Z                 # notes of one version, to stdout
  python scripts/release_notes.py vX.Y.Z-beta.N         # a pre-release: [Unreleased] + changelog.d/ fragments
  python scripts/release_notes.py X.Y.Z --output notes.md

The release workflow passes the tag and uses the output as the release body (body_path), so the notes
always match CHANGELOG.md: New features (Added), Changes (Changed), Bug fixes (Fixed), Security,
Deprecated and Removed. A version that is not in CHANGELOG.md is an error, so a release never goes
out with empty notes.
"""
from __future__ import annotations

import argparse
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = 'iahojenews/newsreel'
_spec = importlib.util.spec_from_file_location('collect_changelog', Path(__file__).with_name('collect_changelog.py'))
cc = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(cc)

# Keep a Changelog section -> heading in the release notes, in the order they are shown
HEADINGS = {
    'added': 'New features',
    'changed': 'Changes',
    'fixed': 'Bug fixes',
    'security': 'Security',
    'deprecated': 'Deprecated',
    'removed': 'Removed',
}


def parse_block(block: str) -> dict:
    """{section: [bullet lines]} of one version's block of CHANGELOG.md."""
    found, cur = {s: [] for s in HEADINGS}, None
    for ln in block.splitlines():
        h = re.match(r'^###\s+(\w+)', ln)
        if h:
            cur = h[1].lower(); continue
        if re.match(r'^\[[^\]]+\]:\s', ln):
            cur = None; continue  # the link references at the end of the file are not entries
        if cur in found and ln.strip():
            if ln[:1].isspace() and found[cur] and not ln.lstrip().startswith('- '):
                found[cur][-1] += ' ' + ln.strip()  # a wrapped bullet stays one bullet
            else:
                found[cur].append(ln.rstrip())
    return found


def versions(text: str) -> dict:
    """{version: block} for every '## [X.Y.Z]' heading of CHANGELOG.md (Unreleased included)."""
    heads = list(re.finditer(r'^## \[([^\]]+)\][^\n]*$', text, re.M))
    return {m[1]: text[m.end():(heads[i + 1].start() if i + 1 < len(heads) else len(text))] for i, m in enumerate(heads)}


def previous_tag(text: str, version: str):
    order = [v for v in versions(text) if v.lower() != 'unreleased']
    i = order.index(version) if version in order else -1
    return f'v{order[i + 1]}' if 0 <= i < len(order) - 1 else None


def render(entries: dict, tag: str, prev) -> str:
    parts = []
    for s, title in HEADINGS.items():
        if entries.get(s):
            parts += [f'## {title}', ''] + entries[s] + ['']
    if not parts:
        raise SystemExit(f'No entries for {tag}: CHANGELOG.md has nothing to put in the release notes.')
    link = f'https://github.com/{REPO}/compare/{prev}...{tag}' if prev else f'https://github.com/{REPO}/commits/{tag}'
    parts += [f'**Full changelog**: [CHANGELOG.md](https://github.com/{REPO}/blob/{tag}/CHANGELOG.md) · [{prev + "..." + tag if prev else "commits"}]({link})', '']
    return '\n'.join(parts)


def notes(tag: str, root: Path = ROOT) -> str:
    version = tag[1:] if tag.startswith('v') else tag
    tag = f'v{version}'
    text = (root / 'CHANGELOG.md').read_text(encoding='utf-8')
    blocks = versions(text)
    if version in blocks:
        return render(parse_block(blocks[version]), tag, previous_tag(text, version))
    base = version.split('-', 1)[0]
    if '-' in version and base not in blocks:
        # a pre-release (vX.Y.Z-beta.N) cut on beta: what is waiting under [Unreleased] and in changelog.d/
        _, old, _ = cc.unreleased(text)
        frags, _ = cc.fragments(root / 'changelog.d')
        entries = {s: old.get(s, []) + frags.get(s, []) for s in HEADINGS}
        released = [v for v in blocks if v.lower() != 'unreleased']
        return render(entries, tag, f'v{released[0]}' if released else None)
    if '-' in version:
        return render(parse_block(blocks[base]), tag, previous_tag(text, base))
    raise SystemExit(f'CHANGELOG.md has no "## [{version}]" section: run scripts/collect_changelog.py {version} in the release PR.')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('tag'); p.add_argument('--output')
    a = p.parse_args(argv)
    body = notes(a.tag)
    if a.output:
        Path(a.output).write_text(body, encoding='utf-8')
    else:
        print(body)


if __name__ == '__main__':
    main()
