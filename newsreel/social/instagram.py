"""Instagram Reels through the Instagram Graph API, on the channel's own professional account (#67).

Flow (Facebook Login for Business, resumable upload of the local file, no public URL needed):
POST /{ig-user-id}/media (media_type=REELS, upload_type=resumable, caption, share_to_feed) ->
POST the file to rupload.facebook.com (headers offset, file_size) -> poll status_code until FINISHED
-> POST /{ig-user-id}/media_publish (creation_id) -> read the permalink.
An app used only by the account's own admins needs no App Review. Secret: {"access_token",
"ig_user_id"} with instagram_basic and instagram_content_publish. Limit: 100 API posts per 24 hours.
Captions are not clickable on Instagram, so the post carries no link (`platforms.instagram.link_note`
can add a line such as "Full episode: link in bio").
"""
from __future__ import annotations

from pathlib import Path

from . import ApiError, check_video, compose, meta_error, poll, public_url, video
from .threads import _call
from ..util import cfg

CAPTION_MAX, MAX_SECONDS, MAX_BYTES = 2200, 900, 1024 ** 3


def base():
    return f'https://graph.facebook.com/{cfg("platforms.instagram.api.version", "v27.0")}'


def build(unit, ep, path):
    v = video(path, unit); size = check_video(v, 'instagram', MAX_SECONDS, 3, MAX_BYTES)
    text = compose(unit, ep, 'instagram', CAPTION_MAX, with_link=False)
    note = cfg('platforms.instagram.link_note')
    if note and len(text) + len(note) + 2 <= CAPTION_MAX:
        text = f'{text}\n\n{note}'
    cover = Path(path).parent / (unit.get('outputs') or {}).get('cover', '')
    return {'video': str(v), 'size': size, 'text': text, 'cover_url': public_url(cover) if cover.is_file() else None}


def send_post(req, s, send, wait):
    tok, uid = s['access_token'], s['ig_user_id']
    params = {'media_type': 'REELS', 'upload_type': 'resumable', 'caption': req['text'], 'share_to_feed': True, 'cover_url': req.get('cover_url')}
    if req['ai_generated']:
        params['is_ai_generated'] = True
    c = _call(send, 'POST', f'{base()}/{uid}/media', tok, params)
    cid = c['id']; uri = c.get('uri') or f'https://rupload.facebook.com/ig-api-upload/{cfg("platforms.instagram.api.version", "v27.0")}/{cid}'
    status, body, _ = send('POST', uri, {'Authorization': f'OAuth {tok}', 'offset': '0', 'file_size': str(req['size']),
                                         'Content-Type': 'application/octet-stream'}, Path(req['video']).read_bytes())
    if status >= 400 or not body.get('success', True):
        raise meta_error(status, body if body.get('error') else {'error': {'message': f'upload failed: {body}'}})

    def ready():
        st = _call(send, 'GET', f'{base()}/{cid}', tok, {'fields': 'status_code,status'})
        if st.get('status_code') in ('ERROR', 'EXPIRED'):
            raise ApiError(f'container_{st["status_code"].lower()}', st.get('status', ''), hint='Instagram could not process the video.')
        return st.get('status_code') in ('FINISHED', 'PUBLISHED')
    poll(ready, wait, 40, 15)
    mid = _call(send, 'POST', f'{base()}/{uid}/media_publish', tok, {'creation_id': cid})['id']
    try:
        url = _call(send, 'GET', f'{base()}/{mid}', tok, {'fields': 'permalink'}).get('permalink')
    except ApiError:
        url = None
    return {'id': mid, 'url': url}


def whoami(s, send):
    me = _call(send, 'GET', f'{base()}/{s["ig_user_id"]}', s['access_token'], {'fields': 'id,username'})
    return {'id': me.get('id'), 'name': me.get('username')}
