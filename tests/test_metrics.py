import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from newsreel import metrics as mt

PUB = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)


class FakeReports:
    def __init__(self):
        self.calls = []

    def query(self, **kw):
        self.calls.append(kw)
        if kw.get('dimensions') == 'elapsedVideoTimeRatio':
            rows = [[i / 100, 1 - i / 200] for i in range(1, 101)]
        else:
            rows = [[1000, 3000, 180, 45.5, 50, 7, 3, 12]]
        return type('Q', (), {'execute': lambda self: {'rows': rows}})()


class FakeYT:
    def __init__(self):
        self.r = FakeReports()

    def reports(self):
        return self.r


class Metrics(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); root = Path(self.t.name)
        ed = root / 'episodes' / '2026-11-30'; (ed / 'shorts' / 'a').mkdir(parents=True)
        (ed / 'episode.json').write_text(json.dumps({'format': 'episode', 'publication_date': '2026-12-01', 'timezone': 'UTC', 'duration_seconds': 600,
                                                     'youtube': {'video_id': 'EP1', 'scheduled_for': PUB.isoformat()},
                                                     'experiment': {'id': 'x', 'variant': 'treatment', 'window': 'youtube_episode_48h', 'metric': 'views'}}))
        (ed / 'shorts' / 'a' / 'short.json').write_text(json.dumps({'format': 'short', 'slug': 'a', 'youtube': {'video_id': 'SH1', 'published_at': PUB.isoformat()},
                                                                    'tiktok': {'url': 'https://www.tiktok.com/@me/video/7300000000000000001', 'published_at': PUB.isoformat()}}))
        self.p = [mock.patch.object(mt, 'episodes_dir', lambda: root / 'episodes'), mock.patch.object(mt, 'data_dir', lambda: root / 'data')]
        for x in self.p: x.start()

    def tearDown(self):
        for x in self.p: x.stop()
        self.t.cleanup()

    def tt(self, ids):
        return {'data': {'videos': [{'id': i, 'view_count': 900, 'like_count': 80, 'comment_count': 4, 'share_count': 2} for i in ids]}, 'error': {'code': 'ok'}}

    def test_units_found(self):
        u = {(x['platform'], x['video']) for x in mt.published_units()}
        self.assertEqual(u, {('youtube', 'EP1'), ('youtube', 'SH1'), ('tiktok', '7300000000000000001')})

    def test_collect_once_per_window(self):
        now = PUB + timedelta(hours=24)
        r = mt.collect(now=now, yt_client=FakeYT(), tt_query=self.tt)
        self.assertTrue(r['ok'], r)
        rows = mt.readings()
        self.assertEqual(sorted((x['platform'], x['window']) for x in rows), [('tiktok', 'tiktok_24h'), ('youtube', 'youtube_short_24h')])
        yt = next(x for x in rows if x['platform'] == 'youtube')
        self.assertEqual(yt['metrics']['views'], 1000); self.assertIn('retention_50', yt['metrics'])
        # same window again: nothing new (single read)
        self.assertEqual(mt.collect(now=now + timedelta(hours=1), yt_client=FakeYT(), tt_query=self.tt)['written'], 0)
        # 48 h: the episode window opens too, stamped with its experiment
        mt.collect(now=PUB + timedelta(hours=48), yt_client=FakeYT(), tt_query=self.tt)
        ep = next(x for x in mt.readings() if x['video'] == 'EP1')
        self.assertEqual(ep['window'], 'youtube_episode_48h'); self.assertEqual(ep['experiment']['variant'], 'treatment')
        self.assertAlmostEqual(ep['metrics']['retention_30s'], 1 - 0.05 / 2, places=3)

    def test_missed_and_tiktok_failure(self):
        def broken(ids):
            return {'error': {'code': 'scope_not_authorized', 'message': 'no video.list'}}
        r = mt.collect(platform='tiktok', now=PUB + timedelta(hours=24), tt_query=broken)
        self.assertFalse(r['ok']); self.assertIn('metrics-manual', r['errors'][0]['next'])
        plan = {x['video']: x for x in mt.plan(PUB + timedelta(hours=60), 'tiktok')}
        self.assertEqual(plan['7300000000000000001']['missed'], ['tiktok_24h', 'tiktok_48h'])

    def test_manual_reading_rules(self):
        at = PUB + timedelta(hours=168)
        r = mt.manual('tiktok', '7300000000000000001', {'views': 5000, 'watched_full_video_pct': 21.5}, 'tiktok_7d', read_at=at)
        self.assertEqual(r['window'], 'tiktok_7d'); self.assertEqual(r['source'], 'manual')
        with self.assertRaises(SystemExit):  # single read
            mt.manual('tiktok', '7300000000000000001', {'views': 5100}, read_at=at + timedelta(hours=1))
        with self.assertRaises(SystemExit):  # wrong window for the age
            mt.manual('youtube', 'EP1', {'impressions': 3000}, 'youtube_episode_48h', read_at=PUB + timedelta(hours=30))
        with self.assertRaises(SystemExit):
            mt.manual('youtube', 'EP1', {'clicks': 1})

    def test_export_and_report(self):
        mt.collect(now=PUB + timedelta(hours=48), yt_client=FakeYT(), tt_query=self.tt)
        e = mt.export()
        self.assertTrue(Path(e['files']['youtube']).name.endswith('-v1.csv'))
        self.assertIn('never added together', Path(e['definitions']).read_text())
        r = mt.report('youtube_episode_48h', 'views')
        self.assertEqual(r['groups'], {'x:treatment': {'n': 1, 'median': 1000}})


if __name__ == '__main__':
    unittest.main()
