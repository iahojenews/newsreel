"""Local-first audit (#98): the shipped default is measured, not assumed; gaps say how they close."""
import copy
import json
import unittest
from pathlib import Path

from newsreel import localfirst

EXAMPLE = json.loads((Path(__file__).resolve().parents[1] / 'config' / 'channel.example.json').read_text())


class Audit(unittest.TestCase):
    def test_shipped_default_still_needs_a_paid_licence(self):
        r = localfirst.audit(copy.deepcopy(EXAMPLE))
        self.assertFalse(r['ok'])
        by = {s['step']: s for s in r['steps']}
        self.assertEqual(by['script draft']['status'], 'paid')       # claude-code is the default writer
        self.assertEqual(by['voice']['status'], 'free')
        self.assertEqual(by['scenes and render']['status'], 'free')
        self.assertEqual(by['research']['status'], 'pending')        # no local browsing harness yet
        self.assertTrue(all(s['action'] for s in r['gaps']))

    def test_local_mode_closes_the_closable_gaps(self):
        cfg = copy.deepcopy(EXAMPLE)
        cfg['llm'].update(provider='openai-compatible', model='qwen3:8b', mode='local')
        cfg['llm']['local']['model'] = 'qwen3:8b'
        cfg['platforms']['youtube']['publish_via'] = 'api'
        r = localfirst.audit(cfg)
        self.assertTrue(r['ok'], r['gaps'])
        by = {s['step']: s['status'] for s in r['steps']}
        self.assertEqual(by['script draft'], 'free')
        self.assertEqual(by['script review'], 'free')
        self.assertEqual(by['publishing'], 'free')
        # the honest remainder stays pending, it does not silently become free
        self.assertEqual(by['research'], 'pending')
        self.assertEqual(by['scheduling'], 'pending')

    def test_hybrid_review_is_the_paid_step(self):
        cfg = copy.deepcopy(EXAMPLE)
        cfg['llm'].update(mode='hybrid')
        cfg['llm']['local']['model'] = 'qwen3:8b'
        by = {s['step']: s for s in localfirst.audit(cfg)['steps']}
        self.assertEqual(by['script draft']['status'], 'free')
        self.assertEqual(by['script review']['status'], 'paid')
        self.assertIn('mode=local', by['script review']['action'])

    def test_x_and_scheduler_are_paid_distribution(self):
        cfg = copy.deepcopy(EXAMPLE)
        cfg['platforms']['x']['enabled'] = True
        by = {s['step']: s for s in localfirst.audit(cfg)['steps']}
        self.assertEqual(by['publishing']['status'], 'paid')
        cfg['distribution']['scheduler'] = {'enabled': True, 'provider': 'buffer'}
        by = {s['step']: s for s in localfirst.audit(cfg)['steps']}
        self.assertIn('scheduler', by['publishing']['path'])

    def test_suggested_patch_needs_a_local_model_first(self):
        r = localfirst.suggested_patch(copy.deepcopy(EXAMPLE))
        self.assertIsNone(r['patch'])
        self.assertIn('llm.local.model', r['blocked_by'])
        cfg = copy.deepcopy(EXAMPLE)
        cfg['llm']['local']['model'] = 'qwen3:8b'
        r = localfirst.suggested_patch(cfg)
        self.assertEqual(r['patch']['llm']['mode'], 'local')
        self.assertEqual(r['patch']['llm']['provider'], 'openai-compatible')
        self.assertEqual(r['patch']['platforms']['youtube']['publish_via'], 'api')
        # applying the patch really does close the paid steps
        merged = copy.deepcopy(cfg)
        merged['llm'].update(r['patch']['llm'])
        merged['platforms']['youtube'].update(r['patch']['platforms']['youtube'])
        self.assertTrue(localfirst.audit(merged)['ok'])


if __name__ == '__main__':
    unittest.main()
