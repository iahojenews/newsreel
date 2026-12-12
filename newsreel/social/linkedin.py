"""LinkedIn personal profile through the Posts and Videos APIs: video plus up to 3,000 characters (#71).

Flow: POST /rest/videos?action=initializeUpload -> PUT each part to its upload URL (keeping the
ETag) -> POST /rest/videos?action=finalizeUpload -> poll the video until AVAILABLE -> POST
/rest/posts (author = the member, lifecycleState PUBLISHED). The link carries UTM tags. Secret:
{"access_token", "person_urn"} of a member token with w_member_social (and openid + profile, so
the wizard can read the member id). A Company Page is out of scope here.
"""
from __future__ import annotations

import json
import re
from urllib.parse import quote

from . import ApiError, check_video, compose, poll, video
from ..util import cfg

API = 'https://api.linkedin.com'
TEXT_MAX, MAX_SECONDS, MAX_BYTES = 3000, 1800, 500 * 1024 * 1024
RESERVED = re.compile(r'([\\|{}@\[\]()<>#*_~])')


def little_text(text):
    """LinkedIn's commentary is "little text": these characters must be escaped or the post is cut or refused."""
    from . import URL_RE
    out, last = [], 0
    for m in URL_RE.finditer(text):  # URLs stay as they are so they become links
        out.append(RESERVED.sub(r'\\\1', text[last:m.start()])); out.append(m.group(0)); last = m.end()
    out.append(RESERVED.sub(r'\\\1', text[last:]))
    return ''.join(out)


def build(unit, ep, path):
    v = video(path, unit); size = check_video(v, 'linkedin', MAX_SECONDS, 3, MAX_BYTES)
    text = compose(unit, ep, 'linkedin', TEXT_MAX)
    return {'video': str(v), 'size': size, 'text': text, 'commentary': little_text(text), 'title': unit.get('title', '')[:200]}


def headers(tok, extra=None):
    return {'Authorization': f'Bearer {tok}', 'LinkedIn-Version': str(cfg('platforms.linkedin.api.version', '202611')),
            'X-Restli-Protocol-Version': '2.0.0', **(extra or {})}


def _call(send, method, url, tok, body=None):
    status, out, hdrs = send(method, url, headers(tok, {'Content-Type': 'application/json'} if body is not None else None),
                             json.dumps(body).encode() if body is not None else None)
    if status >= 400:
        hints = {401: 'The token is invalid or expired (LinkedIn tokens last 60 days). Connect the account again.',
                 403: 'The token lacks w_member_social, or the app is not approved for it.',
                 426: 'platforms.linkedin.api.version is no longer supported: set a recent YYYYMM.',
                 429: 'Too many calls. The queue tries again later.'}
        raise ApiError(f'linkedin_{status}', out.get('message') or json.dumps(out)[:300], status, retry_later=status in (429, 503), hint=hints.get(status, ''))
    return out, hdrs


def send_post(req, s, send, wait):
    tok, me = s['access_token'], s['person_urn']
    init, _ = _call(send, 'POST', f'{API}/rest/videos?action=initializeUpload', tok,
                    {'initializeUploadRequest': {'owner': me, 'fileSizeBytes': req['size'], 'uploadCaptions': False, 'uploadThumbnail': False}})
    v = init['value']; etags = []
    with open(req['video'], 'rb') as f:
        for part in v['uploadInstructions']:
            f.seek(part['firstByte']); blob = f.read(part['lastByte'] - part['firstByte'] + 1)
            status, out, hdrs = send('PUT', part['uploadUrl'], {'Content-Type': 'application/octet-stream'}, blob)
            if status >= 400:
                raise ApiError(f'linkedin_upload_{status}', json.dumps(out)[:300], status, retry_later=status >= 500)
            etags.append(hdrs.get('etag', '').strip('"'))
    _call(send, 'POST', f'{API}/rest/videos?action=finalizeUpload', tok,
          {'finalizeUploadRequest': {'video': v['video'], 'uploadToken': v.get('uploadToken', ''), 'uploadedPartIds': etags}})

    def ready():
        st = _call(send, 'GET', f'{API}/rest/videos/{quote(v["video"], safe="")}', tok)[0].get('status')
        if st == 'PROCESSING_FAILED':
            raise ApiError('linkedin_processing_failed', '', hint='LinkedIn could not process the video.')
        return st == 'AVAILABLE'
    poll(ready, wait, 40, 15)
    _, hdrs = _call(send, 'POST', f'{API}/rest/posts', tok, {
        'author': me, 'commentary': req['commentary'], 'visibility': 'PUBLIC',
        'distribution': {'feedDistribution': 'MAIN_FEED', 'targetEntities': [], 'thirdPartyDistributionChannels': []},
        'content': {'media': {'title': req['title'], 'id': v['video']}}, 'lifecycleState': 'PUBLISHED', 'isReshareDisabledByAuthor': False})
    urn = hdrs.get('x-restli-id') or hdrs.get('x-linkedin-id')
    if not urn:
        raise ApiError('linkedin_no_id', 'the post was accepted without an id', hint='Check the profile before trying again.')
    return {'id': urn, 'url': f'https://www.linkedin.com/feed/update/{urn}/', 'extra': {'video_urn': v['video']}}


def whoami(s, send):
    status, out, _ = send('GET', f'{API}/v2/userinfo', {'Authorization': f'Bearer {s["access_token"]}'}, None)
    if status >= 400:
        raise ApiError(f'linkedin_{status}', json.dumps(out)[:300], status, hint='The token is invalid or lacks openid and profile.')
    return {'id': f'urn:li:person:{out.get("sub")}', 'name': out.get('name')}
