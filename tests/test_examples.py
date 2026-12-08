import json
import unittest
from pathlib import Path

from newsreel import manifest, scenes

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = [ROOT / 'examples/demo/episode.json', ROOT / 'examples/openui/episode.json',
            ROOT / 'examples/openui/shorts/github/short.json']


class Exemplos(unittest.TestCase):
    def test_validos(self):
        for p in EXAMPLES:
            with self.subTest(p=p.name):
                r = manifest.validate(p)
                self.assertTrue(r['ok'], r['errors'])

    def test_cenas_do_short_real_resolvem_sem_trecho_parado(self):
        unit = ROOT / 'examples/openui/shorts/github/short.json'
        d = json.loads(unit.read_text(encoding='utf-8'))
        aligned = json.loads((unit.parent / 'audio/captions-aligned.json').read_text(encoding='utf-8'))
        out = []
        for t in d['script_turns']:
            out += scenes.resolve(dict(lines=[t]), [t], aligned, zero_first=False)
        out[0]['t'] = 0.0
        speech = d['script_turns'][-1]['start'] + d['script_turns'][-1]['duration']
        self.assertEqual(scenes.gaps(out, speech), [])
        self.assertGreaterEqual(len({s['type'] for s in out}), 5)
        self.assertEqual([s['t'] for s in out], sorted(s['t'] for s in out))

    def test_descricao_do_short(self):
        d = manifest.load_unit(ROOT / 'examples/openui/shorts/github/short.json')
        self.assertEqual(d[0]['format'], 'short')
        self.assertEqual(d[1]['format'], 'episode')


if __name__ == '__main__':
    unittest.main()
