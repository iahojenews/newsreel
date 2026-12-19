import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from newsreel import pubqueue as q

T0 = datetime(2026, 12, 12, 23, 0, tzinfo=timezone.utc)


class Queue(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.root = Path(self.t.name)
        (self.root / 'data').mkdir()
        self.unit = self.root / 'episodes' / '2026-12-12' / 'shorts' / 'a' / 'short.json'
        self.unit.parent.mkdir(parents=True); self.unit.write_text('{}')
        for p in (mock.patch.object(q, 'ROOT', self.root), mock.patch.object(q, 'data_dir', lambda: self.root / 'data')):
            p.start(); self.addCleanup(p.stop)
        self.calls = []

    def tearDown(self):
        self.t.cleanup()

    def publisher(self, *results, write_id=None):
        results = list(results)

        def call(unit, privacy):
            self.calls.append(unit)
            r = results.pop(0)
            if isinstance(r, Exception):
                raise r
            if r.get('ok') and write_id:
                unit.write_text(json.dumps({'youtube': {'video_id': write_id}}))
            return r
        return {'youtube': call, 'tiktok': call}

    def job(self):
        return q.load()['jobs'][0]

    def test_add_is_idempotent(self):
        a = q.add(self.unit, 'youtube', now=T0); b = q.add(self.unit, 'youtube', now=T0)
        self.assertEqual(a['action'], 'added'); self.assertEqual(b['action'], 'exists'); self.assertEqual(a['id'], b['id'])
        self.assertEqual(len(q.load()['jobs']), 1)
        self.assertNotEqual(a['id'], q.add(self.unit, 'tiktok', now=T0)['id'])

    def test_add_already_published_never_calls(self):
        self.unit.write_text(json.dumps({'youtube': {'video_id': 'abc'}}))
        self.assertEqual(q.add(self.unit, 'youtube', now=T0)['state'], 'PUBLISHED')
        q.run(now=T0, publishers=self.publisher())
        self.assertEqual(self.calls, [])

    def test_publish_then_never_again(self):
        q.add(self.unit, 'youtube', now=T0)
        r = q.run(now=T0, publishers=self.publisher({'ok': True, 'video_id': 'v1'}, write_id='v1'))
        self.assertTrue(r['ok']); self.assertEqual(self.job()['state'], 'PUBLISHED'); self.assertEqual(self.job()['result']['id'], 'v1')
        q.run(now=T0 + timedelta(hours=1), publishers=self.publisher())
        self.assertEqual(len(self.calls), 1)

    def test_scheduled_job_waits(self):
        q.add(self.unit, 'youtube', at=T0 + timedelta(hours=2), now=T0)
        q.run(now=T0, publishers=self.publisher())
        self.assertEqual(self.calls, []); self.assertEqual(self.job()['state'], 'PENDING')

    def test_temporary_error_retries_with_backoff(self):
        q.add(self.unit, 'youtube', now=T0)
        quota = {'ok': False, 'stage': 'upload', 'error': {'reason': 'quotaExceeded', 'retry_later': True, 'hint': 'tomorrow'}}
        q.run(now=T0, publishers=self.publisher(quota))
        j = self.job(); self.assertEqual(j['state'], 'RETRY'); self.assertEqual(j['attempts'], 1)
        q.run(now=T0 + timedelta(minutes=1), publishers=self.publisher())  # backoff not over
        self.assertEqual(len(self.calls), 1)
        q.run(now=T0 + timedelta(minutes=6), publishers=self.publisher({'ok': True}, write_id='v2'))
        self.assertEqual(self.job()['state'], 'PUBLISHED'); self.assertEqual(len(self.calls), 2)

    def test_gives_up_after_max_attempts(self):
        q.add(self.unit, 'tiktok', now=T0)
        busy = {'ok': False, 'stage': 'tiktok', 'error': {'code': 'rate_limit_exceeded', 'retry_later': True}}
        now = T0
        for _ in range(q.MAX_ATTEMPTS):
            q.run(now=now, publishers=self.publisher(busy)); now += timedelta(hours=7)
        self.assertEqual(self.job()['state'], 'FAILED'); self.assertIn('gave up', self.job()['last_error'])
        self.assertEqual(len(self.calls), q.MAX_ATTEMPTS)

    def test_permanent_error_fails_at_once(self):
        q.add(self.unit, 'youtube', now=T0)
        bad = {'ok': False, 'stage': 'validate --release', 'errors': ['missing title']}
        r = q.run(now=T0, publishers=self.publisher(bad))
        self.assertFalse(r['ok']); self.assertEqual(self.job()['state'], 'FAILED'); self.assertEqual(self.job()['attempts'], 1)
        q.run(now=T0 + timedelta(days=1), publishers=self.publisher())
        self.assertEqual(len(self.calls), 1)

    def test_exception_goes_to_a_person(self):
        q.add(self.unit, 'youtube', now=T0)
        q.run(now=T0, publishers=self.publisher(ConnectionResetError('reset')))
        self.assertEqual(self.job()['state'], 'NEEDS_CHECK')
        q.run(now=T0 + timedelta(hours=1), publishers=self.publisher())
        self.assertEqual(len(self.calls), 1)

    def test_unconfirmed_tiktok_post_goes_to_a_person(self):
        q.add(self.unit, 'tiktok', now=T0)

        def tt(unit, privacy):
            unit.write_text(json.dumps({'tiktok': {'publish_id': 'p1', 'status': 'PROCESSING_UPLOAD'}}))
            return {'ok': False, 'publish_id': 'p1', 'status': 'PROCESSING_UPLOAD'}
        q.run(now=T0, publishers={'tiktok': tt})
        self.assertEqual(self.job()['state'], 'NEEDS_CHECK')

    def test_running_left_by_dead_worker_is_not_retried(self):
        q.add(self.unit, 'youtube', now=T0)
        data = q.load(); data['jobs'][0]['state'] = 'RUNNING'; q.save(data)
        q.run(now=T0, publishers=self.publisher())
        self.assertEqual(self.job()['state'], 'NEEDS_CHECK'); self.assertEqual(self.calls, [])
        self.assertEqual(q.status()['attention'][0]['state'], 'NEEDS_CHECK')

    def test_resolve(self):
        q.add(self.unit, 'youtube', now=T0)
        q.run(now=T0, publishers=self.publisher(TimeoutError()))
        jid = self.job()['id']
        q.resolve(jid, None, now=T0)
        self.assertEqual(self.job()['state'], 'PENDING')
        q.run(now=T0, publishers=self.publisher(TimeoutError()))
        q.resolve(jid, 'seen-in-studio', now=T0)
        self.assertEqual(self.job()['state'], 'PUBLISHED'); self.assertEqual(self.job()['result']['id'], 'seen-in-studio')
        with self.assertRaises(SystemExit):
            q.cancel(jid)

    def test_manifest_id_found_before_call(self):
        q.add(self.unit, 'youtube', now=T0)
        self.unit.write_text(json.dumps({'youtube': {'video_id': 'manual'}}))  # published by hand meanwhile
        q.run(now=T0, publishers=self.publisher())
        self.assertEqual(self.calls, []); self.assertEqual(self.job()['state'], 'PUBLISHED')

    def test_lock_blocks_a_second_worker(self):
        with q.Lock(self.root / 'data' / 'publish-queue.lock'):
            with self.assertRaises(SystemExit):
                q.run(now=T0, publishers=self.publisher())

    def test_lock_left_by_a_dead_worker_is_taken_over(self):  # #198
        q.add(self.unit, 'youtube', now=T0)
        jobs = q.load(); jobs['jobs'][0]['state'] = 'RUNNING'; q.save(jobs)  # the worker died mid-upload
        lock = self.root / 'data' / 'publish-queue.lock'; lock.write_text('999999')
        r = q.run(now=T0, publishers=self.publisher())
        self.assertEqual(self.calls, []); self.assertEqual(self.job()['state'], 'NEEDS_CHECK')
        self.assertIn('taken over', r['note'])
        self.assertEqual(lock.read_text(), '')  # a clean exit leaves no PID behind
        r = q.run(now=T0, publishers=self.publisher())
        self.assertNotIn('note', r)

    def test_dry_run_calls_nothing(self):
        q.add(self.unit, 'youtube', now=T0)
        r = q.run(now=T0, publishers=self.publisher(), dry_run=True)
        self.assertEqual(self.calls, []); self.assertEqual(r['processed'][0]['platform'], 'youtube')
        self.assertEqual(self.job()['state'], 'PENDING')

    def test_jobs_added_during_a_run_are_kept(self):  # #199
        other = self.root / 'episodes' / '2026-12-12' / 'shorts' / 'b' / 'short.json'
        other.parent.mkdir(parents=True); other.write_text('{}')
        q.add(self.unit, 'youtube', now=T0)

        def slow_upload(unit, privacy):
            q.add(other, 'youtube', at=T0 + timedelta(hours=3), now=T0)  # queued from the app meanwhile
            unit.write_text(json.dumps({'youtube': {'video_id': 'v1'}}))
            return {'ok': True, 'video_id': 'v1'}
        q.run(now=T0, publishers={'youtube': slow_upload})
        jobs = {j['unit'].split('/')[-2]: j for j in q.load()['jobs']}
        self.assertEqual(sorted(jobs), ['a', 'b'])
        self.assertEqual(jobs['a']['state'], 'PUBLISHED'); self.assertEqual(jobs['b']['state'], 'PENDING')

    def test_cancel_during_a_run_is_kept_and_not_published(self):  # #199
        other = self.root / 'episodes' / '2026-12-12' / 'shorts' / 'b' / 'short.json'
        other.parent.mkdir(parents=True); other.write_text('{}')
        q.add(self.unit, 'youtube', now=T0); second = q.add(other, 'youtube', now=T0 + timedelta(seconds=1))
        calls = []

        def upload(unit, privacy):
            calls.append(unit.parent.name)
            if len(calls) == 1:
                q.cancel(second['id'], now=T0)  # the owner cancels the next one while the first uploads
            return {'ok': True}
        q.run(now=T0 + timedelta(minutes=1), publishers={'youtube': upload})
        self.assertEqual(calls, ['a'])
        self.assertEqual(next(j for j in q.load()['jobs'] if j['id'] == second['id'])['state'], 'CANCELLED')

    def test_stale_write_lock_is_cleared(self):  # #199
        lock = self.root / 'data' / 'publish-queue.write.lock'; lock.write_text('1')
        old = T0.timestamp() - 3600
        import os
        os.utime(lock, (old, old))
        q.add(self.unit, 'youtube', now=T0)
        self.assertEqual(len(q.load()['jobs']), 1); self.assertFalse(lock.exists())

    def test_busy_write_lock_times_out(self):  # #199
        (self.root / 'data' / 'publish-queue.write.lock').write_text('1')
        with mock.patch.object(q, 'WRITE_LOCK_WAIT', 0.1), self.assertRaises(SystemExit):
            q.add(self.unit, 'youtube', now=T0)

    def test_classify(self):
        self.assertEqual(q.classify({'ok': True})[0], 'published')
        self.assertEqual(q.classify({'ok': True, 'dry_run': True})[0], 'permanent')
        self.assertEqual(q.classify({'ok': False, 'stage': 'duplicate', 'errors': ['x']})[0], 'duplicate')
        self.assertEqual(q.classify({'ok': False, 'stage': 'environment', 'errors': ['staging']})[0], 'permanent')
        self.assertEqual(q.classify({'ok': False, 'stage': 'upload', 'error': {'reason': 'forbidden', 'retry_later': False}})[0], 'permanent')


if __name__ == '__main__':
    unittest.main()
