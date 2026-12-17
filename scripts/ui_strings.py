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
    out |= {'Language model', 'Writes the scripts on this computer (Ollama).'}  # serve._parts, local writer
    out |= set(re.findall(r"'label': '([^']+)', 'href'", (ROOT / 'newsreel/serve.py').read_text(encoding='utf-8')))  # serve._home_checklist
    out |= {'Install these first: {parts}', 'Claude Code is not installed on this computer.',
            'This page needs its access link. Open the address that "newsreel serve" printed (it carries the access token).'}  # serve.start_episode
    out |= {lbl for _k, lbl in serve.PRODUCTION_STAGES}  # serve.production_state
    out |= {'In production', 'Stopped', 'Cancelled', 'Published', 'Waiting for approval', 'Ready', 'Draft',  # serve.unit_state
            'Description', 'Captions', 'QA', 'Sources', 'Write the topic of the episode first.'}
    out |= set(re.findall(r"progress\('\w+', '([^']+)'", (ROOT / 'newsreel/make.py').read_text(encoding='utf-8')))  # make.progress steps
    vs = (ROOT / 'newsreel/voice_samples.py').read_text(encoding='utf-8')  # voice_samples: problems shown per recording
    out |= set(re.findall(r"problems\.append\('([^']+)'\)", vs)) | set(re.findall(r"raise ValueError\('([^']+)'\)", vs))
    for _k, _a, _cli, label, about in onboard.PARTS:
        out |= {label, about}
    out |= {label for label, _cols in onboard.PALETTES.values()} | {p[1] for p in onboard.FONT_PAIRS}  # brand choices
    for s in ('set color_names', 'set field_names'):  # labels kept in a dict inside a template
        for f in (ROOT / 'newsreel/ui/templates').glob('_*_form.html'):
            m = re.search(s + r' = (\{.*?\}) %', f.read_text(encoding='utf-8'), re.S)
            if m:
                out |= set(ast.literal_eval(m.group(1)).values())
    out |= {'Quit', 'About newsreel', 'Check for updates', 'newsreel {have} is up to date.',  # desktop menu and dialogs
            'Could not reach GitHub to check for updates. Try again later.',
            'Version {tag} of newsreel is available (you have {have}). Open the download page?'}
    for tp in onboard.TEMPLATES.values():
        out |= {tp['label'], tp['about']}
    cat = hardware.catalog()
    out |= set(cat['tasks']) | set(cat['tasks'].values()) | {'gpu', 'partial', 'cpu'}
    out |= set(re.findall(r"saved\(request, [^\n]*?, '([^']+)'\)", (ROOT / 'newsreel/serve.py').read_text(encoding='utf-8')))
    out |= {'Saved', 'Nothing changed', 'nothing changed', 'blocked (dry run only)', 'allowed when the owner authorizes it'}
    out |= native_strings()
    from newsreel import results
    out |= {x for pair in results.TESTS.values() for x in pair}  # results.next_tests, shown by the native Results page
    out |= {'Waiting for your review of the script', 'Waiting for your review: some claims have no source', 'Episode ready',
            'Approve', 'newsreel test'}  # make.resume / notify: the notice on the phone
    out |= {'Translating the script'}  # dub.make progress step
    out |= {'newsreel is already open.', 'newsreel on GitHub'}  # native app, lower-case on purpose
    return {s for s in out if re.search('[A-Za-z]', s) and not re.fullmatch(r'[a-z_]+(\.[a-z_]+)+.*', s)}  # config keys stay as they are


# Text in the native app's code that is not shown to people (names of programs, fonts, formats).
NOT_SHOWN = {'Consolas', 'HH:mm', 'Qt', 'YouTube · ', 'English', 'Português (Brasil)', 'Bluesky', 'Facebook', 'Instagram', 'Threads', 'Substack', 'Claude Code', 'Qt for Python (PySide6, LGPL)', 'VoxCPM2 (OpenBMB)', 'Whisper (OpenAI)', 'Ollama',
             'HyperFrames, Node.js, Chromium', 'FFmpeg', 'Google Fonts (SIL Open Font License)'}


def native_strings() -> set[str]:
    """Sentences and labels in the native app (newsreel/gui) and its shared logic (newsreel/appcore.py): every
    string literal that reads like English text, docstrings and code-like strings left out."""
    out: set[str] = set()
    core = ast.parse((ROOT / 'newsreel/appcore.py').read_text(encoding='utf-8'))
    out |= {n.args[0].value for n in ast.walk(core) if isinstance(n, ast.Call) and getattr(n.func, 'id', '') == 't'
            and n.args and isinstance(n.args[0], ast.Constant)}
    for f in (ROOT / 'newsreel/gui').glob('*.py'):
        tree = ast.parse(f.read_text(encoding='utf-8'))
        docs = {id(n.body[0].value) for n in ast.walk(tree)
                if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef)) and n.body and isinstance(n.body[0], ast.Expr)
                and isinstance(n.body[0].value, ast.Constant)}
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
                v = n.value
                if (re.match(r'[A-Z][a-z]', v) and not re.search(r'[<>{]/?[a-z]|\\|/|\.py\b|=', v) and v not in NOT_SHOWN
                        and not re.fullmatch(r'[A-Z][A-Za-z]+[A-Z]\w*', v)):  # CamelCase names are code
                    out.add(v)
                elif re.search(r'\{[a-z]+\}', v) and re.match(r'[A-Z(]', v) and ' ' in v:
                    out.add(v)
    return out


def missing(lang: str) -> list[str]:
    f = ROOT / 'newsreel/ui/i18n' / f'{lang}.json'
    have = json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}
    return sorted(s for s in strings() if s not in have)


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == '--missing':
        print('\n'.join(missing(sys.argv[2])))
    else:
        print('\n'.join(sorted(strings())))
