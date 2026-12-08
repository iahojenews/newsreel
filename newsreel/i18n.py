"""Delivery language: the rules and labels that depend on the language the episode is spoken in.

The repository, its messages and its docs are in English. What the audience sees and hears (script,
captions, description, article, on-screen labels) is in the *delivery language*: the unit's
`language` field, or `channel.language` in config/channel.json. Each language has a file in
newsreel/locales/<code>.json; `en`, `pt-BR` and `es` ship with the project. A code such as `en-US` falls
back to `en`. To add a language, copy en.json, translate the word lists and labels, and add a test.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

LOCALES = Path(__file__).resolve().parent / 'locales'
_active: list[str] = []


def available():
    return sorted(p.stem for p in LOCALES.glob('*.json'))


@lru_cache(None)
def load(code: str):
    code = code or 'en'
    for name in (code, code.split('-')[0]):
        f = LOCALES / f'{name}.json'
        if f.exists():
            data = json.loads(f.read_text(encoding='utf-8'))
            data['code'] = code
            return data
    raise SystemExit(f'No locale for language "{code}". Available: {", ".join(available())}. See newsreel/i18n.py.')


def load_raw(code):
    """The locale file exactly as written, without any fallback."""
    f = LOCALES / f'{code}.json'
    if not f.exists():
        raise SystemExit(f'No locale file for "{code}".')
    return json.loads(f.read_text(encoding='utf-8'))


# Sections whose keys are words of the language (e.g. "gonna" -> "going to"), not
# structure: each locale has its own, so only the section itself must exist.
WORD_MAPS = {'voice.contractions'}


def _flat_keys(data, prefix=''):
    keys = set()
    for k, v in data.items():
        key = f'{prefix}.{k}' if prefix else k
        if isinstance(v, dict) and key not in WORD_MAPS:
            keys |= _flat_keys(v, key)
        else:
            keys.add(key)
    return keys


def check_locales(directory=None):
    """Compare every locale file with the base locale ('en').

    Returns (locales, problems); problems maps a code to
    {'missing': [...], 'extra': [...]}. The comparison uses the files
    as written: load() falls back to English at runtime, so comparing
    the loaded dicts would never see a missing key.
    """
    directory = Path(directory) if directory is not None else LOCALES
    base = _flat_keys(json.loads((directory / 'en.json').read_text(encoding='utf-8')))
    locales = sorted(p.stem for p in directory.glob('*.json'))
    problems = {}
    for code in locales:
        if code == 'en':
            continue
        keys = _flat_keys(json.loads((directory / f'{code}.json').read_text(encoding='utf-8')))
        missing = sorted(base - keys)
        extra = sorted(keys - base)
        if missing or extra:
            problems[code] = {'missing': missing, 'extra': extra}
    return locales, problems


def language_of(d=None):
    from .util import cfg
    return (d or {}).get('language') or cfg('channel.language') or 'en'


def use(d_or_code=None):
    """Make the language of a unit (manifest dict) or a language code the active one."""
    code = d_or_code if isinstance(d_or_code, str) else language_of(d_or_code)
    _active[:] = [code]
    return load(code)


def L():
    """The active locale (the channel's language until a unit is loaded with use())."""
    return load(_active[0] if _active else language_of())


def label(key, **kw):
    return L()['labels'][key].format(**kw)


def setting(path, default=None):
    """A config value that, when empty, falls back to the active locale's `defaults`."""
    from .util import cfg
    v = cfg(path)
    if v not in (None, '', []):
        return v
    return L().get('defaults', {}).get(path.split('.')[-1], default)
