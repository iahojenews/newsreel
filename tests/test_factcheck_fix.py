import json
import shutil
import tempfile
import unittest
from pathlib import Path

from newsreel import factcheck


class Spec:
    label = 'test'


def edition():
    root = Path(tempfile.mkdtemp()); unit = root / 'episode.json'
    (root / 'script').mkdir()
    unit.write_text(json.dumps({'language': 'pt-BR', 'sources': [{'id': 's1', 'title': 'T', 'excerpt': 'A loja tem 300 lojas.'}],
                                'script_turns': [{'id': 't1', 'text': 'A empresa tem 300 lojas. Ela fatura 9 bilhões.'},
                                                 {'id': 't2', 'text': 'Isso foi anunciado ontem.'}]}), encoding='utf-8')
    return root, unit


class Fix(unittest.TestCase):
    def test_rewrite_then_check_passes(self):
        root, unit = edition(); self.addCleanup(shutil.rmtree, root)
        calls = []

        def chat(spec, msgs, schema=None, max_tokens=0):
            calls.append(schema)
            if schema is factcheck.FIX_SCHEMA:
                return {'data': {'turns': [{'turn': 1, 'text': 'A empresa tem 300 lojas.'}]}}
            text = msgs[0]['content']
            bad = 'bilhões' in text.split('TURNS')[-1]
            return {'data': {'claims': [{'turn': 1, 'claim': '300 lojas', 'verdict': 'supported', 'source_id': 's1', 'note': ''}]
                             + ([{'turn': 1, 'claim': 'fatura 9 bilhões', 'verdict': 'unsupported', 'source_id': '', 'note': ''}] if bad else [])}}
        factcheck.check(unit, Spec(), chat)
        fc = factcheck.fix(unit, Spec(), chat)
        self.assertTrue(fc['ok']); self.assertEqual(fc['fixes'][0]['action'], 'rewritten')
        turns = json.loads(unit.read_text(encoding='utf-8'))['script_turns']
        self.assertEqual(turns[0]['text'], 'A empresa tem 300 lojas.'); self.assertEqual(turns[0]['voice_text'], turns[0]['text'])
        self.assertTrue((root / 'script' / 'factcheck-fixes.json').exists())

    def test_sentence_removed_when_rewrites_fail(self):
        root, unit = edition(); self.addCleanup(shutil.rmtree, root)

        def chat(spec, msgs, schema=None, max_tokens=0):
            if schema is factcheck.FIX_SCHEMA:
                return {'data': {'turns': []}}
            return {'data': {'claims': [{'turn': 1, 'claim': 'fatura 9 bilhões', 'verdict': 'unsupported', 'source_id': '', 'note': ''},
                                        {'turn': 2, 'claim': 'anunciado ontem', 'verdict': 'unsupported', 'source_id': '', 'note': ''}]}}
        factcheck.check(unit, Spec(), chat)
        fc = factcheck.fix(unit, Spec(), chat, tries=1)
        self.assertTrue(fc['ok']); self.assertEqual(fc['unsupported'], 0)
        turns = json.loads(unit.read_text(encoding='utf-8'))['script_turns']
        self.assertEqual([t['text'] for t in turns], ['A empresa tem 300 lojas.'])
        self.assertIn('turn removed', [x['action'] for x in fc['fixes']])
