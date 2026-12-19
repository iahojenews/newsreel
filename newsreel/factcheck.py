"""Fact check of the script, claim by claim, before the voice (#16 of the 16/12 plan).

Each turn's factual claims (numbers, dates, names, prices, what someone said or did) are checked against the
excerpts of the sources the edition read. A claim is `supported` (with the source id that says it), `partial`
(the source says something close but not that), or `unsupported` (no source says it). The result goes to
script/factcheck.json and to the review screen.

An unsupported claim no longer stops the edition (pedido de 18/12): `fix` asks the model to rewrite each turn that
has one so it says only what the sources say (or drops that part), checks again, and repeats a few times; a claim
that still has no source after that loses its sentence. Every change goes to script/factcheck-fixes.json and shows
on the review screen.

A rewrite must also make sense (18/12): a local model "fixed" a turn into "O YouTube Premium agora mostra como
plataformas sem adaptar para agilizar atenção tempo". Each rewrite is read again by the model as a listener would
(`incoherent`); one that does not make sense is sent back once with the reason, and a rewrite that still makes no
sense is refused: the turn keeps its old text, and its unsupported sentence is dropped at the end as before.

A check counts only for the words it read, and only when the pipeline itself ran it: each result is also recorded in
the channel's data folder (`data/factchecks.json`, outside the editions the writing agent may edit) with a digest of
the script. A result whose script changed since, or that the record does not hold, reads as no check at all. A check
that could not run is recorded as failed (`status: failed`), never as "nothing to fix", so the edition stops for
review instead of going on. `passed()` is what publishing on its own asks for.

    newsreel factcheck episodes/<edition>/episode.json
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from . import util
from .util import read, write


def digest(unit: Path) -> str:
    """The script's words, as the check reads them."""
    turns = read(Path(unit).resolve()).get('script_turns') or []
    text = json.dumps([[t.get('text') or '', t.get('voice_text') or ''] for t in turns], ensure_ascii=False)
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _ledger_file() -> Path:
    return util.data_dir() / 'factchecks.json'


def _ledger() -> dict:
    f = _ledger_file()
    try:
        return read(f) if f.exists() else {}
    except (OSError, ValueError):
        return {}


def save(unit: Path, out: dict) -> dict:
    """Writes script/factcheck.json and records the result for the current words of the script."""
    unit = Path(unit).resolve()
    out = {**out, 'digest': digest(unit)}
    write(unit.parent / 'script' / 'factcheck.json', out)
    led = {k: v for k, v in _ledger().items() if Path(k).exists()}  # an edition deleted since leaves no entry
    led[unit.as_posix()] = {'digest': out['digest'], 'ok': bool(out.get('ok')), 'status': out.get('status') or 'done'}
    write(_ledger_file(), led)
    return out


def failed(unit: Path, error: object) -> dict:
    """A check that could not run: recorded as failed, so the edition waits for a person."""
    return save(unit, {'ok': False, 'status': 'failed', 'error': str(error)[:300], 'claims': [], 'unsupported': 0,
                       'partial': 0})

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
    return save(unit, out)


def load(unit: Path) -> dict | None:
    """The check of the script as it is now, or None (never run, run on other words, or not run by the pipeline)."""
    unit = Path(unit).resolve()
    f = unit.parent / 'script' / 'factcheck.json'
    if not f.exists():
        return None
    try:
        out = read(f)
    except (OSError, ValueError):
        return None
    rec = _ledger().get(unit.as_posix())
    now = digest(unit)
    if not rec or rec.get('digest') != now or out.get('digest') != now:
        return None
    return {**out, 'ok': bool(rec.get('ok')) and rec.get('status') != 'failed', 'status': rec.get('status') or 'done'}


def passed(unit: Path) -> bool:
    """True only when the pipeline checked these very words and every claim has a source."""
    fc = load(unit)
    return bool(fc and fc.get('ok') and fc.get('status') == 'done')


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

SENSE_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['turns'], 'properties': {'turns': {'type': 'array', 'items': {
    'type': 'object', 'additionalProperties': False, 'required': ['turn', 'makes_sense', 'problem'],
    'properties': {'turn': {'type': 'integer'}, 'makes_sense': {'type': 'boolean'}, 'problem': {'type': 'string'}}}}}}

SENSE_PROMPT = """You proofread lines of a news video script in {language} before a voice reads them aloud.
For each numbered turn, answer makes_sense=false when any sentence in it would confuse a listener: broken grammar,
words in an order that means nothing, a verb or object missing, a sentence that stops mid-thought, or words strung
together without meaning. Example of a sentence that does NOT make sense: "O YouTube Premium agora mostra como
plataformas sem adaptar para agilizar atenção tempo". Do not judge facts, tone or style: only whether every sentence
reads as a clear, complete thought. When makes_sense is false, say in problem which sentence and why, in {language};
otherwise leave problem empty. Answer with every turn listed, by its number.

TURNS
{turns}
"""

RETRY_NOTE = """
Your last rewrite of these turns did not make sense to a listener. Write each one again as clear, complete sentences:
{problems}
"""


def incoherent(texts: dict, language: str, spec, chat) -> dict:
    """{turn number: problem} for the texts that do not make sense, read by the model as a listener. A model that
    does not answer judges nothing (the rewrite stands, as before this check)."""
    if not texts:
        return {}
    prompt = SENSE_PROMPT.replace('{language}', language).replace('{turns}', '\n'.join(f'{i}. {t}' for i, t in sorted(texts.items())))
    try:
        ans = chat(spec, [{'role': 'user', 'content': prompt}], schema=SENSE_SCHEMA, max_tokens=3000)
    except Exception:  # noqa: BLE001 - no verdict: nothing is refused
        return {}
    out = {}
    for r in (ans.get('data') or {}).get('turns') or []:
        if isinstance(r, dict) and r.get('turn') in texts and r.get('makes_sense') is False:
            out[r['turn']] = (r.get('problem') or '').strip() or 'does not make sense'
    return out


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


def _rewrites(ans: dict, bad: dict, turns: list) -> dict:
    """{turn number: new text} of the model's answer, for the turns asked about that it actually changed."""
    out = {}
    for r in (ans.get('data') or {}).get('turns') or []:
        i = r.get('turn'); new = (r.get('text') or '').strip()
        if i in bad and new and new != turns[i - 1].get('text'):
            out[i] = new
    return out


def fix(unit: Path, spec=None, chat=None, tries: int = 2) -> dict:
    """Rewrites the turns with unsupported claims and checks again, up to `tries` times; then drops the sentences
    still without a source (a turn left empty is dropped). Returns the last check, with 'fixes'."""
    from . import llm
    unit = Path(unit).resolve()
    spec = spec or llm.spec('main')
    log = []
    fc = load(unit)
    if not fc or fc.get('status') == 'failed':
        fc = check(unit, spec, chat)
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
        chat_ = chat or llm.chat; lang = d.get('language') or 'en-US'
        try:
            ans = chat_(spec, [{'role': 'user', 'content': prompt}], schema=FIX_SCHEMA, max_tokens=6000)
        except Exception as e:  # noqa: BLE001 - the fallback below still removes the sentences
            log.append({'round': n + 1, 'error': str(e)[:200]}); break
        new = _rewrites(ans, bad, turns)
        odd = incoherent(new, lang, spec, chat_)
        if odd:  # sent back once with the reason; what still makes no sense is refused
            again = prompt + RETRY_NOTE.replace('{problems}', '\n'.join(f'{i}. "{new[i]}": {why}' for i, why in sorted(odd.items())))
            try:
                retry = _rewrites(chat_(spec, [{'role': 'user', 'content': again}], schema=FIX_SCHEMA, max_tokens=6000),
                                  {i: bad[i] for i in odd}, turns)
            except Exception:  # noqa: BLE001 - nothing new: the refused rewrites stay refused
                retry = {}
            still = incoherent(retry, lang, spec, chat_)
            for i, why in odd.items():
                if i in retry and i not in still:
                    new[i] = retry[i]
                else:
                    # no 'action': the text did not change, so the review lists nothing for it; the log keeps why
                    log.append({'round': n + 1, 'turn_id': turns[i - 1].get('id'), 'refused': retry.get(i, new[i]),
                                'claims': bad[i], 'problem': still.get(i, why)})
                    new.pop(i)
        for i, text in sorted(new.items()):
            log.append({'round': n + 1, 'turn_id': turns[i - 1].get('id'), 'action': 'rewritten', 'claims': bad[i],
                        'before': turns[i - 1].get('text'), 'after': text})
            turns[i - 1]['text'] = text; turns[i - 1]['voice_text'] = text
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
    fc = save(unit, fc)
    write(unit.parent / 'script' / 'factcheck-fixes.json', {'fixes': log})
    return fc
