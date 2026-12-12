"""X through the X API v2 (pay-per-use): chunked video upload, post without a link, link in a reply (#70).

Links in the post itself cut its reach on X, so the post carries the caption and hashtags and the
episode link goes in a reply to it. Flow: POST /2/media/upload/initialize (tweet_video) -> append
chunks of 4 MB -> finalize -> poll the status until succeeded -> POST /2/tweets with the media id ->
POST /2/tweets replying with the link. Secret: {"access_token"} of an OAuth 2.0 user token with
tweet.read, tweet.write, users.read and media.write. Every call is billed under pay-per-use: the
manifest records how many write calls each post took (`x.write_calls`), so the monthly cost can be
checked against the developer console (docs/distribution.md).
"""
from __future__ import annotations

import json
from pathlib import Path

from . import ApiError, URL_RE, check_video, compose, multipart, poll, video
from ..util import cfg

API = 'https://api.x.com/2'
CHUNK, TEXT_MAX = 4 * 1024 * 1024, 280


def weight(text):
    """X's weighted length: a URL counts 23, most Latin text 1 per character, other scripts and emoji 2."""
    n = 0; rest = URL_RE.sub(lambda m: '\0', text)
    for ch in rest:
        o = ord(ch)
        n += 23 if ch == '\0' else 1 if (o <= 4351 or 8192 <= o <= 8205 or 8208 <= o <= 8223 or 8242 <= o <= 8247) else 2
    return n


def build(unit, ep, path):
    v = video(path, unit); size = check_video(v, 'x', int(cfg('platforms.x.max_seconds', 140)), max_bytes=512 * 1024 * 1024)
    limit = int(cfg('platforms.x.text_max', TEXT_MAX))
    text = compose(unit, ep, 'x', limit, count=weight, with_link=False)
    from . import link
    url = link(unit, ep, 'x')
    reply = (cfg('platforms.x.reply_prefix') or '').strip()
    return {'video': str(v), 'size': size, 'text': text, 'reply': f'{reply} {url}'.strip() if url else None}


def _call(send, method, url, tok, body=None, raw=None, ctype=None):
    hdrs = {'Authorization': f'Bearer {tok}'}
    if body is not None:
        hdrs['Content-Type'] = 'application/json'; raw = json.dumps(body).encode()
    elif ctype:
        hdrs['Content-Type'] = ctype
    status, out, _ = send(method, url, hdrs, raw)
    if status >= 400 or (out.get('errors') and not out.get('data')):
        e = (out.get('errors') or [{}])[0]
        hints = {401: 'The token is invalid or expired. Connect the account again.',
                 403: 'X refused the call: check the app\'s permissions (read and write) and the account\'s credit balance.',
                 429: 'Too many calls or the usage cap was reached. The queue tries again later.'}
        raise ApiError(f'x_{status}', out.get('detail') or e.get('message') or out.get('title') or '', status, retry_later=status in (429, 503),
                       hint=hints.get(status, ''))
    return out


def send_post(req, s, send, wait):
    tok = s['access_token']; calls = 0
    init = _call(send, 'POST', f'{API}/media/upload/initialize', tok,
                 {'media_type': 'video/mp4', 'total_bytes': req['size'], 'media_category': 'tweet_video'})['data']
    mid = init['id']; calls += 1
    with open(req['video'], 'rb') as f:
        k = 0
        while True:
            part = f.read(CHUNK)
            if not part:
                break
            body, ctype = multipart({'segment_index': k}, {'media': (Path(req['video']).name, part, 'application/octet-stream')})
            _call(send, 'POST', f'{API}/media/upload/{mid}/append', tok, raw=body, ctype=ctype); k += 1; calls += 1
    fin = _call(send, 'POST', f'{API}/media/upload/{mid}/finalize', tok, raw=b'')
    calls += 1
    info = {'p': (fin.get('data') or {}).get('processing_info')}

    def ready():
        p = info['p']
        if not p or p.get('state') == 'succeeded':
            return True
        if p.get('state') == 'failed':
            raise ApiError('x_media_failed', json.dumps(p.get('error') or p)[:300], hint='X could not process the video.')
        info['p'] = (_call(send, 'GET', f'{API}/media/upload?command=STATUS&media_id={mid}', tok).get('data') or {}).get('processing_info')
        return False
    poll(ready, wait, 60, 5)
    post = _call(send, 'POST', f'{API}/tweets', tok, {'text': req['text'], 'media': {'media_ids': [mid]}})['data']
    calls += 1
    out = {'id': post['id'], 'url': f'https://x.com/i/status/{post["id"]}', 'extra': {'media_id': mid}}
    if req.get('reply'):
        try:
            r = _call(send, 'POST', f'{API}/tweets', tok, {'text': req['reply'], 'reply': {'in_reply_to_tweet_id': post['id']}})['data']
            out['extra']['reply_id'] = r['id']; calls += 1
        except ApiError as e:  # the post is up; only the link reply is missing
            out['warning'] = f'Posted, but the link reply failed: {e.code} {e.message}. Reply by hand with: {req["reply"]}'
    out['extra']['write_calls'] = calls
    return out


def whoami(s, send):
    me = _call(send, 'GET', f'{API}/users/me', s['access_token']).get('data') or {}
    return {'id': me.get('id'), 'name': me.get('username')}
