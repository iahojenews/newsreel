"""Import the history of a channel that already exists, as the baseline for learning (#29, #30).

`newsreel channel-import --platform youtube|tiktok` reads the channel's past videos through the platform
API (title, publish time, duration, thumbnail, lifetime counts) and writes:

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
    return found


def entry(platform, vid, title, published_at, duration_s, thumbnail, description, counts, now, local):
    age = None
    if published_at:
        age = round((now - datetime.fromisoformat(published_at.replace('Z', '+00:00'))).total_seconds() / 86400, 1)
    path, man = local.get((platform, vid), (None, {}))
    exp = man.get('experiment') if isinstance(man.get('experiment'), dict) else {}
    return {'platform': platform, 'id': vid, 'title': title, 'published_at': published_at, 'duration_s': duration_s,
            'thumbnail_url': thumbnail, 'counts': counts, 'counts_collected_at': now.isoformat(), 'age_days': age,
            'window': None, 'experiment': exp.get('id') or UNKNOWN, 'variant': exp.get('variant') or UNKNOWN,
            'manifest': str(path) if path else None, 'references': references(description)}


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


def save(platform, rows, now):
    d = data_dir() / 'history'; d.mkdir(parents=True, exist_ok=True)
    f = d / f'{platform}.json'
    write(f, {'platform': platform, 'imported_at': now.isoformat(), 'videos': rows,
              'note': 'Lifetime totals on the import day: a baseline, not comparable with the measurement windows.'})
    cols = ['id', 'published_at', 'title', 'duration_s', 'age_days', 'views', 'likes', 'comments', 'shares',
            'experiment', 'variant', 'references_status', 'references_count', 'thumbnail_url', 'manifest']
    c = d / f'{platform}-baseline.csv'
    with c.open('w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, cols, extrasaction='ignore'); w.writeheader()
        for r in sorted(rows, key=lambda r: r.get('published_at') or ''):
            w.writerow({**r, **r['counts'], 'references_status': r['references']['status'], 'references_count': len(r['references']['items'])})
    return f, c


def summary(rows):
    n = len(rows)
    return {'videos': n, 'references_recovered': sum(r['references']['status'] == 'recovered' for r in rows),
            'references_unknown': sum(r['references']['status'] == UNKNOWN for r in rows),
            'variant_known': sum(r['variant'] != UNKNOWN for r in rows), 'linked_to_manifest': sum(bool(r['manifest']) for r in rows)}


def run(platform, limit=None, now=None, fetch=None, source: Path | None = None):
    """source: a JSON list in the API's own shape (videos.list items or TikTok videos), for an offline import."""
    now = now or _now(); local = local_manifests()
    if source is not None:
        fetch = lambda: json.loads(Path(source).read_text(encoding='utf-8'))  # noqa: E731
    if platform == 'youtube':
        if fetch is None:
            from . import youtube_api
            fetch = lambda: youtube_videos(youtube_api.client(), limit)  # noqa: E731
        rows = from_youtube(fetch(), now, local)
    elif platform == 'tiktok':
        if fetch is None:
            from . import tiktok_api
            fetch = lambda: tiktok_videos(tiktok_api.http, tiktok_api.token(), limit)  # noqa: E731
        rows = from_tiktok(fetch(), now, local)
    else:
        raise SystemExit('platform must be youtube or tiktok')
    f, c = save(platform, rows, now)
    return {'ok': True, 'file': str(f), 'csv': str(c), **summary(rows)}


def load(platform) -> list[dict]:
    f = data_dir() / 'history' / f'{platform}.json'
    return read(f)['videos'] if f.exists() else []

