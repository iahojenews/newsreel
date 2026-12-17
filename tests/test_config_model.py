import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    from newsreel import config_model as cm
except ImportError:  # the ui extra is not installed
    cm = None
from newsreel import util

EXAMPLE = Path(__file__).resolve().parents[1] / 'config' / 'channel.example.json'


@unittest.skipIf(cm is None, 'needs the ui extra (pydantic)')
class ConfigModel(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); root = Path(self.t.name)
        (root / 'config').mkdir(); self.example = root / 'config' / 'channel.example.json'
        self.example.write_text(EXAMPLE.read_text(encoding='utf-8'), encoding='utf-8')
        self.conf = root / 'config' / 'channel.json'
        for p in (mock.patch.object(util, 'EXAMPLE', self.example), mock.patch.object(util, 'CONFIG', self.conf)):
            p.start(); self.addCleanup(p.stop)
        util.reload_config(); self.addCleanup(util.reload_config)

    def tearDown(self):
        self.t.cleanup()

    def test_example_is_valid(self):
        self.assertEqual(cm.validate(), [])

    def test_invalid_config_is_not_saved(self):
        self.conf.write_text(json.dumps({'channel': {'name': 'Mine'}}))
        before = self.conf.read_bytes()
        r = cm.save({'schedule': {'produce_at': '25:00'}, 'brand': {'colors': {'primary': 'teal'}}, 'channel': {'timezone': 'Mars/Base'}})
        self.assertFalse(r['ok']); self.assertFalse(r['saved'])
        self.assertTrue(any(e.startswith('schedule.produce_at') for e in r['errors']))
        self.assertTrue(any('colors' in e for e in r['errors'])); self.assertTrue(any('time zone' in e for e in r['errors']))
        self.assertEqual(self.conf.read_bytes(), before); self.assertEqual(cm.backups(), [])

    def test_saves_only_the_delta(self):
        r = cm.save({'channel': {'name': 'Tech Today', 'language': 'pt-BR', 'timezone': 'America/Sao_Paulo'}, 'schedule': {'produce_at': '23:00'}})
        self.assertTrue(r['saved'])
        on_disk = json.loads(self.conf.read_text())
        self.assertEqual(on_disk, {'channel': {'name': 'Tech Today', 'language': 'pt-BR', 'timezone': 'America/Sao_Paulo'}})  # 23:00 is the default
        self.assertEqual(util.cfg('channel.name'), 'Tech Today')  # re-read at once
        self.assertEqual(cm.save({'channel': {'name': 'Tech Today'}})['note'], 'nothing changed')

    def test_backup_and_restore(self):
        cm.save({'channel': {'name': 'First'}})
        cm.save({'channel': {'name': 'Second'}})
        self.assertEqual(util.cfg('channel.name'), 'Second'); self.assertEqual(len(cm.backups()), 1)
        r = cm.restore()
        self.assertTrue(r['ok']); self.assertEqual(util.cfg('channel.name'), 'First')
        self.assertEqual(len(cm.backups()), 2)  # the current file was backed up before restoring
        with self.assertRaises(SystemExit):
            cm.restore('channel-nope.json')

    def test_restore_refuses_an_invalid_backup(self):
        cm.save({'channel': {'name': 'Ok'}}); cm.save({'channel': {'name': 'Ok2'}})
        bad = cm.backups_dir() / cm.backups()[0]; bad.write_text(json.dumps({'schedule': {'produce_at': 'x'}}))
        before = self.conf.read_bytes()
        self.assertFalse(cm.restore()['ok']); self.assertEqual(self.conf.read_bytes(), before)

    def test_unknown_sections_are_kept(self):
        self.conf.write_text(json.dumps({'custom': {'a': 1}}))
        cm.save({'channel': {'name': 'X'}})
        self.assertEqual(json.loads(self.conf.read_text())['custom'], {'a': 1})

    def test_llm_fields(self):
        self.assertFalse(cm.save({'llm': {'provider': 'nope'}})['ok'])
        self.assertTrue(cm.save({'llm': {'provider': 'anthropic-api', 'effort': 'high'}})['ok'])
        self.assertEqual(util.cfg('llm.effort'), 'high')

    def test_sources(self):
        ok = [{'name': 'Blog', 'url': 'https://example.com/blog', 'weight': 3}, {'name': 'Feed', 'url': 'https://example.com/rss', 'kind': 'rss', 'enabled': False}]
        r = cm.save({'sources': ok}, replace=('sources',))
        self.assertTrue(r['ok'], r); self.assertEqual(len(util.cfg('sources')), 2)
        for bad in ([{'name': 'x', 'url': 'ftp://a'}], [{'name': 'x', 'url': 'https://a.com', 'weight': 9}],
                    [{'name': 'x', 'url': 'https://a.com'}, {'name': 'X', 'url': 'https://b.com'}]):
            self.assertFalse(cm.save({'sources': bad}, replace=('sources',))['ok'])
        self.assertTrue(cm.save({'sources': []}, replace=('sources',))['ok'])
        self.assertEqual(util.cfg('sources'), [])

    def test_delta(self):
        self.assertEqual(cm.user_delta(cm.merged({})), {})
        self.assertEqual(cm.delta({'a': [1, 2], 'b': {'c': 1, 'd': 2}}, {'a': [1], 'b': {'c': 1, 'd': 2}}), {'a': [1, 2]})


class ConfigReload(unittest.TestCase):
    def test_config_follows_the_file(self):
        with tempfile.TemporaryDirectory() as t:
            ex = Path(t) / 'ex.json'; conf = Path(t) / 'c.json'
            ex.write_text(json.dumps({'a': {'b': 1}})); conf.write_text(json.dumps({'a': {'b': 2}}))
            with mock.patch.object(util, 'EXAMPLE', ex), mock.patch.object(util, 'CONFIG', conf):
                util.reload_config(); self.assertEqual(util.cfg('a.b'), 2)
                conf.write_text(json.dumps({'a': {'b': 33}}))
                self.assertEqual(util.cfg('a.b'), 33)
            util.reload_config()


if __name__ == '__main__':
    unittest.main()
