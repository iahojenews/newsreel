"""Publishing a Short to social platforms through each platform's official API (milestone 5).

One module per platform, all with the same shape:

- `build(unit, ep, path)` turns the manifest into the request (text, link, AI label, video) without
  touching the network, so it can be tested and shown in a dry run;
- `send_post(req, secret, send, wait)` runs the platform's upload and publish calls and returns
  `{'id': ..., 'url': ...}`, raising `ApiError` when the platform refuses;
- `whoami(secret, send)` checks a token for the setup wizard's "Connect account" step.

`publish()` here wraps them with the guarantees every publisher has: staging never publishes,
`validate --release` must pass, a unit that already has a post id on that platform is never posted
again, a dry run is the default, and the result is written to the unit's manifest under the
platform's name. Tokens come from newsreel/vault.py (environment, system keyring or a file outside
the repository); this package never asks for an account password and never writes a token.

Which platforms a channel uses, and at what times, is per channel: `platforms.<name>.enabled` and
`platforms.<name>.slots` in config/channel.json (#99). `newsreel queue-plan` turns that into queue
jobs. See docs/distribution.md.
"""
from __future__ import annotations

import importlib
import json
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .. import env
from ..manifest import URL_RE, is_short, load_unit, source_link, validate  # noqa: F401 - URL_RE is used by the platforms
from ..util import cfg, episodes_dir, read, write

PLATFORMS = ('threads', 'instagram', 'facebook', 'bluesky', 'x', 'linkedin')
LABELS = {'threads': 'Threads', 'instagram': 'Instagram', 'facebook': 'Facebook', 'bluesky': 'Bluesky', 'x': 'X', 'linkedin': 'LinkedIn'}


class ApiError(Exception):
    def __init__(self, code, message='', status=None, retry_later=False, hint=''):
        super().__init__(f'{code}: {message}')
        self.code, self.message, self.status, self.retry_later, self.hint = code, message, status, retry_later, hint

    def explain(self):
        return {'code': self.code, 'status': self.status, 'message': self.message[:500],
                'hint': self.hint or 'See the message from the platform above.',
                'retry_later': bool(self.retry_later or (self.status or 0) >= 500 or self.status == 429)}


# ---------------------------------------------------------------- HTTP
def http(method, url, headers=None, data=None, timeout=300):
    """(status, parsed JSON or {}, response headers with lower-case names). Injectable in tests."""
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw, status, hdrs = r.read(), r.status, r.headers
    except urllib.error.HTTPError as e:
        raw, status, hdrs = e.read(), e.code, e.headers
    try:
        body = json.loads(raw or b'{}')
    except ValueError:
        body = {'raw': raw[:300].decode('utf-8', 'replace')}
    return status, body, {k.lower(): v for k, v in (hdrs or {}).items()}


def form(params: dict):
    return urlencode({k: (json.dumps(v) if isinstance(v, (dict, list)) else str(v).lower() if isinstance(v, bool) else v)
                      for k, v in params.items() if v is not None}).encode()


def multipart(fields: dict, files: dict):
    """(body, content type) for a multipart/form-data request; files are {name: (filename, bytes, type)}."""
    boundary = f'newsreel{int(time.time() * 1000)}'
    out = []
    for k, v in fields.items():
        out += [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()]
    for k, (fname, blob, ctype) in files.items():
        out += [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{fname}"\r\nContent-Type: {ctype}\r\n\r\n'.encode(),
                blob, b'\r\n']
    out.append(f'--{boundary}--\r\n'.encode())
    return b''.join(out), f'multipart/form-data; boundary={boundary}'


def poll(check, wait, tries, every):
    """Calls check() until it returns something truthy; waits `every` seconds between calls."""
    for _ in range(tries):
        got = check()
        if got:
            return got
        wait(every)
    raise ApiError('processing_timeout', f'still processing after {tries * every} s', retry_later=False,
                   hint='The platform is still processing the video. Check the account before trying again (the queue marks it NEEDS_CHECK).')


# ---------------------------------------------------------------- text
def graphemes(text: str) -> int:
    """Approximate user-perceived characters: combining marks, joiners and variation selectors do not count."""
    n = 0; join = False
    for ch in text:
        if unicodedata.combining(ch) or ch in '‍︎️' or 0x1F3FB <= ord(ch) <= 0x1F3FF:
            join = ch == '‍'; continue
        if join:
            join = False; continue
        n += 1
    return n


def ai_generated(unit, ep):
    """The AI-content label (#73): the unit's `ai_generated`, else the episode's, else distribution.ai_generated (true)."""
    for d in (unit, ep):
        if isinstance(d.get('ai_generated'), bool):
            return d['ai_generated']
    return bool(cfg('distribution.ai_generated', True))


def utm(url, platform, campaign=''):
    """Adds utm_source (the channel's, newsreel.iahoje.news by default), utm_medium=<platform> and utm_campaign (#74),
    replacing any earlier ones: the source always says the link came from newsreel, the medium says from which network."""
    from ..manifest import utm_source
    parts = urlsplit(url)
    keep = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k not in ('utm_source', 'utm_medium', 'utm_campaign')]
    add = [('utm_source', utm_source()), ('utm_medium', platform)] + ([('utm_campaign', campaign)] if campaign else [])
    return urlunsplit(parts._replace(query=urlencode(keep + add, safe='/:@')))


def link(unit, ep, platform):
    """Where a post sends people: the full episode on YouTube when published, else the first source."""
    url = (ep.get('youtube') or {}).get('url')
    if not url:
        srcs = {s['id']: s for s in ep.get('sources', [])}
        ids = unit.get('source_ids') or [i for s in ep.get('stories', []) if s['id'] in unit.get('story_ids', []) for i in s.get('source_ids', [])]
        url = source_link(srcs[ids[0]]) if ids and ids[0] in srcs else ''
    if not url or is_short(url):
        return url  # a short link already carries its own tracking
    return utm(url, platform, ep.get('coverage_date') or unit.get('coverage_date') or '')


def compose(unit, ep, platform, limit, count=len, with_link=True, tags=True):
    """The post text: `<platform>.text` when written in the manifest, else caption, hashtags and link.

    The caption is shortened (with an ellipsis) to fit `limit` as measured by `count`; the link and the
    hashtags are never cut. Raises ValueError when even that does not fit."""
    own = (unit.get(platform) or {}).get('text')
    if own:
        if count(own) > limit:
            raise ValueError(f'{LABELS[platform]} text has {count(own)} characters; max {limit}.')
        return own
    body = unit.get('caption') or unit.get('title', '')
    hashtags = ' '.join(list(dict.fromkeys(cfg(f'platforms.{platform}.hashtags') or []))[:5]) if tags else ''
    url = link(unit, ep, platform) if with_link else ''
    tail = '\n\n'.join(x for x in (hashtags, url) if x)
    room = limit - (count('\n\n' + tail) if tail else 0)
    if room < 20:
        raise ValueError(f'{LABELS[platform]}: the link and hashtags leave no room for the caption (limit {limit}).')
    if count(body) > room:
        while body and count(body + '…') > room:
            body = body[:-1]
        body = body.rstrip() + '…'
    return '\n\n'.join(x for x in (body, tail) if x)


# ---------------------------------------------------------------- video
def video(path: Path, unit):
    v = Path(path).parent / unit['outputs']['video']
    return v


def seconds(path: Path):
    """Video duration from ffprobe, or None when it cannot be measured (the platform checks again)."""
    try:
        from ..util import duration
        return duration(path)
    except Exception:  # noqa: BLE001 - ffprobe missing or not a real video (tests)
        return None


def check_video(path: Path, platform, max_seconds=None, min_seconds=None, max_bytes=None):
    if not path.is_file():
        raise ValueError(f'{path.name} not found: render the unit first.')
    size = path.stat().st_size
    if max_bytes and size > max_bytes:
        raise ValueError(f'{LABELS[platform]} takes videos up to {max_bytes // 1024 // 1024} MB; {path.name} has {size // 1024 // 1024} MB.')
    dur = seconds(path)
    if dur is not None and max_seconds and dur > max_seconds + .5:
        raise ValueError(f'{LABELS[platform]} takes videos up to {max_seconds} s; {path.name} has {dur:.0f} s.')
    if dur is not None and min_seconds and dur < min_seconds:
        raise ValueError(f'{LABELS[platform]} needs at least {min_seconds} s; {path.name} has {dur:.1f} s.')
    return size


def public_url(path: Path):
    """The video's address on the channel's public file host (`distribution.public_video_base`).

    Threads only takes a video by URL. Upload the episodes folder (or just the Shorts) to a public
    bucket or site and set the base; the relative path under episodes/ is kept."""
    base = (cfg('distribution.public_video_base') or '').rstrip('/')
    if not base:
        return None
    try:
        rel = Path(path).resolve().relative_to(episodes_dir().resolve()).as_posix()
    except ValueError:
        rel = Path(path).name
    from urllib.parse import quote
    return f'{base}/{quote(rel)}'


# ---------------------------------------------------------------- publishing
def module(platform):
    if platform not in PLATFORMS:
        raise SystemExit(f'platform must be one of {PLATFORMS}')
    return importlib.import_module(f'.{platform}', __name__)


def enabled():
    """The platforms this channel publishes to through the API (#99)."""
    return [p for p in PLATFORMS if cfg(f'platforms.{p}.enabled') and cfg(f'platforms.{p}.publish_via', 'api') == 'api']


def secret(platform):
    from .. import vault
    value, _ = vault.load(platform)
    if not value:
        raise SystemExit(f'No {LABELS[platform]} token. Connect the account in Publishing > Accounts.')
    from ..oauth import fresh
    return fresh(platform, value)


LONG_VIDEO = {'facebook'}  # takes the whole episode too (a Page video), not only Reels


def build(platform, path: Path):
    path = Path(path).resolve(); unit, ep, _ = load_unit(path)
    if unit.get('format') != 'short' and platform not in LONG_VIDEO:
        raise ValueError(f'Only Shorts go to {LABELS[platform]} (the vertical cut of the episode).')
    req = module(platform).build(unit, ep, path)
    return {'platform': platform, 'unit': str(path), 'ai_generated': ai_generated(unit, ep), **req}


def posted(platform, unit: dict):
    return (unit.get(platform) or {}).get('post_id')


def publish(platform, path: Path, dry_run: bool = True, send=http, wait=None):
    """Validates, then (unless dry_run) posts the Short. `send` and `wait` are injectable for tests."""
    wait = wait or time.sleep
    blocked = env.publish_blocked(LABELS.get(platform, platform), dry_run)
    if blocked:
        return blocked
    from ..manifest import publishable
    v = publishable(path, validate)
    if not v['ok']:
        return {'ok': False, 'stage': 'validate --release', 'errors': v['errors']}
    try:
        req = build(platform, path)
    except ValueError as e:
        return {'ok': False, 'stage': 'build', 'errors': [str(e)]}
    unit = read(Path(req['unit']))
    if posted(platform, unit):
        return {'ok': False, 'stage': 'duplicate', 'errors': [f'Already posted on {LABELS[platform]}: {posted(platform, unit)}']}
    if dry_run:
        return {'ok': True, 'dry_run': True, 'request': req}
    tok = secret(platform)
    try:
        res = module(platform).send_post(req, tok, send, wait)
    except ApiError as e:
        return {'ok': False, 'stage': platform, 'error': e.explain()}
    unit = read(Path(req['unit']))
    unit.setdefault(platform, {}).update(post_id=res['id'], url=res.get('url'), published_via='api', text=req['text'],
                                         ai_generated=req['ai_generated'], published_at=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                                         **res.get('extra', {}))
    write(Path(req['unit']), unit)
    return {'ok': True, 'platform': platform, 'post_id': res['id'], 'url': res.get('url'), **({'warning': res['warning']} if res.get('warning') else {})}


def connect(platform, send=http):
    """Checks the saved token: who the platform says it belongs to. Never posts."""
    try:
        tok = secret(platform)
    except SystemExit as e:
        return {'ok': False, 'platform': platform, 'error': str(e)}
    try:
        who = module(platform).whoami(tok, send)
    except ApiError as e:
        return {'ok': False, 'platform': platform, 'error': e.explain()}
    return {'ok': True, 'platform': platform, 'account': who}


def meta_error(status, body):
    """ApiError from a Meta Graph (Instagram, Facebook, Threads) error body."""
    err = body.get('error') or {}
    code = err.get('code'); sub = err.get('error_subcode')
    hints = {190: 'The token is invalid or expired. Connect the account again.',
             10: 'The app lacks a permission. Check the scopes listed in docs/distribution.md.',
             200: 'The app lacks a permission. Check the scopes listed in docs/distribution.md.',
             4: 'Too many calls. The queue tries again later.', 17: 'Too many calls. The queue tries again later.',
             32: 'Too many calls. The queue tries again later.', 613: 'Too many calls. The queue tries again later.',
             9004: 'The platform could not download the video from its public URL. Check distribution.public_video_base.',
             9007: 'The video is not ready yet.'}
    return ApiError(f'meta_{code or status}' + (f'_{sub}' if sub else ''), err.get('error_user_msg') or err.get('message', ''), status,
                    retry_later=bool(err.get('is_transient')) or code in (1, 2, 4, 17, 32, 613), hint=hints.get(code, ''))
