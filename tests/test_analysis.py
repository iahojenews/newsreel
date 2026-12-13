"""Aggregation (#86), lightweight ranker (#87), offline model (#88).

Every row is synthetic, generated here with a known pattern so the arithmetic
can be checked; nothing is a real channel result.
"""
import unittest

from newsreel import analysis as an

W = 'youtube_episode_48h'


def row(variant='control', archetype='control_generic', topic='models', value=5.0,
        window=W, metric='impressions_ctr', impressions=2000, **extra):
    return {'window': window, 'platform': 'youtube',
            'experiment': {'variant': variant, 'archetype': archetype, 'topic': topic},
            'metrics': {metric: value, 'impressions': impressions}, **extra}


class Aggregate86(unittest.TestCase):
    def test_groups_by_archetype_and_topic_with_ci(self):
        rows = [row(value=v) for v in (4.0, 5.0, 6.0)] + \
               [row(archetype='big_number_hero', value=v) for v in (7.0, 8.0, 9.0)] + \
               [row(value=99.0, window='youtube_episode_7d')]  # other window: excluded
        r = an.aggregate(rows, 'impressions_ctr', W)
        self.assertEqual(r['observations'], 6)
        g = r['groups']['control_generic|models']
        self.assertEqual((g['n'], g['mean'], g['median']), (3, 5.0, 5.0))
        self.assertLess(g['ci95'][0], 5.0)
        self.assertGreater(g['ci95'][1], 5.0)
        self.assertTrue(g['conclusive'])

    def test_inconclusive_below_samples_or_impressions(self):
        few = an.aggregate([row(value=5.0), row(value=6.0)], 'impressions_ctr', W)
        self.assertFalse(few['groups']['control_generic|models']['conclusive'])
        thin = an.aggregate([row(value=5.0, impressions=100) for _ in range(3)],
                            'impressions_ctr', W)
        reasons = thin['groups']['control_generic|models']['inconclusive_reasons']
        self.assertTrue(any('impressions' in x for x in reasons))

    def test_compare_decision_rule(self):
        rows = [row(value=v) for v in (5.0, 5.1, 4.9)] + \
               [row(variant='treatment', archetype='face_emotion', value=v)
                for v in (6.0, 6.1, 5.9)]
        r = an.compare(rows, 'impressions_ctr', W, 'control', 'treatment')
        self.assertEqual(r['decision'], 'adopt_treatment')
        self.assertAlmostEqual(r['relative_lift'], 0.2, places=6)
        flat = [row(value=5.0) for _ in range(3)] + \
               [row(variant='treatment', value=5.2) for _ in range(3)]
        self.assertEqual(an.compare(flat, 'impressions_ctr', W,
                                    'control', 'treatment')['decision'], 'keep_control')
        short = [row(value=5.0) for _ in range(2)] + \
                [row(variant='treatment', value=9.0) for _ in range(3)]
        self.assertEqual(an.compare(short, 'impressions_ctr', W,
                                    'control', 'treatment')['decision'], 'inconclusive')


def synthetic_labelled(n, metric='impressions_ctr'):
    """Deterministic synthetic rows: big_number_hero beats control by construction."""
    rows = []
    for i in range(n):
        hero = i % 2 == 0
        rows.append(row(variant='treatment' if hero else 'control',
                        archetype='big_number_hero' if hero else 'control_generic',
                        topic='models' if i % 3 else 'research',
                        value=(8.0 if hero else 5.0) + (i % 5) * 0.1,
                        metric=metric, duration_seconds=600 + i,
                        title_chars=40, thumbnail_words=3, stories=3))
    return rows


class Ranker87(unittest.TestCase):
    def test_gate_at_30_labelled(self):
        r = an.ranker(synthetic_labelled(29), 'impressions_ctr', W)
        self.assertFalse(r['ready'])
        self.assertEqual(r['ranking'], [])
        r = an.ranker(synthetic_labelled(30), 'impressions_ctr', W)
        self.assertTrue(r['ready'])
        self.assertEqual(r['suggestion'], 'big_number_hero')
        self.assertEqual(r['action'], 'suggest_only')

    def test_decision_needs_two_batches(self):
        r = an.ranker(synthetic_labelled(40), 'impressions_ctr', W)
        self.assertEqual(an.ranker_decision(r, 1)['decision'], 'none')
        d = an.ranker_decision(r, 2)
        self.assertEqual(d['decision'], 'adopt_suggestion')

    def test_shrinkage_pulls_small_samples_to_the_prior(self):
        rows = synthetic_labelled(30)
        rows.append(row(archetype='face_emotion', value=20.0))  # one lucky outlier
        r = an.ranker(rows, 'impressions_ctr', W)
        face = next(x for x in r['ranking'] if x['value'] == 'face_emotion')
        self.assertLess(face['score'], face['mean'])  # shrunk, not taken at face value


class Offline88(unittest.TestCase):
    def test_gate_at_100_labelled(self):
        r = an.train_offline(synthetic_labelled(99), 'impressions_ctr', W)
        self.assertFalse(r['ready'])
        self.assertIn('1 missing', r['reason'])
        with self.assertRaises(SystemExit):
            an.predict_offline(r, {'archetype': 'big_number_hero'})

    def test_trains_and_predicts_on_synthetic_pattern(self):
        model = an.train_offline(synthetic_labelled(120), 'impressions_ctr', W)
        self.assertTrue(model['ready'])
        self.assertEqual(model['labelled'], 120)
        self.assertEqual(model['validation_holdout']['n'], 24)
        hero = an.predict_offline(model, {'archetype': 'big_number_hero', 'topic': 'models',
                                          'duration_seconds': 600, 'title_chars': 40,
                                          'thumbnail_words': 3, 'stories': 3})
        control = an.predict_offline(model, {'archetype': 'control_generic', 'topic': 'models',
                                             'duration_seconds': 600, 'title_chars': 40,
                                             'thumbnail_words': 3, 'stories': 3})
        self.assertGreater(hero, control)
        self.assertGreater(model['validation_holdout']['r2'], 0.5)

    def test_retention_target_and_bad_target(self):
        rows = synthetic_labelled(100, metric='retention_30s')
        for r in rows:  # scale the synthetic values into a retention range
            r['metrics']['retention_30s'] /= 10
        self.assertTrue(an.train_offline(rows, 'retention_30s', W)['ready'])
        with self.assertRaises(SystemExit):
            an.train_offline(rows, 'views', W)


if __name__ == '__main__':
    unittest.main()
