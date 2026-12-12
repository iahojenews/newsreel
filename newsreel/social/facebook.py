"""A 3-90 s teaser as a Reel on the channel's Facebook Page, with a link to the full episode (#69).

Flow: POST /{page-id}/video_reels (upload_phase=start) -> POST the file to the returned upload_url
(rupload.facebook.com, headers offset and file_size) -> POST /{page-id}/video_reels
(upload_phase=finish, video_state=PUBLISHED, description) -> poll the video's status until published.
Only for a channel that has a Page. Secret: {"page_token", "page_id"} (a Page access token with
pages_manage_posts, pages_read_engagement and pages_show_list). Limit: 30 Reels per 24 hours.
"""
from __future__ import annotations

from pathlib import Path

from . import ApiError, check_video, compose, meta_error, poll, video
from .threads import _call
from ..util import cfg

TEXT_MAX, MIN_SECONDS, MAX_SECONDS = 2200, 3, 90


def base():
    return f'https://graph.facebook.com/{cfg("platforms.facebook.api.version", "v27.0")}'


def build(unit, ep, path):
    v = video(path, unit); size = check_video(v, 'facebook', MAX_SECONDS, MIN_SECONDS)
    return {'video': str(v), 'size': size, 'text': compose(unit, ep, 'facebook', TEXT_MAX), 'title': unit.get('title', '')[:100]}


def send_post(req, s, send, wait):
    tok, page = s['page_token'], s['page_id']
    start = _call(send, 'POST', f'{base()}/{page}/video_reels', tok, {'upload_phase': 'start'})
    vid = start['video_id']; up = start.get('upload_url') or f'https://rupload.facebook.com/video-upload/{cfg("platforms.facebook.api.version", "v27.0")}/{vid}'
    status, body, _ = send('POST', up, {'Authorization': f'OAuth {tok}', 'offset': '0', 'file_size': str(req['size']),
                                        'Content-Type': 'application/octet-stream'}, Path(req['video']).read_bytes())
    if status >= 400 or not body.get('success', True):
        raise meta_error(status, body if body.get('error') else {'error': {'message': f'upload failed: {body}'}})
    params = {'upload_phase': 'finish', 'video_id': vid, 'video_state': 'PUBLISHED', 'description': req['text'], 'title': req['title']}
    if req['ai_generated']:
        params['is_ai_generated'] = True
    _call(send, 'POST', f'{base()}/{page}/video_reels', tok, params)

    def done():
        st = (_call(send, 'GET', f'{base()}/{vid}', tok, {'fields': 'status'}).get('status') or {})
        if st.get('video_status') in ('error', 'upload_failed', 'expired'):
            raise ApiError(f'video_{st["video_status"]}', str(st)[:300], hint='Facebook could not process the Reel.')
        return (st.get('publishing_phase') or {}).get('status') == 'complete' or st.get('video_status') == 'published'
    poll(done, wait, 40, 15)
    return {'id': vid, 'url': f'https://www.facebook.com/reel/{vid}'}


def whoami(s, send):
    me = _call(send, 'GET', f'{base()}/{s["page_id"]}', s['page_token'], {'fields': 'id,name'})
    return {'id': me.get('id'), 'name': me.get('name')}
