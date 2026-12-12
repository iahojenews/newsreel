"""Lists every English text the local UI shows, so each locale in newsreel/ui/i18n/ can be checked.

    python scripts/ui_strings.py            # print them
    python scripts/ui_strings.py --missing pt-BR   # the ones without a translation
"""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def strings() -> set[str]:
    out: set[str] = set()
    for f in (ROOT / 'newsreel/ui/templates').glob('*.html'):
        s = f.read_text(encoding='utf-8')
        out |= {m.group(1).replace("\\'", "'") for m in re.finditer(r"\bt\('((?:[^'\\]|\\.)*)'", s)}
        out |= {m.group(1) for m in re.finditer(r"\('/?[a-z_]*', '([^']+)'\)", s)}
        for m in re.finditer(r'set hints = (\{.*?\}) %', s, re.S):
            out |= set(ast.literal_eval(m.group(1)).values())
        m = re.search(r'set names = (\{.*?\}) %', s, re.S)
        if m:
            out |= set(ast.literal_eval(m.group(1)).values())
    from newsreel import hardware, onboard, serve
    out |= {a[2] for a in serve.ACTIONS.values()}
    for tp in onboard.TEMPLATES.values():
        out |= {tp['label'], tp['about']}
    cat = hardware.catalog()
    out |= set(cat['tasks']) | set(cat['tasks'].values()) | {'gpu', 'partial', 'cpu'}
    out |= set(re.findall(r"saved\(request, [^\n]*?, '([^']+)'\)", (ROOT / 'newsreel/serve.py').read_text(encoding='utf-8')))
    out |= {'Saved', 'Nothing changed', 'nothing changed', 'blocked (dry run only)', 'allowed when the owner authorizes it'}
    return {s for s in out if re.search('[A-Za-z]', s) and not re.fullmatch(r'[a-z_]+(\.[a-z_]+)+.*', s)}  # config keys stay as they are


def missing(lang: str) -> list[str]:
    f = ROOT / 'newsreel/ui/i18n' / f'{lang}.json'
    have = json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}
    return sorted(s for s in strings() if s not in have)


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == '--missing':
        print('\n'.join(missing(sys.argv[2])))
    else:
        print('\n'.join(sorted(strings())))
