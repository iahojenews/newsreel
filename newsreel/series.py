"""Series (quadros) of a channel: formats with their own type, days, length and playlist.

    "series": [
      {"id": "diario", "name": "Tech Today", "type": "news-episode", "days": ["monday", ...], "minutes": [8, 15]},
      {"id": "explica", "name": "Tech Today Explains", "type": "explainer", "days": ["wednesday"], "minutes": [8, 12],
       "about": "one topic in depth", "playlist": "Tech Today Explains"}
    ]

The edition of a day belongs to the series whose `days` include that weekday (the first one listed wins), or
to the series a topic in the queue names. Without series the channel makes its `content.type` every day.
`brief()` is the text both writers get: the series, its structure and its length.
"""
from __future__ import annotations

import re
from datetime import date, datetime

from . import content
from .util import cfg

WEEKDAYS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')


def all_series() -> list[dict]:
    return [s for s in (cfg('series') or []) if isinstance(s, dict) and s.get('id')]


def get(sid: str | None) -> dict | None:
    return next((s for s in all_series() if s['id'] == sid), None) if sid else None


def slug(name: str) -> str:
    import unicodedata
    s = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')[:30] or 'serie'


def of_day(day: date | None = None) -> dict | None:
    if day is None:
        from zoneinfo import ZoneInfo
        day = datetime.now(ZoneInfo(cfg('channel.timezone') or 'UTC')).date()
    wd = WEEKDAYS[day.weekday()]
    return next((s for s in all_series() if wd in (s.get('days') or [])), None)


def plan(topic: dict | None = None, day: date | None = None) -> dict:
    """What the next edition is: its series (if any), its content type, its length and its topic."""
    s = get((topic or {}).get('series')) or of_day(day)
    ctype = content.kind((s or {}).get('type'))
    pipe = content.pipeline((s or {}).get('type'))
    minutes = (s or {}).get('minutes') or pipe.get('minutes')
    return {'series': s, 'type': ctype, 'label': content.TYPES[ctype]['label'], 'minutes': minutes,
            'structure': pipe.get('structure') or [], 'topic': topic}


def brief(p: dict) -> str:
    """The format instructions for the writer, in plain sentences."""
    parts = []
    s = p.get('series')
    if s:
        parts.append(f"This edition belongs to the series \"{s['name']}\"" + (f": {s['about']}" if s.get('about') else '') + '.')
    parts.append(f"Format: {p['label']}, about {p['minutes'][0]} to {p['minutes'][1]} minutes." if p.get('minutes') else f"Format: {p['label']}.")
    if p.get('structure'):
        parts.append('Structure, in this order: ' + '; '.join(p['structure']) + '.')
    t = p.get('topic')
    if t:
        parts.append(f"Topic: {t['subject']}." + (f" Notes from the owner: {t['notes']}." if t.get('notes') else '')
                     + (f" Start from these links: {', '.join(t['links'])}." if t.get('links') else ''))
    return ' '.join(parts)
