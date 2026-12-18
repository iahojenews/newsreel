"""Import the history of a channel that already exists, as the baseline for learning (#29, #30).

`newsreel channel-import --platform <name>` reads the account's past posts through the platform's API (title or
text, publish time, duration, thumbnail, lifetime counts) and writes the files below; `--all` does it for every
connected account. Connecting an account in the app runs it on its own (`after_connect`), and newsreel/learn.py
turns the result into what the channel already knows works, so a channel that already existed does not start
learning from zero. Platforms: youtube (Data API, plus per-video watch numbers from the Analytics API when the
sign-in has yt-analytics.readonly), tiktok (video.list scope), instagram (likes and comments; reach, views,
saves and shares with instagram_manage_insights), facebook (the Page's posts: reactions, comments, shares),
threads (counts need threads_manage_insights), bluesky (public counts, no sign-in needed) and x (public metrics;
reads are billed under pay-per-use, so only when asked or with `learning.include_x`). LinkedIn does not let an
app read a member's posts.

The files:

- data/history/<platform>.json: one entry per video;
- data/history/<platform>-baseline.csv: one row per video, for spreadsheets.

Nothing is invented. What the platform does not say stays `null` or `"unknown"`:
- `variant` / `experiment`: `"unknown"` unless a local manifest with that video id records them;
- `references`: recovered from the description when it has links (`status: "recovered"`, with where
  they came from), otherwise `status: "unknown"`; their type and date are always unknown;
- counts are lifetime totals on the import day (`age_days` says how old the video was), so they are
  NOT comparable with the measurement windows of metrics.md. Use them as a baseline, not as a result.
"""
from __future__ import annotations

import csv
import json
import re
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

from .util import data_dir, episodes_dir, read, write

UNKNOWN = 'unknown'
SECTION = re.compile(r'^\W*(fontes?|refer[êe]ncias?|sources?|references?|links?\s+citados?|leia mais|read more)\b', re.I)
URL = re.compile(r'https?://[^\s<>()\[\]"]+')
OWN = ('youtube.com', 'youtu.be')  # links to videos/playlists are navigation, not sources
PLATFORMS = ('youtube', 'tiktok', 'instagram', 'facebook', 'threads', 'bluesky', 'x')
TIKTOK_FIELDS = 'id,create_time,cover_image_url,share_url,video_description,duration,title,view_count,like_count,comment_count,share_count'


def _now():
    return datetime.now(timezone.utc)


def _iso_duration(s):
    m = re.fullmatch(r'P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', s or '')
    if not m or not s:
        return None
    d, h, mi, se = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + se


def _int(x):
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


def _clean_url(u):
    u = u.rstrip('.,;:!?')
    p = urllib.parse.urlsplit(u)
    q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query) if not k.startswith('utm_')]
    return urllib.parse.urlunsplit(p._replace(query=urllib.parse.urlencode(q)))


def references(description: str | None):
    """Sources listed in a description. A 'Sources' section wins; otherwise every external link.
    Outside a section, links tagged with utm_source (the channel's own cross-links) are left out;
    links to YouTube are always left out, and utm_* parameters are removed."""
    lines = (description or '').splitlines()
    start = next((i for i, ln in enumerate(lines) if SECTION.match(ln.strip())), None)
    scope, how = (lines[start:], 'description_section') if start is not None else (lines, 'description_links')
    items, seen = [], set()
    for i, ln in enumerate(scope):
        if start is not None and not ln.strip() and items:
            nxt = next((x for x in scope[i + 1:] if x.strip()), '')
            if not re.match(r'\s*([-•*·]|\d+[.)]|https?://)', nxt):
                break  # a blank line followed by prose ends the section
        for raw in URL.findall(ln):
            if ('utm_source=' in raw and start is None) or urllib.parse.urlsplit(raw).hostname is None:
                continue
            host = urllib.parse.urlsplit(raw).hostname.removeprefix('www.')
            if any(host == d or host.endswith('.' + d) for d in OWN):
                continue
            url = _clean_url(raw)
            if url in seen:
                continue
            seen.add(url)
            label = URL.sub('', ln).strip(' \t-–—:|•*·>') or None
            if label and SECTION.match(label) and len(label) < 25:
                label = None  # only the section header
            items.append({'url': url, 'label': label, 'type': UNKNOWN, 'published_at': None,
                          'undated_reason': 'imported from the published description; the source date was not recorded'})
    if not items:
        return {'status': UNKNOWN, 'source': None, 'items': []}
    return {'status': 'recovered', 'source': how, 'items': items}


def local_manifests():
    """{(platform, id): (path, manifest)} for units produced by this project."""
    found = {}
    root = episodes_dir()
    if not root.exists():
        return found
    for f in list(root.glob('*/episode.json')) + list(root.glob('*/shorts/*/short.json')):
        try:
            d = read(f)
        except (OSError, ValueError):
            continue
        if vid := (d.get('youtube') or {}).get('video_id'):
            found[('youtube', vid)] = (f, d)
        for pid in (d.get('tiktok') or {}).get('post_ids') or []:
            found[('tiktok', str(pid))] = (f, d)
        for p in PLATFORMS[2:]:
            if pid := (d.get(p) or {}).get('post_id'):
                found[(p, str(pid))] = (f, d)
    return found


def _iso(ts):
    """ISO 8601 in UTC from the shapes the platforms use ('Z', '+0000', epoch seconds)."""
    if ts in (None, ''):
        return None
    if isinstance(ts, (int, float)):
        return datetime.fromtimestamp(ts, timezone.utc).isoformat()
    s = str(ts).replace('Z', '+00:00')
    s = re.sub(r'([+-]\d{2})(\d{2})$', r'\1:\2', s)
    try:
        return datetime.fromisoformat(s).astimezone(timezone.utc).isoformat()
    except ValueError:
        return None


def _first_line(text, n=200):
    line = next((ln.strip() for ln in (text or '').splitlines() if ln.strip()), '')
    return line[:n] or None


def entry(platform, vid, title, published_at, duration_s, thumbnail, description, counts, now, local, **more):
    age = None
    if published_at:
        published_at = _iso(published_at) or published_at
        age = round((now - datetime.fromisoformat(published_at.replace('Z', '+00:00'))).total_seconds() / 86400, 1)
    path, man = local.get((platform, vid), (None, {}))
    exp = man.get('experiment') if isinstance(man.get('experiment'), dict) else {}
    return {'platform': platform, 'id': vid, 'title': title, 'published_at': published_at, 'duration_s': duration_s,
            'thumbnail_url': thumbnail, 'counts': counts, 'counts_collected_at': now.isoformat(), 'age_days': age,
            'window': None, 'experiment': exp.get('id') or UNKNOWN, 'variant': exp.get('variant') or UNKNOWN,
            'manifest': str(path) if path else None, 'references': references(description), **more}


def youtube_videos(yt, limit=None):
    """Every upload of the authorized channel: channels.list → uploads playlist → videos.list (50 per call)."""
    ch = yt.channels().list(part='contentDetails', mine=True).execute()['items'][0]
    uploads = ch['contentDetails']['relatedPlaylists']['uploads']
    ids, token = [], None
    while True:
        r = yt.playlistItems().list(part='contentDetails', playlistId=uploads, maxResults=50, pageToken=token).execute()
        ids += [i['contentDetails']['videoId'] for i in r.get('items', [])]
        token = r.get('nextPageToken')
        if not token or (limit and len(ids) >= limit):
            break
    ids = ids[:limit] if limit else ids
    out = []
    for i in range(0, len(ids), 50):
        r = yt.videos().list(part='snippet,contentDetails,statistics', id=','.join(ids[i:i + 50])).execute()
        out += r.get('items', [])
    return out


def from_youtube(items, now, local):
    rows = []
    for v in items:
        sn, st = v.get('snippet') or {}, v.get('statistics') or {}
        thumbs = sn.get('thumbnails') or {}
        best = next((thumbs[k]['url'] for k in ('maxres', 'standard', 'high', 'medium', 'default') if k in thumbs), None)
        rows.append(entry('youtube', v['id'], sn.get('title'), sn.get('publishedAt'), _iso_duration((v.get('contentDetails') or {}).get('duration')),
                          best, sn.get('description'), {'views': _int(st.get('viewCount')), 'likes': _int(st.get('likeCount')),
                                                         'comments': _int(st.get('commentCount'))}, now, local))
    return rows


def tiktok_videos(send, tok, limit=None):
    """Display API: POST /v2/video/list/ (20 per page, cursor), scope video.list."""
    out, cursor = [], None
    while True:
        body = {'max_count': 20, **({'cursor': cursor} if cursor else {})}
        status, data = send('POST', f'https://open.tiktokapis.com/v2/video/list/?fields={TIKTOK_FIELDS}',
                            {'Authorization': f'Bearer {tok}', 'Content-Type': 'application/json'}, json.dumps(body).encode())
        err = data.get('error') or {}
        if status >= 400 or err.get('code') not in (None, 'ok'):
            raise SystemExit(f'TikTok video/list: {err.get("code") or status} {err.get("message", "")} (the token needs the video.list scope)')
        d = data.get('data') or {}
        out += d.get('videos') or []
        cursor = d.get('cursor')
        if not d.get('has_more') or (limit and len(out) >= limit):
            break
    return out[:limit] if limit else out


def from_tiktok(items, now, local):
    rows = []
    for v in items:
        ts = datetime.fromtimestamp(v['create_time'], timezone.utc).isoformat() if v.get('create_time') else None
        rows.append(entry('tiktok', str(v['id']), v.get('title') or None, ts, _int(v.get('duration')), v.get('cover_image_url'),
                          v.get('video_description'), {k.removesuffix('_count') + 's': _int(v.get(k))
                                                       for k in ('view_count', 'like_count', 'comment_count', 'share_count')}, now, local))
    return rows


YT_ANALYTICS = 'views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,shares,subscribersGained,subscribersLost'
YT_ANALYTICS_KEYS = ('views', 'estimated_minutes_watched', 'average_view_duration_s', 'average_view_percentage', 'likes', 'shares',
                     'subscribers_gained', 'subscribers_lost')
YT_DETAILS = 50  # newest videos that also get their audience retention curve and traffic sources (two calls each)


def youtube_watch(client, end: str, start: str = '2005-04-23', ids=None):
    """{video id: lifetime watch numbers}: the 200 most viewed videos in one Analytics call (the top-videos report
    does not page past 200), then the other ids asked for in calls of 50 filtered by video.
    Optional: an empty dict when the sign-in lacks yt-analytics.readonly."""
    out = {}
    r = client.reports().query(ids='channel==MINE', startDate=start, endDate=end, metrics=YT_ANALYTICS, dimensions='video',
                               sort='-views', maxResults=200).execute()
    for row in r.get('rows') or []:
        out[row[0]] = dict(zip(YT_ANALYTICS_KEYS, row[1:]))
    rest = [i for i in (ids or []) if i and i not in out]
    for k in range(0, len(rest), 50):
        r = client.reports().query(ids='channel==MINE', startDate=start, endDate=end, metrics=YT_ANALYTICS, dimensions='video',
                                   filters='video==' + ','.join(rest[k:k + 50])).execute()
        for row in r.get('rows') or []:
            out[row[0]] = dict(zip(YT_ANALYTICS_KEYS, row[1:]))
    return out


def youtube_details(client, video: str, end: str, seconds=None, start: str = '2005-04-23'):
    """One video's audience retention (share of the audience still watching at 25/50/75% of the video and at 3 s and
    30 s) and where its views came from ({source: share of views}, YouTube's insightTrafficSourceType)."""
    out = {}
    curve = client.reports().query(ids='channel==MINE', startDate=start, endDate=end, metrics='audienceWatchRatio',
                                   dimensions='elapsedVideoTimeRatio', filters=f'video=={video}').execute().get('rows') or []
    if curve:
        at = lambda x: round(min(curve, key=lambda r: abs(r[0] - x))[1], 3)  # noqa: E731
        out.update(retention_25=at(.25), retention_50=at(.5), retention_75=at(.75))
        if seconds:
            out.update(retention_3s=at(min(1.0, 3 / seconds)), retention_30s=at(min(1.0, 30 / seconds)))
    src = client.reports().query(ids='channel==MINE', startDate=start, endDate=end, metrics='views', dimensions='insightTrafficSourceType',
                                 filters=f'video=={video}', sort='-views').execute().get('rows') or []
    total = sum(r[1] for r in src)
    if total:
        out['traffic_sources'] = {r[0]: round(r[1] / total, 3) for r in src if r[1]}
    return out


def _youtube_analytics():
    from googleapiclient.discovery import build

    from . import youtube_api
    return build('youtubeAnalytics', 'v2', credentials=youtube_api.credentials(), cache_discovery=False)


WATCH_KEYS = ('average_view_percentage', 'average_view_duration_s', 'estimated_minutes_watched', 'shares', 'subscribers_gained',
              'subscribers_lost', 'retention_3s', 'retention_30s', 'retention_25', 'retention_50', 'retention_75')


def with_watch(rows, watch, details=None):
    """Adds the Analytics numbers to the imported rows (watch time, share watched, subscribers gained and lost,
    retention, traffic sources); the view, like and comment counts stay the Data API's."""
    for r in rows:
        w = {**(watch.get(r['id']) or {}), **((details or {}).get(r['id']) or {})}
        if w:
            r['counts'].update({k: w[k] for k in WATCH_KEYS if k in w})
            if w.get('traffic_sources'):
                r['traffic_sources'] = w['traffic_sources']
    return rows


def youtube_all_details(client, rows, end, most=YT_DETAILS):
    """youtube_details for the newest videos; stops at the first refusal (a missing scope or the daily quota)."""
    out = {}
    for r in sorted(rows, key=lambda r: r.get('published_at') or '', reverse=True)[:most]:
        out[r['id']] = youtube_details(client, r['id'], end, r.get('duration_s'))
    return out


# ---------------- Meta (Instagram, Facebook, Threads), Bluesky and X ----------------
def _pages(send, url, limit, key='data', next_of=None):
    """Follows a paged JSON list (Graph API's paging.next by default)."""
    out = []
    while url:
        status, body, _ = send('GET', url, {})
        if status >= 400 or body.get('error'):
            from .social import meta_error
            raise meta_error(status, body)
        out += body.get(key) or []
        url = next_of(body) if next_of else (body.get('paging') or {}).get('next')
        if limit and len(out) >= limit:
            break
    return out[:limit] if limit else out


def _graph_url(base, path, tok, **params):
    return f'{base}/{path}?' + urllib.parse.urlencode({**params, 'access_token': tok})


def _insights(send, base, ids, tok, metrics, on_missing, fallback=None):
    """{post id: {metric: value}}, one call per post. Stops at the first permission error (the scope is missing)
    and reports it once with on_missing(); any other error leaves that post without insights. metrics is a string or
    a function of the post id (each kind of post has its own list); when the platform refuses a metric for one post
    (code 100), fallback is tried for it."""
    out = {}
    for pid in ids:
        want = metrics(pid) if callable(metrics) else metrics
        status, body, _ = send('GET', _graph_url(base, f'{pid}/insights', tok, metric=want), {})
        err = body.get('error') or {}
        if err.get('code') == 100 and fallback and want != fallback:
            status, body, _ = send('GET', _graph_url(base, f'{pid}/insights', tok, metric=fallback), {})
            err = body.get('error') or {}
        if err.get('code') in (10, 200, 190) or (status in (401, 403)):
            on_missing(err.get('message') or f'HTTP {status}'); break
        if status >= 400 or err:
            continue
        out[pid] = {m['name']: ((m.get('values') or [{}])[0].get('value') if m.get('values') else m.get('total_value', {}).get('value'))
                    for m in body.get('data') or []}
    return out


IG_FIELDS = 'id,caption,media_type,media_product_type,timestamp,permalink,thumbnail_url,like_count,comments_count'
IG_INSIGHTS = 'reach,views,saved,shares,total_interactions'
IG_REELS = IG_INSIGHTS + ',ig_reels_avg_watch_time,ig_reels_video_view_total_time'  # milliseconds
IG_FEED = IG_INSIGHTS + ',follows,profile_visits'


def instagram_posts(send, s, limit=None, notes=None):
    from .social import instagram
    base = instagram.base(); tok = s['access_token']
    items = _pages(send, _graph_url(base, f'{s["ig_user_id"]}/media', tok, fields=IG_FIELDS, limit=50), limit)
    kind = {i['id']: (i.get('media_product_type') or '').upper() for i in items}
    ins = _insights(send, base, [i['id'] for i in items], tok, lambda pid: IG_REELS if kind[pid] == 'REELS' else IG_FEED,
                    lambda m: (notes if notes is not None else []).append({'platform': 'instagram', 'missing_scope': 'instagram_manage_insights', 'message': m}),
                    fallback=IG_INSIGHTS)
    return [{**i, 'insights': ins.get(i['id']) or {}} for i in items]


def from_instagram(items, now, local):
    rows = []
    for v in items:
        i = v.get('insights') or {}
        rows.append(entry('instagram', str(v['id']), _first_line(v.get('caption')), v.get('timestamp'), None, v.get('thumbnail_url'),
                          v.get('caption'), {'views': _int(i.get('views')), 'reach': _int(i.get('reach')), 'likes': _int(v.get('like_count')),
                                             'comments': _int(v.get('comments_count')), 'shares': _int(i.get('shares')), 'saves': _int(i.get('saved')),
                                             **({'average_view_duration_s': round(i['ig_reels_avg_watch_time'] / 1000, 1)}
                                                if isinstance(i.get('ig_reels_avg_watch_time'), (int, float)) else {}),
                                             **({'follows': _int(i['follows'])} if i.get('follows') is not None else {}),
                                             **({'profile_visits': _int(i['profile_visits'])} if i.get('profile_visits') is not None else {})},
                          now, local, kind=(v.get('media_product_type') or v.get('media_type') or '').lower() or None, url=v.get('permalink')))
    return rows


FB_FIELDS = 'id,message,created_time,permalink_url,full_picture,shares,reactions.summary(total_count).limit(0),comments.summary(total_count).limit(0)'


def facebook_posts(send, s, limit=None, notes=None):
    from .social import facebook
    return _pages(send, _graph_url(facebook.base(), f'{s["page_id"]}/posts', s['page_token'], fields=FB_FIELDS, limit=50), limit)


def from_facebook(items, now, local):
    total = lambda d: _int(((d or {}).get('summary') or {}).get('total_count'))  # noqa: E731
    return [entry('facebook', str(v['id']), _first_line(v.get('message')), v.get('created_time'), None, v.get('full_picture'), v.get('message'),
                  {'likes': total(v.get('reactions')), 'comments': total(v.get('comments')), 'shares': _int((v.get('shares') or {}).get('count'))},
                  now, local, url=v.get('permalink_url')) for v in items]


TH_FIELDS = 'id,text,timestamp,permalink,media_type,thumbnail_url'
TH_INSIGHTS = 'views,likes,replies,reposts,quotes,shares'


def threads_posts(send, s, limit=None, notes=None):
    from .social import threads
    base = threads.base(); tok = s['access_token']
    items = _pages(send, _graph_url(base, f'{s.get("user_id") or "me"}/threads', tok, fields=TH_FIELDS, limit=50), limit)
    ins = _insights(send, base, [i['id'] for i in items], tok, TH_INSIGHTS,
                    lambda m: (notes if notes is not None else []).append({'platform': 'threads', 'missing_scope': 'threads_manage_insights', 'message': m}))
    return [{**i, 'insights': ins.get(i['id']) or {}} for i in items]


def from_threads(items, now, local):
    rows = []
    for v in items:
        i = v.get('insights') or {}
        rows.append(entry('threads', str(v['id']), _first_line(v.get('text')), v.get('timestamp'), None, v.get('thumbnail_url'), v.get('text'),
                          {'views': _int(i.get('views')), 'likes': _int(i.get('likes')), 'comments': _int(i.get('replies')),
                           'shares': (_int(i.get('reposts')) or 0) + (_int(i.get('quotes')) or 0) + (_int(i.get('shares')) or 0) if i else None},
                          now, local, kind=(v.get('media_type') or '').lower() or None, url=v.get('permalink')))
    return rows


BSKY_PUBLIC = 'https://public.api.bsky.app/xrpc'


def bluesky_posts(send, s, limit=None, notes=None):
    """Public AppView (no sign-in): the account's own posts, without replies and reposts."""
    actor = s.get('handle') or s.get('did')
    base = f'{BSKY_PUBLIC}/app.bsky.feed.getAuthorFeed?' + urllib.parse.urlencode({'actor': actor, 'limit': 100, 'filter': 'posts_no_replies'})
    feed = _pages(send, base, limit, key='feed', next_of=lambda b: b.get('cursor') and base + '&cursor=' + urllib.parse.quote(b['cursor']))
    return [f['post'] for f in feed if not f.get('reason') and (f.get('post') or {}).get('author', {}).get('handle') in (None, s.get('handle'))]


def from_bluesky(items, now, local):
    rows = []
    for v in items:
        rec = v.get('record') or {}
        rkey = (v.get('uri') or '').rsplit('/', 1)[-1]
        handle = (v.get('author') or {}).get('handle')
        rows.append(entry('bluesky', v.get('uri') or rkey, _first_line(rec.get('text')), rec.get('createdAt') or v.get('indexedAt'), None,
                          None, rec.get('text'), {'likes': _int(v.get('likeCount')), 'comments': _int(v.get('replyCount')),
                                                  'shares': (_int(v.get('repostCount')) or 0) + (_int(v.get('quoteCount')) or 0)},
                          now, local, url=f'https://bsky.app/profile/{handle}/post/{rkey}' if handle and rkey else None))
    return rows


def x_posts(send, s, limit=None, notes=None):
    """GET /2/users/:id/tweets with public_metrics. Billed per post read under pay-per-use: 100 by default."""
    from .social import x
    head = {'Authorization': f'Bearer {s["access_token"]}'}
    status, me, _ = send('GET', f'{x.API}/users/me', head)
    if status >= 400:
        raise SystemExit(f'X users/me: HTTP {status} {str(me)[:200]}')
    uid = (me.get('data') or {})['id']
    url = f'{x.API}/users/{uid}/tweets?' + urllib.parse.urlencode({'max_results': 100, 'exclude': 'replies,retweets',
                                                                   'tweet.fields': 'created_at,public_metrics,text'})
    out, nxt = [], url
    while nxt and len(out) < (limit or 100):
        status, body, _ = send('GET', nxt, head)
        if status >= 400:
            raise SystemExit(f'X tweets: HTTP {status} {str(body)[:200]}')
        out += body.get('data') or []
        tok = (body.get('meta') or {}).get('next_token')
        nxt = tok and url + '&pagination_token=' + tok
    return out[:limit or 100]


def from_x(items, now, local):
    rows = []
    for v in items:
        m = v.get('public_metrics') or {}
        rows.append(entry('x', str(v['id']), _first_line(v.get('text')), v.get('created_at'), None, None, v.get('text'),
                          {'views': _int(m.get('impression_count')), 'likes': _int(m.get('like_count')), 'comments': _int(m.get('reply_count')),
                           'shares': (_int(m.get('retweet_count')) or 0) + (_int(m.get('quote_count')) or 0)}, now, local,
                          url=f'https://x.com/i/status/{v["id"]}'))
    return rows


SOCIAL_FETCH = {'instagram': (instagram_posts, from_instagram), 'facebook': (facebook_posts, from_facebook),
                'threads': (threads_posts, from_threads), 'bluesky': (bluesky_posts, from_bluesky), 'x': (x_posts, from_x)}


def save(platform, rows, now, notes=None):
    d = data_dir() / 'history'; d.mkdir(parents=True, exist_ok=True)
    f = d / f'{platform}.json'
    write(f, {'platform': platform, 'imported_at': now.isoformat(), 'videos': rows, 'notes': notes or [],
              'note': 'Lifetime totals on the import day: a baseline, not comparable with the measurement windows.'})
    cols = ['id', 'published_at', 'title', 'duration_s', 'age_days', 'views', 'reach', 'likes', 'comments', 'shares', 'saves',
            'average_view_percentage', 'average_view_duration_s', 'retention_30s', 'subscribers_gained', 'subscribers_lost', 'follows',
            'experiment', 'variant', 'references_status', 'references_count', 'thumbnail_url', 'manifest']
    c = d / f'{platform}-baseline.csv'
    with c.open('w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, cols, extrasaction='ignore'); w.writeheader()
        for r in sorted(rows, key=lambda r: r.get('published_at') or ''):
            w.writerow({**r, **{k: v for k, v in r['counts'].items() if k in cols}, 'references_status': r['references']['status'], 'references_count': len(r['references']['items'])})
    return f, c


def summary(rows):
    n = len(rows)
    return {'videos': n, 'references_recovered': sum(r['references']['status'] == 'recovered' for r in rows),
            'references_unknown': sum(r['references']['status'] == UNKNOWN for r in rows),
            'variant_known': sum(r['variant'] != UNKNOWN for r in rows), 'linked_to_manifest': sum(bool(r['manifest']) for r in rows)}


def run(platform, limit=None, now=None, fetch=None, source: Path | None = None, send=None, watch=None, details=None):
    """source: a JSON list in the API's own shape (videos.list items, TikTok videos, Graph API posts...), for an offline
    import. fetch / send / watch are injectable for tests."""
    now = now or _now(); local = local_manifests(); notes = []
    if source is not None:
        fetch = lambda: json.loads(Path(source).read_text(encoding='utf-8'))  # noqa: E731
    if platform == 'youtube':
        live = fetch is None
        if live:
            from . import youtube_api
            fetch = lambda: youtube_videos(youtube_api.client(), limit)  # noqa: E731
        rows = from_youtube(fetch(), now, local)
        if watch or live:
            got, det = {}, {}
            try:
                client = None if watch else _youtube_analytics()
                got = watch() if watch else youtube_watch(client, now.date().isoformat(), ids=[r.get('id') for r in rows])
                det = details() if details else youtube_all_details(client, rows, now.date().isoformat()) if client else {}
            except (Exception, SystemExit) as e:  # noqa: BLE001 - the watch numbers are a bonus; the counts stand without them
                notes.append({'platform': 'youtube', 'missing_scope': 'yt-analytics.readonly', 'message': str(e)[:300]})
            with_watch(rows, got, det)
    elif platform == 'tiktok':
        if fetch is None:
            from . import tiktok_api
            fetch = lambda: tiktok_videos(tiktok_api.http, tiktok_api.token(), limit)  # noqa: E731
        rows = from_tiktok(fetch(), now, local)
    elif platform in SOCIAL_FETCH:
        get, shape = SOCIAL_FETCH[platform]
        if fetch is None:
            from . import social
            s = social.secret(platform)
            fetch = lambda: get(send or social.http, s, limit or (100 if platform == 'x' else 500), notes)  # noqa: E731
        rows = shape(fetch(), now, local)
    else:
        raise SystemExit(f'platform must be one of {", ".join(PLATFORMS)} (LinkedIn does not let an app read past posts)')
    f, c = save(platform, rows, now, notes)
    return {'ok': True, 'platform': platform, 'file': str(f), 'csv': str(c), **summary(rows), **({'notes': notes} if notes else {})}


def connected() -> list[str]:
    """The platforms with an account connected that this module can read (X only with learning.include_x)."""
    from . import oauth
    from .util import cfg
    try:
        st = oauth.state()
    except Exception:  # noqa: BLE001
        return []
    return [p for p in PLATFORMS if (st.get(p) or {}).get('connected') and (p != 'x' or cfg('learning.include_x', False))]


def run_all(platforms=None, limit=None, now=None):
    """Imports every connected account, then rebuilds what the channel learned. One failure does not stop the rest."""
    out = {}
    for p in platforms or connected():
        try:
            out[p] = run(p, limit, now=now)
        except (Exception, SystemExit) as e:  # noqa: BLE001
            out[p] = {'ok': False, 'platform': p, 'error': str(e)[:300]}
    from . import learn
    return {'imports': out, 'learned': learn.build(now=now)}


def _status_file():
    return data_dir() / 'history' / 'status.json'


def status() -> dict:
    f = _status_file()
    return read(f) if f.exists() else {}


def after_connect(platform, start=None):
    """Called when an account is connected: imports its past posts and relearns, in the background, so the app's
    \"connected\" answer does not wait. Off with learning.import_on_connect: false. start(fn) runs fn (a thread by default)."""
    import os

    from .util import cfg
    if os.environ.get('NEWSREEL_IMPORT_ON_CONNECT') == '0':
        return False
    if platform not in PLATFORMS or not cfg('learning.import_on_connect', True) or (platform == 'x' and not cfg('learning.include_x', False)):
        return False

    def job():
        f = _status_file(); f.parent.mkdir(parents=True, exist_ok=True)
        st = status(); st[platform] = {'state': 'importing', 'at': _now().isoformat(timespec='seconds')}; write(f, st)
        try:
            r = run_all([platform])
        except (Exception, SystemExit) as e:  # noqa: BLE001 - a background job must leave its state behind
            r = {'imports': {platform: {'ok': False, 'error': str(e)[:300]}}}
        st = status(); st[platform] = {'state': 'done' if r['imports'][platform].get('ok') else 'failed', 'at': _now().isoformat(timespec='seconds'),
                                      **{k: r['imports'][platform].get(k) for k in ('videos', 'error', 'notes') if r['imports'][platform].get(k) is not None}}
        write(f, st)
        return r
    if start is None:
        import threading
        threading.Thread(target=job, name=f'history-{platform}', daemon=True).start()
        return True
    return start(job)


def load(platform) -> list[dict]:
    f = data_dir() / 'history' / f'{platform}.json'
    return read(f)['videos'] if f.exists() else []

