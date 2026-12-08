import json
import unittest
from pathlib import Path

from newsreel import i18n, manifest, scenes

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = [ROOT / 'examples/demo/episode.json', ROOT / 'examples/demo/shorts/demo/short.json',
            ROOT / 'examples/openui/episode.json', ROOT / 'examples/openui/shorts/github/short.json']


class Examples(unittest.TestCase):
    def test_valid(self):
        for p in EXAMPLES:
            with self.subTest(p=str(p.relative_to(ROOT))):
                r = manifest.validate(p)
                self.assertTrue(r['ok'], r['errors'])

    def test_real_short_scenes_resolve_without_idle_stretch(self):
        unit = ROOT / 'examples/openui/shorts/github/short.json'
        d = json.loads(unit.read_text(encoding='utf-8')); i18n.use(d)
        aligned = json.loads((unit.parent / 'audio/captions-aligned.json').read_text(encoding='utf-8'))
        out = []
        for t in d['script_turns']:
            out += scenes.resolve(dict(lines=[t]), [t], aligned, zero_first=False)
        out[0]['t'] = 0.0
        speech = d['script_turns'][-1]['start'] + d['script_turns'][-1]['duration']
        self.assertEqual(scenes.gaps(out, speech), [])
        self.assertGreaterEqual(len({s['type'] for s in out}), 5)
        self.assertEqual([s['t'] for s in out], sorted(s['t'] for s in out))

    def test_short_loads_its_episode(self):
        d = manifest.load_unit(ROOT / 'examples/openui/shorts/github/short.json')
        self.assertEqual(d[0]['format'], 'short')
        self.assertEqual(d[1]['format'], 'episode')

    def test_numbers_follow_delivery_language(self):
        i18n.use('pt-BR'); self.assertEqual(scenes.number('1.306')[0], 1306.0)
        self.assertEqual(scenes.number('R$ 8,90')[:2], (8.9, 'R$ '))
        i18n.use('en-US'); self.assertEqual(scenes.number('1,306')[0], 1306.0)
        self.assertEqual(scenes.number('$8.90')[:2], (8.9, '$'))

    def test_demo_is_english_and_openui_is_portuguese(self):
        self.assertEqual(i18n.language_of(json.loads((ROOT / 'examples/demo/episode.json').read_text(encoding='utf-8'))), 'en-US')
        self.assertEqual(i18n.language_of(json.loads((ROOT / 'examples/openui/episode.json').read_text(encoding='utf-8'))), 'pt-BR')


if __name__ == '__main__':
    unittest.main()
