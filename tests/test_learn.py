import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from newsreel import channel_import as ci, learn, results, suggest

NOW = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)


def post(i, views, age, duration=None, title='Notícia do dia', hour=12, platform='youtube', **counts):
    when = (NOW - timedelta(days=age)).replace(hour=hour)
    return {'platform': platform, 'id': f'v{i}', 'title': title, 'published_at': when.isoformat(), 'duration_s': duration,
            'age_days': age, 'counts': {'views': views, **counts}, 'references': {'status': 'unknown', 'items': []}}


def channel():
    """20 videos: the Shorts get 4x the views of long videos of the same age; titles about 'agentes' do better."""
    rows = []
    for i in range(20):
        age = 5 + i * 9
        short = i % 2 == 0
        base = 200 * (1 + age) ** .5
        views = int(base * (4 if short else 1))
        rows.append(post(i, views, age, 45 if short else 900,
                         title=('Agentes de IA chegam' if i % 4 == 0 else 'Resumo do dia em IA'),
                         average_view_percentage=80 if short else 40, subscribers_gained=round(views * (.001 if short else .01)),
                         subscribers_lost=0))
        rows[-1]['traffic_sources'] = {'SHORTS': .6, 'YT_SEARCH': .3, 'EXT_URL': .01}
    return rows


class Learn(unittest.TestCase):
    def test_age_is_taken_out(self):
        rows = [post(i, int(100 * (1 + a)), a) for i, a in enumerate([1, 3, 10, 30, 60, 90, 120, 200, 300, 365])]
        gaps = [g for _, g in learn.adjusted(rows, 'views')]
        self.assertLess(max(abs(g) for g in gaps), .05)  # views that only grew with age: every post is typical

    def test_findings_and_brief(self):
        d = learn.platform(channel(), timezone.utc)
        top = d['findings'][0]
        self.assertIn((top['feature'], top['value']), {('format', 'short'), ('duration', 'under-1m'), ('format', 'long'), ('duration', '10-20m')})
        short = next(x for x in d['findings'] if (x['feature'], x['value']) == ('format', 'short'))
        self.assertGreater(short['lift'], 3); self.assertEqual(short['n'], 10)
        q = {(x['outcome'], x['feature'], x['value']): x for x in d['quality']}
        self.assertEqual((q[('average_view_percentage', 'format', 'short')]['a'], q[('average_view_percentage', 'format', 'short')]['b']), (80, 40))
        self.assertIn(('subs_per_1k', 'format', 'long'), q)  # long videos bring more subscribers per view
        self.assertNotIn(('average_view_percentage', 'format', 'long'), q)  # one side of a two-sided trait
        self.assertEqual(d['traffic'], {'SHORTS': .6, 'YT_SEARCH': .3})
        self.assertIn('typical', d); self.assertIn('average_view_percentage', d['typical'])
        self.assertIn('agentes', d['words_up'])
        text = learn.brief({'platforms': {'youtube': d}})
        self.assertIn('<', '<' + text); self.assertIn('Shorts got about', text); self.assertIn('of posts of the same age', text)

    def test_outcomes_need_enough_views_for_rates(self):
        o = learn.outcomes({'counts': {'views': 50, 'subscribers_gained': 5, 'average_view_percentage': 41.2, 'retention_30s': .62}})
        self.assertEqual(o, {'average_view_percentage': 41.2, 'retention_30s': 62.0})
        o = learn.outcomes({'counts': {'reach': 2000, 'follows': 4, 'saves': 10, 'shares': 6}})
        self.assertEqual((o['follows_per_1k'], o['saves_per_1k'], o['shares_per_1k']), (2.0, 5.0, 3.0))

    def test_too_few_posts_say_nothing(self):
        self.assertIsNone(learn.platform(channel()[:6]))
        self.assertEqual(learn.brief({}), ''); self.assertEqual(learn.next_tests({}), [])

    def test_no_finding_when_the_gap_is_small(self):
        rows = [post(i, 1000 + (50 if i % 2 else 0), 30, 45 if i % 2 else 900) for i in range(20)]
        self.assertEqual([x for x in learn.platform(rows, timezone.utc)['findings'] if x['feature'] == 'format'], [])

    def test_interactions_when_there_are_no_views(self):
        rows = [{'platform': 'facebook', 'id': str(i), 'title': 'x', 'age_days': 10, 'counts': {'likes': i, 'comments': 1}} for i in range(10)]
        self.assertEqual(learn.metric_of(rows), 'interactions')

    def test_build_reads_the_imports_and_feeds_results_and_suggest(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            with mock.patch.object(ci, 'data_dir', lambda: root), mock.patch.object(learn, 'data_dir', lambda: root):
                ci.save('youtube', channel(), NOW)
                r = learn.build(now=NOW)
                self.assertEqual(r['platforms']['youtube']['posts'], 20)
                tests = results.next_tests([])
                self.assertEqual(tests[0]['key'], 'history_good'); self.assertEqual(tests[-1]['key'], 'first')
                self.assertEqual(tests[0]['kw']['platform'], 'YouTube')
                for x in tests:
                    x['why'].format(**x['kw'])  # every placeholder is filled
                self.assertTrue(any(x['key'].startswith('history_q_') for x in tests))
                self.assertEqual(learn.word_weights().get('agentes'), 1)
                c = {'title': 'Novos agentes da OpenAI', 'origin': 'HN', 'ts': None}
                self.assertGreater(suggest.score(c, set(), 0, learn.word_weights()), suggest.score(c, set(), 0, {}))


class Prompts(unittest.TestCase):
    def test_draft_prompt_carries_the_history_as_data(self):
        from newsreel import hybrid
        with mock.patch.object(learn, 'brief', lambda: 'What has worked on this channel before:\n- YouTube: Shorts got about 4x'):
            text = hybrid._fill(hybrid.prompt('draft'), {'format': 'short'})
        self.assertIn('<channel_history>\nWhat has worked', text); self.assertNotIn('{history}', text)

    def test_history_scopes_only_when_asked(self):
        from newsreel import oauth
        app = {'client_key': 'k'}
        self.assertNotIn('video.list', oauth.authorize_url('tiktok', app, 's', 'c'))
        with mock.patch('newsreel.util.cfg', lambda k, d=None: True if k == 'learning.history_scopes' else d):
            self.assertIn('video.list', oauth.authorize_url('tiktok', app, 's', 'c'))
