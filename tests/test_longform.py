"""Long-form pipeline (#96): structure validation only -- no voice, no render, no real channel data."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from newsreel import longform, manifest

TITLES = ['The promise', 'How we got here', 'The mechanism', 'What breaks', 'The payoff']


def filled_unit():
    """A structurally sound 12-minute long-form manifest, synthetic script included."""
    plan = longform.outline('Why local models matter', TITLES, target_minutes=12)
    plan['promise'] = 'By the end you will know when a local model is enough.'
    for c in plan['chapters'][:-1]:
        c['open_loop'] = f'What does {c["title"].lower()} hide?'
    turns = []
    for c in plan['chapters']:
        words = int(c['target_seconds'] * longform.WORDS_PER_SECOND)
        turns.append({'id': f't-{c["id"]}', 'chapter_id': c['id'], 'text': 'word ' * words,
                      'voice_text': 'word', 'emotion': 'neutral', 'story_ids': [], 'source_ids': []})
    return {'format': 'episode', 'edition_kind': 'long-form', 'title': 'Local models, honestly',
            'longform': plan, 'script_turns': turns, 'chapters': [],
            'youtube': {'title': 'When a local model is enough for real work'},
            'thumbnail_variants': [
                {'id': 'A', 'archetype': 'big-number', 'lines': ['8B', 'IS ENOUGH'], 'hypothesis': 'a number promises a verdict'},
                {'id': 'B', 'archetype': 'question', 'lines': ['CLOUD', 'OR LAPTOP?'], 'hypothesis': 'a choice invites a click'},
                {'id': 'C', 'archetype': 'contrast', 'lines': ['FREE', 'VS PAID'], 'hypothesis': 'contrast frames the stakes'}]}


class Outline(unittest.TestCase):
    def test_beats_and_targets(self):
        plan = longform.outline('Topic', TITLES, target_minutes=12)
        beats = [c['beat'] for c in plan['chapters']]
        self.assertEqual(beats[0], 'hook'); self.assertEqual(beats[-1], 'payoff')
        self.assertEqual(plan['chapters'][-1]['payoff_of'], 'ch1')
        self.assertAlmostEqual(sum(c['target_seconds'] for c in plan['chapters']), 720, delta=5)

    def test_too_few_chapters_is_refused(self):
        with self.assertRaises(ValueError):
            longform.outline('Topic', ['Only', 'Two'])


class Check(unittest.TestCase):
    def test_a_sound_structure_passes(self):
        self.assertEqual(longform.problems(filled_unit()), [])

    def test_missing_promise_loops_and_payoff_are_named(self):
        d = filled_unit()
        d['longform']['promise'] = ''
        d['longform']['chapters'][1]['open_loop'] = ''
        d['longform']['chapters'][-1]['beat'] = 'deep-dive'
        probs = longform.problems(d)
        self.assertTrue(any('promise' in p for p in probs))
        self.assertTrue(any('open_loop' in p for p in probs))
        self.assertTrue(any('pay off' in p for p in probs))

    def test_retention_gap_and_stray_turns_are_caught(self):
        d = filled_unit()
        d['script_turns'][2]['text'] = 'word ' * int(600 * longform.WORDS_PER_SECOND)  # one 10-minute chapter
        d['script_turns'].append({'id': 'stray', 'chapter_id': 'nope', 'text': 'hi'})
        probs = longform.problems(d)
        self.assertTrue(any('retention gap' in p for p in probs))
        self.assertTrue(any('chapter_id' in p for p in probs))

    def test_a_retention_beat_closes_the_gap(self):
        d = filled_unit()
        d['script_turns'][2]['text'] = 'word ' * int(300 * longform.WORDS_PER_SECOND)
        stamps, _ = longform.chapter_stamps(d)
        d['longform']['retention_beats'] = [
            {'at_seconds': stamps[2]['start'] + 140, 'what': 'the counter-example lands'},
            {'at_seconds': stamps[2]['start'] + 280, 'what': 'the number nobody expects'}]
        probs = [p for p in longform.problems(d) if 'retention gap' in p]
        self.assertEqual(probs, [])

    def test_thumbnail_rules(self):
        d = filled_unit()
        d['thumbnail_variants'][1]['archetype'] = 'big-number'  # same archetype twice
        d['thumbnail_variants'][2]['lines'] = ['ONE', 'TWO', 'THREE', 'FOUR', 'FIVE']
        probs = longform.problems(d)
        self.assertTrue(any('archetypes' in p for p in probs))
        self.assertTrue(any('words' in p for p in probs))

    def test_chapter_stamps_start_at_zero_and_increase(self):
        stamps, total = longform.chapter_stamps(filled_unit())
        self.assertEqual(stamps[0]['start'], 0)
        self.assertEqual([s['start'] for s in stamps], sorted(s['start'] for s in stamps))
        self.assertAlmostEqual(total / 60, 12, delta=0.5)


class InitAndValidate(unittest.TestCase):
    def test_init_needs_the_longform_content_type(self):
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(longform, 'episodes_dir', lambda: Path(t)), \
                mock.patch.object(longform, 'cfg', lambda p, d=None: 'news-episode' if p == 'content.type' else d):
            with self.assertRaises(SystemExit):
                longform.init('my-video', 'Topic', TITLES)
            r = longform.init('my-video', 'Topic', TITLES, force=True)
            self.assertEqual(r['action'], 'created')
            d = json.loads(Path(r['episode']).read_text())
            self.assertEqual(d['edition_kind'], 'long-form')
            self.assertEqual(len(d['longform']['chapters']), 5)

    def test_validate_runs_the_longform_check(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / 'episode.json'
            d = {**filled_unit(), 'run_date': '2026-12-12', 'coverage_date': '2026-12-12',
                 'timezone': 'UTC', 'window_start': '2026-12-11T00:00:00+00:00',
                 'window_end': '2026-12-12T00:00:00+00:00', 'historical_reprocess': True,
                 'sources': [], 'stories': [], 'language': 'en-US'}
            f.write_text(json.dumps(d), encoding='utf-8')
            codes = [e['code'] for e in manifest.validate(f)['errors']]
            self.assertNotIn('longform', codes)
            d['longform']['promise'] = ''
            f.write_text(json.dumps(d), encoding='utf-8')
            codes = [e['code'] for e in manifest.validate(f)['errors']]
            self.assertIn('longform', codes)


if __name__ == '__main__':
    unittest.main()
