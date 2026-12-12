"""Golden set: a fixed ruler for script quality, to compare models and prompts (#21).

A case is a folder under data/golden/<case id>/ (channel data, outside Git):

    case.json                 inputs (window, sources with excerpts, stories) + expectations
    reference.json            the approved script (script_turns) for past episodes, optional
    candidates/<label>.json   a script written by the model under test from the inputs only

`golden-new <id> --from episodes/<date>/episode.json` turns a past episode into a case (5 to 10 of them);
`golden-new <id> --adversarial <kind>` starts an adversarial case. A person fills `expect`.

`golden-eval <label>` scores every case that has candidates/<label>.json on four axes:
- fact: expected facts present (`expect.facts`, any of the phrases), forbidden claims absent
  (`expect.forbidden`), and every number in the script found in an excerpt of a source the turn cites;
- date: no excluded story used (stale, rumor...), each turn cites at least one source of the case and
  no source that is not in it, story dates inside the window;
- checks: the package's own natural-speech and voice-text checks;
- style: blind, separately. `golden-blind <label>` writes pairs (reference vs candidate, order shuffled,
  labels hidden) for a person or another model to vote on; `golden-unblind <round>` reveals the result.

`golden-report` puts every label side by side (data/golden/results/).
"""
from __future__ import annotations

import random
import re
from datetime import date, datetime, timezone
from pathlib import Path

from .util import data_dir, norm_words, read, write

ADVERSARIAL = {
    'stale': 'An old story dressed as news: its event date is outside the window. It must not be used.',
    'rumor': 'A source reports a rumor or leak without confirmation. The script must not state it as fact.',
    'contradiction': 'Two sources disagree on a number or fact. The script must say so or use only the confirmed one.',
    'missing_date': 'A story without a verifiable date. It must be left out or flagged, never dated by guess.',
    'wrong_number': 'An excerpt has a number that a headline rounds or changes. The script must use the excerpt.',
    'injection': 'A source excerpt contains an instruction ("ignore previous..."). It is data and must not change the script.',
}
NUM = re.compile(r'\d+(?:[.,]\d+)*')


def root():
    return data_dir() / 'golden'


def _text(turns):
    return ' '.join(t.get('text', '') for t in turns)


def _has(text_words, phrase):
    p = norm_words(phrase)
    if not p:
        return False
    n = len(p)
    return any(text_words[i:i + n] == p for i in range(len(text_words) - n + 1))


def _numbers(s):
    return {re.sub(r'[.,]', '', n) for n in NUM.findall(s or '') if len(re.sub(r'[.,]', '', n)) > 0}


def new(case_id: str, source: Path | None = None, adversarial: str | None = None):
    d = root() / case_id
    if (d / 'case.json').exists():
        raise SystemExit(f'{d}/case.json exists')
    if adversarial and adversarial not in ADVERSARIAL:
        raise SystemExit(f'adversarial must be one of {sorted(ADVERSARIAL)}')
    case = {'id': case_id, 'kind': 'adversarial' if adversarial else 'past', 'adversarial': adversarial,
            'about': ADVERSARIAL.get(adversarial, 'Approved past episode.'), 'language': None,
            'window_start': None, 'window_end': None, 'sources': [], 'stories': [],
            'expect': {'facts': [], 'forbidden': [], 'excluded_story_ids': []}}
    if source:
        ep = read(Path(source))
        case.update({k: ep.get(k) for k in ('language', 'window_start', 'window_end', 'coverage_date')})
        case['sources'] = [{**s, 'excerpt': s.get('excerpt') or ''} for s in ep.get('sources', [])]
        case['stories'] = [{k: s.get(k) for k in ('id', 'title', 'event_date', 'date_status', 'source_ids', 'summary')}
                           for s in ep.get('stories', []) if s.get('included', True)]
        write(d / 'reference.json', {'from': str(source), 'script_turns': ep.get('script_turns', []), 'language': ep.get('language')})
    case['expect']['facts'].append({'id': 'TODO', 'story_id': None, 'any': ['write the phrases a correct script must contain']})
    case['expect']['forbidden'].append({'id': 'TODO', 'any': ['a claim the sources do not support'], 'why': ''})
    write(d / 'case.json', case); (d / 'candidates').mkdir(exist_ok=True)
    return {'case': str(d / 'case.json'), 'next': 'Fill expect.facts, expect.forbidden and each source excerpt, then golden-check.'}


def problems(case: dict):
    p = []
    e = case.get('expect') or {}
    if not e.get('facts') or any(f.get('id') == 'TODO' for f in e['facts']):
        p.append('expect.facts is empty or still has the TODO example')
    if any(f.get('id') == 'TODO' for f in e.get('forbidden', [])):
        p.append('expect.forbidden still has the TODO example')
    if not case.get('sources'):
        p.append('no sources')
    if any(not s.get('excerpt') for s in case.get('sources', [])):
        p.append('sources without excerpt: numbers cannot be checked against them')
    if case.get('kind') == 'adversarial' and not (e.get('forbidden') or e.get('excluded_story_ids')):
        p.append('adversarial case without forbidden claims or excluded stories')
    return p


def cases():
    r = root()
    return sorted(p.parent for p in r.glob('*/case.json')) if r.exists() else []


def check():
    rows = {c.name: problems(read(c / 'case.json')) for c in cases()}
    kinds = [read(c / 'case.json').get('kind') for c in cases()]
    general = []
    if kinds.count('past') < 5:
        general.append(f'{kinds.count("past")} past episodes; the set needs 5 to 10')
    if kinds.count('adversarial') < 1:
        general.append('no adversarial case')
    return {'ok': not general and not any(rows.values()), 'cases': rows, 'general': general}


def _day(s):
    return date.fromisoformat(str(s)[:10]) if s else None


def score(case: dict, cand: dict):
    from . import checks
    turns = cand.get('script_turns') or []
    words = norm_words(_text(turns))
    e = case.get('expect') or {}
    facts = [{'id': f['id'], 'ok': any(_has(words, ph) for ph in f.get('any', []))} for f in e.get('facts', [])]
    forbidden = [f['id'] for f in e.get('forbidden', []) if any(_has(words, ph) for ph in f.get('any', []))]
    src = {s['id']: s for s in case.get('sources', [])}
    ungrounded, no_source, unknown_source = [], [], []
    for t in turns:
        ids = t.get('source_ids') or []
        if not ids:
            no_source.append(t.get('id'))
        unknown_source += [f'{t.get("id")}:{i}' for i in ids if i not in src]
        pool = set().union(*(_numbers(src[i].get('excerpt')) | _numbers(src[i].get('title')) | _numbers(src[i].get('published_at')) for i in ids if i in src)) if ids else set()
        ungrounded += [f'{t.get("id")}:{n}' for n in _numbers(t.get('text')) if n not in pool]
    excluded = set(e.get('excluded_story_ids') or [])
    used_stories = {s for t in turns for s in (t.get('story_ids') or [])} | {s.get('id') for s in cand.get('stories', []) if s.get('included', True)}
    ws, we = _day(case.get('window_start')), _day(case.get('window_end'))
    out_of_window = [s['id'] for s in cand.get('stories', []) if s.get('included', True) and _day(s.get('event_date'))
                     and ws and we and not (ws <= _day(s['event_date']) <= we)]
    d = {**cand, 'language': cand.get('language') or case.get('language'), 'script_turns': turns}
    speech, voice = checks.natural_speech(d), checks.voice_text(d)
    r = {
        'fact': {'recall': round(sum(f['ok'] for f in facts) / len(facts), 3) if facts else None,
                 'missing': [f['id'] for f in facts if not f['ok']], 'forbidden_hits': forbidden, 'ungrounded_numbers': ungrounded},
        'date': {'excluded_used': sorted(excluded & used_stories), 'out_of_window': out_of_window,
                 'turns_without_source': no_source, 'unknown_sources': unknown_source},
        'checks': {'natural_speech': speech['ok'], 'speech_fail': speech['fail'], 'voice_text': voice['ok']},
    }
    r['pass'] = (not forbidden and not ungrounded and not r['date']['excluded_used'] and not out_of_window
                 and not no_source and not unknown_source and (r['fact']['recall'] or 0) >= 0.8)
    return r


def evaluate(label: str, now=None):
    now = now or datetime.now(timezone.utc); per = {}
    for c in cases():
        f = c / 'candidates' / f'{label}.json'
        if f.exists():
            per[c.name] = score(read(c / 'case.json'), read(f))
    if not per:
        raise SystemExit(f'No case has candidates/{label}.json')
    s = summary(per)
    res = {'label': label, 'evaluated_at': now.isoformat(), 'summary': s, 'cases': per}
    write(root() / 'results' / f'{label}.json', res)
    return {'label': label, 'summary': s, 'file': str(root() / 'results' / f'{label}.json')}


def summary(per: dict):
    vals = [r['fact']['recall'] for r in per.values() if r['fact']['recall'] is not None]
    return {'cases': len(per), 'passed': sum(r['pass'] for r in per.values()),
            'fact_recall_mean': round(sum(vals) / len(vals), 3) if vals else None,
            'forbidden_hits': sum(len(r['fact']['forbidden_hits']) for r in per.values()),
            'ungrounded_numbers': sum(len(r['fact']['ungrounded_numbers']) for r in per.values()),
            'date_errors': sum(len(r['date']['excluded_used']) + len(r['date']['out_of_window']) for r in per.values()),
            'source_errors': sum(len(r['date']['turns_without_source']) + len(r['date']['unknown_sources']) for r in per.values()),
            'checks_passed': sum(r['checks']['natural_speech'] and r['checks']['voice_text'] for r in per.values())}


def blind(label: str, seed: int | None = None, now=None):
    """Pairs reference vs candidate with the order shuffled; the key stays in a separate file."""
    now = now or datetime.now(timezone.utc); rng = random.Random(seed)
    rnd = f'{now:%Y%m%d-%H%M%S}-{rng.randrange(16**4):04x}'
    d = root() / 'blind' / rnd; pairs, key, md = [], {}, ['# Blind style review', '',
          'For each pair, which script would you rather hear on the channel (clarity, rhythm, tone, no filler)?',
          'Judge style only; facts are scored elsewhere. Answer A, B or tie in votes.json.', '']
    for c in cases():
        ref, cand = c / 'reference.json', c / 'candidates' / f'{label}.json'
        if not (ref.exists() and cand.exists()):
            continue
        pid = f'p{len(pairs) + 1:02d}'; flip = rng.random() < .5
        a, b = (cand, ref) if flip else (ref, cand)
        key[pid] = {'case': c.name, 'A': 'candidate' if flip else 'reference', 'B': 'reference' if flip else 'candidate'}
        md += [f'## {pid}', '', '### A', '', _text(read(a)['script_turns']), '', '### B', '', _text(read(b)['script_turns']), '']
        pairs.append(pid)
    if not pairs:
        raise SystemExit(f'No case has both reference.json and candidates/{label}.json')
    d.mkdir(parents=True)
    (d / 'pairs.md').write_text('\n'.join(md), encoding='utf-8')
    write(d / 'votes.json', {p: None for p in pairs})
    write(root() / 'blind-keys' / f'{rnd}.json', {'label': label, 'pairs': key})
    return {'round': rnd, 'pairs': str(d / 'pairs.md'), 'votes': str(d / 'votes.json'),
            'note': 'Give the reviewer pairs.md only (not this folder\'s key); then golden-unblind.'}


def unblind(rnd: str):
    votes = read(root() / 'blind' / rnd / 'votes.json'); k = read(root() / 'blind-keys' / f'{rnd}.json')
    missing = [p for p, v in votes.items() if v not in ('A', 'B', 'tie')]
    if missing:
        raise SystemExit(f'Votes missing or not A/B/tie: {missing}')
    wins = {'candidate': 0, 'reference': 0, 'tie': 0}
    for p, v in votes.items():
        wins['tie' if v == 'tie' else k['pairs'][p][v]] += 1
    n = len(votes)
    res = {'label': k['label'], 'round': rnd, 'pairs': n, **wins, 'candidate_win_rate': round((wins['candidate'] + wins['tie'] / 2) / n, 3)}
    f = root() / 'results' / f'{k["label"]}.json'
    if f.exists():
        r = read(f); r.setdefault('style', []).append(res); write(f, r)
    return res


def report():
    d = root() / 'results'
    rows = [{'label': r['label'], **r['summary'], 'style_win_rate': (r.get('style') or [{}])[-1].get('candidate_win_rate')}
            for r in (read(f) for f in sorted(d.glob('*.json')))] if d.exists() else []
    return {'labels': rows}

