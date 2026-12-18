"""Script drafting and verification through any LLM provider (Phase 3: #57, #58, #59, #60).

- `draft(unit)`: the narration from the dossier (sources with excerpts, stories, window) through
  `llm.chat`. With `llm.mode: "hybrid"` the routine drafts locally and Claude reviews (#59); the draft is
  stored in `script_draft`, never straight into `script_turns`.
- `review(unit, iterations)`: records the review (iterations, share of turns Claude changed).
- `judge(unit)`: a model checks each turn against the excerpts it cites (#60), into script/judge.json.
  It adds to the deterministic checks (validate --release); it never replaces them.
- `golden_draft(label)` / `golden_judge(label)`: the same steps on every golden-set case, so a local model
  is measured with the golden harness (#21) before it touches a real edition (#57, #58).

Every call is appended to the unit's `llm_runs` (provider, model, seconds, tokens, $), which cost-report adds.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from importlib import resources
from pathlib import Path

from . import llm
from .checks import EMOTIONS as _EMOTIONS
from .util import cfg, read, write

TURN = {
    'type': 'object', 'additionalProperties': False,
    'required': ['id', 'story_ids', 'source_ids', 'text', 'voice_text', 'emotion'],
    'properties': {'id': {'type': 'string'}, 'story_ids': {'type': 'array', 'items': {'type': 'string'}},
                   'source_ids': {'type': 'array', 'items': {'type': 'string'}}, 'text': {'type': 'string'},
                   'voice_text': {'type': 'string'}, 'emotion': {'type': 'string', 'enum': list(_EMOTIONS)}},  # only what the voice knows
}
DRAFT_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['script_turns'],
                'properties': {'script_turns': {'type': 'array', 'items': TURN}}}
VERDICT = {
    'type': 'object', 'additionalProperties': False, 'required': ['id', 'supported', 'numbers_ok', 'date_ok', 'issues'],
    'properties': {'id': {'type': 'string'}, 'supported': {'type': 'boolean'}, 'numbers_ok': {'type': 'boolean'},
                   'date_ok': {'type': 'boolean'}, 'issues': {'type': 'array', 'items': {'type': 'string'}}},
}
JUDGE_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['turns'],
                'properties': {'turns': {'type': 'array', 'items': VERDICT}}}


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def prompt(name: str) -> str:
    return resources.files('newsreel').joinpath('prompts', f'{name}.md').read_text(encoding='utf-8')


def _sources(d):
    keep = ('id', 'title', 'publisher', 'published_at', 'url', 'excerpt')
    return json.dumps([{k: s.get(k) for k in keep if s.get(k) is not None} for s in d.get('sources') or []], ensure_ascii=False, indent=1)


def _stories(d):
    keep = ('id', 'title', 'event_date', 'date_status', 'source_ids', 'summary')
    rows = [s for s in d.get('stories') or [] if s.get('included', True)]
    return json.dumps([{k: s.get(k) for k in keep if s.get(k) is not None} for s in rows], ensure_ascii=False, indent=1)


def _words_target():
    from .content import target_words
    return target_words()


def _turns():
    w = _words_target()  # turns of about 28 words (two short sentences)
    return f'{max(6, round(w / 34))} to {max(8, round(w / 24))}'


def _structure(d: dict) -> str:
    """The series and format brief for an episode (empty for a Short)."""
    if d.get('format') == 'short':
        return d.get('brief') or ''
    from . import series
    topic = d.get('topic') if isinstance(d.get('topic'), dict) else ({'subject': d['topic']} if d.get('topic') else None)
    return series.brief(series.plan(topic))


def _history() -> str:
    """What the channel's past posts showed (newsreel/learn.py), or nothing."""
    from . import learn
    try:
        return learn.brief()
    except (OSError, ValueError, KeyError):
        return ''


def _fill(template: str, d: dict, **extra):
    from .checks import EMOTIONS
    vals = {'channel': cfg('channel.name') or '', 'promise': cfg('channel.promise') or '', 'audience': cfg('channel.audience') or '',
            'host_name': cfg('host.name') or 'the narrator', 'host_role': cfg('host.role') or 'narrator',
            'host_tone': cfg('host.tone') or 'clear', 'language': d.get('language') or cfg('channel.language') or 'en-US',
            'format': d.get('format') or 'episode', 'episode_turns': _turns(), 'episode_words': _words_target(), 'window_start': d.get('window_start') or '?',
            'window_end': d.get('window_end') or '?', 'structure': _structure(d), 'emotions': ', '.join(EMOTIONS), 'sources': _sources(d), 'stories': _stories(d), 'history': _history(), **extra}
    out = template
    for k, v in vals.items():
        out = out.replace('{' + k + '}', str(v))
    return out


def _run_entry(step, r, **more):
    return {'step': step, 'at': _now(), 'provider': r['provider'], 'model': r.get('model'), 'seconds': r['seconds'],
            'input_tokens': r['usage'].get('input_tokens', 0), 'output_tokens': r['usage'].get('output_tokens', 0),
            'usd': r.get('usd'), **more}


def _checks(d, turns):
    from . import checks
    x = {**d, 'script_turns': turns}
    s, v = checks.natural_speech(x), checks.voice_text(x)
    return {'natural_speech': s['ok'], 'voice_text': v['ok'], 'speech_fail': s.get('fail')}


def draft_turns(d: dict, s: llm.Spec, transport=None):
    from . import hosts
    talk = hosts.conversation()
    text = _fill(prompt('draft'), d) + (hosts.brief() if talk else '')
    r = llm.chat(s, [{'role': 'user', 'content': text}], schema=hosts.schema(DRAFT_SCHEMA) if talk else DRAFT_SCHEMA, transport=transport)
    turns = (r.get('data') or {}).get('script_turns') or []
    if not turns:
        raise llm.LLMError(f'{s.label} returned no turns')
    for t in turns:
        t.setdefault('pause_after_ms', 0)
    return turns, r


def draft(unit: Path, role: str | None = None, transport=None, use=None, **override):
    """Writes `script_draft` into the unit. role: local (default with llm.mode hybrid/local) or main; `use` is a
    ready Spec (the provider the owner chose for the script stage)."""
    d = read(unit)
    role = role or ('local' if (cfg('llm.mode') or 'claude') in ('hybrid', 'local') else 'main')
    s = use or llm.spec(role, **override)
    if role == 'local' and use is None:
        c = llm.check(s)
        if not c['ok']:
            raise SystemExit(c['error'])
    turns, r = draft_turns(d, s, transport)
    d['script_draft'] = {'by': s.label, 'at': _now(), 'script_turns': turns, 'checks': _checks(d, turns)}
    d.setdefault('llm_runs', []).append(_run_entry('draft', r, role=role, mode=cfg('llm.mode') or 'claude'))
    write(unit, d)
    return {'unit': str(unit), 'by': s.label, 'turns': len(turns), 'seconds': r['seconds'], 'usd': r.get('usd'),
            'checks': d['script_draft']['checks'], 'next': 'Review the draft (references/03-daily-routine.md), write the result '
            'into script_turns, then: newsreel hybrid-review <unit> --iterations N'}


def review(unit: Path, iterations: int):
    """After Claude reviewed the draft into script_turns: how much changed and in how many rounds (#59)."""
    d = read(unit)
    dr = (d.get('script_draft') or {}).get('script_turns')
    if not dr:
        raise SystemExit('No script_draft in this unit: run newsreel draft first.')
    final = d.get('script_turns') or []
    before = {(t.get('text') or '').strip() for t in dr}
    changed = sum(1 for t in final if (t.get('text') or '').strip() not in before)
    share = round(changed / len(final), 3) if final else None
    d.setdefault('llm_runs', []).append({'step': 'review', 'at': _now(), 'iterations': int(iterations), 'turns_changed': changed,
                                         'turns_final': len(final), 'turns_draft': len(dr), 'changed_share': share})
    write(unit, d)
    return {'unit': str(unit), 'iterations': iterations, 'turns_changed': changed, 'changed_share': share}


def judge_turns(d: dict, turns: list, s: llm.Spec, transport=None):
    script = json.dumps([{k: t.get(k) for k in ('id', 'story_ids', 'source_ids', 'text')} for t in turns], ensure_ascii=False, indent=1)
    r = llm.chat(s, [{'role': 'user', 'content': _fill(prompt('judge'), d, script=script)}], schema=JUDGE_SCHEMA, transport=transport)
    got = {v['id']: v for v in (r.get('data') or {}).get('turns') or []}
    verdicts = [got.get(t.get('id')) or {'id': t.get('id'), 'supported': False, 'numbers_ok': False, 'date_ok': False,
                                         'issues': ['the judge returned no verdict for this turn']} for t in turns]
    ok = all(v['supported'] and v['numbers_ok'] and v['date_ok'] for v in verdicts)
    return {'ok': ok, 'turns': verdicts}, r


def judge(unit: Path, transport=None, **override):
    d = read(unit)
    turns = d.get('script_turns') or (d.get('script_draft') or {}).get('script_turns') or []
    if not turns:
        raise SystemExit('No script_turns to judge.')
    s = llm.spec('judge', **override)
    res, r = judge_turns(d, turns, s, transport)
    rep = {'by': s.label, 'at': _now(), **res, 'note': 'Advisory: validate --release stays the gate.'}
    write(unit.parent / 'script' / 'judge.json', rep)
    d.setdefault('llm_runs', []).append(_run_entry('judge', r)); write(unit, d)
    failing = [v for v in res['turns'] if not (v['supported'] and v['numbers_ok'] and v['date_ok'])]
    return {'ok': res['ok'], 'by': s.label, 'failing': failing, 'file': str(unit.parent / 'script' / 'judge.json')}


# ------------------------------------------------------------------ golden set (#57, #58, #60)
def golden_draft(label: str, role: str = 'local', transport=None, **override):
    """Drafts every golden case with one model into candidates/<label>.json, with time and memory."""
    from . import golden
    s = llm.spec(role, **override)
    rows, errors = {}, {}
    for c in golden.cases():
        case = read(c / 'case.json')
        try:
            turns, r = draft_turns(case, s, transport)
        except llm.LLMError as e:
            errors[c.name] = str(e); continue
        mem = llm.memory(s) if s.provider == 'openai-compatible' and transport is None else None
        meta = {k: r.get(k) for k in ('provider', 'model', 'seconds', 'usage', 'usd')}
        write(c / 'candidates' / f'{label}.json', {'label': label, 'language': case.get('language'), 'script_turns': turns,
                                                    'run': {**meta, 'memory': mem, 'at': _now()}})
        rows[c.name] = {**meta, 'memory': mem}
    if not rows:
        raise SystemExit(f'No case drafted: {errors or "the golden set is empty (golden-new)"}')
    secs = [r['seconds'] for r in rows.values()]
    vram = [m['vram_bytes'] for m in (r['memory'] for r in rows.values()) if m and m.get('vram_bytes') is not None]
    summary = {'label': label, 'by': s.label, 'cases': len(rows), 'failed': errors, 'seconds_total': round(sum(secs), 1),
               'seconds_max': max(secs), 'usd': round(sum(r['usd'] or 0 for r in rows.values()), 4),
               'vram_max_bytes': max(vram) if vram else None}
    write(golden.root() / 'results' / f'{label}-run.json', {**summary, 'cases': rows})
    return {**summary, 'next': f'newsreel golden-eval {label}  (quality), then golden-report'}


def golden_judge(label: str, transport=None, **override):
    """Runs the judge on candidates/<label>.json of every case and compares it with the deterministic score:
    how often the judge agrees, and how many bad scripts it would have let through (false accepts)."""
    from . import golden
    s = llm.spec('judge', **override)
    rows = {}
    for c in golden.cases():
        f = c / 'candidates' / f'{label}.json'
        if not f.exists():
            continue
        case, cand = read(c / 'case.json'), read(f)
        truth = golden.score(case, cand)['pass']
        res, r = judge_turns(case, cand.get('script_turns') or [], s, transport)
        rows[c.name] = {'judge_ok': res['ok'], 'harness_pass': truth, 'seconds': r['seconds'], 'turns': res['turns']}
    if not rows:
        raise SystemExit(f'No case has candidates/{label}.json')
    agree = sum(r['judge_ok'] == r['harness_pass'] for r in rows.values())
    out = {'label': label, 'judge': s.label, 'cases': len(rows), 'agreement': round(agree / len(rows), 3),
           'false_accepts': sorted(k for k, r in rows.items() if r['judge_ok'] and not r['harness_pass']),
           'false_rejects': sorted(k for k, r in rows.items() if not r['judge_ok'] and r['harness_pass'])}
    tag = ''.join(ch if ch.isalnum() or ch in '.-' else '_' for ch in (s.model or s.provider))
    write(golden.root() / 'results' / f'{label}-judge-{tag}.json', {**out, 'rows': rows})
    return out
