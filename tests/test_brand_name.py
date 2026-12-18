"""The product is written "Newsreel" in every text a person reads: the app (both UIs and their translations), the
installers, the website in its three languages, the README and the docs. Only the logo keeps the lower-case
"newsreel" (the wordmark beside the icon), and so do the things that are code: the package, the CLI commands
(`newsreel make`), paths such as ~/.newsreel and URLs."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMMANDS = set(re.findall(r"add_parser\('([\w-]+)'", (ROOT / 'newsreel' / 'cli.py').read_text(encoding='utf-8')))
LOWER = re.compile(r'(?<![\w./~\-@#$`"\'])newsreel(?![\w/\-]|\.[a-z])')


def lower_case_names(text: str) -> list[str]:
    """Each prose "newsreel" in text, with what follows it; a CLI command (newsreel tts) is code, not a name."""
    out = []
    for m in LOWER.finditer(text):
        after = text[m.end():m.end() + 30]
        cmd = re.match(r' ([\w-]+)', after)
        if not (cmd and cmd.group(1) in COMMANDS):
            out.append(text[max(0, m.start() - 30):m.end() + 30])
    return out


def test_the_app_translations_write_newsreel_with_a_capital_n():
    bad = [x for k, v in json.loads((ROOT / 'newsreel/ui/i18n/pt-BR.json').read_text(encoding='utf-8')).items()
           for x in lower_case_names(k) + lower_case_names(v)]
    assert bad == []


def test_the_website_writes_newsreel_with_a_capital_n_except_in_the_logo():
    bad = {}
    for page in (ROOT / 'docs').rglob('*.html'):
        text = page.read_text(encoding='utf-8')
        text = text.replace('<span>newsreel</span>', '')  # the wordmark beside the icon
        text = re.sub(r'<code>.*?</code>|https?://[^\s"\'<>]+', '', text, flags=re.S)
        found = lower_case_names(re.sub(r'<[^>]+>', ' ', text))
        if found:
            bad[str(page.relative_to(ROOT))] = found
    assert bad == {}


def test_the_window_shows_only_the_product_name():
    src = (ROOT / 'newsreel/gui/window.py').read_text(encoding='utf-8')
    assert "self.setWindowTitle('Newsreel')" in src
