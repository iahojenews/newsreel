import json
import tempfile
import unittest
from datetime import datetime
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
    def __init__(self, fail_upload=None, fail_thumb=None):
        self.fail_upload, self.fail_thumb, self.calls = fail_upload, fail_thumb, []

    def videos(self): return self
    def thumbnails(self): return self
    def captions(self): return self
    def playlistItems(self): return self

    def insert(self, **kw):
        self.calls.append(('insert', kw.get('part')))
        outer = self

        class Ins:
            def next_chunk(self_inner):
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


if __name__ == '__main__':
    unittest.main()
