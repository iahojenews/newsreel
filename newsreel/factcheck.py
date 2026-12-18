"""Fact check of the script, claim by claim, before the voice (#16 of the 16/12 plan).

Each turn's factual claims (numbers, dates, names, prices, what someone said or did) are checked against the
excerpts of the sources the edition read. A claim is `supported` (with the source id that says it), `partial`
(the source says something close but not that), or `unsupported` (no source says it). The result goes to
script/factcheck.json and to the review screen.

An unsupported claim no longer stops the edition (pedido de 18/12): `fix` asks the model to rewrite each turn that
has one so it says only what the sources say (or drops that part), checks again, and repeats a few times; a claim
that still has no source after that loses its sentence. Every change goes to script/factcheck-fixes.json and shows
on the review screen.

    newsreel factcheck episodes/<edition>/episode.json
"""
from __future__ import annotations

import re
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


FIX_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['turns'], 'properties': {'turns': {'type': 'array', 'items': {
    'type': 'object', 'additionalProperties': False, 'required': ['turn', 'text'],
    'properties': {'turn': {'type': 'integer'}, 'text': {'type': 'string'}}}}}}

FIX_PROMPT = """You fix a video script so every fact in it comes from its sources.
Below are turns of the script and, for each, the claims no source excerpt supports. Rewrite each turn so it keeps
its tone, length and spoken style, but every fact matches a source excerpt: correct the number, date or name the
source gives, or leave that fact out. Do not add facts. Keep the rest of the turn as it is. Write in {language}.
Answer with every turn listed, by its number, and its new text.

SOURCES
{sources}

TURNS TO FIX
{turns}
"""

_SENT = re.compile(r'(?<=[.!?…])\s+')


def _words(s: str) -> set:
    return {w for w in re.findall(r'\w+', (s or '').lower()) if len(w) > 2}


def _drop_sentence(text: str, claim: str) -> tuple[str, str]:
    """Takes out the sentence that best matches the claim; returns (new text, removed sentence)."""
    parts = [p for p in _SENT.split(text.strip()) if p.strip()]
    if not parts:
        return text, ''
    cw = _words(claim)
    best = max(range(len(parts)), key=lambda i: len(cw & _words(parts[i])) / (len(cw) or 1))
    gone = parts.pop(best)
    return ' '.join(parts), gone


def fix(unit: Path, spec=None, chat=None, tries: int = 2) -> dict:
    """Rewrites the turns with unsupported claims and checks again, up to `tries` times; then drops the sentences
    still without a source (a turn left empty is dropped). Returns the last check, with 'fixes'."""
    from . import llm
    unit = Path(unit).resolve()
    spec = spec or llm.spec('main')
    log = []
    fc = load(unit) or check(unit, spec, chat)
    for n in range(tries):
        if fc['ok']:
            break
        d = read(unit); turns = d.get('script_turns') or []
        bad: dict[int, list] = {}
        for c in fc['claims']:
            if c['verdict'] == 'unsupported' and 1 <= c.get('turn', 0) <= len(turns):
                bad.setdefault(c['turn'], []).append(c['claim'])
        if not bad:
            break
        listing = '\n\n'.join(f"{i}. {turns[i - 1].get('text', '')}\n   no source: " + '; '.join(cl) for i, cl in sorted(bad.items()))
        prompt = FIX_PROMPT.replace('{language}', d.get('language') or 'en-US').replace('{sources}', _sources(d, unit)).replace('{turns}', listing)
        try:
            ans = (chat or llm.chat)(spec, [{'role': 'user', 'content': prompt}], schema=FIX_SCHEMA, max_tokens=6000)
        except Exception as e:  # noqa: BLE001 - the fallback below still removes the sentences
            log.append({'round': n + 1, 'error': str(e)[:200]}); break
        for r in (ans.get('data') or {}).get('turns') or []:
            i = r.get('turn'); new = (r.get('text') or '').strip()
            if i in bad and new and new != turns[i - 1].get('text'):
                log.append({'round': n + 1, 'turn_id': turns[i - 1].get('id'), 'action': 'rewritten', 'claims': bad[i],
                            'before': turns[i - 1].get('text'), 'after': new})
                turns[i - 1]['text'] = new; turns[i - 1]['voice_text'] = new
        d['script_turns'] = turns; write(unit, d)
        fc = check(unit, spec, chat)
    if not fc['ok']:  # still without a source: the sentence goes, production does not wait for a person
        d = read(unit); turns = d.get('script_turns') or []
        for c in sorted((c for c in fc['claims'] if c['verdict'] == 'unsupported'), key=lambda c: -c.get('turn', 0)):
            i = c.get('turn', 0)
            if not 1 <= i <= len(turns):
                continue
            new, gone = _drop_sentence(turns[i - 1].get('text') or '', c['claim'])
            if not gone:
                continue
            entry = {'round': 'final', 'turn_id': turns[i - 1].get('id'), 'action': 'removed', 'claims': [c['claim']],
                     'before': turns[i - 1].get('text'), 'after': new}
            log.append(entry)
            c['verdict'] = 'removed'; c['note'] = (c.get('note') or '') + ' (sentence removed)'
            if new.strip():
                turns[i - 1]['text'] = new; turns[i - 1]['voice_text'] = new
            else:
                entry['action'] = 'turn removed'; turns[i - 1] = None
        d['script_turns'] = [t for t in turns if t]; write(unit, d)
        fc['unsupported'] = sum(c['verdict'] == 'unsupported' for c in fc['claims'])
        fc['ok'] = fc['unsupported'] == 0
    fc['fixes'] = log
    write(unit.parent / 'script' / 'factcheck.json', fc)
    write(unit.parent / 'script' / 'factcheck-fixes.json', {'fixes': log})
    return fc
