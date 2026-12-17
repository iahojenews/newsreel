"""Cost and time of each episode (#15 of the 16/12 plan).

While newsreel produces an edition, every model call adds its dollars (llm.chat) and every stage change adds the time
spent in the stage before (make.progress). It all goes to <edition>/cost/ledger.json, kept across a pause for review and
a resume. Calls made before the edition folder exists wait in memory and are written when it does.

Dollars are what the provider's price list says for the tokens: a local model costs 0, and Claude Code on a plan is
the equivalent API price, not the bill. Time waiting for your review is kept apart from working time.
"""
from __future__ import annotations

import time
from pathlib import Path

from .util import read, write

ACTIVE: Path | None = None
_pending: dict = {}
_stage: list = [None, None]  # stage, since (monotonic)


def _empty():
    return {'usd': 0.0, 'calls': 0, 'models': {}, 'stages': {}}


def _add(dst: dict, src: dict):
    dst['usd'] = round(dst.get('usd', 0) + src.get('usd', 0), 6); dst['calls'] = dst.get('calls', 0) + src.get('calls', 0)
    for k, v in (src.get('models') or {}).items():
        m = dst.setdefault('models', {}).setdefault(k, {'usd': 0.0, 'calls': 0})
        m['usd'] = round(m['usd'] + v['usd'], 6); m['calls'] += v['calls']
    for k, v in (src.get('stages') or {}).items():
        dst.setdefault('stages', {})[k] = round(dst.get('stages', {}).get(k, 0) + v, 1)


def _flush():
    global _pending
    if ACTIVE is None or not _pending:
        return
    cur = read(ACTIVE) if ACTIVE.exists() else _empty()
    _add(cur, _pending); cur['updated'] = time.time()
    ACTIVE.parent.mkdir(parents=True, exist_ok=True); write(ACTIVE, cur)
    _pending = {}


def start(unit: Path):
    """From now on, charges go to this edition."""
    global ACTIVE
    ACTIVE = Path(unit).resolve().parent / 'cost' / 'ledger.json'
    if ACTIVE.exists():  # back from a pause for review: the wait counts as review time, not work
        cur = read(ACTIVE)
        if cur.get('waiting_since'):
            _add(cur, {'stages': {'review': max(0.0, time.time() - cur.pop('waiting_since'))}}); write(ACTIVE, cur)
    _flush()


def charge(usd: float, model: str | None, seconds: float = 0):
    p = _pending or _empty()
    _add(p, {'usd': float(usd or 0), 'calls': 1, 'models': {model or '?': {'usd': float(usd or 0), 'calls': 1}}})
    globals()['_pending'] = p
    _flush()


def stage(name: str | None):
    """The production moved to stage `name` (None = it ended): the time of the stage before is added."""
    now = time.monotonic(); old, since = _stage
    if old == name:
        return
    if old is not None and since is not None:
        p = _pending or _empty(); _add(p, {'stages': {old: now - since}}); globals()['_pending'] = p
    _stage[:] = [None, None] if name == 'review' else [name, now]
    _flush()
    if name == 'review' and ACTIVE is not None:
        cur = read(ACTIVE) if ACTIVE.exists() else _empty()
        cur['waiting_since'] = time.time(); ACTIVE.parent.mkdir(parents=True, exist_ok=True); write(ACTIVE, cur)


def summary(unit: Path) -> dict:
    """{usd, work_seconds, review_seconds, stages, models, calls} of one edition; zeros when nothing was recorded."""
    f = Path(unit).resolve().parent / 'cost' / 'ledger.json'
    d = read(f) if f.exists() else _empty()
    stages = d.get('stages') or {}
    out = {'usd': round(d.get('usd', 0), 4), 'calls': d.get('calls', 0), 'models': d.get('models') or {}, 'stages': stages,
           'work_seconds': round(sum(v for k, v in stages.items() if k != 'review')), 'review_seconds': round(stages.get('review', 0))}
    usage = f.parent / 'usage.json'  # Claude Code editions: cost-import reads the agent's own transcripts
    if usage.exists():
        try:
            u = read(usage); out['usd'] = round(out['usd'] + float((u.get('total') or {}).get('usd') or 0), 4)
        except (OSError, ValueError, TypeError):
            pass
    return out
