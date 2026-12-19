"""Optional third-party scheduler adapter: Buffer / Metricool as MVP or fallback (#72, D-11).

newsreel's own publishers (official platform APIs, newsreel/social/) stay the default. This adapter
exists for the channel that cannot yet get a platform app approved, or wants one queue for every
network on day one: it hands a finished post to a scheduler's official API and lets the scheduler
publish it. It is **off by default** and stays off until the channel owner turns it on:

    "distribution": {"scheduler": {"enabled": false, "provider": "buffer" | "metricool",
                                   "dry_run": true, "channels": {"threads": "<scheduler channel id>"}}}

Guarantees, the same as every publisher: dry run by default (the exact request is shown, nothing
is sent), staging never sends, the token comes from the environment
(`NEWSREEL_BUFFER_TOKEN` / `NEWSREEL_METRICOOL_TOKEN`) and is never written to disk or a manifest,
no account is created and no login is automated. The request shape is the provider's documented
create-post call with a configurable base URL (`distribution.scheduler.base_url`), because both
providers version their APIs; confirm the endpoint and the price when contracting -- see
docs/scheduler-decision.md, which compares cost and engineering and deliberately invents no prices.

Cost is recorded per channel (`data/scheduler-costs.jsonl`): what the plan costs a month for that
channel and how many posts went through it, so the 30-day keep-or-drop decision in
docs/distribution.md has real numbers instead of a guess.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from . import env
from .util import cfg, data_dir, read

PROVIDERS = ('buffer', 'metricool')
# Documented create-post endpoints; base_url in config overrides the host when a provider moves.
ENDPOINTS = {'buffer': ('https://api.bufferapp.com', '/1/updates/create.json'),
             'metricool': ('https://app.metricool.com', '/api/actions/schedule-post')}
TOKEN_ENV = {'buffer': 'NEWSREEL_BUFFER_TOKEN', 'metricool': 'NEWSREEL_METRICOOL_TOKEN'}


def settings():
    c = cfg('distribution.scheduler') or {}
    return {'enabled': bool(c.get('enabled')), 'provider': c.get('provider'),
            'dry_run': bool(c.get('dry_run', True)), 'channels': c.get('channels') or {},
            'base_url': c.get('base_url')}


def build(provider, channel_id, text, scheduled_at, media_url=None, link=None, ai_generated=True):
    """The create-post request body for one provider, without touching the network.

    The AI-generated label travels in the payload note: whether the scheduler forwards it to each
    platform's own field is the provider's behaviour, so the dry run shows it and the decision doc
    lists it as a thing to verify before relying on this path (docs/scheduler-decision.md).
    """
    if provider not in PROVIDERS:
        raise ValueError(f'provider must be one of {PROVIDERS}, got {provider!r}')
    if not channel_id:
        raise ValueError('a scheduler channel id is required (distribution.scheduler.channels.<platform>)')
    if not text or not text.strip():
        raise ValueError('empty post text')
    when = scheduled_at.isoformat() if isinstance(scheduled_at, datetime) else str(scheduled_at)
    if provider == 'buffer':
        body = {'profile_ids[]': channel_id, 'text': text, 'scheduled_at': when, 'now': False}
        body.update(_buffer_media(media_url, link, body))
    else:
        body = {'blogId': channel_id, 'text': text, 'publicationDate': when, 'autoPublish': True,
                'media': [media_url] if media_url else [], 'link': link}
    return {'provider': provider, 'channel_id': channel_id, 'scheduled_at': when,
            'ai_generated': bool(ai_generated), 'body': body}


VIDEO_EXT = ('.mp4', '.mov', '.m4v', '.webm')


def _buffer_media(media_url, link, body):
    """Buffer's media fields (#203). `media[link]` is a link card, not a picture or a video, so the file goes in
    `media[video]`, or in `media[photo]` with `media[thumbnail]`. Buffer takes a post as either a media post or a
    link card, never both: when a post has a file and a link, the file is attached and the link goes at the end of
    the text, so neither is lost."""
    out = {}
    if media_url:
        if urllib.parse.urlsplit(media_url).path.lower().endswith(VIDEO_EXT):
            out['media[video]'] = media_url
        else:
            out['media[photo]'] = media_url; out['media[thumbnail]'] = media_url
        if link and link not in body['text']:
            out['text'] = f"{body['text'].rstrip()}\n\n{link}"
    elif link:
        out['media[link]'] = link
    return out


def _http(method, url, headers, data):
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b'{}')
        except ValueError:
            return e.code, {'error': f'http_{e.code}'}


def schedule(provider, channel_id, text, scheduled_at, media_url=None, link=None, ai_generated=True,
             dry_run=None, transport=None, token=None):
    """Queue one post through the scheduler. Dry run unless config and caller both say send."""
    s = settings()
    if provider not in PROVIDERS:
        raise ValueError(f'provider must be one of {PROVIDERS}, got {provider!r}')
    req = build(provider, channel_id, text, scheduled_at, media_url, link, ai_generated)
    send = not (s['dry_run'] if dry_run is None else dry_run)
    if not send:
        return {'ok': True, 'dry_run': True, 'request': req,
                'note': 'Nothing sent. Enable distribution.scheduler and pass --send to really queue it.'}
    if not s['enabled']:
        return {'ok': False, 'dry_run': False,
                'errors': ['distribution.scheduler.enabled is false: the third-party scheduler is opt-in (#72).']}
    blocked = env.publish_blocked(f'scheduler:{provider}', dry_run=False)
    if blocked:
        return blocked
    token = token or os.environ.get(TOKEN_ENV[provider])
    if not token:
        return {'ok': False, 'dry_run': False,
                'errors': [f'No token: set {TOKEN_ENV[provider]} (from your {provider} account; never in the repository).']}
    base, path = ENDPOINTS[provider]
    url = (s['base_url'] or base).rstrip('/') + path
    headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}
    status, body = (transport or _http)('POST', url, headers, json.dumps(req['body']).encode())
    ok = 200 <= status < 300
    return {'ok': ok, 'dry_run': False, 'provider': provider, 'channel_id': channel_id,
            'scheduled_at': req['scheduled_at'], 'status': status,
            'remote_id': (body.get('id') or body.get('update_id') or body.get('postId')) if ok else None,
            **({} if ok else {'errors': [f'{provider} answered {status}: {str(body)[:300]}']})}


def plan(unit: Path, platform, scheduled_at, provider=None, dry_run=None, transport=None):
    """Queue a finished unit (Short or episode) on one platform through the scheduler."""
    s = settings()
    provider = provider or s['provider']
    if not provider:
        raise SystemExit('No scheduler provider configured (distribution.scheduler.provider: buffer or metricool).')
    d = read(unit)
    text = (d.get(platform) or {}).get('text') or d.get('caption') or d.get('title') or ''
    link = (d.get('youtube') or {}).get('url')
    media = None
    base = cfg('distribution.public_video_base') or ''
    video = (d.get('outputs') or {}).get('video')
    if base and video:
        media = base.rstrip('/') + '/' + str(video).replace('\\', '/')
    return schedule(provider, s['channels'].get(platform), text, scheduled_at, media_url=media, link=link,
                    ai_generated=bool(cfg('distribution.ai_generated', True)), dry_run=dry_run, transport=transport)


# ------------------------------------------------------------------ cost per channel
def costs_file():
    return data_dir() / 'scheduler-costs.jsonl'


def record_cost(provider, channel, month, amount, currency, posts=0, note='', path: Path | None = None):
    """One month of scheduler cost for one channel. `amount=None` records 'price to confirm',
    which is the honest state until the owner contracts a plan (docs/scheduler-decision.md)."""
    if provider not in PROVIDERS:
        raise ValueError(f'provider must be one of {PROVIDERS}, got {provider!r}')
    row = {'provider': provider, 'channel': channel, 'month': month, 'amount': amount,
           'currency': currency, 'posts': int(posts), 'note': note,
           'recorded_at': datetime.now(timezone.utc).isoformat(timespec='seconds')}
    f = path or costs_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open('a', encoding='utf-8') as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + '\n')
    return row


def cost_report(path: Path | None = None):
    f = path or costs_file()
    rows = [json.loads(ln) for ln in f.read_text(encoding='utf-8').splitlines() if ln.strip()] if f.exists() else []
    by = {}
    for r in rows:  # last record per (provider, channel, month) wins: a corrected invoice replaces the estimate
        by[(r['provider'], r['channel'], r['month'])] = r
    out = []
    for (provider, channel, month), r in sorted(by.items()):
        per_post = (r['amount'] / r['posts']) if r.get('amount') is not None and r.get('posts') else None
        out.append({**r, 'cost_per_post': round(per_post, 4) if per_post is not None else None,
                    'price_status': 'recorded' if r.get('amount') is not None else 'to confirm at contracting'})
    totals = {}
    for r in out:
        if r.get('amount') is not None:
            k = (r['provider'], r['month'], r['currency'])
            totals[k] = round(totals.get(k, 0) + r['amount'], 2)
    return {'channels': out, 'totals': [{'provider': p, 'month': m, 'currency': c, 'amount': a}
                                        for (p, m, c), a in sorted(totals.items())],
            'note': 'Compare with the own-API path (no per-channel fee; engineering and app approvals instead) '
                    'in docs/scheduler-decision.md before renewing.'}
