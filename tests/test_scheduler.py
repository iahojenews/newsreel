"""Third-party scheduler adapter (#72) against a fake transport: no account, no credential, no network."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from newsreel import scheduler

WHEN = '2026-12-20T12:00:00-03:00'


class Build(unittest.TestCase):
    def test_buffer_and_metricool_bodies(self):
        b = scheduler.build('buffer', 'chan-1', 'hello', WHEN, media_url='https://cdn.example/v.mp4')
        self.assertEqual(b['body']['profile_ids[]'], 'chan-1')
        self.assertEqual(b['body']['scheduled_at'], WHEN)
        self.assertTrue(b['ai_generated'])
        m = scheduler.build('metricool', 'blog-9', 'hello', WHEN, media_url='https://cdn.example/v.mp4')
        self.assertEqual(m['body']['blogId'], 'blog-9')
        self.assertEqual(m['body']['media'], ['https://cdn.example/v.mp4'])

    def test_buffer_post_with_media_and_link_keeps_both(self):  # #203
        b = scheduler.build('buffer', 'chan-1', 'hello', WHEN, media_url='https://cdn.example/v.mp4',
                            link='https://youtu.be/abc')['body']
        self.assertEqual(b['media[video]'], 'https://cdn.example/v.mp4')
        self.assertNotIn('media[link]', b)  # a link card would replace the video
        self.assertTrue(b['text'].startswith('hello') and b['text'].endswith('https://youtu.be/abc'))
        p = scheduler.build('buffer', 'chan-1', 'hello', WHEN, media_url='https://cdn.example/cover.jpg?x=1')['body']
        self.assertEqual((p['media[photo]'], p['media[thumbnail]']), ('https://cdn.example/cover.jpg?x=1',) * 2)
        self.assertEqual(p['text'], 'hello')
        only_link = scheduler.build('buffer', 'chan-1', 'hello', WHEN, link='https://youtu.be/abc')['body']
        self.assertEqual(only_link['media[link]'], 'https://youtu.be/abc'); self.assertEqual(only_link['text'], 'hello')
        said = scheduler.build('buffer', 'chan-1', 'see https://youtu.be/abc', WHEN, media_url='https://cdn.example/v.mp4',
                               link='https://youtu.be/abc')['body']
        self.assertEqual(said['text'], 'see https://youtu.be/abc')  # already in the text: not repeated

    def test_unknown_provider_and_empty_text_are_refused(self):
        with self.assertRaises(ValueError):
            scheduler.build('hootsuite', 'c', 'hi', WHEN)
        with self.assertRaises(ValueError):
            scheduler.build('buffer', '', 'hi', WHEN)
        with self.assertRaises(ValueError):
            scheduler.build('buffer', 'c', '  ', WHEN)


class Schedule(unittest.TestCase):
    def settings(self, **kw):
        base = {'enabled': False, 'provider': 'buffer', 'dry_run': True, 'channels': {}, 'base_url': None}
        return mock.patch.object(scheduler, 'settings', lambda: {**base, **kw})

    def test_dry_run_is_the_default_and_sends_nothing(self):
        calls = []
        with self.settings():
            r = scheduler.schedule('buffer', 'chan-1', 'hello', WHEN,
                                   transport=lambda *a: calls.append(a) or (200, {}))
        self.assertTrue(r['ok']); self.assertTrue(r['dry_run']); self.assertEqual(calls, [])
        self.assertEqual(r['request']['body']['text'], 'hello')

    def test_send_needs_the_opt_in_flag(self):
        with self.settings(enabled=False, dry_run=False):
            r = scheduler.schedule('buffer', 'chan-1', 'hello', WHEN, dry_run=False, token='x',
                                   transport=lambda *a: (200, {'id': '1'}))
        self.assertFalse(r['ok'])
        self.assertIn('opt-in', r['errors'][0])

    def test_send_needs_a_token_from_the_environment(self):
        with self.settings(enabled=True, dry_run=False), mock.patch.dict('os.environ', {}, clear=True):
            r = scheduler.schedule('metricool', 'blog-9', 'hello', WHEN, dry_run=False,
                                   transport=lambda *a: (200, {}))
        self.assertFalse(r['ok'])
        self.assertIn('NEWSREEL_METRICOOL_TOKEN', r['errors'][0])

    def test_fake_transport_send_and_error(self):
        seen = {}

        def fake(method, url, headers, data):
            seen.update(method=method, url=url, headers=headers, body=json.loads(data))
            return 200, {'id': 'remote-42'}

        with self.settings(enabled=True, dry_run=False):
            r = scheduler.schedule('buffer', 'chan-1', 'hello', WHEN, dry_run=False,
                                   token='secret-token', transport=fake)
        self.assertTrue(r['ok']); self.assertEqual(r['remote_id'], 'remote-42')
        self.assertEqual(seen['headers']['Authorization'], 'Bearer secret-token')
        self.assertNotIn('secret-token', json.dumps(r))  # the token never lands in a result or manifest
        with self.settings(enabled=True, dry_run=False):
            bad = scheduler.schedule('buffer', 'chan-1', 'hello', WHEN, dry_run=False, token='t',
                                     transport=lambda *a: (422, {'error': 'channel disconnected'}))
        self.assertFalse(bad['ok']); self.assertIn('422', bad['errors'][0])

    def test_staging_never_sends(self):
        with self.settings(enabled=True, dry_run=False), \
                mock.patch.object(scheduler.env, 'is_staging', lambda: True):
            r = scheduler.schedule('buffer', 'chan-1', 'hello', WHEN, dry_run=False, token='t',
                                   transport=lambda *a: (200, {'id': '1'}))
        self.assertFalse(r['ok']); self.assertEqual(r['environment'], 'staging')


class Cost(unittest.TestCase):
    def test_cost_per_channel_and_per_post(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / 'costs.jsonl'
            scheduler.record_cost('buffer', 'threads', '2026-12', None, 'USD', posts=30, path=f)
            scheduler.record_cost('buffer', 'threads', '2026-12', 12.0, 'USD', posts=30, path=f)  # invoice wins
            scheduler.record_cost('metricool', 'instagram', '2026-12', None, 'USD', posts=10, path=f)
            r = scheduler.cost_report(f)
        by = {(c['provider'], c['channel']): c for c in r['channels']}
        self.assertEqual(by[('buffer', 'threads')]['cost_per_post'], 0.4)
        self.assertEqual(by[('buffer', 'threads')]['price_status'], 'recorded')
        self.assertIsNone(by[('metricool', 'instagram')]['cost_per_post'])
        self.assertEqual(by[('metricool', 'instagram')]['price_status'], 'to confirm at contracting')
        self.assertEqual(r['totals'], [{'provider': 'buffer', 'month': '2026-12', 'currency': 'USD', 'amount': 12.0}])


if __name__ == '__main__':
    unittest.main()
