"""Results dashboard (#10) and publishing calendar (#13 of the 16/12 plan).

`rows()`: each edition with its latest numbers per platform (data/metrics.jsonl), the A/B pairs it went out with, its
cost and its production time (ledger). `next_tests(rows)`: what to test next, from rules any channel can read: the
click rate decides the title and thumbnail, the share watched decides the opening, and so on. A rule speaks only when
there are enough numbers behind it, and says how many it used.
`calendar(start, days)`: what went out, what is scheduled and what is planned (queued topics, series of the day).
"""
from __future__ import annotations

import statistics
from datetime import date, timedelta

from . import ledger
from .util import ROOT, episodes_dir, read

MIN_IMPRESSIONS = 1000  # below this the click rate says nothing (YouTube's own advice)


def _latest(readings) -> dict:
    """{(platform, video): merged metrics of the latest window read, plus window and read_at}."""
    out = {}
    for r in sorted(readings, key=lambda r: r.get('read_at') or ''):
        k = (r['platform'], r['video'])
        prev = out.get(k)
        if prev and prev['window'] == r.get('window'):
            prev['metrics'].update(r.get('metrics') or {}); prev['read_at'] = r.get('read_at')
        else:
            out[k] = {'window': r.get('window'), 'read_at': r.get('read_at'), 'metrics': dict(r.get('metrics') or {})}
    return out


def rows(readings=None) -> list[dict]:
    from . import metrics
    try:
        latest = _latest(metrics.readings() if readings is None else readings)
    except (OSError, ValueError):
        latest = {}
    out = []
    root = episodes_dir()
    for m in sorted(root.glob('*/episode.json'), reverse=True) if root.exists() else []:
        d = read(m)
        yt = d.get('youtube') or {}
        shorts = []
        for s in sorted(m.parent.glob('shorts/*/short.json')):
            sd = read(s); sid = (sd.get('youtube') or {}).get('video_id')
            tid = metrics.tiktok_id(sd.get('tiktok') or {})
            shorts.append({'name': s.parent.name, 'title': sd.get('title'),
                           'youtube': (latest.get(('youtube', sid)) or {}).get('metrics') if sid else None,
                           'tiktok': (latest.get(('tiktok', tid)) or {}).get('metrics') if tid else None})
        num = latest.get(('youtube', yt.get('video_id'))) if yt.get('video_id') else None
        out.append({'edition': m.parent.name, 'unit': m.relative_to(ROOT).as_posix() if ROOT in m.parents else str(m),
                    'date': d.get('publication_date') or d.get('run_date') or m.parent.name[:10],
                    'title': yt.get('title') or d.get('title') or m.parent.name, 'status': d.get('status'),
                    'video_id': yt.get('video_id'), 'scheduled_for': yt.get('scheduled_for'), 'published_at': yt.get('published_at'),
                    'seconds': d.get('duration_seconds'), 'pairs': d.get('title_options') or [],
                    'youtube': (num or {}).get('metrics'), 'window': (num or {}).get('window'), 'shorts': shorts,
                    'cost': ledger.summary(m)})
    return out


def _avg(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return round(statistics.mean(xs), 2) if xs else None


# What each suggestion says; the numbers go in the {placeholders}. English keys, translated by the app.
TESTS = {
    'first': ('Record the first numbers', 'No reading yet: connect YouTube Analytics or type the numbers from YouTube Studio in "Add numbers". '
              'With 3 episodes read, this screen suggests what to test.'),
    'title': ('Test a new idea in the title and thumbnail', 'The click rate of the last {n} episodes averages {ctr}%. Keep A as the '
              'control and put an idea not tried yet in B and C.'),
    'wait': ('Wait for more impressions', 'The click rate needs {min} impressions per episode to mean something; type the impressions '
             'from Studio when they get there.'),
    'opening': ('Test a shorter opening', 'People watch {pct}% of the episode on average. Prove the promise of the title in the first '
                '5 seconds and say who you are after the first answer.'),
    'longer': ('Test a longer episode', 'People watch {pct}% on average: there is room for one more story told in depth.'),
    'first30': ('Test the first 30 seconds', '{pct}% are still watching at 30 s. Open with the fact that surprises, not with the greeting.'),
    'tiktok': ('Put the Shorts first on TikTok', 'Shorts average {tt} views on TikTok and {yt} on YouTube.'),
    'cost': ('Lower the cost per episode', 'Each episode costs about US$ {usd} in model calls. A local model for research and checks, '
             'and the main model only for the script, usually halves it.'),
    'history_good': ('Do more of what already worked', '{platform}: {what} got about {x}x the {metric} of your other posts of the same age '
                     '({n} of {total} past posts).'),
    'history_bad': ('Do less of what did not work', '{platform}: {what} got about {pct}% less {metric} than your other posts of the '
                    'same age ({n} of {total} past posts).'),
    'history_q_average_view_percentage': ('Hold attention like your best videos', '{platform}: in {what} people watched {a}% of the '
                                          'video, against {b}% in the others ({n} posts).'),
    'history_q_retention_30s': ('Hold attention like your best videos', '{platform}: in {what} {a}% were still watching at 30 seconds, '
                                'against {b}% in the others ({n} posts).'),
    'history_q_average_view_duration_s': ('Hold attention like your best videos', '{platform}: in {what} people watched {a} s on average, '
                                          'against {b} s in the others ({n} posts).'),
    'history_q_subs_per_1k': ('What brings new subscribers', '{platform}: {what} brought {a} net new subscribers per 1,000 views, against '
                              '{b} in the others ({n} posts).'),
    'history_q_follows_per_1k': ('What brings new followers', '{platform}: {what} brought {a} new followers per 1,000 people reached, '
                                 'against {b} in the others ({n} posts).'),
    'history_q_shares_per_1k': ('What gets shared', '{platform}: {what} were shared {a} times per 1,000 views, against {b} in the others '
                                '({n} posts).'),
    'history_q_saves_per_1k': ('What gets saved', '{platform}: {what} were saved {a} times per 1,000 views, against {b} in the others '
                               '({n} posts).'),
    'history_q_comments_per_1k': ('What gets comments', '{platform}: {what} got {a} comments per 1,000 views, against {b} in the others '
                                  '({n} posts).'),
    'history_words': ('Topics that already worked', '{platform}: your posts about {words} did better than the rest ({total} past posts).'),
    'keep': ('Keep the current recipe', 'No number is out of line in the last episodes. Change one thing at a time when you test.'),
}


def _s(key, based_on, **kw):
    title, why = TESTS[key]
    return {'key': key, 'title': title, 'why': why, 'kw': kw, 'based_on': based_on}


def _history():
    """What the channel's past posts already showed (newsreel/learn.py), as suggestions."""
    from . import learn
    try:
        return [_s(x['key'], x['based_on'], **x['kw']) for x in learn.next_tests()]
    except (OSError, ValueError, KeyError):
        return []


def next_tests(rs: list[dict]) -> list[dict]:
    """Suggestions, most useful first: {key, title, why (with {placeholders}), kw, based_on}. Before the channel's own
    numbers are enough, what its past posts showed comes first, so a channel that already existed starts from them."""
    past = _history()
    out = _own(rs)
    if out[0]['key'] in ('first', 'keep'):
        return past + out if past and out[0]['key'] == 'first' else out + past
    return out + past


def _own(rs: list[dict]) -> list[dict]:
    out = []
    yt = [r for r in rs if r.get('youtube')]
    if not yt:
        return [_s('first', 0)]
    ctr = [r for r in yt if (r['youtube'].get('impressions') or 0) >= MIN_IMPRESSIONS and r['youtube'].get('impressions_ctr') is not None]
    if len(ctr) >= 3:
        avg = _avg(r['youtube']['impressions_ctr'] for r in ctr[:5])
        if avg is not None and avg < 4:
            out.append(_s('title', len(ctr[:5]), n=len(ctr[:5]), ctr=avg))
    else:
        out.append(_s('wait', len(ctr), min=MIN_IMPRESSIONS))
    pct = [r['youtube'].get('average_view_percentage') for r in yt[:5] if r['youtube'].get('average_view_percentage') is not None]
    if len(pct) >= 3:
        avg = _avg(pct)
        if avg < 35:
            out.append(_s('opening', len(pct), pct=avg))
        elif avg > 55:
            out.append(_s('longer', len(pct), pct=avg))
    r30 = [r['youtube'].get('retention_30s') for r in yt[:5] if r['youtube'].get('retention_30s') is not None]
    if len(r30) >= 3 and _avg(r30) < .6:
        out.append(_s('first30', len(r30), pct=round(_avg(r30) * 100)))
    sv = [x for r in rs[:7] for s in r['shorts'] if isinstance(x := (s.get('youtube') or {}).get('views'), (int, float))]
    tv = [x for r in rs[:7] for s in r['shorts'] if isinstance(x := (s.get('tiktok') or {}).get('views'), (int, float))]
    if len(sv) >= 3 and len(tv) >= 3 and _avg(tv) > 2 * _avg(sv):
        out.append(_s('tiktok', len(sv) + len(tv), tt=_avg(tv), yt=_avg(sv)))
    usd = [r['cost']['usd'] for r in rs[:7] if r['cost']['calls']]
    if len(usd) >= 3 and _avg(usd) > 2:
        out.append(_s('cost', len(usd), usd=_avg(usd)))
    if not out:
        out.append(_s('keep', len(yt)))
    return out


def calendar(start: date | None = None, days: int = 42) -> dict:
    """{YYYY-MM-DD: [{kind: published|scheduled|made|planned|series, title, ...}]}"""
    from . import series, topics
    start = start or date.today() - timedelta(days=days // 2)
    end = start + timedelta(days=days)
    out: dict = {}
    for r in rows(readings=[]):
        when = r.get('published_at') or r.get('scheduled_for')
        day = str(when)[:10] if when else r['date']
        if not (start.isoformat() <= day < end.isoformat()):
            continue
        kind = 'published' if r.get('published_at') else 'scheduled' if r.get('scheduled_for') else 'made'
        out.setdefault(day, []).append({'kind': kind, 'title': r['title'], 'edition': r['edition'], 'unit': r['unit'],
                                        'time': str(when)[11:16] if when and len(str(when)) > 15 else ''})
    try:
        for day, ts in topics.by_day(start.isoformat()).items():
            if day < end.isoformat():
                out.setdefault(day, []).extend({'kind': 'planned', 'title': t['subject'], 'id': t['id']} for t in ts)
    except (OSError, ValueError, SystemExit):
        pass
    d = max(start, date.today())
    while d < end:
        s = series.of_day(d)
        if s and not any(x['kind'] in ('planned', 'scheduled', 'published', 'made') for x in out.get(d.isoformat(), [])):
            out.setdefault(d.isoformat(), []).append({'kind': 'series', 'title': s.get('name') or s.get('id')})
        d += timedelta(days=1)
    return out

