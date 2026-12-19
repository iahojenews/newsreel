"""Publishing queue: scheduled jobs, retry only for temporary errors, never publishing the same video twice.

A job is one unit on one platform (`youtube` or `tiktok`), kept in data/publish-queue.json:

    PENDING ──run──► RUNNING ──ok──► PUBLISHED
       ▲                │ temporary error (quota, rate limit, 5xx, network)
       └──── RETRY ◄────┘ (backoff 5, 15, 45 min ... up to 6 h; at most `max_attempts`)
                        │ account must be connected again ──► RETRY every hour, `needs: reconnect`, shown in queue-status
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
keeps two workers from running at once; the system releases it when a worker dies, so a crash or a shutdown
mid-upload does not stop later runs (#198). Every change to the queue file (add, cancel, resolve and each
step of the worker) is a short read-modify-write under a second lock (`publish-queue.write.lock`), and
the worker re-reads the file and changes only its own job by id, so a job queued, cancelled or resolved
from the app while an upload runs is kept (#199). Publishing still needs the owner's authorization (SKILL.md
rule 6); queueing a job is that authorization for that unit and platform.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .util import ROOT, data_dir, read, write

STATES = ('PENDING', 'RUNNING', 'RETRY', 'PUBLISHED', 'FAILED', 'NEEDS_CHECK', 'CANCELLED')
PLATFORMS = ('youtube', 'tiktok', 'threads', 'instagram', 'facebook', 'bluesky', 'x', 'linkedin')
BACKOFF_MIN = (5, 15, 45, 135, 360)
MAX_ATTEMPTS = 5
RECONNECT_WAIT_MIN = 60  # a job waiting for the owner to connect an account again is tried once an hour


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


WRITE_LOCK_WAIT = 30    # seconds a writer waits for another one's read-modify-write
WRITE_LOCK_STALE = 120  # a write lock older than this was left by a process that died mid-write


@contextmanager
def editing():
    """The queue, loaded under the write lock and saved when the block ends without an error.

    Keep the block short (no platform calls inside): every writer, the app included, waits for it."""
    path = data_dir() / 'publish-queue.write.lock'; path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + WRITE_LOCK_WAIT
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY); break
        except FileExistsError:
            try:
                if time.time() - path.stat().st_mtime > WRITE_LOCK_STALE:
                    path.unlink(missing_ok=True); continue
            except OSError:
                continue  # removed between the open and the stat: try again
            if time.monotonic() > deadline:
                raise SystemExit(f'The publishing queue is busy ({path}). Try again in a moment.') from None
            time.sleep(0.05)
    try:
        os.write(fd, str(os.getpid()).encode())
        q = load()
        yield q
        save(q)
    finally:
        os.close(fd); path.unlink(missing_ok=True)


def _update(jid, change):
    """Re-reads the queue and applies `change(job)` to the job with this id only; returns a copy of it (None if gone)."""
    with editing() as q:
        job = next((j for j in q['jobs'] if j['id'] == jid), None)
        if job is not None:
            change(job)
        return dict(job) if job is not None else None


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
    now = now or _now(); jid = job_id(platform, unit)
    pid = published_id(platform, unit)
    with editing() as q:
        job = next((j for j in q['jobs'] if j['id'] == jid), None)
        if job and job['state'] not in ('CANCELLED', 'FAILED'):
            return {'action': 'exists', **job}
        new = {'id': jid, 'platform': platform, 'unit': rel(unit), 'privacy': privacy, 'not_before': (at or now).isoformat(),
               'state': 'PUBLISHED' if pid else 'PENDING', 'attempts': 0, 'created_at': now.isoformat(), 'history': [],
               'result': {'id': pid, 'note': 'already published before queueing'} if pid else None, 'next_attempt_at': None, 'last_error': None}
        q['jobs'] = [j for j in q['jobs'] if j['id'] != jid] + [new]
    return {'action': 'added' if not job else 're-added', **new}


def unit_path(job):
    p = Path(job['unit'])
    return p if p.is_absolute() else ROOT / p


def classify(result: dict):
    """('published' | 'temporary' | 'permanent' | 'duplicate' | 'unknown' | 'reconnect', reason).

    Temporary means the platform refused the request and said why (quota, rate limit, 5xx): nothing was
    posted, so trying again later is safe. An exception in the middle of a call is 'unknown'."""
    if result.get('ok') and not result.get('dry_run'):
        return 'published', ''
    stage = result.get('stage', '')
    err = result.get('error') or {}
    if stage == 'exception':
        return 'unknown', f'{err.get("code")}: {err.get("hint", "")} (the call may have reached the platform)'
    if stage == 'upload_unknown':
        return 'unknown', f'{err.get("reason") or err.get("code")}: {err.get("hint", "")}'
    if result.get('needs') == 'reconnect':
        return 'reconnect', err.get('hint', '') if isinstance(err, dict) else str(err)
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
        return youtube_api.publish(unit, privacy, dry_run=False, interactive=False)  # never a browser sign-in here (#200)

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
    """Keeps two queue workers from running at once (#198).

    The lock is an OS lock on `publish-queue.lock` (`fcntl.flock` / `msvcrt.locking`), so the system releases
    it when the worker dies: a computer shut down or put to sleep mid-upload, a killed process or a crash
    no longer leaves a lock that stops every later run. The file stays and holds the last worker's PID;
    `took_over` is true when the previous worker left without cleaning up (its RUNNING jobs go to NEEDS_CHECK)."""

    def __init__(self, path: Path):
        self.path = path; self.took_over = False; self.fd = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR)
        try:
            _os_lock(fd)
        except OSError:
            os.close(fd)
            age = _now().timestamp() - self.path.stat().st_mtime
            raise SystemExit(f'Another queue worker is running ({self.path}, started {age / 60:.0f} min ago).') from None
        self.fd = fd
        self.took_over = bool(os.read(fd, 64).strip())  # a clean exit empties the file: a PID left here means a worker died
        os.lseek(fd, 0, os.SEEK_SET); os.ftruncate(fd, 0); os.write(fd, str(os.getpid()).encode())
        return self

    def __exit__(self, *exc):
        try:
            os.ftruncate(self.fd, 0); _os_unlock(self.fd)
        finally:
            os.close(self.fd)


if os.name == 'nt':
    import msvcrt

    def _os_lock(fd):
        os.lseek(fd, 1 << 30, os.SEEK_SET)  # lock one byte far past the PID, so the PID can still be written
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        finally:
            os.lseek(fd, 0, os.SEEK_SET)

    def _os_unlock(fd):
        os.lseek(fd, 1 << 30, os.SEEK_SET)
        try:
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        finally:
            os.lseek(fd, 0, os.SEEK_SET)
else:
    import fcntl

    def _os_lock(fd):
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _os_unlock(fd):
        fcntl.flock(fd, fcntl.LOCK_UN)


def _event(job, now, what, detail=''):
    job['history'].append({'at': now.isoformat(), 'event': what, **({'detail': detail} if detail else {})})


def _due(job, now):
    return (job['state'] in ('PENDING', 'RETRY') and _ts(job['not_before']) <= now
            and (not job.get('next_attempt_at') or _ts(job['next_attempt_at']) <= now))


def _settle(job, now, result, unit):
    """Applies a publisher's answer to the job (already re-read from the file)."""
    kind, why = classify(result)
    job.pop('needs', None)
    after = published_id(job['platform'], unit) if unit.exists() else None
    if kind == 'reconnect':  # waits for the owner without using up its attempts; shown in queue-status
        job['attempts'] -= 1
        job.update(state='RETRY', needs='reconnect', last_error=why, next_attempt_at=(now + timedelta(minutes=RECONNECT_WAIT_MIN)).isoformat())
    elif kind == 'unknown' or (kind not in ('published', 'duplicate') and after and result.get('status') != 'FAILED'):
        job.update(state='NEEDS_CHECK', last_error=why or f'the platform has id {after} but did not confirm the post')
    elif kind in ('published', 'duplicate'):
        job.update(state='PUBLISHED', result={'id': after or result.get('video_id') or result.get('publish_id'), 'url': result.get('url')}, last_error=None)
    elif kind == 'temporary' and job['attempts'] < MAX_ATTEMPTS:
        wait = BACKOFF_MIN[min(job['attempts'] - 1, len(BACKOFF_MIN) - 1)]
        job.update(state='RETRY', last_error=why, next_attempt_at=(now + timedelta(minutes=wait)).isoformat())
    else:
        job.update(state='FAILED', last_error=why if kind == 'permanent' else f'gave up after {job["attempts"]} attempts: {why}')
    _event(job, now, job['state'].lower(), job.get('last_error') or '')


def run(now=None, publishers=None, max_jobs: int | None = None, dry_run=False):
    """Publishes the due jobs, one at a time.

    The queue file is never held across a platform call: each step re-reads it under the write lock and
    changes only the job being worked on, so jobs added, cancelled or resolved meanwhile are kept (#199)."""
    now = now or _now(); publishers = publishers or default_publishers(); done = []
    with Lock(data_dir() / 'publish-queue.lock') as lock:
        with editing() as q:
            for job in q['jobs']:
                if job['state'] == 'RUNNING':  # a previous worker died mid-call: the upload may have happened
                    job['state'] = 'NEEDS_CHECK'; _event(job, now, 'needs_check', 'worker stopped during the call; check the platform before resolving')
            due = sorted((j for j in q['jobs'] if _due(j, now)), key=lambda j: j['not_before'])
        for picked in due[:max_jobs] if max_jobs else due:
            jid = picked['id']; unit = unit_path(picked)
            if dry_run:
                if unit.exists() and published_id(picked['platform'], unit):
                    done.append({'id': jid, 'state': 'PUBLISHED', 'note': 'already in the manifest; would not be called'})
                else:
                    done.append({'id': jid, 'would_publish': picked['unit'], 'platform': picked['platform']})
                continue
            step = {}

            def claim(job):
                if not _due(job, now):  # cancelled, resolved or rescheduled from the app since the run began
                    step['skip'] = True; return
                pid = published_id(job['platform'], unit) if unit.exists() else None
                if pid:
                    job.update(state='PUBLISHED', result={'id': pid, 'note': 'found in the manifest; not called again'})
                    _event(job, now, 'already_published'); step['published'] = True; return
                job['state'] = 'RUNNING'; job['attempts'] += 1; _event(job, now, 'start', f'attempt {job["attempts"]}')
            job = _update(jid, claim)
            if job is None or step.get('skip'):
                continue
            if step.get('published'):
                done.append({'id': jid, 'state': 'PUBLISHED'}); continue
            try:
                result = publishers[job['platform']](unit, job.get('privacy'))
            except Exception as e:  # noqa: BLE001 - the call may have reached the platform: a person checks
                result = {'ok': False, 'stage': 'exception', 'error': {'code': type(e).__name__, 'hint': str(e)[:200]}}
            job = _update(jid, lambda j: _settle(j, now, result, unit))
            if job is not None:
                done.append({'id': jid, 'platform': job['platform'], 'unit': job['unit'], 'state': job['state'], 'error': job.get('last_error')})
    r = {'ok': not any(d.get('state') in ('FAILED', 'NEEDS_CHECK') for d in done), 'processed': done, 'dry_run': dry_run}
    if lock.took_over:
        r['note'] = 'the previous queue worker stopped without finishing; its lock was taken over'
    return r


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
            'attention': [{k: j.get(k) for k in ('id', 'platform', 'unit', 'state', 'needs', 'last_error')} for j in q['jobs']
                          if j['state'] in ('FAILED', 'NEEDS_CHECK') or j.get('needs')],
            'next': sorted(({k: j.get(k) for k in ('id', 'platform', 'unit', 'state', 'not_before', 'next_attempt_at')} for j in q['jobs']
                            if j['state'] in ('PENDING', 'RETRY')), key=lambda j: j.get('next_attempt_at') or j['not_before'])}


def _find(q, jid):
    job = next((j for j in q['jobs'] if j['id'] == jid), None)
    if not job:
        raise SystemExit(f'No job {jid}')
    return job


def cancel(jid, now=None):
    with editing() as q:
        job = _find(q, jid)
        if job['state'] in ('PUBLISHED', 'RUNNING'):
            raise SystemExit(f'{jid} is {job["state"]}; it cannot be cancelled.')
        job['state'] = 'CANCELLED'; _event(job, now or _now(), 'cancelled')
    return job


def resolve(jid, published: str | None, now=None):
    """After a person checked the platform: the video exists (its id) or it does not (back to PENDING)."""
    with editing() as q:
        job = _find(q, jid)
        if job['state'] != 'NEEDS_CHECK':
            raise SystemExit(f'{jid} is {job["state"]}; only NEEDS_CHECK is resolved by hand.')
        if published:
            job.update(state='PUBLISHED', result={'id': published, 'note': 'confirmed by a person'})
            _event(job, now or _now(), 'resolved_published', published)
        else:
            job.update(state='PENDING', next_attempt_at=None); _event(job, now or _now(), 'resolved_not_published')
    return job
