"""Several channels on one machine (#95), the topic queue (#93) and content types (#92)."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from newsreel import content, env, pubqueue, topics, util


class Channels(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.p = mock.patch.object(util, 'channels_dir', lambda: self.tmp)
        self.p.start()
        for name, tz in (('tech', 'Europe/Lisbon'), ('kids', 'America/Sao_Paulo')):
            util.write(self.tmp / name / 'channel.json', {'channel': {'name': name.title(), 'timezone': tz},
                                                         'platforms': {'bluesky': {'enabled': name == 'tech', 'slots': ['08:00' if name == 'tech' else '18:00']}}})

    def tearDown(self):
        util.use_channel(None); self.p.stop(); shutil.rmtree(self.tmp, ignore_errors=True)

    def test_each_channel_has_its_own_config_episodes_and_data(self):
        util.use_channel('tech')
        self.assertEqual(util.cfg('channel.name'), 'Tech'); self.assertEqual(util.data_dir(), self.tmp / 'tech' / 'data')
        self.assertEqual(util.episodes_dir(), self.tmp / 'tech' / 'episodes')
        util.use_channel('kids')
        self.assertEqual(util.cfg('channel.timezone'), 'America/Sao_Paulo'); self.assertEqual(util.data_dir(), self.tmp / 'kids' / 'data')
        util.use_channel(None)
        self.assertEqual(util.CONFIG, util.ROOT / 'config' / 'channel.json'); self.assertEqual(util.data_dir(), util.ROOT / 'data')

    def test_platforms_and_queues_do_not_mix(self):
        from newsreel import social
        util.use_channel('tech'); self.assertEqual(social.enabled(), ['bluesky'])
        topics.add('Local LLMs'); q_tech = topics.qfile()
        util.use_channel('kids'); self.assertEqual(social.enabled(), [])
        self.assertEqual(topics.listing()['topics'], []); self.assertNotEqual(topics.qfile(), q_tech)
        self.assertNotEqual(pubqueue.qfile(), self.tmp / 'tech' / 'data' / 'publish-queue.json')

    def test_tokens_are_per_channel(self):
        with mock.patch.dict('os.environ', {'NEWSREEL_HOME': str(self.tmp / 'home')}):
            util.use_channel('tech')
            self.assertEqual(env.expand('~/.newsreel/x-token.json'), self.tmp / 'home' / 'channels' / 'tech' / 'x-token.json')
            util.use_channel(None)
            self.assertEqual(env.expand('~/.newsreel/x-token.json'), self.tmp / 'home' / 'x-token.json')

    def test_bad_names_are_refused(self):
        for bad in ('../etc', 'A B', 'x' * 41):
            with self.assertRaises(SystemExit):
                util.use_channel(bad)

    def test_list_channels(self):
        names = [c['name'] for c in util.list_channels()]
        self.assertEqual(names, [None, 'kids', 'tech'])


class Topics(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.p = mock.patch.object(topics, 'data_dir', lambda: self.tmp); self.p.start()

    def tearDown(self):
        self.p.stop(); shutil.rmtree(self.tmp, ignore_errors=True)

    def subjects(self):
        return [t['subject'] for t in topics.listing()['topics']]

    def test_add_reorder_schedule_and_next(self):
        a = topics.add('A')['added']['id']; topics.add('B'); c = topics.add('C', at=1)['added']['id']
        self.assertEqual(self.subjects(), ['C', 'A', 'B'])
        topics.move(c, 3); self.assertEqual(self.subjects(), ['A', 'B', 'C'])
        topics.schedule(c, '2026-12-20')
        self.assertEqual(topics.next_topic('2026-12-19')['topic']['subject'], 'A')
        self.assertEqual(topics.next_topic('2026-12-20')['topic']['subject'], 'C')  # scheduled and due wins
        topics.done(a, 'episodes/2026-12-19')
        self.assertEqual(self.subjects(), ['B', 'C']); self.assertEqual(topics.listing(True)['topics'][-1]['status'], 'done')

    def test_only_future_topics_means_none_today(self):
        topics.add('Later', on='2027-01-01')
        r = topics.next_topic('2026-12-12')
        self.assertIsNone(r['topic']); self.assertEqual(r['next_scheduled'], '2027-01-01')

    def test_duplicates_and_bad_dates_are_refused(self):
        topics.add('Same')
        with self.assertRaises(SystemExit):
            topics.add('same')
        with self.assertRaises(SystemExit):
            topics.add('Other', on='12/20/2026')


class ContentTypes(unittest.TestCase):
    def test_overrides_merge_on_the_type(self):
        conf = {'content.type': 'long-form', 'content.pipeline': {'minutes': [10, 15]}}
        with mock.patch.object(content, 'cfg', lambda k, d=None: conf.get(k, d)):
            p = content.pipeline()
        self.assertEqual(p['minutes'], [10, 15]); self.assertEqual(p['chapters'], 'required')

    def test_config_rejects_unknown_pipeline_keys(self):
        try:
            from newsreel import config_model as cm
        except ImportError:
            self.skipTest('pydantic (the ui extra) is not installed')
        base = cm.merged({})
        bad = json.loads(json.dumps(base)); bad['content']['pipeline'] = {'speed': 2}
        self.assertTrue(cm.validate(bad))
        good = json.loads(json.dumps(base)); good['content']['pipeline'] = {'minutes': [6, 10]}
        self.assertEqual(cm.validate(good), [])


if __name__ == '__main__':
    unittest.main()
