"""What one edition costs in agent work: tokens per step, wall time and $ per episode.

The routine marks the start of each step (`newsreel cost-mark <episode> <step>`). After the edition,
`newsreel cost-import <episode>` reads the agent's session transcripts (Claude Code writes them as
JSONL under ~/.claude/projects/), keeps the model calls made while the edition was being produced,
assigns each call to the step whose mark came last, and writes `<edition>/cost/usage.json`.
`newsreel cost-report` puts the editions side by side and writes the baseline to data/cost-baseline.csv.

Dollars are the API list price of the tokens (config `costs.prices`, per million tokens). When the
routine runs on a subscription plan, read them as the equivalent API cost, not as the bill.
"""
from __future__ import annotations

import csv
import json
import statistics
from datetime import datetime, timezone
from pathlib import Path

from .util import cfg, data_dir, episodes_dir, read, write

STEPS = ('results', 'research', 'packaging', 'script', 'production', 'shorts', 'publishing', 'report')
TOKEN_KINDS = ('input', 'output', 'cache_write', 'cache_read')
# USD per million tokens, Anthropic API list prices (checked 2026-11-03; override in config costs.prices).
# cache_write is the 5-minute cache write (1.25x input) when not listed.
PRICES = {
    'claude-fable-5-2': {'input': 8.0, 'output': 40.0, 'cache_read': 0.20},
    'claude-fable-5-1': {'input': 10.0, 'output': 50.0},
    'claude-fable-5': {'input': 10.0, 'output': 50.0},
    'claude-opus-5-5': {'input': 4.0, 'output': 20.0, 'cache_read': 0.20},
    'claude-opus-5': {'input': 5.0, 'output': 25.0},
    'claude-opus-4': {'input': 5.0, 'output': 25.0},
    'claude-sonnet-5-5': {'input': 2.0, 'output': 10.0, 'cache_read': 0.10},
    'claude-sonnet-5': {'input': 2.0, 'output': 10.0},
    'claude-sonnet-4': {'input': 3.0, 'output': 15.0},
    'claude-haiku-5-5': {'input': 0.10, 'output': 0.50},
    'claude-haiku-4': {'input': 1.0, 'output': 5.0},
}


def _now():
    return datetime.now(timezone.utc)


def _ts(s):
    t = datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def folder_of(unit: Path):
    unit = Path(unit).resolve()
    return unit.parent if unit.is_file() or unit.suffix == '.json' else unit


def marks_file(unit):
    return folder_of(unit) / 'cost' / 'marks.jsonl'


def mark(unit: Path, step: str, at: datetime | None = None):
    """Records that `step` starts now. Steps outside STEPS are allowed (sub-steps), but say so."""
    f = marks_file(unit); f.parent.mkdir(parents=True, exist_ok=True)
    row = {'step': step, 'at': (at or _now()).isoformat()}
    with f.open('a', encoding='utf-8') as fh:
        fh.write(json.dumps(row) + '\n')
    return {**row, 'file': str(f), 'known_step': step in STEPS}


def marks(unit):
    f = marks_file(unit)
    if not f.exists():
        return []
    rows = [json.loads(ln) for ln in f.read_text(encoding='utf-8').splitlines() if ln.strip()]
    return sorted(({'step': r['step'], 'at': _ts(r['at'])} for r in rows), key=lambda r: r['at'])


# ---------------- prices ----------------
def price(model: str):
    table = {**PRICES, **(cfg('costs.prices') or {})}
    best = max((k for k in table if str(model).startswith(k)), key=len, default=None)
    if not best:
        return None
    p = dict(table[best])
    p.setdefault('cache_write', p['input'] * 1.25)
    p.setdefault('cache_read', p['input'] * 0.1)
    return p


def dollars(model, tokens):
    p = price(model)
    if p is None:
        return None
    return sum(tokens.get(k, 0) * p[k] for k in TOKEN_KINDS) / 1e6


# ---------------- transcripts ----------------
def transcript_dir():
    return Path(str(cfg('costs.transcripts', '~/.claude/projects'))).expanduser()


def usage_rows(paths):
    """One row per model call in Claude Code JSONL transcripts, deduplicated by message id."""
    seen = set()
    for path in paths:
        try:
            lines = Path(path).read_text(encoding='utf-8', errors='replace').splitlines()
        except OSError:
            continue
        for ln in lines:
            try:
                e = json.loads(ln)
            except ValueError:
                continue
            msg = e.get('message') if isinstance(e, dict) else None
            if e.get('type') != 'assistant' or not isinstance(msg, dict) or not isinstance(msg.get('usage'), dict) or not e.get('timestamp'):
                continue
            key = msg.get('id') or e.get('requestId') or e.get('uuid')
            if key in seen:
                continue
            seen.add(key)
            u = msg['usage']
            yield {'at': _ts(e['timestamp']), 'model': msg.get('model', 'unknown'), 'session': e.get('sessionId', ''),
                   'tokens': {'input': int(u.get('input_tokens') or 0), 'output': int(u.get('output_tokens') or 0),
                              'cache_write': int(u.get('cache_creation_input_tokens') or 0),
                              'cache_read': int(u.get('cache_read_input_tokens') or 0)}}


def find_transcripts(start: datetime, end: datetime, base: Path | None = None):
    base = base or transcript_dir()
    if not base.exists():
        return []
    lo = start.timestamp() - 86400
    return sorted(p for p in base.rglob('*.jsonl') if p.stat().st_mtime >= lo)


def _empty():
    return {k: 0 for k in TOKEN_KINDS}


def summarize(unit: Path, transcripts=None, until: datetime | None = None):
    """Assigns each model call between the first mark and `until` (default: the last call) to a step."""
    ms = marks(unit)
    if not ms:
        raise SystemExit(f'No step marks in {marks_file(unit)}: run "newsreel cost-mark <episode> <step>" at the start of each step.')
    start = ms[0]['at']
    paths = transcripts if transcripts is not None else find_transcripts(start, until or _now())
    calls = [r for r in usage_rows(paths) if r['at'] >= start and (until is None or r['at'] <= until)]
    calls.sort(key=lambda r: r['at'])
    end = until or (calls[-1]['at'] if calls else ms[-1]['at'])
    steps, unpriced = {}, set()
    for i, m in enumerate(ms):
        nxt = ms[i + 1]['at'] if i + 1 < len(ms) else end
        s = steps.setdefault(m['step'], {'tokens': _empty(), 'calls': 0, 'usd': 0.0, 'wall_seconds': 0.0, 'models': {}})
        s['wall_seconds'] += max(0.0, (nxt - m['at']).total_seconds())
    for c in calls:
        step = [m for m in ms if m['at'] <= c['at']][-1]['step']
        s = steps[step]; s['calls'] += 1
        for k in TOKEN_KINDS:
            s['tokens'][k] += c['tokens'][k]
        s['models'][c['model']] = s['models'].get(c['model'], 0) + 1
        usd = dollars(c['model'], c['tokens'])
        if usd is None:
            unpriced.add(c['model'])
        else:
            s['usd'] += usd
    total = {'tokens': _empty(), 'calls': sum(s['calls'] for s in steps.values()),
             'usd': round(sum(s['usd'] for s in steps.values()), 4),
             'wall_seconds': round((end - start).total_seconds(), 1)}
    for s in steps.values():
        s['usd'] = round(s['usd'], 4); s['wall_seconds'] = round(s['wall_seconds'], 1)
        for k in TOKEN_KINDS:
            total['tokens'][k] += s['tokens'][k]
    all_runs = (read(unit).get('llm_runs') or []) if Path(unit).is_file() else []
    runs = [r for r in all_runs if r.get('step') != 'review']  # calls outside Claude Code (#59)
    if runs:
        total['usd'] = round(total['usd'] + sum(r.get('usd') or 0 for r in runs), 4)
        total['llm_runs'] = {'calls': len(runs), 'seconds': round(sum(r.get('seconds') or 0 for r in runs), 1),
                             'usd': round(sum(r.get('usd') or 0 for r in runs), 4), 'by': sorted({f"{r['provider']}:{r.get('model')}" for r in runs})}
    reviews = [r for r in all_runs if r.get('step') == 'review']
    if reviews:
        total['review'] = reviews[-1]
    return {'edition': folder_of(unit).name, 'start': start.isoformat(), 'end': end.isoformat(),
            'sessions': sorted({c['session'] for c in calls if c['session']}), 'transcripts': len(paths),
            'steps': steps, 'total': total, 'unpriced_models': sorted(unpriced),
            'prices_note': 'API list prices; on a subscription plan this is the equivalent API cost, not the bill.'}


def import_usage(unit: Path, transcripts=None):
    r = summarize(unit, transcripts)
    out = folder_of(unit) / 'cost' / 'usage.json'
    write(out, r)
    return {'file': str(out), 'total': r['total'], 'calls': r['total']['calls'], 'unpriced_models': r['unpriced_models']}


# ---------------- baseline ----------------
FIELDS = ['edition', 'calls', 'input', 'output', 'cache_write', 'cache_read', 'usd', 'wall_minutes'] + [f'usd_{s}' for s in STEPS]


def report(root: Path | None = None, out: Path | None = None):
    rows = []
    for f in sorted((root or episodes_dir()).glob('*/cost/usage.json')):
        u = read(f); t = u['total']
        row = {'edition': u['edition'], 'calls': t['calls'], **t['tokens'], 'usd': t['usd'], 'wall_minutes': round(t['wall_seconds'] / 60, 1)}
        row.update({f'usd_{s}': (u['steps'].get(s) or {}).get('usd', 0) for s in STEPS})
        rows.append(row)
    out = out or data_dir() / 'cost-baseline.csv'
    if rows:
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open('w', newline='', encoding='utf-8') as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS); w.writeheader(); w.writerows(rows)

    def stat(key):
        vals = [r[key] for r in rows]
        return {'median': round(statistics.median(vals), 4), 'mean': round(statistics.mean(vals), 4), 'min': min(vals), 'max': max(vals)} if vals else None
    return {'editions': len(rows), 'csv': str(out) if rows else None, 'usd_per_episode': stat('usd'),
            'wall_minutes_per_episode': stat('wall_minutes'), 'output_tokens_per_episode': stat('output'),
            'note': 'A baseline needs at least 5 editions measured the same way.' if len(rows) < 5 else ''}
