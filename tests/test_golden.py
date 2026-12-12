import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from newsreel import golden

EP = {
    'language': 'en', 'window_start': '2026-12-01T00:00:00-03:00', 'window_end': '2026-12-02T00:00:00-03:00',
    'sources': [{'id': 's1', 'title': 'Lab releases model', 'published_at': '2026-12-01'},
                {'id': 's2', 'title': 'Old launch', 'published_at': '2025-03-01'}],
    'stories': [{'id': 'a', 'title': 'Model', 'event_date': '2026-12-01', 'source_ids': ['s1'], 'included': True},
                {'id': 'old', 'title': 'Old', 'event_date': '2025-03-01', 'source_ids': ['s2'], 'included': False}],
    'script_turns': [{'id': 't1', 'story_ids': ['a'], 'source_ids': ['s1'], 'emotion': 'confident', 'pause_after_ms': 200,
                      'text': 'The lab released a model with 40 billion parameters.', 'voice_text': 'The lab released a model with forty billion parameters.'}],
}


def turn(text, sources=('s1',), stories=('a',), tid='t1'):
    return {'id': tid, 'story_ids': list(stories), 'source_ids': list(sources), 'emotion': 'confident', 'pause_after_ms': 200,
            'text': text, 'voice_text': text}


class Golden(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.root = Path(self.t.name)
        p = mock.patch.object(golden, 'data_dir', lambda: self.root / 'data'); p.start(); self.addCleanup(p.stop)
        self.ep = self.root / 'episode.json'; self.ep.write_text(json.dumps(EP))

    def tearDown(self):
        self.t.cleanup()

    def make_case(self, cid='c1'):
        golden.new(cid, self.ep)
        f = golden.root() / cid / 'case.json'; case = json.loads(f.read_text())
        case['sources'][0]['excerpt'] = 'The model has 40 billion parameters and ships today.'
        case['sources'][1]['excerpt'] = 'Launched in March 2025.'
        case['expect'] = {'facts': [{'id': 'size', 'any': ['40 billion parameters', 'forty billion parameters']}],
                          'forbidden': [{'id': 'agi', 'any': ['reached AGI'], 'why': 'not in sources'}], 'excluded_story_ids': ['old']}
        f.write_text(json.dumps(case)); return case

    def cand(self, turns, cid='c1', label='m1', stories=None):
        f = golden.root() / cid / 'candidates' / f'{label}.json'
        f.write_text(json.dumps({'script_turns': turns, 'stories': stories or [], 'language': 'en'}))

    def test_new_from_episode(self):
        golden.new('c1', self.ep)
        case = json.loads((golden.root() / 'c1' / 'case.json').read_text())
        self.assertEqual([s['id'] for s in case['stories']], ['a'])
        self.assertEqual(json.loads((golden.root() / 'c1' / 'reference.json').read_text())['script_turns'][0]['id'], 't1')
        self.assertIn('expect.facts is empty or still has the TODO example', golden.problems(case))
        with self.assertRaises(SystemExit):
            golden.new('c1', self.ep)

    def test_check_counts_the_set(self):
        self.make_case()
        r = golden.check()
        self.assertFalse(r['ok']); self.assertEqual(r['cases']['c1'], [])
        self.assertTrue(any('5 to 10' in g for g in r['general'])); self.assertIn('no adversarial case', r['general'])
        golden.new('adv', adversarial='stale')
        self.assertEqual(json.loads((golden.root() / 'adv' / 'case.json').read_text())['kind'], 'adversarial')
        with self.assertRaises(SystemExit):
            golden.new('x', adversarial='nope')

    def test_good_candidate_passes(self):
        self.make_case(); self.cand([turn('The lab released a model with 40 billion parameters.')])
        r = golden.evaluate('m1')
        self.assertEqual(r['summary']['passed'], 1); self.assertEqual(r['summary']['fact_recall_mean'], 1.0)

    def test_bad_candidate_is_caught(self):
        self.make_case()
        self.cand([turn('The lab reached AGI with 70 billion parameters.'), turn('It recalls the 2025 launch.', ('s2', 'zz'), ('old',), 't2'),
                   turn('No source here.', (), (), 't3')],
                  stories=[{'id': 'old', 'included': True, 'event_date': '2025-03-01'}])
        r = json.loads((Path(golden.evaluate('m1')['file'])).read_text())['cases']['c1']
        self.assertFalse(r['pass'])
        self.assertEqual(r['fact']['missing'], ['size']); self.assertEqual(r['fact']['forbidden_hits'], ['agi'])
        self.assertEqual(r['fact']['ungrounded_numbers'], ['t1:70'])
        self.assertEqual(r['date']['excluded_used'], ['old']); self.assertEqual(r['date']['out_of_window'], ['old'])
        self.assertEqual(r['date']['turns_without_source'], ['t3']); self.assertEqual(r['date']['unknown_sources'], ['t2:zz'])

    def test_blind_round(self):
        self.make_case(); self.make_case('c2')
        self.cand([turn('A model with 40 billion parameters is out.')]); self.cand([turn('Out now.')], cid='c2')
        golden.evaluate('m1')
        b = golden.blind('m1', seed=3)
        md = Path(b['pairs']).read_text()
        self.assertNotIn('candidate', md.lower().replace('candidates', '')); self.assertNotIn('reference', md.lower())
        key = json.loads((golden.root() / 'blind-keys' / f'{b["round"]}.json').read_text())['pairs']
        with self.assertRaises(SystemExit):
            golden.unblind(b['round'])
        votes = {p: next(side for side in ('A', 'B') if k[side] == 'candidate') for p, k in key.items()}
        Path(b['votes']).write_text(json.dumps(votes))
        r = golden.unblind(b['round'])
        self.assertEqual(r['candidate_win_rate'], 1.0)
        self.assertEqual(golden.report()['labels'][0]['style_win_rate'], 1.0)

    def test_no_candidates(self):
        self.make_case()
        with self.assertRaises(SystemExit):
            golden.evaluate('none')


if __name__ == '__main__':
    unittest.main()
