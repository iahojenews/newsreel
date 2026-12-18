"""What the channel already knows works, learned from its past posts (data/history/, newsreel/channel_import.py).

A channel that existed before newsreel should not start learning from zero. When an account is connected, its past
posts are imported; `build()` reads them and writes data/history/learned.json:

- per platform, which traits of a post went with more reach: format (Short or long video), duration, day of the
  week, time of day (in the channel's time zone), the shape of the title (a number, a question, its length) and the
  kind of post (Reel, carousel...); on YouTube, also the share of the video people watched;
- the words of the titles that went with more (and less) reach;
- the best and the weakest posts, as examples.

Counts imported on one day are lifetime totals, and an old post has had more time to gather views. So a post is
compared with the channel's other posts of the same age: log(1 + views) is fitted against log(1 + age in days), and
what is compared is how far each post landed above or below that line. A trait speaks only when at least
MIN_GROUP posts have it and MIN_GROUP do not, when the median gap is at least MIN_LIFT times (or 1 / MIN_LIFT), and
when most posts with the trait sit on the same side of the channel's median. Each finding says how many posts it
used. Nothing here is a cause: it is what went with more reach on this channel, to try first and then confirm with
the channel's own experiments (newsreel/experiments.py), which still decide.

What uses it: the script and title prompts (`brief()`, in hybrid.py), the topic suggestions (`word_weights()`, in
suggest.py) and the Results screen (`next_tests()`, in results.py), from the first edition on.
"""
from __future__ import annotations

import math
import re
import statistics
from datetime import datetime, timezone

from .util import cfg, data_dir, read, write

MIN_POSTS = 8      # a platform with fewer imported posts says nothing
MIN_GROUP = 5      # posts with (and without) a trait before it speaks
MIN_LIFT = 1.25    # smaller gaps are noise at these sizes
MIN_WORD = 3       # posts a title word needs
WORD_LIFT = 1.5
BINARY = {'format', 'title_number', 'title_question'}
WEEKDAYS = ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')
LABELS = {
    ('format', 'short'): 'Shorts', ('format', 'long'): 'long videos',
    ('duration', 'under-1m'): 'videos under 1 minute', ('duration', '1-3m'): 'videos of 1 to 3 minutes',
    ('duration', '3-10m'): 'videos of 3 to 10 minutes', ('duration', '10-20m'): 'videos of 10 to 20 minutes',
    ('duration', 'over-20m'): 'videos over 20 minutes',
    ('daypart', 'night'): 'posts at night (0 to 6 h)', ('daypart', 'morning'): 'posts in the morning (6 to 12 h)',
    ('daypart', 'afternoon'): 'posts in the afternoon (12 to 18 h)', ('daypart', 'evening'): 'posts in the evening (18 to 24 h)',
    **{('weekday', d): f'posts on {d}s' for d in WEEKDAYS},
    ('title_number', 'yes'): 'titles with a number', ('title_number', 'no'): 'titles without a number',
    ('title_question', 'yes'): 'titles that ask a question', ('title_question', 'no'): 'titles that do not ask a question',
    ('title_length', 'short'): 'short titles (up to 40 characters)', ('title_length', 'medium'): 'titles of 41 to 70 characters',
    ('title_length', 'long'): 'long titles (over 70 characters)',
    ('kind', 'reels'): 'Reels', ('kind', 'feed'): 'feed posts', ('kind', 'carousel_album'): 'carousels', ('kind', 'image'): 'image posts',
    ('kind', 'video'): 'video posts', ('kind', 'text_post'): 'text posts', ('kind', 'story'): 'stories',
}
SOURCES = {'SHORTS': 'Shorts feed', 'YT_SEARCH': 'YouTube search', 'SUBSCRIBER': 'subscribers', 'RELATED_VIDEO': 'suggested videos',
           'YT_OTHER_PAGE': 'other YouTube pages', 'YT_CHANNEL': 'channel pages', 'EXT_URL': 'external sites', 'NO_LINK_OTHER': 'direct or unknown',
           'PLAYLIST': 'playlists', 'NOTIFICATION': 'notifications', 'END_SCREEN': 'end screens', 'ANNOTATION': 'cards', 'HASHTAGS': 'hashtags',
           'SOUND_PAGE': 'sound pages', 'YT_PLAYLIST_PAGE': 'playlist pages', 'CAMPAIGN_CARD': 'campaigns', 'ADVERTISING': 'ads'}
METRIC_LABELS = {'views': 'views', 'reach': 'reach', 'interactions': 'interactions'}
PLATFORM_LABELS = {'youtube': 'YouTube', 'tiktok': 'TikTok', 'instagram': 'Instagram', 'facebook': 'Facebook', 'threads': 'Threads',
                   'bluesky': 'Bluesky', 'x': 'X'}


def learned_file():
    return data_dir() / 'history' / 'learned.json'


def load() -> dict:
    f = learned_file()
    try:
        return read(f) if f.exists() else {}
    except (OSError, ValueError):
        return {}


# ---------------------------------------------------------------- numbers
def interactions(r):
    c = r.get('counts') or {}
    xs = [c.get(k) for k in ('likes', 'comments', 'shares', 'saves') if isinstance(c.get(k), (int, float))]
    return sum(xs) if xs else None


def metric_of(rows) -> str | None:
    """The reach number most posts have: views, else reach, else interactions."""
    for m in ('views', 'reach'):
        if sum(isinstance((r.get('counts') or {}).get(m), (int, float)) for r in rows) >= max(MIN_POSTS, .6 * len(rows)):
            return m
    return 'interactions' if sum(interactions(r) is not None for r in rows) >= MIN_POSTS else None


def value(r, metric):
    return interactions(r) if metric == 'interactions' else (r.get('counts') or {}).get(metric)


def adjusted(rows, metric):
    """[(row, gap)]: log(1 + metric) minus the line fitted on log(1 + age in days); 0 is a typical post of its age."""
    pts = [(r, math.log1p(value(r, metric)), math.log1p(max(r.get('age_days') or 0, 0))) for r in rows
           if isinstance(value(r, metric), (int, float)) and value(r, metric) >= 0]
    if len(pts) < MIN_POSTS:
        return []
    ys, xs = [p[1] for p in pts], [p[2] for p in pts]
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx > 1e-9 else 0.0
    a = my - b * mx
    return [(r, y - (a + b * x)) for r, y, x in pts]


# ---------------------------------------------------------------- traits
def _tz():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(cfg('channel.timezone') or 'UTC')
    except Exception:  # noqa: BLE001
        return timezone.utc


def features(r, tz=None) -> dict:
    f = {}
    d = r.get('duration_s')
    if isinstance(d, (int, float)) and d > 0:
        if r.get('platform') == 'youtube':
            f['format'] = 'short' if d <= 180 else 'long'
        f['duration'] = ('under-1m' if d < 60 else '1-3m' if d <= 180 else '3-10m' if d <= 600 else '10-20m' if d <= 1200 else 'over-20m')
    if r.get('published_at'):
        try:
            t = datetime.fromisoformat(str(r['published_at']).replace('Z', '+00:00')).astimezone(tz or _tz())
            f['weekday'] = WEEKDAYS[t.weekday()]
            f['daypart'] = ('night', 'morning', 'afternoon', 'evening')[t.hour // 6]
        except ValueError:
            pass
    title = (r.get('title') or '').strip()
    if title:
        f['title_number'] = 'yes' if re.search(r'\d', title) else 'no'
        f['title_question'] = 'yes' if '?' in title else 'no'
        f['title_length'] = 'short' if len(title) <= 40 else 'medium' if len(title) <= 70 else 'long'
    if r.get('kind') and ('kind', r['kind']) in LABELS:
        f['kind'] = r['kind']
    return f


def _words(title):
    from .suggest import _words as w
    return w(title or '')


def compare(scored, key_of, min_group=MIN_GROUP, min_lift=MIN_LIFT):
    """[{feature, value, lift, n, share_above}] for the traits that stand out. scored: [(row, gap)]; key_of(row) -> {feature: value}."""
    if not scored:
        return []
    med = statistics.median(g for _, g in scored)
    groups: dict = {}
    for r, g in scored:
        for k, v in key_of(r).items():
            groups.setdefault((k, v), []).append(g)
    out = []
    for (k, v), gs in groups.items():
        rest = [g for r, g in scored if key_of(r).get(k) != v]
        if len(gs) < min_group or len(rest) < min_group:
            continue
        lift = math.exp(statistics.median(gs) - statistics.median(rest))
        above = sum(g > med for g in gs) / len(gs)
        if (lift >= min_lift and above >= .6) or (lift <= 1 / min_lift and above <= .4):
            out.append({'feature': k, 'value': v, 'lift': round(lift, 2), 'n': len(gs), 'share_above': round(above, 2)})
    # a trait with two sides says the same thing twice (Shorts up = long videos down): keep the side that went up
    up = {x['feature'] for x in out if x['lift'] > 1}
    out = [x for x in out if x['lift'] > 1 or x['feature'] not in up or x['feature'] not in BINARY]
    return sorted(out, key=lambda x: (x['lift'] < 1, -abs(math.log(x['lift']))))


# What a post did besides reach, per post: each is compared across traits like reach is, without the age fit (these are
# rates and averages, which settle in the first days). unit: 'pct' (a share, compared in points), 'per1k' (per 1,000
# views or reach), 's' (seconds).
OUTCOMES = {
    'average_view_percentage': ('pct', 'share watched'),
    'retention_30s': ('pct', 'still watching at 30 s'),
    'average_view_duration_s': ('s', 'average watch time'),
    'subs_per_1k': ('per1k', 'net new subscribers per 1,000 views'),
    'follows_per_1k': ('per1k', 'new followers per 1,000 reached'),
    'shares_per_1k': ('per1k', 'shares per 1,000 views'),
    'saves_per_1k': ('per1k', 'saves per 1,000 views'),
    'comments_per_1k': ('per1k', 'comments per 1,000 views'),
}
QUALITY_FEATURES = ('format', 'duration', 'title_length', 'title_question', 'title_number', 'daypart', 'kind')
MIN_POINTS = 8  # percentage points between two groups before a share speaks


def outcomes(r) -> dict:
    """The per-post numbers of OUTCOMES that this post has."""
    c = r.get('counts') or {}
    base = next((c[k] for k in ('views', 'reach') if isinstance(c.get(k), (int, float)) and c[k] > 0), None)
    out = {}
    if isinstance(c.get('average_view_percentage'), (int, float)):
        out['average_view_percentage'] = float(c['average_view_percentage'])
    if isinstance(c.get('retention_30s'), (int, float)):
        out['retention_30s'] = round(c['retention_30s'] * 100, 1)
    if isinstance(c.get('average_view_duration_s'), (int, float)):
        out['average_view_duration_s'] = float(c['average_view_duration_s'])
    if base and base >= 100:  # a rate on fewer views is mostly noise
        if isinstance(c.get('subscribers_gained'), (int, float)):
            out['subs_per_1k'] = round((c['subscribers_gained'] - (c.get('subscribers_lost') or 0)) / base * 1000, 2)
        if isinstance(c.get('follows'), (int, float)):
            out['follows_per_1k'] = round(c['follows'] / base * 1000, 2)
        for k, name in (('shares', 'shares_per_1k'), ('saves', 'saves_per_1k'), ('comments', 'comments_per_1k')):
            if isinstance(c.get(k), (int, float)):
                out[name] = round(c[k] / base * 1000, 2)
    return out


def quality_findings(rows, tz=None):
    """[{outcome, feature, value, a, b, n}]: traits whose posts did clearly better (or worse) on an outcome than the rest."""
    out = []
    for name, (unit, _) in OUTCOMES.items():
        pts = [(r, o[name]) for r in rows if name in (o := outcomes(r))]
        if len(pts) < MIN_POSTS:
            continue
        med = statistics.median(v for _, v in pts)
        feats = [(features(r, tz), v) for r, v in pts]
        for k in QUALITY_FEATURES:
            for val in {f[k] for f, _ in feats if k in f}:
                vs = [v for f, v in feats if f.get(k) == val]
                rest = [v for f, v in feats if k in f and f[k] != val]
                if len(vs) < MIN_GROUP or len(rest) < MIN_GROUP:
                    continue
                a, b = statistics.median(vs), statistics.median(rest)
                big = abs(a - b) >= MIN_POINTS if unit == 'pct' else (b > 0 and (a / b >= MIN_LIFT or a / b <= 1 / MIN_LIFT)) or (b == 0 and a > 0)
                side = sum(v > med for v in vs) / len(vs)
                if big and ((a > b and side >= .6) or (a < b and side <= .4)) and (k not in BINARY or a > b):
                    out.append({'outcome': name, 'feature': k, 'value': val, 'a': round(a, 1 if unit != 'per1k' else 2),
                                'b': round(b, 1 if unit != 'per1k' else 2), 'n': len(vs)})
    return sorted(out, key=lambda x: (x['a'] < x['b'], -abs(x['a'] - x['b']) / (abs(x['b']) or 1)))


def traffic(rows) -> dict:
    """{source: median share of a video's views} over the videos that have their traffic sources (YouTube)."""
    srcs = [r['traffic_sources'] for r in rows if r.get('traffic_sources')]
    if len(srcs) < 3:
        return {}
    keys = {k for s in srcs for k in s}
    med = {k: round(statistics.median(s.get(k, 0) for s in srcs), 3) for k in keys}
    return dict(sorted(((k, v) for k, v in med.items() if v >= .05), key=lambda x: -x[1]))


def totals(rows) -> dict:
    """The channel's typical post on each outcome (medians), the baseline the findings are read against."""
    out = {}
    for name in OUTCOMES:
        vs = [o[name] for r in rows if name in (o := outcomes(r))]
        if len(vs) >= MIN_POSTS:
            out[name] = round(statistics.median(vs), 2)
    return out


def _example(r, gap, metric):
    return {'title': r.get('title'), 'url': r.get('url') or (f'https://youtu.be/{r["id"]}' if r.get('platform') == 'youtube' else None),
            'published_at': r.get('published_at'), metric: value(r, metric), 'vs_same_age': round(math.exp(gap), 2)}


def platform(rows, tz=None) -> dict | None:
    metric = metric_of(rows)
    scored = adjusted(rows, metric) if metric else []
    if not scored:
        return None
    tz = tz or _tz()
    feats = {id(r): features(r, tz) for r, _ in scored}
    words = {id(r): {w: 'yes' for w in _words(r.get('title'))} for r, _ in scored}
    ws = compare(scored, lambda r: words[id(r)], min_group=MIN_WORD, min_lift=WORD_LIFT)
    by = sorted(scored, key=lambda x: -x[1])
    return {'posts': len(rows), 'measured': len(scored), 'metric': metric,
            'findings': compare(scored, lambda r: feats[id(r)])[:8],
            'quality': quality_findings(rows, tz)[:10], 'typical': totals(rows), 'traffic': traffic(rows),
            'words_up': [w['feature'] for w in ws if w['lift'] > 1][:10],
            'words_down': [w['feature'] for w in ws if w['lift'] < 1][:6],
            'best': [_example(r, g, metric) for r, g in by[:5]],
            'weakest': [_example(r, g, metric) for r, g in by[-3:][::-1]] if len(by) >= 10 else []}


def build(now=None, platforms=None) -> dict:
    """Rebuilds data/history/learned.json from every imported platform. Returns a short summary."""
    from . import channel_import
    now = now or datetime.now(timezone.utc); tz = _tz(); out = {}
    for p in platforms or channel_import.PLATFORMS:
        rows = channel_import.load(p)
        if len(rows) >= MIN_POSTS and (got := platform(rows, tz)):
            out[p] = got
    f = learned_file(); f.parent.mkdir(parents=True, exist_ok=True)
    write(f, {'built_at': now.isoformat(timespec='seconds'), 'timezone': str(tz), 'platforms': out,
              'note': 'What went with more reach on this channel, against its other posts of the same age. Not a cause: '
                      'try it first, then let the experiments decide.'})
    return {'file': str(f), 'platforms': {p: {'posts': v['posts'], 'findings': len(v['findings']) + len(v['quality'])} for p, v in out.items()}}


# ---------------------------------------------------------------- uses
def _times(lift):
    return f'{lift:.1f}'.rstrip('0').rstrip('.')


def lines(data=None) -> list[str]:
    """Plain English lines, most telling first, for prompts and the command line."""
    data = data if data is not None else load()
    out = []
    for p, d in (data.get('platforms') or {}).items():
        name, metric = PLATFORM_LABELS.get(p, p), METRIC_LABELS.get(d['metric'], d['metric'])
        for x in d['findings'][:4]:
            what = LABELS.get((x['feature'], x['value']), f'{x["feature"]} {x["value"]}')
            more = (f'about {_times(x["lift"])}x the {metric} of' if x['lift'] > 1 else f'about {round((1 - x["lift"]) * 100)}% less {metric} than')
            out.append(f'{name}: {what} got {more} posts of the same age ({x["n"]} of {d["measured"]} posts).')
        for x in d.get('quality', [])[:4]:
            what = LABELS.get((x['feature'], x['value']), x['value'])
            unit, label = OUTCOMES[x['outcome']]
            u = '%' if unit == 'pct' else ' s' if unit == 's' else ''
            out.append(f'{name}: {what}: {label} {x["a"]}{u}, against {x["b"]}{u} in the others ({x["n"]} posts).')
        if d.get('traffic'):
            out.append(f'{name}: where views come from (median share per video): '
                       + ', '.join(f'{SOURCES.get(k, k)} {round(v * 100)}%' for k, v in list(d['traffic'].items())[:4]) + '.')
        if d.get('words_up'):
            out.append(f'{name}: titles about {", ".join(d["words_up"][:6])} did better than the rest.')
        if d.get('best'):
            titles = list(dict.fromkeys(b['title'] for b in d['best'] if b.get('title')))[:3]
            if titles:
                out.append(f'{name}: best past titles: ' + ' | '.join(f'"{x}"' for x in titles))
    return out


def brief(data=None) -> str:
    """The block the script and title prompts get: empty when nothing was learned."""
    ls = lines(data)
    if not ls:
        return ''
    return ('What has worked on this channel before (its past posts against other posts of the same age; a hint to lean on, '
            'never a reason to bend the facts or the date window):\n' + '\n'.join(f'- {x}' for x in ls[:10]))


def word_weights(data=None) -> dict:
    """{word: +1 for words of titles that did better, -1 for words of titles that did worse}, every platform together."""
    data = data if data is not None else load()
    w: dict = {}
    for d in (data.get('platforms') or {}).values():
        for x in d.get('words_up') or []:
            w[x] = w.get(x, 0) + 1
        for x in d.get('words_down') or []:
            w[x] = w.get(x, 0) - 1
    return {k: max(-1, min(1, v)) for k, v in w.items() if v}


def next_tests(data=None) -> list[dict]:
    """Suggestions for the Results screen, in the shape of results.next_tests ({key, kw, based_on}); see results.TESTS."""
    data = data if data is not None else load()
    out = []
    for p, d in (data.get('platforms') or {}).items():
        name, metric = PLATFORM_LABELS.get(p, p), METRIC_LABELS.get(d['metric'], d['metric'])
        for x in d['findings'][:2]:
            what = LABELS.get((x['feature'], x['value']))
            if not what:
                continue
            if x['lift'] > 1:
                out.append(('history_good', x['n'], dict(platform=name, what=what, x=_times(x['lift']), metric=metric, n=x['n'], total=d['measured'])))
            else:
                out.append(('history_bad', x['n'], dict(platform=name, what=what, pct=round((1 - x['lift']) * 100), metric=metric, n=x['n'],
                                                        total=d['measured'])))
        for x in d.get('quality', [])[:2]:
            what = LABELS.get((x['feature'], x['value']))
            if what and x['a'] > x['b']:
                out.append((f'history_q_{x["outcome"]}', x['n'], dict(platform=name, what=what, a=x['a'], b=x['b'], n=x['n'])))
        if d.get('words_up'):
            out.append(('history_words', d['measured'], dict(platform=name, words=', '.join(d['words_up'][:5]), total=d['measured'])))
    return [{'key': k, 'based_on': n, 'kw': kw} for k, n, kw in out]


def past_posts(limit: int = 200) -> list[dict]:
    """The imported posts of every platform, newest first, for the Results screen: {platform, date, title, counts, url}."""
    from . import channel_import
    out = []
    for p in channel_import.PLATFORMS:
        for r in channel_import.load(p):
            out.append({'platform': PLATFORM_LABELS.get(p, p), 'date': str(r.get('published_at') or '')[:10], 'title': r.get('title') or '',
                        'counts': r.get('counts') or {}, 'url': r.get('url'), 'traffic_sources': r.get('traffic_sources') or {}})
    return sorted(out, key=lambda r: r['date'], reverse=True)[:limit]
