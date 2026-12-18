"""Topic suggestions (#3 of the 16/12 plan): what is rising in the channel's niche, for the owner to accept or drop.

Reads public lists that need no account: news search for the channel's beats and promise (Bing News RSS, in the
channel's language), Hacker News front page, GitHub Trending of the day, Google Trends daily searches of the
channel's country and, when `suggest.reddit` lists subreddits, their hot posts. Each candidate is scored by how
many words it shares with the channel (promise, audience, beats, series) and how fresh it is; topics already in
the queue or dropped before are left out. Nothing is added by itself: `accept()` puts one in the queue.

    newsreel topic-suggest            # the list, best first
    newsreel topic-accept <n>         # the n-th of the last list goes to the queue
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from .util import cfg, data_dir, read, write

UA = {'User-Agent': 'newsreel-topic-suggest'}
STOP = set('noticias notícias news hoje today daily diário'.split()) | set('a an and the of to in on for with by from is are be as at it its this that what how why your you new o os as um uma de da do das dos '
           'e em no na nos nas para por com que se ao à é são sobre mais seu sua como el la los las y en con para por es'.split())


def _get(url: str, timeout=15) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def _words(s: str) -> set[str]:
    return {w for w in re.findall(r'[\wÀ-ÿ]{3,}', (s or '').lower()) if w not in STOP}


def _rss(url: str, origin: str) -> list[dict]:
    out = []
    root = ET.fromstring(_get(url))
    for it in root.iter('item'):
        title = (it.findtext('title') or '').strip()
        when = it.findtext('pubDate')
        try:
            ts = parsedate_to_datetime(when).timestamp() if when else None
        except (TypeError, ValueError):
            ts = None
        link = it.findtext('link') or ''
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(link).query)
        link = q['url'][0] if 'url' in q else link
        if title:
            out.append({'title': title, 'url': link, 'origin': origin, 'ts': ts})
    return out


def news(queries: list[str]) -> list[dict]:
    lang = cfg('channel.language') or 'en-US'
    out = []
    for q in queries[:6]:
        url = 'https://www.bing.com/news/search?' + urllib.parse.urlencode({'q': q, 'format': 'rss', 'setlang': lang, 'qft': 'sortbydate="1"'})
        try:
            out += _rss(url, 'News: ' + q)[:12]
        except Exception:  # noqa: BLE001 - one list failing never stops the others
            pass
    return out


def hacker_news() -> list[dict]:
    try:
        ids = json.loads(_get('https://hacker-news.firebaseio.com/v0/topstories.json'))[:30]
    except Exception:  # noqa: BLE001
        return []
    out = []
    for i in ids:
        try:
            it = json.loads(_get(f'https://hacker-news.firebaseio.com/v0/item/{i}.json', 8))
        except Exception:  # noqa: BLE001
            continue
        if it and it.get('title'):
            out.append({'title': it['title'], 'url': it.get('url') or f'https://news.ycombinator.com/item?id={i}', 'origin': 'Hacker News',
                        'ts': it.get('time'), 'score': it.get('score')})
    return out


def github_trending() -> list[dict]:
    try:
        html = _get('https://github.com/trending?since=daily').decode('utf-8', 'replace')
    except Exception:  # noqa: BLE001
        return []
    out = []
    for m in re.finditer(r'<h2 class="h3 lh-condensed">\s*<a href="/([^"]+)"[\s\S]*?</h2>\s*(?:<p class="[^"]*">\s*([\s\S]*?)\s*</p>)?', html):
        repo, desc = m.group(1).strip(), re.sub(r'<[^>]+>|\s+', ' ', m.group(2) or '').strip()
        out.append({'title': f'{repo}: {desc}' if desc else repo, 'url': f'https://github.com/{repo}', 'origin': 'GitHub Trending', 'ts': time.time()})
    return out[:25]


def google_trends() -> list[dict]:
    geo = (cfg('channel.language') or 'en-US').split('-')[-1].upper()
    try:
        return [{**x, 'origin': 'Google Trends'} for x in _rss(f'https://trends.google.com/trending/rss?geo={geo}', 'Google Trends')][:20]
    except Exception:  # noqa: BLE001
        return []


def reddit() -> list[dict]:
    out = []
    for sub in (cfg('suggest.reddit') or [])[:6]:
        try:
            d = json.loads(_get(f'https://www.reddit.com/r/{sub}/hot.json?limit=15'))
        except Exception:  # noqa: BLE001
            continue
        for c in d.get('data', {}).get('children', []):
            p = c.get('data') or {}
            if p.get('title') and not p.get('stickied'):
                out.append({'title': p['title'], 'url': 'https://www.reddit.com' + p.get('permalink', ''), 'origin': f'r/{sub}',
                            'ts': p.get('created_utc'), 'score': p.get('score')})
    return out


def channel_words() -> set[str]:
    from . import series
    text = ' '.join([cfg('channel.promise') or '', cfg('channel.audience') or '', ' '.join(cfg('editorial.beats') or []),
                     ' '.join(cfg('suggest.keywords') or []), ' '.join(s.get('name', '') + ' ' + s.get('about', '') for s in series.all_series())])
    return _words(text)


def queries() -> list[str]:
    kws = cfg('suggest.keywords') or []
    if kws:
        return list(kws)
    beats = [b for b in (cfg('editorial.beats') or []) if b]
    name = cfg('channel.name') or ''
    niche = (cfg('suggest.niche') or name).strip()
    return [niche, *(f'{niche} {b}' for b in beats[:5])] if niche else beats[:5]


def _seen() -> set[str]:
    from . import topics as tq
    q = tq.load()
    seen = {t['subject'].casefold() for t in q['topics']}
    seen |= set(read(_dropped_file()).get('titles', [])) if _dropped_file().exists() else set()
    return seen


def _dropped_file():
    return data_dir() / 'topic-suggestions-dropped.json'


def _last_file():
    return data_dir() / 'topic-suggestions.json'


def score(c: dict, mine: set[str], now: float, past: dict | None = None) -> float:
    """past: {word: +1 / -1} from the channel's own past posts (learn.word_weights): words of titles that did better
    lift a candidate, words of titles that did worse lower it."""
    words = _words(c['title'])
    common = len(words & mine)
    age_h = (now - c['ts']) / 3600 if c.get('ts') else 48
    fresh = max(0.0, 1 - age_h / 72)
    learned = sum((past or {}).get(w, 0) for w in words)
    return common * 2 + fresh + (0.5 if c['origin'].startswith('News') else 0) + min((c.get('score') or 0) / 500, 1) + learned


def suggest(limit: int = 20, collectors=None) -> list[dict]:
    """The best candidates now, saved as the last list (accept() reads it)."""
    collectors = collectors or (lambda: news(queries()), hacker_news, github_trending, google_trends, reddit)
    cands = []
    for fn in collectors:
        try:
            cands += fn()
        except Exception:  # noqa: BLE001
            pass
    mine, now, seen, out, titles = channel_words(), time.time(), _seen(), [], set()
    from . import learn
    past = learn.word_weights()
    mine |= {w for w, v in past.items() if v > 0}  # what the audience already liked is part of the channel's subject
    for c in sorted(cands, key=lambda c: score(c, mine, now, past), reverse=True):
        key = re.sub(r'\W+', ' ', c['title'].casefold()).strip()
        if key in titles or c['title'].casefold() in seen or not (_words(c['title']) & mine):
            continue
        titles.add(key)
        out.append({**c, 'score': round(score(c, mine, now, past), 2), 'matches': sorted(_words(c['title']) & mine)})
        if len(out) >= limit:
            break
    write(_last_file(), {'at': now, 'items': out})
    return out


def last() -> list[dict]:
    f = _last_file()
    return read(f).get('items', []) if f.exists() else []


def accept(item: dict, on=None, series=None) -> dict:
    from . import topics as tq
    return tq.add(item['title'], f"{item.get('origin', '')}".strip(), on, None, series, [item['url']] if item.get('url') else None)


def drop(item: dict):
    f = _dropped_file(); d = read(f) if f.exists() else {'titles': []}
    d['titles'] = (d.get('titles', []) + [item['title'].casefold()])[-500:]
    write(f, d)
