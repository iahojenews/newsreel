import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from newsreel import cost


def call(ts, mid, model='claude-opus-5-5', inp=1000, out=200, cw=0, cr=0, kind='assistant'):
    return json.dumps({'type': kind, 'timestamp': ts, 'sessionId': 's1', 'requestId': 'r' + mid,
                       'message': {'id': mid, 'model': model, 'usage': {'input_tokens': inp, 'output_tokens': out,
                                                                        'cache_creation_input_tokens': cw, 'cache_read_input_tokens': cr}}})


def at(h, m):
    return datetime(2026, 12, 11, h, m, tzinfo=timezone.utc)


class Cost(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); root = Path(self.t.name)
        self.ep = root / 'episodes' / '2026-12-10' / 'episode.json'; self.ep.parent.mkdir(parents=True); self.ep.write_text('{}')
        cost.mark(self.ep, 'research', at(23, 0)); cost.mark(self.ep, 'script', at(23, 30)); cost.mark(self.ep, 'production', at(23, 50))
        self.tr = root / 'session.jsonl'
        self.tr.write_text('\n'.join([
            call('2026-12-11T22:00:00Z', 'old'),                       # before the first mark: ignored
            call('2026-12-11T23:05:00Z', 'a', inp=10_000, out=2_000),  # research
            call('2026-12-11T23:05:00Z', 'a', inp=10_000, out=2_000),  # same message repeated: counted once
            call('2026-12-11T23:35:00Z', 'b', inp=0, out=1_000_000, cr=1_000_000),  # script
            call('2026-12-11T23:55:00Z', 'c', model='mystery-model'),  # production, no price
            json.dumps({'type': 'user', 'timestamp': '2026-12-11T23:56:00Z'}),
            'not json',
        ]), encoding='utf-8')

    def tearDown(self):
        self.t.cleanup()

    def test_calls_go_to_the_step_of_the_last_mark(self):
        r = cost.summarize(self.ep, [self.tr])
        self.assertEqual(r['total']['calls'], 3)
        self.assertEqual(r['steps']['research']['tokens']['input'], 10_000)
        self.assertEqual(r['steps']['script']['tokens']['output'], 1_000_000)
        self.assertEqual(r['steps']['production']['calls'], 1)
        self.assertEqual(r['unpriced_models'], ['mystery-model'])
        self.assertEqual(r['steps']['research']['wall_seconds'], 30 * 60)
        # opus 5.5: $4 in, $20 out, $0.20 cache read per million
        self.assertAlmostEqual(r['steps']['research']['usd'], (10_000 * 4 + 2_000 * 20) / 1e6, places=6)
        self.assertAlmostEqual(r['steps']['script']['usd'], 20.0 + 0.20, places=4)

    def test_import_and_report(self):
        cost.import_usage(self.ep, [self.tr])
        out = Path(self.t.name) / 'data' / 'cost-baseline.csv'
        r = cost.report(self.ep.parents[1], out)
        self.assertEqual(r['editions'], 1)
        self.assertTrue(out.exists())
        self.assertIn('2026-12-10', out.read_text())
        self.assertIn('at least 5', r['note'])

    def test_prices(self):
        self.assertEqual(cost.price('claude-opus-4-8')['input'], 5.0)
        self.assertAlmostEqual(cost.price('claude-opus-4-8')['cache_write'], 6.25)
        self.assertIsNone(cost.price('gpt-x'))

    def test_without_marks_fails_clearly(self):
        other = Path(self.t.name) / 'episodes' / 'x' / 'episode.json'; other.parent.mkdir(parents=True)
        with self.assertRaises(SystemExit):
            cost.summarize(other, [])


if __name__ == '__main__':
    unittest.main()
