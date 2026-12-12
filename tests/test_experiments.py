import json
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from newsreel import experiments as ex
from newsreel import manifest, windows

DEMO = Path(__file__).resolve().parents[1] / 'examples' / 'demo'

FILLED = """id: title-number
title: Number in the title
created: 2026-12-12
status: draft
hypothesis: A concrete number in the title raises CTR because it promises something specific
variable: title
variants:
  - control: title without a number   # comment
  - treatment: title with a number
unit: episode
platform: youtube
metric: ctr
window: youtube_episode_48h
min_samples: 3
min_impressions: 1000
assignment: alternate
decision_rule: Adopt if treatment median CTR beats control by 10% after 3 editions each
stop_rule: 6 editions per variant
result:
decision:
"""


class Yaml(unittest.TestCase):
    def test_subset(self):
        d = ex.parse_yaml('a: 1\nb: "x # not a comment"\nc:\n  - one\n  - k: v\nd:\n  e: 2.5\n  f: true\ng:\n')
        self.assertEqual(d, {'a': 1, 'b': 'x # not a comment', 'c': ['one', {'k': 'v'}], 'd': {'e': 2.5, 'f': True}, 'g': None})

    def test_errors(self):
        with self.assertRaises(ValueError):
            ex.parse_yaml('  indented: first')
        with self.assertRaises(ValueError):
            ex.parse_yaml('just text')

    def test_template_parses(self):
        self.assertIn('variants', ex.parse_yaml(ex.template_text()))


class Registry(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.root = Path(self.t.name)
        self.p = mock.patch.object(ex, 'registry', lambda: self.root / 'experiments'); self.p.start()
        self.q = mock.patch.object(ex, 'episodes_dir', lambda: self.root / 'episodes'); self.q.start()

    def tearDown(self):
        self.p.stop(); self.q.stop(); self.t.cleanup()

    def write(self, text=FILLED):
        f = self.root / 'experiments' / 'title-number' / 'prereg.yaml'; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text, encoding='utf-8'); return f

    def test_new_from_template_is_incomplete(self):
        r = ex.new('my-test', '2026-12-12')
        self.assertEqual(r['action'], 'created')
        probs = ex.check('my-test')['experiments'][0]['problems']
        self.assertTrue(any('template text' in p for p in probs))
        with self.assertRaises(SystemExit):
            ex.new('Bad Id')

    def test_lifecycle(self):
        f = self.write()
        self.assertTrue(ex.check('title-number')['ok'])
        self.assertTrue(ex.start('title-number', '2026-12-12')['ok'])
        self.assertTrue(ex.check('title-number')['ok'])
        f.write_text(f.read_text().replace('ctr', 'views'))  # editing after the start
        self.assertFalse(ex.check('title-number')['ok'])
        f.write_text(f.read_text().replace('views', 'ctr'))
        self.assertTrue(ex.check('title-number')['ok'])
        ep = self.root / 'episodes' / '2026-01-01'; shutil.copytree(DEMO, ep)
        r = ex.assign(ep / 'episode.json', 'title-number', 'treatment')
        self.assertEqual(r['window'], 'youtube_episode_48h')
        self.assertEqual(ex.stamp_problems(json.loads((ep / 'episode.json').read_text())), [])
        with self.assertRaises(SystemExit):
            ex.assign(ep / 'episode.json', 'title-number', 'other')
        with self.assertRaises(SystemExit):
            ex.assign(ep / 'shorts' / 'demo' / 'short.json', 'title-number', 'control')
        ex.finish('title-number', 'concluded', 'treatment +12% CTR (3 vs 3)', 'adopt numbers in titles')
        self.assertTrue(ex.check('title-number')['ok'])
        log = ex.log()
        text = Path(log['file']).read_text()
        self.assertIn('treatment (1 editions)', text); self.assertIn('adopt numbers in titles', text)
        # a unit stamped with a concluded experiment no longer validates
        v = manifest.validate(ep / 'episode.json')
        self.assertIn('experiment', [e['code'] for e in v['errors']])

    def test_rules(self):
        bad = FILLED.replace('variable: title', 'variable: everything').replace('min_samples: 3', 'min_samples: 1').replace('window: youtube_episode_48h', 'window: tiktok_24h')
        probs = ex.problems(ex.parse_yaml(bad))
        self.assertTrue(any('variable' in p for p in probs)); self.assertTrue(any('min_samples' in p for p in probs))
        self.assertTrue(any('platform' in p for p in probs))


class Windows(unittest.TestCase):
    def test_classify_and_due(self):
        pub = datetime(2026, 12, 1, 6, tzinfo=timezone.utc)
        self.assertEqual(windows.classify('youtube', 'episode', pub, pub + timedelta(hours=50)), 'youtube_episode_48h')
        self.assertIsNone(windows.classify('youtube', 'episode', pub, pub + timedelta(hours=30)))
        d = windows.due('tiktok', 'short', pub, pub + timedelta(hours=23), already_read=())
        self.assertEqual(d['open'], ['tiktok_24h'])
        d = windows.due('tiktok', 'short', pub, pub + timedelta(hours=23), already_read=('tiktok_24h',))
        self.assertEqual(d['open'], []); self.assertEqual(d['next'], 'tiktok_48h')

    def test_single_read(self):
        rs = [{'platform': 'youtube', 'video': 'v', 'window': 'youtube_episode_48h', 'read_at': '2026-12-03T06:00', 'views': 100},
              {'platform': 'youtube', 'video': 'v', 'window': 'youtube_episode_48h', 'read_at': '2026-12-03T09:00', 'views': 130},
              {'platform': 'youtube', 'video': 'v', 'window': None, 'read_at': '2026-12-02T09:00', 'views': 50}]
        kept, dropped = windows.comparable(rs)
        self.assertEqual([r['views'] for r in kept], [100])
        self.assertEqual(sorted(d['why'] for d in dropped), ['off_window', 'second_read'])


if __name__ == '__main__':
    unittest.main()
