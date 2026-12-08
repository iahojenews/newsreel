import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from newsreel import tiktok_api as t
from newsreel.util import cfg

ROOT = Path(__file__).resolve().parents[1]
MB = 1024 * 1024


class ChunkPlan(unittest.TestCase):
    def test_small_video_is_one_chunk(self):
        self.assertEqual(t.chunk_plan(3 * MB), {'video_size': 3 * MB, 'chunk_size': 3 * MB, 'total_chunk_count': 1})

    def test_large_video_last_chunk_takes_the_rest(self):
        plan = t.chunk_plan(150 * MB)
        self.assertEqual(plan['chunk_size'], 64 * MB); self.assertEqual(plan['total_chunk_count'], 2)
        r = t.ranges(plan)
        self.assertEqual(r[0], (0, 64 * MB - 1)); self.assertEqual(r[-1][1], 150 * MB - 1)

    def test_ranges_cover_every_byte(self):
        for size in (1, 5 * MB, 64 * MB + 7, 200 * MB + 3):
            r = t.ranges(t.chunk_plan(size))
            self.assertEqual(r[0][0], 0); self.assertEqual(r[-1][1], size - 1)
            self.assertTrue(all(b + 1 == c for (_, b), (c, _) in zip(r, r[1:])))


class Request(unittest.TestCase):
    def test_caption_has_source_and_hashtags(self):
        r = t.build_post(ROOT / 'examples/demo/shorts/demo/short.json')
        cap = r['body']['post_info']['title']
        self.assertIn('github.com/heygen-com/hyperframes', cap)
        for tag in cfg('platforms.tiktok.hashtags'):
            self.assertIn(tag, cap)
        self.assertLessEqual(len(cap), t.CAPTION_MAX)

    def test_ai_label_and_private_by_default(self):
        info = t.build_post(ROOT / 'examples/demo/shorts/demo/short.json')['body']['post_info']
        self.assertTrue(info['is_aigc']); self.assertEqual(info['privacy_level'], 'SELF_ONLY')

    def test_episode_is_refused(self):
        with self.assertRaises(ValueError):
            t.build_post(ROOT / 'examples/demo/episode.json')

    def test_bad_privacy_is_refused(self):
        with self.assertRaises(ValueError):
            t.build_post(ROOT / 'examples/demo/shorts/demo/short.json', 'EVERYONE')

    def test_errors_are_explained(self):
        e = t.explain('spam_risk_too_many_posts')
        self.assertTrue(e['retry_later']); self.assertIn('daily post cap', e['hint'])
        self.assertIn('SELF_ONLY', t.explain('unaudited_client_can_only_post_to_private_accounts')['hint'])


class Flow(unittest.TestCase):
    """Full flow against a fake transport: creator_info -> init -> PUT -> status."""
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        shutil.copytree(ROOT / 'examples/demo', self.tmp / 'demo')
        self.unit = self.tmp / 'demo/shorts/demo/short.json'
        (self.unit.parent / 'demo-short.mp4').write_bytes(b'v' * 1000)
        self.calls = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def transport(self, privacy_options=('SELF_ONLY',), init_error=None):
        def send(method, url, headers, data=None):
            self.calls.append((method, url.rsplit('/', 2)[-2] if url.endswith('/') else 'upload', headers.get('Content-Range')))
            if url.endswith('creator_info/query/'):
                return 200, {'data': {'privacy_level_options': list(privacy_options)}, 'error': {'code': 'ok'}}
            if url.endswith('video/init/'):
                if init_error: return 429, {'error': {'code': init_error, 'message': 'x'}}
                body = json.loads(data); assert body['source_info']['source'] == 'FILE_UPLOAD'
                return 200, {'data': {'publish_id': 'p1', 'upload_url': 'https://upload.example/u'}, 'error': {'code': 'ok'}}
            if method == 'PUT':
                return 201, {}
            return 200, {'data': {'status': 'PUBLISH_COMPLETE'}, 'error': {'code': 'ok'}}
        return send

    def run_publish(self, **kw):
        with mock.patch.object(t, 'validate', lambda *a, **k: {'ok': True, 'errors': []}), \
             mock.patch.dict('os.environ', {'NEWSREEL_TIKTOK_TOKEN': 'test-token'}):
            return t.publish(self.unit, dry_run=False, wait=lambda s: None, **kw)

    def test_publish_records_the_post(self):
        r = self.run_publish(send=self.transport())
        self.assertTrue(r['ok'], r); self.assertEqual(r['publish_id'], 'p1')
        self.assertEqual([c[0] for c in self.calls], ['POST', 'POST', 'PUT', 'POST'])
        self.assertEqual(self.calls[2][2], 'bytes 0-999/1000')
        saved = json.loads(self.unit.read_text(encoding='utf-8'))['tiktok']
        self.assertEqual(saved['publish_id'], 'p1'); self.assertEqual(saved['published_via'], 'api')

    def test_second_publish_is_refused(self):
        self.run_publish(send=self.transport())
        r = self.run_publish(send=self.transport())
        self.assertEqual(r['stage'], 'duplicate')

    def test_rate_limit_is_explained_and_nothing_recorded(self):
        r = self.run_publish(send=self.transport(init_error='rate_limit_exceeded'))
        self.assertFalse(r['ok']); self.assertTrue(r['error']['retry_later'])
        self.assertNotIn('publish_id', json.loads(self.unit.read_text(encoding='utf-8')).get('tiktok', {}))

    def test_privacy_not_allowed_for_account(self):
        r = self.run_publish(send=self.transport(privacy_options=('PUBLIC_TO_EVERYONE',)))
        self.assertEqual(r['error']['code'], 'privacy_level_option_mismatch')

    def test_dry_run_is_default_and_sends_nothing(self):
        with mock.patch.object(t, 'validate', lambda *a, **k: {'ok': True, 'errors': []}):
            r = t.publish(self.unit, send=self.transport())
        self.assertTrue(r['dry_run']); self.assertEqual(self.calls, [])


if __name__ == '__main__':
    unittest.main()
