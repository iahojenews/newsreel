"""Bandit (#90) and off-policy evaluation (#91) on synthetic data with fixed seeds.

No real channel data: the archetypes, impressions and rewards here are invented, and every random
draw is seeded so a failure means the code changed, not that the dice did.
"""
import random
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from newsreel import bandit, ope


def row(arm, impressions, ctr, video='v1', window='youtube_episode_48h'):
    return {'platform': 'youtube', 'video': video, 'window': window,
            'experiment': {'id': 'thumb-archetypes', 'variant': arm},
            'metrics': {'impressions': impressions, 'impressions_ctr': ctr}}


class Bandit(unittest.TestCase):
    def state(self):
        return bandit.new_state(['big-number', 'question', 'face'], prior=(1.0, 19.0))

    def test_posterior_update_from_metrics_rows(self):
        st = self.state()
        r = bandit.apply_readings(st, [row('big-number', 10000, 8.0), row('question', 10000, 4.0, 'v2')])
        self.assertEqual(r['applied_readings'], 2)
        s = bandit.summary(st)
        self.assertAlmostEqual(s['big-number']['mean_ctr'], 801 / 10020, places=4)
        self.assertGreater(s['big-number']['mean_ctr'], s['question']['mean_ctr'])
        self.assertEqual(s['face']['impressions'], 0)

    def test_readings_apply_once_and_small_ones_are_skipped(self):
        st = self.state()
        rows = [row('face', 5000, 6.0), row('face', 500, 20.0, 'v2')]  # second is below the floor
        bandit.apply_readings(st, rows)
        again = bandit.apply_readings(st, rows)
        self.assertEqual(again['applied_readings'], 0)
        self.assertEqual(st['arms']['face']['impressions'], 5000)
        self.assertTrue(any('concludes nothing' in x['why'] for x in again['skipped']))

    def test_exploration_floor_bounds_every_probability(self):
        st = self.state()
        bandit.apply_readings(st, [row('big-number', 100000, 12.0), row('question', 100000, 2.0, 'v2'),
                                   row('face', 100000, 2.0, 'v3')])
        pol = bandit.policy(st, floor=0.05, seed=7)
        self.assertAlmostEqual(sum(pol.values()), 1.0, places=9)
        self.assertGreaterEqual(min(pol.values()), 0.05)
        self.assertGreater(pol['big-number'], 0.8)
        with self.assertRaises(ValueError):
            bandit.policy(st, floor=0.34, seed=7)  # 3 arms: floor must stay below 1/3

    def test_choose_is_seeded_and_logs_propensity(self):
        st = self.state()
        a, b = bandit.choose(st, seed=42), bandit.choose(st, seed=42)
        self.assertEqual(a['arm'], b['arm'])
        self.assertEqual(a['propensity'], a['policy'][a['arm']])
        self.assertGreaterEqual(a['propensity'], bandit.settings()['floor'])

    def test_weekly_update_runs_once_per_iso_week(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / 'thumbnail.json'
            st = self.state()
            monday = date(2026, 12, 7)  # a Monday
            r1 = bandit.weekly_update(st, rows=[row('face', 5000, 6.0)], today=monday, path=f)
            self.assertTrue(r1['updated']); self.assertEqual(r1['applied_readings'], 1)
            r2 = bandit.weekly_update(bandit.load(f), rows=[row('face', 5000, 6.0, 'v9')],
                                      today=date(2026, 12, 11), path=f)  # same week
            self.assertFalse(r2['updated'])
            r3 = bandit.weekly_update(bandit.load(f), rows=[row('face', 5000, 6.0, 'v9')],
                                      today=date(2026, 12, 14), path=f)  # next week
            self.assertTrue(r3['updated']); self.assertEqual(r3['applied_readings'], 1)

    def test_assignment_log_roundtrip(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / 'assignments.jsonl'
            bandit.record_assignment(bandit.choose(self.state(), seed=1), path=f)
            got = bandit.assignments(f)
            self.assertEqual(len(got), 1)
            self.assertIn('propensity', got[0])


class Ope(unittest.TestCase):
    """Known ground truth: arm A pays 0.10, arm B pays 0.04, logging was uniform."""

    def log(self, n=4000, seed=3):
        rng = random.Random(seed)
        out = []
        for _ in range(n):
            arm = 'A' if rng.random() < 0.5 else 'B'
            reward = 1.0 if rng.random() < (0.10 if arm == 'A' else 0.04) else 0.0
            out.append({'arm': arm, 'reward': reward, 'propensity': 0.5})
        return out

    def test_ips_and_dr_recover_the_known_policy_value(self):
        ev = ope.evaluate(self.log(), {'A': 1.0, 'B': 0.0})
        self.assertAlmostEqual(ev['ips']['value'], 0.10, delta=0.02)
        self.assertAlmostEqual(ev['dr']['value'], 0.10, delta=0.02)
        self.assertLess(ev['dr']['ci95'][0], 0.10)
        self.assertGreater(ev['dr']['ci95'][1], 0.10)
        self.assertAlmostEqual(ev['snips']['value'], 0.10, delta=0.02)
        # DR with a good reward model is tighter than raw IPS
        self.assertLess(ev['dr']['se'], ev['ips']['se'])

    def test_dr_with_true_reward_model_is_exact_on_average(self):
        ev = ope.evaluate(self.log(), {'A': 0.8, 'B': 0.2}, q_hat={'A': 0.10, 'B': 0.04})
        self.assertAlmostEqual(ev['dr']['value'], 0.8 * 0.10 + 0.2 * 0.04, delta=0.01)

    def test_gate_promotes_a_clear_winner_and_blocks_the_rest(self):
        log = self.log()
        good = ope.promotion_gate(log, {'A': 1.0}, incumbent_value=0.07)
        self.assertTrue(good['promote'], good['reasons'])
        weak = ope.promotion_gate(log, {'B': 1.0}, incumbent_value=0.07)
        self.assertFalse(weak['promote'])
        tiny = ope.promotion_gate(log[:10], {'A': 1.0}, incumbent_value=0.0)
        self.assertFalse(tiny['promote'])
        self.assertTrue(any('logged records' in r for r in tiny['reasons']))

    def test_gate_blocks_no_overlap_and_dominating_weights(self):
        log = [{'arm': 'A', 'reward': 1.0, 'propensity': 0.001}] + \
              [{'arm': 'B', 'reward': 0.0, 'propensity': 0.999} for _ in range(99)]
        r = ope.promotion_gate(log, {'A': 1.0}, incumbent_value=0.0)
        self.assertFalse(r['promote'])
        self.assertTrue(any('weight' in x or 'effective sample' in x for x in r['reasons']))
        unseen = ope.promotion_gate(self.log(200), {'A': 0.5, 'C': 0.5}, incumbent_value=0.0)
        self.assertFalse(unseen['promote'])
        self.assertTrue(any('never logged' in x for x in unseen['reasons']))

    def test_bad_logs_and_policies_are_refused(self):
        with self.assertRaises(ValueError):
            ope.evaluate([{'arm': 'A', 'reward': 2.0, 'propensity': 0.5}], {'A': 1.0})
        with self.assertRaises(ValueError):
            ope.evaluate([{'arm': 'A', 'reward': 1.0, 'propensity': 0}], {'A': 1.0})
        with self.assertRaises(ValueError):
            ope.evaluate(self.log(10), {'A': 0.5})

    def test_bandit_log_feeds_ope(self):
        """The propensity the bandit logs is exactly what OPE consumes."""
        st = bandit.new_state(['big-number', 'question'], prior=(1.0, 19.0))
        rng = random.Random(11)
        truth = {'big-number': 0.09, 'question': 0.05}
        log = []
        for i in range(600):
            a = bandit.choose(st, seed=1000 + i)
            log.append({'arm': a['arm'], 'propensity': a['propensity'],
                        'reward': 1.0 if rng.random() < truth[a['arm']] else 0.0})
        ev = ope.evaluate(log, {'big-number': 1.0})
        self.assertAlmostEqual(ev['dr']['value'], 0.09, delta=0.035)


if __name__ == '__main__':
    unittest.main()
