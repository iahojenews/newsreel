"""The channel's topic queue (#93): upcoming topics chosen by the owner, in order, optionally on a day.

The daily beats in `editorial.beats` find the news; this queue is for what the owner wants covered:
a subject for a long-form video, a theme for the week, a guest for the podcast. Each channel has its
own queue in data/topics.json (data/ is per channel, so two channels never share one).

    newsreel topic-add "How local LLMs got good" --on 2026-12-20
    newsreel topics                 # the queue, next first
    newsreel topic-move <id> 1      # make it the next one
    newsreel topic-next             # what today's edition takes
    newsreel topic-done <id> --edition episodes/2026-12-20

`topic-next` gives the earliest topic scheduled for today or before; when none is due, the first one
without a day. A topic scheduled for a later day waits. The routine records the topic it used with
`topic-done`, so it is never taken twice.
"""
from __future__ import annotations

import hashlib
from datetime import date, datetime, timezone

from .util import cfg, data_dir, read, write

STATES = ('queued', 'done', 'skipped')


def qfile():
    return data_dir() / 'topics.json'


def load():
    f = qfile()
    return read(f) if f.exists() else {'topics': []}


def save(q):
    f = qfile(); tmp = f.with_suffix('.tmp'); write(tmp, q); tmp.replace(f)


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _day(s):
    if not s:
        return None
    try:
        return date.fromisoformat(str(s)).isoformat()
    except ValueError:
        raise SystemExit(f'{s!r} is not a date (YYYY-MM-DD)') from None


def _queued(q):
    return [t for t in q['topics'] if t['status'] == 'queued']


def _find(q, tid):
    t = next((t for t in q['topics'] if t['id'] == tid or t['id'].startswith(tid) and len(tid) >= 4), None)
    if not t:
        raise SystemExit(f'No topic {tid}')
    return t


def listing(all_=False):
    q = load()
    rows = q['topics'] if all_ else _queued(q)
    return {'channel': cfg('channel.name'), 'topics': [{'position': i + 1 if t['status'] == 'queued' else None, **t} for i, t in enumerate(rows)]}


def add(subject, notes='', on=None, at=None, series=None, links=None, files=None):
    subject = (subject or '').strip()
    if not subject:
        raise SystemExit('A topic needs a subject.')
    q = load()
    if any(t['subject'].casefold() == subject.casefold() for t in _queued(q)):
        raise SystemExit(f'"{subject}" is already in the queue.')
    t = {'id': hashlib.sha256(f'{subject}{_now()}'.encode()).hexdigest()[:8], 'subject': subject[:300], 'notes': (notes or '').strip()[:2000],
         'on': _day(on), 'status': 'queued', 'created_at': _now(),
         **({'series': series} if series else {}), **({'links': [u.strip() for u in links if u.strip()][:10]} if links else {}),
         **({'files': [str(f) for f in files if str(f).strip()][:20]} if files else {})}
    queued = _queued(q); others = [x for x in q['topics'] if x['status'] != 'queued']
    pos = len(queued) if not at else max(0, min(int(at) - 1, len(queued)))
    queued.insert(pos, t); q['topics'] = queued + others; save(q)
    return {'added': t, 'position': pos + 1}


def move(tid, position):
    q = load(); t = _find(q, tid)
    if t['status'] != 'queued':
        raise SystemExit(f'{t["id"]} is {t["status"]}; only queued topics move.')
    queued = [x for x in _queued(q) if x is not t]; others = [x for x in q['topics'] if x['status'] != 'queued']
    pos = max(0, min(int(position) - 1, len(queued)))
    queued.insert(pos, t); q['topics'] = queued + others; save(q)
    return {'moved': t['id'], 'position': pos + 1}


def schedule(tid, day=None):
    q = load(); t = _find(q, tid); t['on'] = _day(day); save(q)
    return {'topic': t}


def done(tid, edition=None, skipped=False):
    q = load(); t = _find(q, tid)
    t.update(status='skipped' if skipped else 'done', used_at=_now(), **({'edition': str(edition)} if edition else {}))
    q['topics'] = _queued(q) + [x for x in q['topics'] if x['status'] != 'queued']; save(q)
    return {'topic': t}


def update(tid, **fields):
    """Changes a topic's subject, notes, series or links (the day has schedule())."""
    q = load(); t = _find(q, tid)
    for k in ('subject', 'notes', 'series'):
        if k in fields and fields[k] is not None:
            t[k] = str(fields[k]).strip()[:2000] if k == 'notes' else str(fields[k]).strip()[:300]
    if fields.get('files') is not None:
        t['files'] = [str(f) for f in fields['files'] if str(f).strip()][:20]
        if not t['files']:
            t.pop('files')
    if fields.get('links') is not None:
        t['links'] = [u.strip() for u in fields['links'] if u.strip()][:10]
    if not t.get('series'):
        t.pop('series', None)
    save(q)
    return {'topic': t}


def by_day(start=None, days=42):
    """Queued topics with a day, from start on: {YYYY-MM-DD: [topics]} for the calendar."""
    out = {}
    for t in _queued(load()):
        if t.get('on') and (not start or t['on'] >= start):
            out.setdefault(t['on'], []).append(t)
    return out


def remove(tid):
    q = load(); t = _find(q, tid); q['topics'] = [x for x in q['topics'] if x is not t]; save(q)
    return {'removed': t['id']}


def next_topic(today=None):
    """The topic for the edition of `today` (the channel's date): scheduled and due first, else the first undated."""
    from zoneinfo import ZoneInfo
    day = _day(today) or datetime.now(ZoneInfo(cfg('channel.timezone') or 'UTC')).date().isoformat()
    queued = _queued(load())
    due = sorted((t for t in queued if t.get('on') and t['on'] <= day), key=lambda t: t['on'])
    pick = due[0] if due else next((t for t in queued if not t.get('on')), None)
    later = [t for t in queued if t.get('on') and t['on'] > day]
    return {'day': day, 'topic': pick, 'waiting': len(queued) - (1 if pick else 0),
            'next_scheduled': min((t['on'] for t in later), default=None),
            'note': None if pick else 'The queue has nothing for today: the edition follows editorial.beats.'}
