"""Unified metrics collection: one collector per platform, read in fixed windows, definitions next to the numbers.

`newsreel metrics-collect` walks the published units, works out which measurement window is open for
each video (newsreel/windows.py), reads the platform's numbers once and appends one line per
(video, window) to data/metrics.jsonl. Nothing is overwritten and nothing is added across platforms:
a YouTube view and a TikTok view are different things, so every row carries its platform and the
version of the metric definitions (`DEFINITIONS`) it was read under.

- YouTube (#25): YouTube Analytics API v2 (`reports.query`, scope yt-analytics.readonly): views,
  watch time, average view duration and percentage, likes, comments, shares, subscribers gained, and
  the retention curve (audienceWatchRatio by elapsedVideoTimeRatio) summarized as retention at 30 s
  and at 25/50/75 %. The whole curve (100 points) is also kept on every pull in data/retention.jsonl for the
  retention-by-shot report (newsreel/retention.py, #192). Impressions and impressions CTR are not in the Analytics API (they come from
  the Reporting API's reach reports or from Studio): record them with `metrics-manual`.
- TikTok (#26): Display API `POST /v2/video/query/` (scope video.list): views, likes, comments,
  shares. If the API fails or the app lacks the scope, the window stays due and the weekly manual
  fallback is `metrics-manual tiktok <video> --window tiktok_7d ...` from TikTok Studio.
- `metrics-export` writes one CSV per platform, versioned by schema (data/metrics/<platform>-v1.csv),
  and data/metrics/DEFINITIONS.md with what each column means.
"""
from __future__ import annotations

import csv
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .util import cfg, data_dir, episodes_dir, read
from .windows import WINDOWS, classify, due

SCHEMA = 1
DEFINITIONS = {
    'youtube': {
        'views': 'YouTube Analytics "views": legitimate views counted by YouTube for the video, all surfaces, from publishing to the read date.',
        'estimated_minutes_watched': 'Minutes watched in total (YouTube Analytics "estimatedMinutesWatched").',
        'average_view_duration_s': 'Average seconds watched per view ("averageViewDuration").',
        'average_view_percentage': 'Average percentage of the video watched per view ("averageViewPercentage").',
        'likes': 'Likes ("likes").', 'comments': 'Comments ("comments").', 'shares': 'Shares through the share button ("shares").',
        'subscribers_gained': 'Subscriptions started from this video ("subscribersGained").',
        'retention_30s': 'audienceWatchRatio at the point nearest to 30 s (share of views still watching; can exceed 1 with rewatches).',
        'retention_25': 'audienceWatchRatio at 25 % of the video.', 'retention_50': 'audienceWatchRatio at 50 %.', 'retention_75': 'audienceWatchRatio at 75 %.',
        'shorts_viewed_pct': 'Shorts only: share of feed impressions viewed rather than swiped away, in % (Studio "Viewed vs. swiped away"); manual: the YouTube Analytics API does not expose it.',
        'impressions': 'Thumbnail impressions (Studio or Reporting API reach report "video_thumbnail_impressions"); manual.',
        'impressions_ctr': 'Impressions click-through rate in % (Studio or "video_thumbnail_impressions_ctr"); manual. Below 1,000 impressions it concludes nothing.',
    },
    'tiktok': {
        'views': 'TikTok Display API "view_count": plays counted by TikTok (counts replays; not comparable with YouTube views).',
        'likes': '"like_count".', 'comments': '"comment_count".', 'shares': '"share_count".',
        'avg_watch_time_s': 'Average watch time in seconds from TikTok Studio; manual.',
        'watched_full_video_pct': 'Percentage who watched the full video, from TikTok Studio; manual.',
    },
}


def log_file():
    return data_dir() / 'metrics.jsonl'


def readings():
    f = log_file()
    if not f.exists():
        return []
    return [json.loads(ln) for ln in f.read_text(encoding='utf-8').splitlines() if ln.strip()]


def append(row):
    f = log_file(); f.parent.mkdir(parents=True, exist_ok=True)
    with f.open('a', encoding='utf-8') as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + '\n')
    return row


def _ts(s):
    t = datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    return t if t.tzinfo else t.replace(tzinfo=ZoneInfo(cfg('channel.timezone')))


def published_at(unit: dict, ep: dict, platform: str):
    """When the video went public: recorded time, else the scheduled slot of its publication day."""
    p = unit.get(platform) or {}
    for k in ('published_at', 'scheduled_for'):
        if p.get(k):
            return _ts(p[k])
    day = ep.get('publication_date') or ep.get('run_date')
    if not day or not p:
        return None
    zone = ZoneInfo(ep.get('timezone') or cfg('channel.timezone'))
    hhmm = cfg('schedule.publish_episode_at') if unit.get('format') != 'short' else (cfg('schedule.publish_shorts_at') or ['12:00'])[0]
    return datetime.combine(datetime.fromisoformat(day).date(), time.fromisoformat(hhmm), zone)


def tiktok_id(t: dict):
    ids = t.get('post_ids') or []
    if ids:
        return str(ids[0])
    m = re.search(r'/video/(\d+)', t.get('url') or '')
    return m[1] if m else None


def published_units():
    """(platform, format, video id, published_at, edition, unit name, manifest path) for every published video."""
    out = []
    for m in sorted(episodes_dir().glob('*/episode.json')):
        ep = read(m)
        for path in [m, *sorted(m.parent.glob('shorts/*/short.json'))]:
            d = ep if path == m else read(path)
            fmt = 'short' if d.get('format') == 'short' else 'episode'
            name = 'episode' if fmt == 'episode' else path.parent.name
            vid = (d.get('youtube') or {}).get('video_id')
            if vid:
                out.append({'platform': 'youtube', 'format': fmt, 'video': vid, 'published_at': published_at(d, ep, 'youtube'),
                            'edition': m.parent.name, 'unit': name, 'experiment': d.get('experiment'), 'seconds': d.get('duration_seconds')})
            tid = tiktok_id(d.get('tiktok') or {}) if fmt == 'short' else None
            if tid:
                out.append({'platform': 'tiktok', 'format': fmt, 'video': tid, 'published_at': published_at(d, ep, 'tiktok'),
                            'edition': m.parent.name, 'unit': name, 'experiment': d.get('experiment'), 'seconds': d.get('duration_seconds')})
    return out


def read_windows(rows=None):
    got = {}
    for r in rows if rows is not None else readings():
        if r.get('window'):
            got.setdefault((r['platform'], r['video']), set()).add(r['window'])
    return got


def plan(now: datetime | None = None, platform: str | None = None):
    """What is due now, what was missed (window closed unread) and what comes next."""
    now = now or datetime.now(timezone.utc); got = read_windows(); rows = []
    for u in published_units():
        if platform and u['platform'] != platform or not u['published_at']:
            continue
        done = got.get((u['platform'], u['video']), set())
        d = due(u['platform'], u['format'], u['published_at'], now, done)
        missed = [k for k in WINDOWS if WINDOWS[k]['platform'] == u['platform'] and WINDOWS[k]['format'] == u['format'] and k not in done
                  and now > u['published_at'] + timedelta(hours=WINDOWS[k]['age_h'] + WINDOWS[k]['tolerance_h'])]
        rows.append({**u, 'published_at': u['published_at'].isoformat(), 'open': d['open'], 'next': d['next'], 'next_at': d['next_at'], 'missed': missed})
    return rows


# ---------------- YouTube ----------------
YT_METRICS = 'views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,comments,shares,subscribersGained,subscribersLost'
YT_KEYS = ('views', 'estimated_minutes_watched', 'average_view_duration_s', 'average_view_percentage', 'likes', 'comments', 'shares', 'subscribers_gained', 'subscribers_lost')


def youtube_client():
    from .youtube_api import _expand
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as e:
        raise SystemExit('Install the API libraries: pip install -e ".[api]"') from e
    scopes = ['https://www.googleapis.com/auth/yt-analytics.readonly']
    secrets = _expand(cfg('platforms.youtube.api.client_secrets', '~/.newsreel/client_secret.json'))
    token = _expand(cfg('platforms.youtube.api.analytics_token', '~/.newsreel/youtube-analytics-token.json'))
    creds = Credentials.from_authorized_user_file(str(token), scopes) if token.exists() else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    elif not creds or not creds.valid:
        if not secrets.exists():
            raise SystemExit(f'Missing the OAuth client at {secrets} (see docs/youtube.md).')
        creds = InstalledAppFlow.from_client_secrets_file(str(secrets), scopes).run_local_server(port=0)
    token.parent.mkdir(parents=True, exist_ok=True); token.write_text(creds.to_json(), encoding='utf-8')
    return build('youtubeAnalytics', 'v2', credentials=creds, cache_discovery=False)


def youtube_curve(client, video: str, start: str, end: str) -> list:
    """The whole retention curve: [[elapsedVideoTimeRatio, audienceWatchRatio], ...] (100 points), or [] if unavailable."""
    try:
        return client.reports().query(ids='channel==MINE', startDate=start, endDate=end, metrics='audienceWatchRatio',
                                      dimensions='elapsedVideoTimeRatio', filters=f'video=={video}').execute().get('rows') or []
    except Exception:  # noqa: BLE001 - retention is optional; the base numbers stand
        return []


def youtube_read(client, video: str, start: str, end: str, seconds: float | None = None, curve: list | None = None):
    r = client.reports().query(ids='channel==MINE', startDate=start, endDate=end, metrics=YT_METRICS, filters=f'video=={video}').execute()
    row = (r.get('rows') or [[0] * len(YT_KEYS)])[0]
    out = {k: v for k, v in zip(YT_KEYS, row)}
    ret = curve if curve is not None else youtube_curve(client, video, start, end)
    if ret:
        at = lambda x: min(ret, key=lambda r: abs(r[0] - x))[1]
        out.update(retention_25=at(.25), retention_50=at(.5), retention_75=at(.75))
        if seconds:
            out['retention_30s'] = at(min(1.0, 30 / seconds))
    return out


# ---------------- TikTok ----------------
TT_FIELDS = 'id,create_time,view_count,like_count,comment_count,share_count,duration'


def tiktok_token():
    env = os.environ.get('NEWSREEL_TIKTOK_TOKEN')
    if env:
        return env
    from .youtube_api import _expand
    f = _expand(cfg('platforms.tiktok.api.token', '~/.newsreel/tiktok-token.json'))
    if not f.exists():
        raise SystemExit('No TikTok token (video.list scope): set NEWSREEL_TIKTOK_TOKEN or save it to platforms.tiktok.api.token.')
    return read(f)['access_token']


def tiktok_http(ids, token):
    req = urllib.request.Request(f'https://open.tiktokapis.com/v2/video/query/?fields={TT_FIELDS}', method='POST',
                                 data=json.dumps({'filters': {'video_ids': ids}}).encode(),
                                 headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read() or b'{}')
        except ValueError:
            return {'error': {'code': f'http_{e.code}'}}


def tiktok_read(ids, query=None):
    query = query or (lambda ids: tiktok_http(ids, tiktok_token()))
    out = {}
    for k in range(0, len(ids), 20):  # the endpoint takes up to 20 ids
        r = query(ids[k:k + 20]); err = (r.get('error') or {}).get('code')
        if err not in (None, 'ok'):
            raise RuntimeError(f'TikTok {err}: {(r.get("error") or {}).get("message", "")}')
        for v in (r.get('data') or {}).get('videos') or []:
            out[str(v['id'])] = {'views': v.get('view_count'), 'likes': v.get('like_count'), 'comments': v.get('comment_count'), 'shares': v.get('share_count')}
    return out


# ---------------- collect ----------------
def row(u, window, read_at, numbers, source):
    pub = _ts(u['published_at']) if isinstance(u['published_at'], str) else u['published_at']
    age = round((read_at - pub).total_seconds() / 3600, 1)
    r = {'schema': SCHEMA, 'platform': u['platform'], 'format': u['format'], 'video': u['video'], 'edition': u.get('edition'),
         'unit': u.get('unit'), 'published_at': pub.isoformat(), 'read_at': read_at.isoformat(), 'age_h': age,
         'window': window, 'source': source, 'metrics': numbers}
    if u.get('experiment'):
        r['experiment'] = u['experiment']
    return r


def collect(platform: str | None = None, now: datetime | None = None, yt_client=None, tt_query=None, dry_run=False):
    now = now or datetime.now(timezone.utc); todo = [u for u in plan(now, platform) if u['open']]
    written, errors = [], []
    yt = [u for u in todo if u['platform'] == 'youtube']
    if yt and not dry_run:
        try:
            client = yt_client or youtube_client()
            for u in yt:
                pub = _ts(u['published_at']); start, end = pub.date().isoformat(), now.date().isoformat()
                curve = youtube_curve(client, u['video'], start, end)
                nums = youtube_read(client, u['video'], start, end, u.get('seconds'), curve=curve)
                if curve:  # the whole curve, once per pull (#192)
                    from . import retention
                    retention.store({**u, 'published_at': pub}, now, curve, windows=u['open'])
                for w in u['open']:
                    written.append(append(row(u, w, now, nums, 'youtube_analytics_api')))
        except Exception as e:  # noqa: BLE001
            errors.append({'platform': 'youtube', 'error': str(e)[:300], 'next': 'run again inside the window, or record it with metrics-manual'})
    tt = [u for u in todo if u['platform'] == 'tiktok']
    if tt and not dry_run:
        try:
            got = tiktok_read([u['video'] for u in tt], tt_query)
            for u in tt:
                if u['video'] not in got:
                    errors.append({'platform': 'tiktok', 'video': u['video'], 'error': 'not returned (not owned by the token user?)'}); continue
                for w in u['open']:
                    written.append(append(row(u, w, now, got[u['video']], 'tiktok_display_api')))
        except Exception as e:  # noqa: BLE001
            errors.append({'platform': 'tiktok', 'error': str(e)[:300], 'next': 'weekly fallback: metrics-manual tiktok <video> --window tiktok_7d ... from TikTok Studio'})
    return {'ok': not errors, 'due': [{k: u[k] for k in ('platform', 'video', 'edition', 'unit', 'open')} for u in todo],
            'written': len(written), 'errors': errors, 'dry_run': dry_run}


def manual(platform: str, video: str, numbers: dict, window: str | None = None, read_at: datetime | None = None, extra_of: str | None = None):
    """A reading taken by hand (Studio). Single-read rule: an already-read window takes only fields it lacks."""
    if platform not in DEFINITIONS:
        raise SystemExit(f'platform must be one of {sorted(DEFINITIONS)}')
    unknown = [k for k in numbers if k not in DEFINITIONS[platform]]
    if unknown:
        raise SystemExit(f'Unknown metrics for {platform}: {unknown}. Defined: {sorted(DEFINITIONS[platform])}')
    u = next((x for x in published_units() if x['platform'] == platform and x['video'] == video), None)
    if not u:
        raise SystemExit(f'{platform} video {video} is not in any published manifest.')
    read_at = read_at or datetime.now(timezone.utc)
    w = classify(platform, u['format'], u['published_at'], read_at)
    if window and window != w:
        raise SystemExit(f'Read at {round((read_at - u["published_at"]).total_seconds() / 3600, 1)} h: that is {w or "outside every window"}, not {window}.')
    prior = [r for r in readings() if r['platform'] == platform and r['video'] == video and r.get('window') == w and w]
    if prior:
        have = set().union(*(r['metrics'] for r in prior))
        dup = [k for k in numbers if k in have]
        if dup:
            raise SystemExit(f'{w} already has {dup} for this video (single-read rule).')
    return append(row({**u, 'published_at': u['published_at']}, w, read_at, numbers, 'manual'))


def export(out_dir: Path | None = None):
    out_dir = out_dir or data_dir() / 'metrics'; out_dir.mkdir(parents=True, exist_ok=True); files = {}
    rows = readings()
    for platform, defs in DEFINITIONS.items():
        prow = [r for r in rows if r['platform'] == platform]
        if not prow:
            continue
        f = out_dir / f'{platform}-v{SCHEMA}.csv'
        cols = ['edition', 'unit', 'format', 'video', 'window', 'age_h', 'published_at', 'read_at', 'source', 'experiment', 'variant'] + list(defs)
        with f.open('w', newline='', encoding='utf-8') as fh:
            w = csv.DictWriter(fh, fieldnames=cols); w.writeheader()
            for r in prow:
                x = r.get('experiment') or {}
                w.writerow({**{k: r.get(k) for k in cols[:9]}, 'window': r.get('window') or 'off_window', 'experiment': x.get('id'), 'variant': x.get('variant'),
                            **{k: r['metrics'].get(k) for k in defs}})
        files[platform] = str(f)
    lines = [f'# Metric definitions (schema v{SCHEMA})', '', 'Each CSV is one platform; numbers from different platforms are never added together.', '']
    for platform, defs in DEFINITIONS.items():
        lines += [f'## {platform}', ''] + [f'- `{k}`: {v}' for k, v in defs.items()] + ['']
    lines += ['## Windows', ''] + [f'- `{k}`: {w["platform"]} {w["format"]}, read at {w["age_h"]} h ± {w["tolerance_h"]} h' for k, w in WINDOWS.items()]
    (out_dir / 'DEFINITIONS.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return {'files': files, 'definitions': str(out_dir / 'DEFINITIONS.md'), 'rows': len(rows)}


def report(window: str, metric: str):
    """Median of one metric in one window, per experiment variant (or overall). One window, one platform."""
    from statistics import median
    from .windows import comparable
    if window not in WINDOWS:
        raise SystemExit(f'window must be one of {sorted(WINDOWS)}')
    kept, dropped = comparable([r for r in readings() if r.get('window') == window and metric in r.get('metrics', {})])
    groups = {}
    for r in kept:
        x = r.get('experiment') or {}
        groups.setdefault(f'{x.get("id")}:{x.get("variant")}' if x else 'all', []).append(r['metrics'][metric])
    return {'window': window, 'platform': WINDOWS[window]['platform'], 'metric': metric,
            'groups': {k: {'n': len(v), 'median': median(v)} for k, v in groups.items() if all(isinstance(x, (int, float)) for x in v)},
            'ignored_second_reads': sum(1 for d in dropped if d['why'] == 'second_read')}
