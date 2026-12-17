"""Bluesky through the AT Protocol: video to video.bsky.app, post up to 300 graphemes (#68).

Flow: com.atproto.server.createSession (handle + app password) -> getServiceAuth for the PDS ->
POST the file to video.bsky.app/xrpc/app.bsky.video.uploadVideo -> poll getJobStatus until the
blob is ready -> com.atproto.repo.createRecord (app.bsky.feed.post with an app.bsky.embed.video
embed and a link facet). Secret: {"handle", "app_password", "pds"}. An app password is made in
Bluesky's Settings > Privacy and security > App passwords and can be revoked there; the account
password is refused. Video posting needs a verified email on the account; limits: 3 minutes, 100 MB.
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit

from . import ApiError, URL_RE, check_video, compose, graphemes, poll, video
from ..util import cfg

TEXT_MAX, MAX_SECONDS, MAX_BYTES = 300, 180, 100 * 1024 * 1024
VIDEO = 'https://video.bsky.app'
APP_PASSWORD = re.compile(r'^[a-z0-9]{4}(-[a-z0-9]{4}){3}$')


def build(unit, ep, path):
    v = video(path, unit); size = check_video(v, 'bluesky', MAX_SECONDS, max_bytes=MAX_BYTES)
    text = compose(unit, ep, 'bluesky', TEXT_MAX, count=graphemes)
    return {'video': str(v), 'size': size, 'text': text, 'facets': facets(text), 'langs': [(unit.get('language') or ep.get('language') or 'en')[:2]],
            'alt': (unit.get('title') or '')[:1000]}


def facets(text):
    """Link facets with UTF-8 byte offsets (Bluesky does not turn URLs into links by itself)."""
    out = []
    for m in URL_RE.finditer(text):
        url = m.group(0).rstrip('.,;:')
        a = len(text[:m.start()].encode()); b = a + len(url.encode())
        out.append({'index': {'byteStart': a, 'byteEnd': b}, 'features': [{'$type': 'app.bsky.richtext.facet#link', 'uri': url}]})
    return out


def _xrpc(send, method, url, headers=None, body=None):
    data = json.dumps(body).encode() if isinstance(body, (dict, list)) else body
    hdrs = {**({'Content-Type': 'application/json'} if isinstance(body, (dict, list)) else {}), **(headers or {})}
    status, out, _ = send(method, url, hdrs, data)
    if status >= 400 or (out.get('error') and not out.get('jobId') and not (out.get('jobStatus') or {}).get('jobId')):
        code = out.get('error') or f'http_{status}'
        hints = {'AuthenticationRequired': 'Bluesky refused the app password. Make a new one and connect again.',
                 'RateLimitExceeded': 'Too many calls. The queue tries again later.',
                 'ExpiredToken': 'The session expired. Try again.'}
        raise ApiError(code, out.get('message', ''), status, retry_later=code == 'RateLimitExceeded', hint=hints.get(code, ''))
    return out


def session(s, send):
    pw = (s.get('app_password') or '').strip()
    if not APP_PASSWORD.match(pw):
        raise ApiError('not_an_app_password', 'Use an app password (xxxx-xxxx-xxxx-xxxx), never the account password.',
                       hint='Create one in Bluesky: Settings > Privacy and security > App passwords.')
    pds = (s.get('pds') or cfg('platforms.bluesky.pds') or 'https://bsky.social').rstrip('/')
    out = _xrpc(send, 'POST', f'{pds}/xrpc/com.atproto.server.createSession', body={'identifier': s['handle'], 'password': pw})
    svc = [x.get('serviceEndpoint') for x in (out.get('didDoc') or {}).get('service', []) if x.get('id') == '#atproto_pds']
    return {'jwt': out['accessJwt'], 'did': out['did'], 'handle': out.get('handle'), 'pds': (svc[0] if svc else pds).rstrip('/')}


def send_post(req, s, send, wait):
    ses = session(s, send); auth = {'Authorization': f'Bearer {ses["jwt"]}'}
    aud = 'did:web:' + urlsplit(ses['pds']).netloc
    svc = _xrpc(send, 'GET', f'{ses["pds"]}/xrpc/com.atproto.server.getServiceAuth?aud={quote(aud)}&lxm=com.atproto.repo.uploadBlob'
                f'&exp={int(time.time()) + 1800}', auth)['token']
    name = Path(req['video']).name
    up = _xrpc(send, 'POST', f'{VIDEO}/xrpc/app.bsky.video.uploadVideo?did={quote(ses["did"])}&name={quote(name)}',
               {'Authorization': f'Bearer {svc}', 'Content-Type': 'video/mp4', 'Content-Length': str(req['size'])}, Path(req['video']).read_bytes())
    job = up.get('jobStatus') or up
    blob = {'v': job.get('blob')}

    def ready():
        if blob['v']:
            return True
        st = _xrpc(send, 'GET', f'{VIDEO}/xrpc/app.bsky.video.getJobStatus?jobId={quote(job["jobId"])}', auth).get('jobStatus') or {}
        if st.get('state') == 'JOB_STATE_FAILED' and not st.get('blob'):
            raise ApiError('video_failed', st.get('error') or st.get('message') or '', hint='Bluesky could not process the video.')
        blob['v'] = st.get('blob')
        return bool(blob['v'])
    poll(ready, wait, 60, 5)
    record = {'$type': 'app.bsky.feed.post', 'text': req['text'], 'createdAt': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
              'langs': req['langs'], 'embed': {'$type': 'app.bsky.embed.video', 'video': blob['v'], 'alt': req['alt'],
                                               'aspectRatio': {'width': 1080, 'height': 1920}}}
    if req['facets']:
        record['facets'] = req['facets']
    out = _xrpc(send, 'POST', f'{ses["pds"]}/xrpc/com.atproto.repo.createRecord', auth,
                {'repo': ses['did'], 'collection': 'app.bsky.feed.post', 'record': record})
    rkey = out['uri'].rsplit('/', 1)[-1]
    return {'id': out['uri'], 'url': f'https://bsky.app/profile/{ses["handle"] or ses["did"]}/post/{rkey}', 'extra': {'cid': out.get('cid')}}


def whoami(s, send):
    ses = session(s, send)
    return {'id': ses['did'], 'name': ses['handle']}
