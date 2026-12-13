"""Phase 5 batch plans #76-#85: preregistrations, 7-day schedules, treatment checks.

All data here is synthetic; no experiment result is asserted or implied.
"""
import tempfile
import unittest
from pathlib import Path

from newsreel import experiment_plans as plans
from newsreel import experiments as ex

OPT_IN = {'experiments': {'third_party_logo_opt_in': True}}
OPT_OUT = {'experiments': {'third_party_logo_opt_in': False}}


class Plans(unittest.TestCase):
    def test_every_issue_has_a_complete_plan(self):
        self.assertEqual(sorted(plans.PLANS), list(range(76, 86)))
        for issue, p in plans.PLANS.items():
            self.assertEqual(p['batch_days'], 7, issue)
            self.assertEqual(set(p['variants']), {'control', 'treatment'}, issue)
            self.assertIn(p['variable'], ex.VARIABLES, issue)
            text = plans.prereg_text(p, '2026-01-01')
            parsed = ex.parse_yaml(text)
            bad = [x for x in ex.problems(parsed)
                   if 'frozen' not in x and 'experiment-start' not in x]
            self.assertEqual(bad, [], (issue, bad))

    def test_schedule_alternates_over_seven_days(self):
        rows = plans.schedule(81, '2026-01-05')
        self.assertEqual([r['variant'] for r in rows],
                         ['control', 'treatment'] * 3 + ['control'])
        self.assertEqual(rows[0]['date'], '2026-01-05')
        self.assertEqual(rows[-1]['date'], '2026-01-11')
        thumb = plans.schedule(78, '2026-01-05')
        self.assertEqual([r['archetype'] for r in thumb[:2]],
                         ['control_generic', 'big_number_hero'])

    def test_create_writes_prereg_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = plans.create(81, '2026-01-01', root=Path(tmp))
            self.assertEqual(r['action'], 'created')
            self.assertTrue(Path(r['file']).exists())
            self.assertEqual(plans.create(81, root=Path(tmp))['action'], 'exists')

    def test_logo_plan_refuses_without_opt_in_or_logo(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                plans.create(76, root=Path(tmp), config=OPT_OUT, logo_file='acme.png')
            with self.assertRaises(SystemExit):
                plans.create(76, root=Path(tmp), config=OPT_IN)  # no logo: does not run
            logo = Path(tmp) / 'acme.png'; logo.write_bytes(b'synthetic')
            r = plans.create(76, root=Path(tmp), config=OPT_IN, logo_file=str(logo))
            self.assertEqual(r['action'], 'created')
            with self.assertRaises(SystemExit):  # #79 control arm is the logo too
                plans.create(79, root=Path(tmp), config=OPT_OUT, logo_file='acme.png')


class TreatmentValidation(unittest.TestCase):
    def test_thumbnail_archetypes_76_to_79(self):
        self.assertEqual(plans.validate_unit(
            77, {'archetype': {'archetype': 'face_emotion', 'face_file': 'f.png',
                               'emotion': 'surprise'}}, 'treatment', OPT_OUT), [])
        self.assertTrue(plans.validate_unit(
            77, {'archetype': {'archetype': 'control_generic'}}, 'treatment', OPT_OUT))
        self.assertTrue(plans.validate_unit(  # logo without opt-in never validates
            76, {'archetype': {'archetype': 'cited_company_logo', 'cited_company': 'Acme',
                               'logo_file': 'a.png'}}, 'treatment', OPT_OUT))
        self.assertEqual(plans.validate_unit(
            79, {'archetype': {'archetype': 'brand_name_text', 'brand_name': 'Acme'}},
            'treatment', OPT_OUT), [])
        self.assertEqual(plans.validate_unit(
            78, {'archetype': {'archetype': 'big_number_hero', 'number': '3x'}},
            'treatment', OPT_OUT), [])

    def test_hook_first_81(self):
        good = {'opening': {'style': 'hook_first', 'hook_seconds': 2.5, 'impact': 'It doubled.'}}
        self.assertEqual(plans.validate_unit(81, good, 'treatment'), [])
        late = {'opening': {'style': 'hook_first', 'hook_seconds': 9, 'impact': 'It doubled.'}}
        self.assertTrue(plans.validate_unit(81, late, 'treatment'))
        self.assertEqual(plans.validate_unit(
            81, {'opening': {'style': 'context_first'}}, 'control'), [])

    def test_structure_82_and_motion_83_and_closing_84(self):
        self.assertEqual(plans.validate_unit(82, {'structure': {
            'style': 'hero_plus_shorts', 'hero_stories': 1, 'shorts': 2}}, 'treatment'), [])
        self.assertTrue(plans.validate_unit(82, {'structure': {
            'style': 'hero_plus_shorts', 'hero_stories': 2, 'shorts': 1}}, 'treatment'))
        self.assertEqual(plans.validate_unit(83, {'motion': {
            'style': 'continuous_motion', 'motion_share': 0.9, 'max_static_seconds': 2}},
            'treatment'), [])
        self.assertTrue(plans.validate_unit(83, {'motion': {
            'style': 'continuous_motion', 'motion_share': 0.4}}, 'treatment'))
        self.assertEqual(plans.validate_unit(84, {'closing': {
            'style': 'recap_next_hook', 'recap': 'Today: A and B.',
            'next_episode_hook': 'Tomorrow: C.'}}, 'treatment'), [])
        self.assertTrue(plans.validate_unit(84, {'closing': {
            'style': 'recap_next_hook', 'recap': 'Today: A.'}}, 'treatment'))

    def test_shorter_shorts_85(self):
        good = {'short_length': {'baseline_seconds': 80, 'duration_seconds': 60,
                                 'story_ids': ['s1'], 'control_story_ids': ['s1']}}
        self.assertEqual(plans.validate_unit(85, good, 'treatment'), [])
        barely = {'short_length': {'baseline_seconds': 80, 'duration_seconds': 78}}
        self.assertTrue(plans.validate_unit(85, barely, 'treatment'))
        other_content = {'short_length': {'baseline_seconds': 80, 'duration_seconds': 60,
                                          'story_ids': ['s2'], 'control_story_ids': ['s1']}}
        self.assertTrue(plans.validate_unit(85, other_content, 'treatment'))

    def test_analyze_uses_the_plans_window_and_rule(self):
        rows = ([{'window': 'youtube_episode_48h', 'variant': 'control',
                  'retention_30s': v} for v in (0.50, 0.52, 0.51)] +
                [{'window': 'youtube_episode_48h', 'variant': 'treatment',
                  'retention_30s': v} for v in (0.60, 0.62, 0.61)] +
                [{'window': 'youtube_episode_7d', 'variant': 'treatment',
                  'retention_30s': 0.99}])  # other window: ignored
        r = plans.analyze(81, rows)
        self.assertEqual(r['decision'], 'adopt_treatment')
        self.assertEqual(r['treatment']['n'], 3)


if __name__ == '__main__':
    unittest.main()
