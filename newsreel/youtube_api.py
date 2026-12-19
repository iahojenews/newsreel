"""Publishing to YouTube through the YouTube Data API v3 (an alternative to the browser).

Turn it on with `platforms.youtube.publish_via: "api"`. Needs a Google Cloud project with the YouTube
Data API v3 enabled and an OAuth client of type "Desktop app" (client_secret.json). The token stays
outside the repository (`platforms.youtube.api.token`, default ~/.newsreel/).

What the API does: video upload, title, description, tags, category, language, "not made for kids",
synthetic content, scheduling (publishAt), subscriber notification, thumbnail (episode), captions and
playlists. What it does not do, left in `distribution_pending` for the browser: A/B test, end screen,
pinned comment and the Shorts' "Related video".

Errors are translated by `explain()`: quota and rate limits get a plain message and a next step, and
the manifest is only written after the video is uploaded, so a failed run can simply be repeated.

A dropped connection, a timeout or a 5xx answer during the upload is retried with backoff on the same
upload session (#200). When it keeps failing, the result says whether the video may already be on
YouTube: if the failed request could have carried the last bytes, the stage is `upload_unknown` (the
queue sends the job to a person) and the manifest keeps `youtube.upload_unknown`, so the next attempt
first looks for the video on the channel instead of uploading it again. Otherwise nothing was created
and the error is marked `retry_later`.

Unattended runs (`newsreel queue-run`) call `publish(..., interactive=False)`: when the saved sign-in
cannot be renewed they never open a browser; they return stage `auth` with `needs: reconnect`, the
job waits, and the queue shows it to the owner until YouTube is connected again.

Note: videos uploaded by an API project that YouTube has not audited (created after 2020-07-28) stay
locked as private until the project passes YouTube's API audit.
"""
from __future__ import annotations

import json
import socket
import ssl
import time as _time
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import env
from .manifest import load_unit, validate
from .util import cfg, read, write

SCOPES = ['https://www.googleapis.com/auth/youtube.upload', 'https://www.googleapis.com/auth/youtube.force-ssl']
CATEGORIES = {  # name (as shown in Studio, English or Portuguese) -> API ID
    'science & technology': '28', 'ciência e tecnologia': '28', 'education': '27', 'educação': '27',
    'news & politics': '25', 'notícias e política': '25', 'people & blogs': '22', 'pessoas e blogs': '22',
    'entertainment': '24', 'entretenimento': '24', 'howto & style': '26', 'instruções e estilo': '26'}
API_LIMITS = ('ab_test', 'end_screen', 'pinned_comment')
# Quota units per call (YouTube Data API v3 docs; check the current values). Default project quota: 10,000/day.
QUOTA_COST = {'videos.insert': 1600, 'thumbnails.set': 50, 'captions.insert': 400, 'playlistItems.insert': 50, 'playlists.list': 1}
DAILY_QUOTA = 10000
CHUNK = 8 * 1024 * 1024     # resumable upload chunk
UPLOAD_RETRIES = 5          # tries per chunk after a network error or a 5xx, with backoff 1, 2, 4, 8, 16 s
TRANSIENT_STATUS = (500, 502, 503, 504)
TRANSIENT_NAMES = {'ServerNotFoundError', 'HttpLib2Error', 'TransportError', 'IncompleteRead', 'RemoteDisconnected'}
RECONNECT = 'YouTube needs to be connected again: open Publishing > Accounts and connect YouTube. The job waits and is sent after that.'


class ReconnectNeeded(SystemExit):
    """The saved sign-in cannot be renewed and this run must not open a browser."""

QUOTA = ('Daily quota of your Google Cloud project is used up. It resets at midnight Pacific Time. Run the same command '
         'again after that (nothing was recorded in the manifest), publish this one through the browser, or request '
         'more quota in Google Cloud console > IAM & Admin > Quotas.')
RATE = 'Too many requests in a short time. Wait a few minutes and run the same command again.'
HINTS = {
    'quotaExceeded': (QUOTA, True), 'dailyLimitExceeded': (QUOTA, True),
    'rateLimitExceeded': (RATE, True), 'userRateLimitExceeded': (RATE, True),
    'uploadLimitExceeded': ("The channel hit YouTube's upload limit (per channel, not the API quota). Try again in 24 h "
                            'or upload through the browser.', True),
    'forbidden': ('The authorized account cannot do this on the channel. Check that you authorized the right channel '
                  '(delete the token file to authorize again).', False),
    'insufficientPermissions': ('The token lacks a permission. Delete the token file and authorize again.', False),
    'authError': ('Authorization failed or expired. Delete the token file and authorize again.', False),
    'invalidCategoryId': ('Unknown category. Use a name from CATEGORIES or the numeric ID in platforms.youtube.category.', False),
    'invalidTitle': ('YouTube rejected the title (empty, over 100 characters or with < >).', False),
    'invalidDescription': ('YouTube rejected the description (over 5,000 bytes or with < >).', False),
    'invalidPublishAt': ('Invalid scheduled time: it must be in the future and the video must be private.', False),
}


def explain(exc):
    """Turns a googleapiclient HttpError (or anything with .resp.status and .content) into a plain dict."""
    status = getattr(getattr(exc, 'resp', None), 'status', None)
    reason, message = '', str(exc)
    raw = getattr(exc, 'content', b'') or b''
    try:
        err = json.loads(raw.decode('utf-8') if isinstance(raw, bytes) else raw).get('error', {})
        message = err.get('message') or message
        reason = ((err.get('errors') or [{}])[0].get('reason') or err.get('status') or '')
    except (ValueError, AttributeError):
        pass
    hint, wait = HINTS.get(reason, ('', False))
    if not hint and status in (500, 502, 503, 504):
        hint, wait = 'YouTube had a temporary error. Run the same command again in a few minutes.', True
    try:
        status = int(status) if status is not None else None
    except (TypeError, ValueError):
        status = None
    return {'status': status, 'reason': reason or 'unknown', 'message': message,
            'quota': reason in ('quotaExceeded', 'dailyLimitExceeded'), 'retry_later': wait,
            'hint': hint or 'See the message from YouTube above.'}


def transient(exc):
    """A connection error, a timeout or a 5xx answer: nothing says the request was refused for good."""
    status = getattr(getattr(exc, 'resp', None), 'status', None)
    try:
        status = int(status) if status is not None else None
    except (TypeError, ValueError):
        status = None
    if status is not None:
        return status in TRANSIENT_STATUS
    if isinstance(exc, (ConnectionError, TimeoutError, socket.timeout, socket.gaierror, ssl.SSLError)):
        return True
    return bool({c.__name__ for c in type(exc).__mro__} & TRANSIENT_NAMES)


def category_id(name):
    name = str(name or '').strip()
    return name if name.isdigit() else CATEGORIES.get(name.casefold(), '28')


def publish_at(unit, ep, now=None):
    """Publishing time in the channel's time zone; None if it already passed (publish now)."""
    zone = ZoneInfo(ep.get('timezone') or cfg('channel.timezone'))
    day = date.fromisoformat(ep.get('publication_date') or ep['run_date'])
    if unit.get('format') == 'short':
        slots = cfg('schedule.publish_shorts_at') or ['12:00']
        slugs = [s.get('slug') for s in ep.get('shorts') or []]
        i = slugs.index(unit['slug']) if unit.get('slug') in slugs else 0
        hhmm = slots[min(i, len(slots) - 1)]
    else:
        hhmm = cfg('schedule.publish_episode_at')
    when = datetime.combine(day, time.fromisoformat(hhmm), zone)
    now = now or datetime.now(zone)
    return None if when <= now + timedelta(minutes=15) else when


def build_request(path: Path, privacy: str = 'schedule', now=None):
    """Builds the request without touching the network (testable). privacy: schedule | private | public."""
    path = Path(path).resolve()
    unit, ep, _ = load_unit(path)
    short = unit.get('format') == 'short'
    folder = path.parent
    out = unit.get('outputs', {})
    yt = unit.get('youtube') or {}
    title = (unit.get('title') if short else yt.get('title')) or yt.get('title') or unit.get('title') or ''  # packaging may not have run
    desc_file = folder / out.get('description', '_')
    description = desc_file.read_text(encoding='utf-8') if desc_file.is_file() else ''
    status = {'selfDeclaredMadeForKids': bool(cfg('platforms.youtube.made_for_kids', False)),
              'containsSyntheticMedia': bool(cfg('platforms.youtube.altered_content', True)),
              'embeddable': True}
    when = None
    if privacy == 'schedule':
        when = publish_at(unit, ep, now)
        if when:
            status.update(privacyStatus='private', publishAt=when.isoformat())
        else:
            status['privacyStatus'] = 'public'
    else:
        status['privacyStatus'] = privacy
    notify = bool(cfg('platforms.youtube.notify_shorts' if short else 'platforms.youtube.notify_episode'))
    pl = cfg('platforms.youtube.playlists') or {}
    if short:
        playlists = list(pl.get('shorts') or []) + (list(pl.get('repo_short') or []) if unit.get('slug') == 'github' else [])
    else:
        playlists = list(pl.get('episode') or [])
    lang = unit.get('language') or ep.get('language') or cfg('channel.language') or 'en'
    thumb = None if short else (str(folder / out['thumbnail']) if out.get('thumbnail') else None)
    captions = str(folder / out['captions']) if out.get('captions') else None
    return {
        'unit': str(path), 'short': short,
        'body': {'snippet': {'title': title, 'description': description, 'tags': list(yt.get('tags') or []),
                             'categoryId': category_id(cfg('platforms.youtube.category')),
                             'defaultLanguage': lang, 'defaultAudioLanguage': lang},
                 'status': status},
        'notify': notify,
        'video': str(folder / out['video']),
        'thumbnail': thumb, 'captions': captions,
        'caption_language': lang, 'playlists': playlists,
        'scheduled_for': when.isoformat() if when else None,
        'quota_estimate': quota_estimate(thumb, captions, playlists),
    }


def quota_estimate(thumbnail, captions, playlists):
    c = QUOTA_COST
    units = c['videos.insert'] + (c['thumbnails.set'] if thumbnail else 0) + (c['captions.insert'] if captions else 0)
    if playlists:
        units += c['playlistItems.insert'] * len(playlists) + (c['playlists.list'] if any(not str(p).startswith('PL') for p in playlists) else 0)
    return {'units': units, 'daily_default': DAILY_QUOTA, 'uploads_per_day_at_default': DAILY_QUOTA // units}


def _expand(p):
    return env.expand(p)


def credentials(interactive: bool = True):
    """The YouTube sign-in, renewed when needed. With interactive=False (scheduled runs) it never opens a browser:
    a sign-in that cannot be renewed raises ReconnectNeeded."""
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError as e:
        raise SystemExit('Install the API libraries: pip install -e ".[api]"  (or -r install/requirements-api.txt)') from e
    secrets = _expand(cfg('platforms.youtube.api.client_secrets', '~/.newsreel/client_secret.json'))
    from google.auth.exceptions import RefreshError

    from . import vault
    old, _ = vault.load('youtube')
    if old and old.get('broker'):  # connected with the project's app: the broker renews it, google-auth never sees a secret
        from . import oauth
        try:
            old = oauth.google_fresh(old)
        except SystemExit as e:
            raise ReconnectNeeded(f'{e} {RECONNECT}') from None
        from datetime import datetime as _dt
        return Credentials(token=old['token'], scopes=old.get('scopes') or SCOPES,
                           expiry=_dt.strptime(old['expiry'], '%Y-%m-%dT%H:%M:%SZ') if old.get('expiry') else None)
    creds = Credentials.from_authorized_user_info(old, SCOPES) if old else None
    issued = (old or {}).get('issued_at')
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError as e:  # revoked or expired for good: only a new sign-in helps
            if not interactive:
                raise ReconnectNeeded(f'YouTube refused to renew the sign-in ({e}). {RECONNECT}') from None
            creds = None
    if not creds or not creds.valid:
        if not interactive:
            raise ReconnectNeeded(RECONNECT)
        if not secrets.exists():
            raise SystemExit(f'Missing the OAuth client at {secrets} (see docs/youtube.md).')
        creds = InstalledAppFlow.from_client_secrets_file(str(secrets), SCOPES).run_local_server(port=0)
        issued = datetime.now(timezone.utc).isoformat()
    vault.save('youtube', {**json.loads(creds.to_json()), 'issued_at': issued})
    return creds


def client(interactive: bool = True):
    from googleapiclient.discovery import build
    return build('youtube', 'v3', credentials=credentials(interactive), cache_discovery=False)


def _media(path, mimetype, resumable=False):
    from googleapiclient.http import MediaFileUpload
    if resumable:
        return MediaFileUpload(path, chunksize=CHUNK, resumable=True, mimetype=mimetype)
    return MediaFileUpload(path, mimetype=mimetype)


def playlist_ids(yt, names):
    """Accepts an ID (PL...) or the exact title of a playlist on the channel."""
    want = [n for n in names if not str(n).startswith('PL')]
    ids = [n for n in names if str(n).startswith('PL')]
    if want:
        found, token = {}, None
        while True:
            r = yt.playlists().list(part='snippet', mine=True, maxResults=50, pageToken=token).execute()
            found.update({i['snippet']['title']: i['id'] for i in r.get('items', [])})
            token = r.get('nextPageToken')
            if not token: break
        missing = [n for n in want if n not in found]
        if missing: raise SystemExit(f'Playlist not found on the channel: {missing}')
        ids += [found[n] for n in want]
    return ids


def _upload(ins, video, sleep):
    """Sends the chunks, retrying a chunk after a network error or a 5xx. After an error the client library asks
    the same upload session how much arrived and goes on from there (or gets the video, if the last bytes had
    already landed). Returns (response, None) or (None, failed result)."""
    status, resp, tries = None, None, 0
    while resp is None:
        try:
            status, resp = ins.next_chunk()
            tries = 0
        except Exception as e:  # noqa: BLE001 - every API error becomes a readable result
            if transient(e) and tries < UPLOAD_RETRIES:
                sleep(2 ** tries); tries += 1; continue
            err = explain(e)
            if not transient(e):
                return None, {'ok': False, 'stage': 'upload', 'error': err}
            try:
                size = Path(video).stat().st_size
            except OSError:
                size = 0
            sent = getattr(status, 'resumable_progress', 0) or 0
            started = getattr(ins, 'resumable_uri', True)  # None: the upload session was never opened, nothing was sent
            if started and sent + CHUNK >= size:  # the request that failed may have carried the last bytes: the video may exist
                return None, {'ok': False, 'stage': 'upload_unknown', 'error': {
                    **err, 'retry_later': False,
                    'hint': 'The connection failed while the last part of the video was being sent, so it may be on the channel. '
                            'Check YouTube Studio before sending it again; the next attempt looks for it on the channel first.'}}
            return None, {'ok': False, 'stage': 'upload', 'error': {
                **err, 'retry_later': True, 'hint': f'The connection failed during the upload ({err["message"][:120]}); '
                                                    'nothing was created on YouTube. It is sent again later.'}}
    return resp, None


def send(yt, req, sleep=_time.sleep):
    """Uploads and applies the extras. Returns (result, video_id or None). Never raises on API errors."""
    try:
        ins = yt.videos().insert(part='snippet,status', body=req['body'], notifySubscribers=req['notify'],
                                 media_body=_media(req['video'], 'video/mp4', resumable=True))
    except Exception as e:  # noqa: BLE001 - every API error becomes a readable result
        err = explain(e)
        if transient(e):
            err['retry_later'] = True
        return {'ok': False, 'stage': 'upload', 'error': err}, None
    resp, failed = _upload(ins, req['video'], sleep)
    if failed:
        return failed, None
    vid = resp['id']; done, pending, errors = ['video'], [], []

    def step(name, fn):
        try:
            fn(); done.append(name)
        except SystemExit as e:
            pending.append(name); errors.append({'step': name, 'message': str(e)})
        except Exception as e:  # noqa: BLE001
            pending.append(name); errors.append({'step': name, **explain(e)})

    if req['thumbnail'] and Path(req['thumbnail']).is_file():  # needs a phone-verified channel
        step('thumbnail', lambda: yt.thumbnails().set(videoId=vid, media_body=_media(req['thumbnail'], 'image/png')).execute())
    if req['captions'] and Path(req['captions']).is_file():
        step('captions', lambda: yt.captions().insert(
            part='snippet', body={'snippet': {'videoId': vid, 'language': req['caption_language'], 'name': '', 'isDraft': False}},
            media_body=_media(req['captions'], 'application/octet-stream')).execute())
    if req['playlists']:
        def add():
            for pid in playlist_ids(yt, req['playlists']):
                yt.playlistItems().insert(part='snippet', body={'snippet': {'playlistId': pid, 'resourceId': {'kind': 'youtube#video', 'videoId': vid}}}).execute()
        step('playlists', add)
    pending += ['related_video'] if req['short'] else list(API_LIMITS)
    return {'ok': True, 'done': done, 'pending_in_browser': pending, 'errors': errors}, vid


def find_on_channel(yt, title, since):
    """The id of a video with this title uploaded to the channel at or after `since` (ISO time), or None."""
    ch = yt.channels().list(part='contentDetails', mine=True).execute()
    uploads = ((ch.get('items') or [{}])[0].get('contentDetails') or {}).get('relatedPlaylists', {}).get('uploads')
    if not uploads:
        return None
    start = datetime.fromisoformat(since.replace('Z', '+00:00')) - timedelta(minutes=5)
    r = yt.playlistItems().list(part='snippet', playlistId=uploads, maxResults=25).execute()
    for item in r.get('items', []):
        sn = item.get('snippet') or {}
        try:
            at = datetime.fromisoformat(str(sn.get('publishedAt', '')).replace('Z', '+00:00'))
        except ValueError:
            continue
        if sn.get('title') == title and at >= start:
            return (sn.get('resourceId') or {}).get('videoId')
    return None


def _mark_unknown(path, req, now=None):
    unit = read(path)
    unit.setdefault('youtube', {})['upload_unknown'] = {'at': (now or datetime.now(timezone.utc)).isoformat(),
                                                        'title': req['body']['snippet']['title']}
    write(path, unit)


def record(req, vid, result):
    unit = read(Path(req['unit']))
    url = f'https://www.youtube.com/{"shorts/" if req["short"] else "watch?v="}{vid}'
    ytm = unit.setdefault('youtube', {})
    ytm.pop('upload_unknown', None)
    ytm.update(video_id=vid, url=url, scheduled_for=req['scheduled_for'], published_via='api', privacy=req['body']['status']['privacyStatus'])
    if req['thumbnail'] and 'thumbnail' in result.get('done', []):
        from .thumbnails import by_hash, registry
        try:
            v = by_hash(Path(req['unit']).parent, req['thumbnail'])
            if v:
                r = registry(Path(req['unit']).parent)[v]
                unit['thumbnail_published'] = {'mode': 'single', 'variants': [v], 'files': {v: r['file']}, 'sha256': {v: r['sha256']},
                                               'hypotheses': {v: r.get('hypothesis', '')}, 'set_at': datetime.now().astimezone().isoformat(),
                                               'via': 'api', 'winner': v}
        except SystemExit:
            pass
    dp = unit.setdefault('distribution_pending', [])
    dp += [f'youtube:{p}' for p in result['pending_in_browser'] if f'youtube:{p}' not in dp]
    write(Path(req['unit']), unit)
    if req['short']:
        _, _, ep_path = load_unit(Path(req['unit']))
        ep = read(ep_path)
        for s in ep.get('shorts') or []:
            if s.get('slug') == unit.get('slug'): s.update(video_id=vid, url=url)
        if not any(s.get('slug') == unit.get('slug') for s in ep.get('shorts') or []):
            ep.setdefault('shorts', []).append({'slug': unit.get('slug'), 'video_id': vid, 'url': url})
        write(ep_path, ep)
    return url


def publish(path: Path, privacy: str | None = None, dry_run: bool = False, interactive: bool = True, sleep=_time.sleep):
    """interactive=False for unattended runs: never opens a browser to sign in (see the module notes)."""
    privacy = privacy or cfg('platforms.youtube.api.privacy', 'schedule')
    blocked = env.publish_blocked('YouTube', dry_run)
    if blocked:
        return blocked
    from .manifest import publishable
    v = publishable(path, validate)
    if not v['ok']:
        return {'ok': False, 'stage': 'validate --release', 'errors': v['errors']}
    req = build_request(path, privacy)
    unit = read(Path(req['unit']))
    if (unit.get('youtube') or {}).get('video_id'):
        return {'ok': False, 'stage': 'duplicate', 'errors': [f'Already uploaded: {unit["youtube"]["video_id"]}']}
    if dry_run:
        return {'ok': True, 'dry_run': True, 'request': req}
    try:
        yt = client(interactive)
    except ReconnectNeeded as e:
        return {'ok': False, 'stage': 'auth', 'needs': 'reconnect',
                'error': {'reason': 'reconnect', 'retry_later': True, 'hint': str(e)}}
    unknown = (unit.get('youtube') or {}).get('upload_unknown')
    if unknown:  # an earlier upload may have gone through: look before sending it again
        try:
            found = find_on_channel(yt, unknown.get('title') or req['body']['snippet']['title'], unknown['at'])
        except Exception as e:  # noqa: BLE001 - nothing was sent; try again later
            return {'ok': False, 'stage': 'upload', 'error': {**explain(e), 'retry_later': True,
                    'hint': 'Could not check the channel for the earlier upload; trying again later.'}}
        if found:
            result = {'ok': True, 'done': ['video'], 'errors': [], 'found_on_channel': True,
                      'pending_in_browser': ['thumbnail', 'captions', 'playlists'] + (['related_video'] if req['short'] else list(API_LIMITS))}
            url = record(req, found, result)
            return {**result, 'video_id': found, 'url': url, 'scheduled_for': req['scheduled_for']}
    result, vid = send(yt, req, sleep)
    if not vid:
        if result.get('stage') == 'upload_unknown':
            _mark_unknown(Path(req['unit']), req)
        return result
    url = record(req, vid, result)
    return {**result, 'video_id': vid, 'url': url, 'scheduled_for': req['scheduled_for']}


if __name__ == '__main__':
    import sys
    print(json.dumps(build_request(Path(sys.argv[1])), ensure_ascii=False, indent=2))
