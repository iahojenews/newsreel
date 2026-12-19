"""Publishing a Short to TikTok through the official Content Posting API (experimental).

The default is still the browser (references/publish-tiktok.md). Use this only if you have a TikTok
developer app with the `video.publish` scope. Limits that matter (check TikTok's current docs):
- An app that has not passed TikTok's audit can only post as private (`SELF_ONLY`), to accounts set
  to private. Public posts need the audited app.
- The API publishes now: there is no scheduling field. To publish at a slot, run the command at that
  time (a scheduled task) or schedule in the browser.
- Each creator has a daily post cap and the init call has a per-minute rate limit.

Token: the user authorizes the app through TikTok's OAuth (Login Kit) and stores the user access token
outside the repository: environment variable NEWSREEL_TIKTOK_TOKEN, or the JSON file in
`platforms.tiktok.api.token` (default ~/.newsreel/tiktok-token.json, {"access_token": "..."}).
This module never asks for a password and never writes the token.

Flow: creator_info/query (allowed privacy levels) -> video/init (FILE_UPLOAD) -> PUT chunks to the
upload_url -> status/fetch until PUBLISH_COMPLETE or FAILED.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path

from . import env
from .manifest import load_unit, source_link, validate
from .util import cfg, read, write

API = 'https://open.tiktokapis.com/v2/post/publish'
MB = 1024 * 1024
MIN_CHUNK, MAX_CHUNK, CAPTION_MAX = 5 * MB, 64 * MB, 2200
PRIVACY = ('SELF_ONLY', 'MUTUAL_FOLLOW_FRIENDS', 'FOLLOWER_OF_CREATOR', 'PUBLIC_TO_EVERYONE')
HINTS = {
    'access_token_invalid': 'The token is invalid or expired. Authorize the app again and save the new token.',
    'scope_not_authorized': 'The token lacks the video.publish scope. Authorize the app again with that scope.',
    'rate_limit_exceeded': 'Too many requests. Wait a minute and run the same command again.',
    'spam_risk_too_many_posts': "The account hit TikTok's daily post cap. Publish the rest tomorrow or in the browser.",
    'spam_risk_user_banned_from_posting': 'The account cannot post right now. Check the TikTok app.',
    'unaudited_client_can_only_post_to_private_accounts': 'An unaudited app can only post as SELF_ONLY to a private '
                                                          'account. Use --privacy SELF_ONLY or publish in the browser.',
    'privacy_level_option_mismatch': 'This account does not allow that privacy level. Use one listed by creator_info.',
    'url_ownership_unverified': 'Not used here (FILE_UPLOAD does not need a verified URL).',
    'invalid_params': 'TikTok rejected a field. Check the caption length and the video file.',
}


class TikTokError(Exception):
    def __init__(self, code, message='', status=None):
        super().__init__(f'{code}: {message}')
        self.code, self.message, self.status = code, message, status


def explain(code, message='', status=None):
    return {'code': code, 'status': status, 'message': message, 'hint': HINTS.get(code, 'See the message from TikTok above.'),
            'retry_later': code in ('rate_limit_exceeded', 'spam_risk_too_many_posts') or (status or 0) >= 500}


def chunk_plan(size: int):
    """TikTok's chunk rules: under 5 MB one chunk; otherwise chunks of up to 64 MB, the last one takes the rest."""
    if size <= 0:
        raise ValueError('empty video')
    if size < MIN_CHUNK:
        return {'video_size': size, 'chunk_size': size, 'total_chunk_count': 1}
    chunk = min(MAX_CHUNK, size)
    return {'video_size': size, 'chunk_size': chunk, 'total_chunk_count': max(1, size // chunk)}


def ranges(plan):
    size, chunk, n = plan['video_size'], plan['chunk_size'], plan['total_chunk_count']
    out = []
    for k in range(n):
        a = k * chunk; b = size - 1 if k == n - 1 else a + chunk - 1
        out.append((a, b))
    return out


def caption(unit, ep):
    """Caption: tiktok.caption if written, else caption + first source link + hashtags; at most 2,200 characters."""
    tk = unit.get('tiktok') or {}
    if tk.get('caption'):
        text = tk['caption']
    else:
        srcs = {s['id']: s for s in ep.get('sources', [])}
        ids = unit.get('source_ids') or [i for s in ep.get('stories', []) if s['id'] in unit.get('story_ids', []) for i in s.get('source_ids', [])]
        link = source_link(srcs[ids[0]]) if ids and ids[0] in srcs else ''
        tags = list(dict.fromkeys(list(cfg('platforms.tiktok.hashtags') or []) + list(tk.get('hashtags') or [])))[:5]
        text = '\n\n'.join(x for x in [unit.get('caption') or unit.get('title', ''), link, ' '.join(tags)] if x)
    if len(text) > CAPTION_MAX:
        raise ValueError(f'TikTok caption has {len(text)} characters; max {CAPTION_MAX}.')
    return text


def _ai(unit, ep):
    from .social import ai_generated
    return ai_generated(unit, ep)


def build_post(path: Path, privacy: str | None = None):
    """Builds the init request without touching the network (testable)."""
    path = Path(path).resolve(); unit, ep, _ = load_unit(path)
    if unit.get('format') != 'short':
        raise ValueError('Only Shorts go to TikTok.')
    privacy = privacy or cfg('platforms.tiktok.api.privacy', 'SELF_ONLY')
    if privacy not in PRIVACY:
        raise ValueError(f'privacy must be one of {PRIVACY}')
    video = path.parent / unit['outputs']['video']
    size = video.stat().st_size if video.is_file() else 0
    body = {'post_info': {'title': caption(unit, ep), 'privacy_level': privacy, 'disable_duet': False, 'disable_comment': False,
                          'disable_stitch': False, 'video_cover_timestamp_ms': int(cfg('platforms.tiktok.api.cover_ms', 1000)),
                          'is_aigc': _ai(unit, ep)},  # AI-generated content label, from the metadata (#73)
            'source_info': {'source': 'FILE_UPLOAD', **(chunk_plan(size) if size else {'video_size': 0})}}
    return {'unit': str(path), 'video': str(video), 'body': body}


def token(now=None):
    """The user access token (env, keyring or file; newsreel/vault.py), renewed first if it expires within 10 minutes."""
    from datetime import datetime, timedelta, timezone

    from . import vault
    value, where = vault.load('tiktok')
    if not value:
        raise SystemExit(f'No TikTok token: set NEWSREEL_TIKTOK_TOKEN or save {{"access_token": "...", "refresh_token": "..."}} to {vault.path_of("tiktok")} (see docs/tiktok.md).')
    exp = vault._when(value.get('expires_at'))
    if exp and value.get('refresh_token') and exp <= (now or datetime.now(timezone.utc)) + timedelta(minutes=10):
        vault.tiktok_refresh(now=now); value, _ = vault.load('tiktok')
    return value['access_token']


def http(method, url, headers, data=None):
    """Minimal HTTP call; returns (status, parsed JSON or {})."""
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            raw = r.read(); status = r.status
    except urllib.error.HTTPError as e:
        raw = e.read(); status = e.code
    try:
        return status, json.loads(raw or b'{}')
    except ValueError:
        return status, {}


def _call(send, tok, endpoint, body):
    status, data = send('POST', f'{API}/{endpoint}/', {'Authorization': f'Bearer {tok}', 'Content-Type': 'application/json; charset=UTF-8'},
                        json.dumps(body).encode('utf-8'))
    err = data.get('error') or {}
    if status >= 400 or err.get('code') not in (None, 'ok'):
        raise TikTokError(err.get('code') or f'http_{status}', err.get('message', ''), status)
    return data.get('data') or {}


def upload(send, req, init):
    plan = req['body']['source_info']; size = plan['video_size']
    with open(req['video'], 'rb') as f:
        for a, b in ranges(plan):
            f.seek(a); part = f.read(b - a + 1)
            status, data = send('PUT', init['upload_url'], {'Content-Type': 'video/mp4', 'Content-Length': str(len(part)),
                                                            'Content-Range': f'bytes {a}-{b}/{size}'}, part)
            if status not in (200, 201, 206):
                raise TikTokError(f'upload_http_{status}', json.dumps(data)[:200], status)


def publish(path: Path, privacy: str | None = None, dry_run: bool = True, send=http, wait=None, polls=60):
    """Validates, then (unless dry_run) posts the Short. `send` and `wait` are injectable for tests."""
    import time as _time
    wait = wait or _time.sleep
    blocked = env.publish_blocked('TikTok', dry_run)
    if blocked:
        return blocked
    from .manifest import publishable
    v = publishable(path, validate)
    if not v['ok']:
        return {'ok': False, 'stage': 'validate --release', 'errors': v['errors']}
    req = build_post(path, privacy)
    unit = read(Path(req['unit']))
    if (unit.get('tiktok') or {}).get('publish_id'):
        return {'ok': False, 'stage': 'duplicate', 'errors': [f'Already posted: {unit["tiktok"]["publish_id"]}']}
    if dry_run:
        return {'ok': True, 'dry_run': True, 'request': req}
    tok = token()
    try:
        info = _call(send, tok, 'creator_info/query', {})
        allowed = info.get('privacy_level_options') or []
        if allowed and req['body']['post_info']['privacy_level'] not in allowed:
            raise TikTokError('privacy_level_option_mismatch', f'allowed: {allowed}')
        init = _call(send, tok, 'video/init', req['body'])
        upload(send, req, init)
        state = {}
        for _ in range(polls):
            state = _call(send, tok, 'status/fetch', {'publish_id': init['publish_id']})
            if state.get('status') in ('PUBLISH_COMPLETE', 'FAILED', 'SEND_TO_USER_INBOX'):
                break
            wait(5)
    except TikTokError as e:
        return {'ok': False, 'stage': 'tiktok', 'error': explain(e.code, e.message, e.status)}
    ok = state.get('status') in ('PUBLISH_COMPLETE', 'SEND_TO_USER_INBOX')
    unit.setdefault('tiktok', {}).update(publish_id=init['publish_id'], status=state.get('status'), published_via='api',
                                         privacy=req['body']['post_info']['privacy_level'], caption=req['body']['post_info']['title'],
                                         post_ids=state.get('publicaly_available_post_id') or state.get('publicly_available_post_id') or [])
    write(Path(req['unit']), unit)
    return {'ok': ok, 'publish_id': init['publish_id'], 'status': state.get('status'), 'fail_reason': state.get('fail_reason')}
