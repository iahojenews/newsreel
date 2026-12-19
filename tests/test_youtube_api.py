import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from newsreel import youtube_api as y
from newsreel.util import cfg

DEMO = Path(__file__).resolve().parents[1] / 'examples' / 'demo'


class FakeHttpError(Exception):
    """Same shape as googleapiclient.errors.HttpError (resp.status + JSON content)."""
    def __init__(self, status, reason, message='msg'):
        super().__init__(message)
        self.resp = type('R', (), {'status': status})()
        self.content = json.dumps({'error': {'code': status, 'message': message, 'errors': [{'reason': reason}]}}).encode()


class Request(unittest.TestCase):
    def test_category(self):
        self.assertEqual(y.category_id('Science & Technology'), '28')
        self.assertEqual(y.category_id('Ciência e tecnologia'), '28')
        self.assertEqual(y.category_id('27'), '27')

    def test_episode_scheduled(self):
        zone = ZoneInfo('America/New_York')
        r = y.build_request(DEMO / 'episode.json', 'schedule', now=datetime(2000, 1, 1, tzinfo=zone))
        st = r['body']['status']
        self.assertEqual(st['privacyStatus'], 'private')
        self.assertTrue(st['publishAt'].startswith('2026-01-02T' + cfg('schedule.publish_episode_at')))
        self.assertTrue(st['containsSyntheticMedia'])
        self.assertFalse(r['short'])
        self.assertEqual(r['notify'], bool(cfg('platforms.youtube.notify_episode')))
        self.assertEqual(r['body']['snippet']['defaultLanguage'], 'en-US')

    def test_past_time_publishes_now(self):
        zone = ZoneInfo('America/New_York')
        r = y.build_request(DEMO / 'episode.json', 'schedule', now=datetime(2999, 1, 1, tzinfo=zone))
        self.assertEqual(r['body']['status']['privacyStatus'], 'public')
        self.assertIsNone(r['scheduled_for'])

    def test_short_without_notification_or_thumbnail(self):
        r = y.build_request(DEMO / 'shorts' / 'demo' / 'short.json', 'private')
        self.assertTrue(r['short'])
        self.assertIsNone(r['thumbnail'])
        self.assertEqual(r['body']['status']['privacyStatus'], 'private')
        self.assertEqual(r['notify'], bool(cfg('platforms.youtube.notify_shorts')))

    def test_quota_estimate(self):
        q = y.quota_estimate('t.png', 'c.srt', ['PLx'])
        self.assertEqual(q['units'], 1600 + 50 + 400 + 50)
        self.assertEqual(q['uploads_per_day_at_default'], 10000 // q['units'])


class Errors(unittest.TestCase):
    def test_quota_exceeded_is_explained(self):
        e = y.explain(FakeHttpError(403, 'quotaExceeded', 'The request cannot be completed because you have exceeded your quota.'))
        self.assertTrue(e['quota']); self.assertTrue(e['retry_later'])
        self.assertEqual(e['status'], 403)
        self.assertIn('midnight Pacific', e['hint'])

    def test_rate_and_upload_limits(self):
        self.assertIn('few minutes', y.explain(FakeHttpError(403, 'rateLimitExceeded'))['hint'])
        u = y.explain(FakeHttpError(400, 'uploadLimitExceeded'))
        self.assertFalse(u['quota']); self.assertIn('per channel', u['hint'])

    def test_server_error_suggests_retry(self):
        e = y.explain(FakeHttpError(503, 'backendError'))
        self.assertTrue(e['retry_later'])

    def test_non_json_error(self):
        e = y.explain(RuntimeError('socket closed'))
        self.assertEqual(e['reason'], 'unknown'); self.assertEqual(e['message'], 'socket closed')


class Fake:
    """Minimal stand-in for the googleapiclient service object."""
    def __init__(self, fail_upload=None, fail_thumb=None, chunks=None):
        self.fail_upload, self.fail_thumb, self.calls = fail_upload, fail_thumb, []
        self.chunks = list(chunks or [])  # answers of next_chunk, in order: an exception or a (status, response) pair

    def videos(self): return self
    def thumbnails(self): return self
    def captions(self): return self
    def playlistItems(self): return self

    def insert(self, **kw):
        self.calls.append(('insert', kw.get('part')))
        outer = self

        class Ins:
            def next_chunk(self_inner):
                if outer.chunks:
                    r = outer.chunks.pop(0)
                    if isinstance(r, Exception): raise r
                    return r
                if outer.fail_upload: raise outer.fail_upload
                return None, {'id': 'VID123'}

            def execute(self_inner):
                return {}
        return Ins()

    def set(self, **kw):
        if self.fail_thumb: raise self.fail_thumb
        return type('X', (), {'execute': lambda s: {}})()


class Send(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); d = Path(self.tmp.name)
        for n in ('v.mp4', 't.png', 'c.srt'): (d / n).write_bytes(b'x')
        self.req = {'body': {'status': {'privacyStatus': 'private'}}, 'notify': True, 'video': str(d / 'v.mp4'),
                    'thumbnail': str(d / 't.png'), 'captions': str(d / 'c.srt'), 'caption_language': 'en', 'playlists': [], 'short': False}
        self.patch = mock.patch.object(y, '_media', lambda *a, **k: object()); self.patch.start()

    def tearDown(self):
        self.patch.stop(); self.tmp.cleanup()

    def test_quota_on_upload_returns_clear_error_and_no_video(self):
        res, vid = y.send(Fake(fail_upload=FakeHttpError(403, 'quotaExceeded')), self.req)
        self.assertIsNone(vid); self.assertFalse(res['ok'])
        self.assertEqual(res['stage'], 'upload'); self.assertTrue(res['error']['quota'])

    def test_quota_after_upload_keeps_video_and_marks_pending(self):
        res, vid = y.send(Fake(fail_thumb=FakeHttpError(403, 'quotaExceeded')), self.req)
        self.assertEqual(vid, 'VID123'); self.assertTrue(res['ok'])
        self.assertIn('thumbnail', res['pending_in_browser'])
        self.assertTrue(res['errors'][0]['quota'])
        self.assertIn('captions', res['done'])

    def test_episode_leaves_browser_only_steps_pending(self):
        res, _ = y.send(Fake(), self.req)
        for p in y.API_LIMITS:
            self.assertIn(p, res['pending_in_browser'])


class Progress:
    def __init__(self, sent): self.resumable_progress = sent


class NetworkErrors(unittest.TestCase):  # #200
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); d = Path(self.tmp.name)
        (d / 'v.mp4').write_bytes(b'x' * (y.CHUNK * 3))  # three chunks
        self.req = {'body': {'status': {'privacyStatus': 'private'}, 'snippet': {'title': 'T'}}, 'notify': True, 'video': str(d / 'v.mp4'),
                    'thumbnail': None, 'captions': None, 'caption_language': 'en', 'playlists': [], 'short': True}
        self.patch = mock.patch.object(y, '_media', lambda *a, **k: object()); self.patch.start()
        self.waits = []

    def tearDown(self):
        self.patch.stop(); self.tmp.cleanup()

    def send(self, fake):
        return y.send(fake, self.req, sleep=self.waits.append)

    def test_connection_drop_is_retried_on_the_same_session(self):
        fake = Fake(chunks=[(Progress(y.CHUNK), None), ConnectionResetError('reset'), TimeoutError(), (None, {'id': 'V9'})])
        res, vid = self.send(fake)
        self.assertEqual(vid, 'V9'); self.assertTrue(res['ok']); self.assertEqual(self.waits, [1, 2])
        self.assertEqual(fake.calls.count(('insert', 'snippet,status')), 1)  # one upload session

    def test_5xx_is_transient_and_4xx_is_not(self):
        self.assertTrue(y.transient(FakeHttpError(503, 'backendError')))
        self.assertFalse(y.transient(FakeHttpError(403, 'forbidden')))
        self.assertTrue(y.transient(ConnectionResetError()))
        self.assertFalse(y.transient(FileNotFoundError()))

    def test_failure_early_in_the_upload_is_temporary(self):
        res, vid = self.send(Fake(chunks=[(Progress(0), None)] + [ConnectionResetError('reset')] * (y.UPLOAD_RETRIES + 1)))
        self.assertIsNone(vid); self.assertEqual(res['stage'], 'upload'); self.assertTrue(res['error']['retry_later'])
        from newsreel import pubqueue
        self.assertEqual(pubqueue.classify(res)[0], 'temporary')
        self.assertEqual(len(self.waits), y.UPLOAD_RETRIES)

    def test_failure_on_the_last_chunk_is_unknown(self):
        res, vid = self.send(Fake(chunks=[(Progress(y.CHUNK * 2), None)] + [ConnectionResetError('reset')] * (y.UPLOAD_RETRIES + 1)))
        self.assertIsNone(vid); self.assertEqual(res['stage'], 'upload_unknown')
        from newsreel import pubqueue
        self.assertEqual(pubqueue.classify(res)[0], 'unknown')

    def test_failure_before_the_session_opens_is_temporary(self):
        fake = Fake(chunks=[ConnectionResetError('reset')] * (y.UPLOAD_RETRIES + 1))
        real_insert = fake.insert

        def insert(**kw):
            ins = real_insert(**kw); ins.resumable_uri = None; return ins
        fake.insert = insert
        res, _ = self.send(fake)
        self.assertEqual(res['stage'], 'upload'); self.assertTrue(res['error']['retry_later'])

    def test_permanent_api_error_is_not_retried(self):
        res, _ = self.send(Fake(fail_upload=FakeHttpError(400, 'invalidTitle')))
        self.assertEqual(self.waits, []); self.assertFalse(res['error']['retry_later'])


class Channel:
    def __init__(self, items): self.items = items
    def channels(self): return self
    def playlistItems(self): return self

    def list(self, **kw):
        out = {'items': [{'contentDetails': {'relatedPlaylists': {'uploads': 'UU1'}}}]} if kw.get('mine') else {'items': self.items}
        return type('X', (), {'execute': lambda s: out})()


class FindOnChannel(unittest.TestCase):  # #200
    def test_finds_the_same_title_uploaded_after_the_attempt(self):
        items = [{'snippet': {'title': 'T', 'publishedAt': '2026-12-19T10:00:00Z', 'resourceId': {'videoId': 'OLD'}}},
                 {'snippet': {'title': 'T', 'publishedAt': '2026-12-19T12:01:00Z', 'resourceId': {'videoId': 'NEW'}}}]
        self.assertEqual(y.find_on_channel(Channel(items), 'T', '2026-12-19T12:00:00+00:00'), 'NEW')
        self.assertIsNone(y.find_on_channel(Channel(items[:1]), 'T', '2026-12-19T12:00:00+00:00'))


class Unattended(unittest.TestCase):  # #200
    @unittest.skipUnless(__import__('importlib').util.find_spec('google_auth_oauthlib'), 'needs the [api] extra')
    def test_queue_worker_never_opens_a_browser(self):
        flow = mock.MagicMock()
        with mock.patch('newsreel.vault.load', return_value=(None, None)), \
             mock.patch('google_auth_oauthlib.flow.InstalledAppFlow', flow):
            with self.assertRaises(y.ReconnectNeeded):
                y.credentials(interactive=False)
        flow.from_client_secrets_file.assert_not_called()

    def test_reconnect_waits_in_the_queue_and_is_shown(self):
        from datetime import timezone

        from newsreel import pubqueue as q
        with tempfile.TemporaryDirectory() as t:
            root = Path(t); (root / 'data').mkdir(); unit = root / 'short.json'; unit.write_text('{}')
            with mock.patch.object(q, 'ROOT', root), mock.patch.object(q, 'data_dir', lambda: root / 'data'):
                now = datetime(2026, 12, 19, 12, tzinfo=timezone.utc)
                q.add(unit, 'youtube', now=now)
                answer = {'ok': False, 'stage': 'auth', 'needs': 'reconnect', 'error': {'reason': 'reconnect', 'retry_later': True, 'hint': y.RECONNECT}}
                for _ in range(q.MAX_ATTEMPTS + 2):
                    q.run(now=now, publishers={'youtube': lambda u, p: answer}); now += timedelta(hours=2)
                job = q.load()['jobs'][0]
                self.assertEqual(job['state'], 'RETRY'); self.assertEqual(job['needs'], 'reconnect'); self.assertEqual(job['attempts'], 0)
                self.assertEqual(q.status()['attention'][0]['needs'], 'reconnect')
                q.run(now=now, publishers={'youtube': lambda u, p: {'ok': True, 'video_id': 'V'}})
                job = q.load()['jobs'][0]
                self.assertEqual(job['state'], 'PUBLISHED'); self.assertNotIn('needs', job)


if __name__ == '__main__':
    unittest.main()
