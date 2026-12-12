"""Publishing queue: scheduled jobs, retry only for temporary errors, never publishing the same video twice.

A job is one unit on one platform (`youtube` or `tiktok`), kept in data/publish-queue.json:

    PENDING ──run──► RUNNING ──ok──► PUBLISHED
       ▲                │ temporary error (quota, rate limit, 5xx, network)
       └──── RETRY ◄────┘ (backoff 5, 15, 45 min ... up to 6 h; at most `max_attempts`)
                        │ permanent error (validation, auth, rejected field) ──► FAILED
    RUNNING found by a later run (the worker died mid-call), an exception during the call, or a post the
    platform received but did not confirm ──► NEEDS_CHECK (a person looks in Studio / TikTok)

Idempotence, in three layers:
1. the job id is derived from (platform, unit), so adding the same unit twice returns the same job;
2. before every call the worker re-reads the manifest: a unit that already has its platform id
   (`youtube.video_id`, `tiktok.publish_id`) is marked PUBLISHED without calling the platform;
3. a job left RUNNING is never retried automatically, because the upload may have gone through:
   `newsreel queue-resolve <id> --published <video id>` or `--not-published` after checking.

The publishers themselves still validate (`validate --release`) and refuse duplicates. A file lock
keeps two workers from running at once. Publishing still needs the owner's authorization (SKILL.md
rule 6); queueing a job is that authorization for that unit and platform.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .util import ROOT, data_dir, read, write

STATES = ('PENDING', 'RUNNING', 'RETRY', 'PUBLISHED', 'FAILED', 'NEEDS_CHECK', 'CANCELLED')
PLATFORMS = ('youtube', 'tiktok', 'threads', 'instagram', 'facebook', 'bluesky', 'x', 'linkedin')
BACKOFF_MIN = (5, 15, 45, 135, 360)
MAX_ATTEMPTS = 5


def _now():
    return datetime.now(timezone.utc)


def _ts(s):
    t = datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def qfile():
    return data_dir() / 'publish-queue.json'


def load():
    f = qfile()
    return read(f) if f.exists() else {'jobs': []}


def save(q):
    f = qfile(); tmp = f.with_suffix('.tmp'); write(tmp, q); tmp.replace(f)


def rel(unit: Path):
    unit = Path(unit).resolve()
    try:
        return unit.relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return unit.as_posix()


def job_id(platform, unit):
    return hashlib.sha256(f'{platform}:{rel(unit)}'.encode()).hexdigest()[:12]


def published_id(platform, unit: Path):
    d = read(unit)
    if platform == 'youtube':
        return (d.get('youtube') or {}).get('video_id')
    if platform != 'tiktok':
        return (d.get(platform) or {}).get('post_id')
    t = d.get('tiktok') or {}
    return t.get('publish_id') if t.get('status') != 'FAILED' else None  # TikTok refused it: not on the channel


def add(unit: Path, platform: str, at: datetime | None = None, privacy: str | None = None, now=None):
    if platform not in PLATFORMS:
        raise SystemExit(f'platform must be one of {PLATFORMS}')
    unit = Path(unit).resolve()
    if not unit.exists():
        raise SystemExit(f'{unit} not found')
    now = now or _now(); q = load(); jid = job_id(platform, unit)
    job = next((j for j in q['jobs'] if j['id'] == jid), None)
    if job and job['state'] not in ('CANCELLED', 'FAILED'):
        return {'action': 'exists', **job}
    pid = published_id(platform, unit)
    new = {'id': jid, 'platform': platform, 'unit': rel(unit), 'privacy': privacy, 'not_before': (at or now).isoformat(),
           'state': 'PUBLISHED' if pid else 'PENDING', 'attempts': 0, 'created_at': now.isoformat(), 'history': [],
           'result': {'id': pid, 'note': 'already published before queueing'} if pid else None, 'next_attempt_at': None, 'last_error': None}
    q['jobs'] = [j for j in q['jobs'] if j['id'] != jid] + [new]; save(q)
    return {'action': 'added' if not job else 're-added', **new}


def unit_path(job):
    p = Path(job['unit'])
    return p if p.is_absolute() else ROOT / p


def classify(result: dict):
    """('published' | 'temporary' | 'permanent' | 'duplicate' | 'unknown', reason).

    Temporary means the platform refused the request and said why (quota, rate limit, 5xx): nothing was
    posted, so trying again later is safe. An exception in the middle of a call is 'unknown'."""
    if result.get('ok') and not result.get('dry_run'):
        return 'published', ''
    stage = result.get('stage', '')
    err = result.get('error') or {}
    if stage == 'exception':
        return 'unknown', f'{err.get("code")}: {err.get("hint", "")} (the call may have reached the platform)'
    if stage == 'duplicate':
        return 'duplicate', '; '.join(map(str, result.get('errors') or []))
    if stage in ('validate --release', 'environment'):
        return 'permanent', f'{stage}: ' + '; '.join(str(e.get('message', e)) if isinstance(e, dict) else str(e) for e in (result.get('errors') or []))[:300]
    if isinstance(err, dict) and err.get('retry_later'):
        return 'temporary', f'{err.get("reason") or err.get("code")}: {err.get("hint", "")}'
    if result.get('status') == 'FAILED':
        return 'permanent', f'platform rejected the post: {result.get("fail_reason")}'
    return 'permanent', json.dumps(err or result, ensure_ascii=False)[:300]


def default_publishers():
    def yt(unit, privacy):
        from . import youtube_api
        return youtube_api.publish(unit, privacy, dry_run=False)

    def tt(unit, privacy):
        from . import tiktok_api
        return tiktok_api.publish(unit, privacy, dry_run=False)
    def social(name):
        def go(unit, privacy):
            from . import social as s
            return s.publish(name, unit, dry_run=False)
        return go
    from .social import PLATFORMS as SOCIAL
    return {'youtube': yt, 'tiktok': tt, **{n: social(n) for n in SOCIAL}}


class Lock:
    def __init__(self, path: Path):
        self.path = path

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            age = _now().timestamp() - self.path.stat().st_mtime
            raise SystemExit(f'Another queue worker is running ({self.path}, {age / 60:.0f} min old). If it died, delete the lock file.') from None
        os.write(self.fd, str(os.getpid()).encode()); return self

    def __exit__(self, *exc):
        os.close(self.fd); self.path.unlink(missing_ok=True)


def _event(job, now, what, detail=''):
    job['history'].append({'at': now.isoformat(), 'event': what, **({'detail': detail} if detail else {})})


def run(now=None, publishers=None, max_jobs: int | None = None, dry_run=False):
    now = now or _now(); publishers = publishers or default_publishers(); done = []
    with Lock(data_dir() / 'publish-queue.lock'):
        q = load()
        for job in q['jobs']:
            if job['state'] == 'RUNNING':  # a previous worker died mid-call: the upload may have happened
                job['state'] = 'NEEDS_CHECK'; _event(job, now, 'needs_check', 'worker stopped during the call; check the platform before resolving')
        save(q)
        due = [j for j in q['jobs'] if j['state'] in ('PENDING', 'RETRY') and _ts(j['not_before']) <= now
               and (not j.get('next_attempt_at') or _ts(j['next_attempt_at']) <= now)]
        due.sort(key=lambda j: j['not_before'])
        for job in due[:max_jobs] if max_jobs else due:
            unit = unit_path(job)
            pid = published_id(job['platform'], unit) if unit.exists() else None
            if pid:
                job.update(state='PUBLISHED', result={'id': pid, 'note': 'found in the manifest; not called again'})
                _event(job, now, 'already_published'); done.append({'id': job['id'], 'state': 'PUBLISHED'}); save(q); continue
            if dry_run:
                done.append({'id': job['id'], 'would_publish': job['unit'], 'platform': job['platform']}); continue
            job['state'] = 'RUNNING'; job['attempts'] += 1; _event(job, now, 'start', f'attempt {job["attempts"]}'); save(q)
            try:
                result = publishers[job['platform']](unit, job.get('privacy'))
            except Exception as e:  # noqa: BLE001 - the call may have reached the platform: a person checks
                result = {'ok': False, 'stage': 'exception', 'error': {'code': type(e).__name__, 'hint': str(e)[:200]}}
            kind, why = classify(result)
            after = published_id(job['platform'], unit)
            if kind == 'unknown' or (kind not in ('published', 'duplicate') and after and result.get('status') != 'FAILED'):
                job.update(state='NEEDS_CHECK', last_error=why or f'the platform has id {after} but did not confirm the post')
            elif kind in ('published', 'duplicate'):
                pid = published_id(job['platform'], unit)
                job.update(state='PUBLISHED', result={'id': pid or result.get('video_id') or result.get('publish_id'), 'url': result.get('url')}, last_error=None)
            elif kind == 'temporary' and job['attempts'] < MAX_ATTEMPTS:
                wait = BACKOFF_MIN[min(job['attempts'] - 1, len(BACKOFF_MIN) - 1)]
                job.update(state='RETRY', last_error=why, next_attempt_at=(now + timedelta(minutes=wait)).isoformat())
            else:
                job.update(state='FAILED', last_error=why if kind == 'permanent' else f'gave up after {job["attempts"]} attempts: {why}')
            _event(job, now, job['state'].lower(), job.get('last_error') or ''); save(q)
            done.append({'id': job['id'], 'platform': job['platform'], 'unit': job['unit'], 'state': job['state'], 'error': job.get('last_error')})
    return {'ok': not any(d.get('state') in ('FAILED', 'NEEDS_CHECK') for d in done), 'processed': done, 'dry_run': dry_run}


def slot_times(platform, day, tz):
    from zoneinfo import ZoneInfo
    from .util import cfg
    slots = cfg(f'platforms.{platform}.slots') or cfg('schedule.publish_shorts_at') or []
    out = []
    for hhmm in slots:
        h, m = map(int, str(hhmm).split(':'))
        out.append(datetime(day.year, day.month, day.day, h, m, tzinfo=ZoneInfo(tz)).astimezone(timezone.utc))
    return sorted(out)


def plan(unit: Path, platforms=None, now=None, index: int | None = None):
    """Queues a Short on every platform this channel publishes to through the API, each at its own slot (#99).

    `platforms.<name>.enabled` picks the platforms and `platforms.<name>.slots` the times (HH:MM in the
    channel's time zone; the Shorts times of `schedule` when a platform has none). The n-th Short of
    the day (`index`, from the unit's position in the episode) takes the n-th slot; a slot already past
    today moves to the next day. Queueing is the owner's authorization for that unit and platform."""
    from .social import enabled
    from .util import cfg
    now = now or _now(); tz = cfg('channel.timezone') or 'UTC'
    names = platforms or (['tiktok'] if cfg('platforms.tiktok.enabled') and cfg('platforms.tiktok.publish_via') == 'api' else []) + enabled()
    if index is None:
        try:
            d = read(Path(unit)); ep = read((Path(unit).parent / d['parent']).resolve()) if d.get('parent') else {}
            slugs = [s.get('slug') for s in ep.get('shorts', []) if isinstance(s, dict)]
            index = slugs.index(d.get('slug')) if d.get('slug') in slugs else 0
        except (OSError, ValueError, KeyError):
            index = 0
    from zoneinfo import ZoneInfo
    today = now.astimezone(ZoneInfo(tz)).date(); out = []
    for name in names:
        times = slot_times(name, today, tz)
        at = times[index % len(times)] if times else now
        if at < now:
            at += timedelta(days=1)
        out.append(add(unit, name, at=at, now=now))
    return {'unit': rel(unit), 'jobs': [{k: j[k] for k in ('action', 'id', 'platform', 'not_before', 'state')} for j in out]}


def status():
    q = load()
    counts = {s: sum(1 for j in q['jobs'] if j['state'] == s) for s in STATES}
    return {'counts': {k: v for k, v in counts.items() if v},
            'attention': [{k: j.get(k) for k in ('id', 'platform', 'unit', 'state', 'last_error')} for j in q['jobs'] if j['state'] in ('FAILED', 'NEEDS_CHECK')],
            'next': sorted(({k: j.get(k) for k in ('id', 'platform', 'unit', 'state', 'not_before', 'next_attempt_at')} for j in q['jobs']
                            if j['state'] in ('PENDING', 'RETRY')), key=lambda j: j.get('next_attempt_at') or j['not_before'])}


def _find(q, jid):
    job = next((j for j in q['jobs'] if j['id'] == jid), None)
    if not job:
        raise SystemExit(f'No job {jid}')
    return job


def cancel(jid, now=None):
    q = load(); job = _find(q, jid)
    if job['state'] in ('PUBLISHED', 'RUNNING'):
        raise SystemExit(f'{jid} is {job["state"]}; it cannot be cancelled.')
    job['state'] = 'CANCELLED'; _event(job, now or _now(), 'cancelled'); save(q); return job


def resolve(jid, published: str | None, now=None):
    """After a person checked the platform: the video exists (its id) or it does not (back to PENDING)."""
    q = load(); job = _find(q, jid)
    if job['state'] != 'NEEDS_CHECK':
        raise SystemExit(f'{jid} is {job["state"]}; only NEEDS_CHECK is resolved by hand.')
    if published:
        job.update(state='PUBLISHED', result={'id': published, 'note': 'confirmed by a person'})
        _event(job, now or _now(), 'resolved_published', published)
    else:
        job.update(state='PENDING', next_attempt_at=None); _event(job, now or _now(), 'resolved_not_published')
    save(q); return job
