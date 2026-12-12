"""Threads (Meta) through the Threads API: video by public URL, text up to 500 characters (#66).

Flow: POST /{user-id}/threads (media_type=VIDEO, video_url, text) -> poll the container's status
until FINISHED -> POST /{user-id}/threads_publish (creation_id) -> read the permalink.
Threads downloads the video from a public URL, so `distribution.public_video_base` must point to
where the channel's videos are served (docs/distribution.md). Secret: {"access_token", "user_id"}
with the threads_basic and threads_content_publish permissions. Limit: 250 posts per 24 hours.
"""
from __future__ import annotations

from . import ApiError, check_video, compose, form, meta_error, poll, public_url, video
from ..util import cfg

TEXT_MAX, MAX_SECONDS, MAX_BYTES = 500, 300, 1024 ** 3


def base():
    return f'https://graph.threads.com/{cfg("platforms.threads.api.version", "v1.0")}'


def build(unit, ep, path):
    v = video(path, unit); check_video(v, 'threads', MAX_SECONDS, max_bytes=MAX_BYTES)
    url = public_url(v)
    if not url:
        raise ValueError('Threads takes the video from a public URL: set distribution.public_video_base (docs/distribution.md).')
    return {'video': str(v), 'video_url': url, 'text': compose(unit, ep, 'threads', TEXT_MAX)}


def _call(send, method, url, tok, params=None):
    params = {**(params or {}), 'access_token': tok}
    if method == 'GET':
        from urllib.parse import urlencode
        status, body, _ = send('GET', f'{url}?{urlencode(params)}', {})
    else:
        status, body, _ = send('POST', url, {'Content-Type': 'application/x-www-form-urlencoded'}, form(params))
    if status >= 400 or body.get('error'):
        raise meta_error(status, body)
    return body


def send_post(req, s, send, wait):
    tok, uid = s['access_token'], s.get('user_id') or 'me'
    params = {'media_type': 'VIDEO', 'video_url': req['video_url'], 'text': req['text']}
    if req['ai_generated']:
        params['is_made_with_ai'] = True
    cid = _call(send, 'POST', f'{base()}/{uid}/threads', tok, params)['id']

    def ready():
        st = _call(send, 'GET', f'{base()}/{cid}', tok, {'fields': 'status,error_message'})
        if st.get('status') in ('ERROR', 'EXPIRED'):
            raise ApiError(f'container_{st["status"].lower()}', st.get('error_message', ''), hint='Threads could not process the video.')
        return st.get('status') == 'FINISHED'
    poll(ready, wait, 40, 15)
    pid = _call(send, 'POST', f'{base()}/{uid}/threads_publish', tok, {'creation_id': cid})['id']
    try:
        url = _call(send, 'GET', f'{base()}/{pid}', tok, {'fields': 'permalink'}).get('permalink')
    except ApiError:
        url = None
    return {'id': pid, 'url': url}


def whoami(s, send):
    me = _call(send, 'GET', f'{base()}/{s.get("user_id") or "me"}', s['access_token'], {'fields': 'id,username'})
    return {'id': me.get('id'), 'name': me.get('username')}
