"""Fact check of the script, claim by claim, before the voice (#16 of the 16/12 plan).

Each turn's factual claims (numbers, dates, names, prices, what someone said or did) are checked against the
excerpts of the sources the edition read. A claim is `supported` (with the source id that says it), `partial`
(the source says something close but not that), or `unsupported` (no source says it). The result goes to
script/factcheck.json and to the review screen; an unsupported claim stops the edition before the voice.

    newsreel factcheck episodes/<edition>/episode.json
"""
from __future__ import annotations

from pathlib import Path

from .util import read, write

SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['claims'], 'properties': {'claims': {'type': 'array', 'items': {
    'type': 'object', 'additionalProperties': False, 'required': ['turn', 'claim', 'verdict', 'source_id', 'note'],
    'properties': {'turn': {'type': 'integer'}, 'claim': {'type': 'string'},
                   'verdict': {'type': 'string', 'enum': ['supported', 'partial', 'unsupported']},
                   'source_id': {'type': 'string'}, 'note': {'type': 'string'}}}}}}

PROMPT = """You check a video script against its sources before it is recorded.
For each numbered turn below, list every factual claim (numbers, dates, names, prices, availability, what a company
or person said or did). Opinions, advice and transitions are not claims. For each claim answer:
- supported: a source excerpt says it (give its id);
- partial: a source says something close but not exactly that (say what differs in note);
- unsupported: no excerpt says it (source_id empty).
Answer only from the excerpts. Write the note in {language}.

SOURCES
{sources}

TURNS
{turns}
"""


def _sources(d: dict, unit: Path) -> str:
    out = []
    for s in d.get('sources') or []:
        full = unit.parent / 'research' / f"{s['id']}.txt"
        text = full.read_text(encoding='utf-8', errors='replace')[:6000] if full.exists() else s.get('excerpt') or ''
        out.append(f"[{s['id']}] {s.get('publisher', '')} · {s.get('title', '')}\n{text}")
    return '\n\n'.join(out)


def check(unit: Path, spec=None, chat=None) -> dict:
    """Runs the check and writes script/factcheck.json: {'ok', 'claims', 'unsupported', 'partial'}."""
    from . import llm
    unit = Path(unit).resolve(); d = read(unit)
    turns = d.get('script_turns') or []
    if not turns:
        raise SystemExit('No script to check yet.')
    spec = spec or llm.spec('main')
    prompt = PROMPT.replace('{language}', d.get('language') or 'en-US').replace('{sources}', _sources(d, unit)) \
        .replace('{turns}', '\n'.join(f"{i + 1}. {t.get('text', '')}" for i, t in enumerate(turns)))
    ans = (chat or llm.chat)(spec, [{'role': 'user', 'content': prompt}], schema=SCHEMA, max_tokens=8000)
    claims = (ans.get('data') or {}).get('claims') or []
    ids = {s['id'] for s in d.get('sources') or []}
    for c in claims:  # a source id the model made up does not count as support
        if isinstance(c.get('source_id'), str):  # "[s1]" as the sources are listed in the prompt is still s1
            c['source_id'] = c['source_id'].strip().strip('[]()').strip()
        if c['verdict'] != 'unsupported' and c.get('source_id') not in ids:
            c['verdict'] = 'unsupported'; c['note'] = (c.get('note') or '') + ' (source id not in the edition)'
    for c in claims:
        c['turn_id'] = turns[c['turn'] - 1].get('id') if 1 <= c.get('turn', 0) <= len(turns) else None
    out = {'by': spec.label, 'usd': ans.get('usd', 0), 'ok': not any(c['verdict'] == 'unsupported' for c in claims), 'claims': claims,
           'unsupported': sum(c['verdict'] == 'unsupported' for c in claims), 'partial': sum(c['verdict'] == 'partial' for c in claims)}
    write(unit.parent / 'script' / 'factcheck.json', out)
    return out


def load(unit: Path) -> dict | None:
    f = Path(unit).resolve().parent / 'script' / 'factcheck.json'
    return read(f) if f.exists() else None
