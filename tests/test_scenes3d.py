import json
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from newsreel import i18n, scenes, scenes3d


def js():
    j = scenes.Js(); j.first = False; return j


class Scenes3DTest(unittest.TestCase):
    def setUp(self):
        i18n.use('en-US')

    def tearDown(self):  # the marks and sound cues are module state: leave none for the next test
        from newsreel import sound
        scenes.USED.clear(); sound.CUES.clear()

    def test_types_are_registered_with_sound(self):
        for k in ('spin', 'columns', 'swarm'):
            self.assertIn(k, scenes.SCENES); self.assertIn(k, scenes.SOUND)

    def test_columns_parse_numbers_in_delivery_language(self):
        j = js(); s = dict(items=[dict(label='Model A', value='1,300'), dict(label='Model B', value='$8.90')], marks=[1.0, 2.0])
        html = scenes.SCENES['columns']('s3', s, .5, 4.0, j)
        self.assertIn('<canvas', html)
        spec = j.three[0]
        self.assertEqual((spec['kind'], spec['t'], spec['end']), ('columns', .5, 4.0))
        self.assertEqual([i['num'] for i in spec['items']], [1300.0, 8.9])
        self.assertEqual(spec['items'][1]['pre'], '$')

    def test_each_item_needs_its_word(self):
        with self.assertRaises(SystemExit):
            scenes.SCENES['columns']('s1', dict(items=[dict(label='A', value='1'), dict(label='B', value='2')], marks=[1.0]), 0, 3, js())
        with self.assertRaises(SystemExit):
            scenes.SCENES['spin']('s1', dict(name='X', icon='lucide:cpu', items=[dict(icon='lucide:star', label='a')] * 2, marks=[1.0]), 0, 3, js())

    def test_rejects_bad_input(self):
        with self.assertRaises(SystemExit):  # not a number
            scenes.SCENES['columns']('s1', dict(items=[dict(label='A', value='many')], marks=[1.0]), 0, 3, js())
        with self.assertRaises(SystemExit):  # unknown shape
            scenes.SCENES['spin']('s1', dict(shape='car', name='X', icon='lucide:cpu', marks=[1.0]), 0, 3, js())
        with self.assertRaises(SystemExit):  # label too long for the canvas
            scenes.SCENES['swarm']('s1', dict(icon='lucide:cpu', label='x' * 40, marks=[1.0]), 0, 3, js())

    def test_page_ships_three_with_its_license_and_no_clock(self):
        src = (Path(scenes3d.__file__).parent / 'scenes3d.js').read_text(encoding='utf-8')
        for bad in ('Math.random', 'Date.now', 'performance.now', 'requestAnimationFrame', 'setTimeout', 'setInterval', 'setAnimationLoop'):
            self.assertNotIn(bad, src)
        lib = scenes3d.ENGINE / 'node_modules' / 'three'
        if not (lib / 'build' / 'three.module.js').exists(): self.skipTest('engine not installed')
        j = js(); scenes.SCENES['swarm']('s0', dict(icon='lucide:cpu', marks=[1.0]), 0, 3, j)
        with tempfile.TemporaryDirectory() as d:
            html = scenes3d.page(j, Path(d))
            self.assertIn('MIT', (Path(d) / 'assets/three/LICENSE').read_text(encoding='utf-8'))
            self.assertTrue((Path(d) / 'assets/three/scenes3d.js').exists())
        self.assertIn('buildReady.nr3d', html); self.assertIn('hf-seek', html)
        data = json.loads(html.split('id="nr3d">')[1].split('</script>')[0].replace('<\\/', '</'))
        self.assertEqual(data['scenes'][0]['kind'], 'swarm')

    @mock.patch.object(scenes, 'icon', lambda *a, **k: '<svg/>')  # no icon sets in CI
    def test_they_wear_the_story_accent_and_material(self):
        j = js(); s = dict(name='X', icon='lucide:cpu', items=[dict(icon='lucide:star', label='a')], marks=[1.0],
                           _accent=('#123456', '#654321'), _material='paper')
        scenes.SCENES['spin']('s1', s, 0, 3, j)
        self.assertEqual((j.three[0]['acc'], j.three[0]['material']), (['#123456', '#654321'], 'paper'))
        j = js(); scenes.SCENES['swarm']('s0', dict(icon='lucide:cpu', marks=[1.0]), 0, 3, j)
        self.assertEqual(j.three[0]['material'], 'solid')  # without the look: the brand's primary and accent
        self.assertEqual(len(j.three[0]['acc']), 2)

    def test_columns_stand_like_a_diagram(self):
        j = js(); s = dict(items=[dict(label='A', value='1,300')], marks=[1.0], source='GitHub')
        html = scenes.SCENES['columns']('s2', s, .5, 4.0, j)
        self.assertIn('id="s2src"', html)  # the source under the chart (#189)
        self.assertTrue(any('#disc' in x and 'opacity(0)' in x for x in j))  # no studio disc under a chart

    def test_columns_numbers_must_be_backed(self):
        from newsreel import scenes_diagram
        s = dict(type='columns', items=[dict(label='A', value='1,306')], t=1.0, reframes=[[2.5, 'close']])
        turns = [dict(text='1,300 stars in a day')]
        self.assertTrue(scenes_diagram.check_data([s], {}, turns))
        s['items'][0]['value'] = '1,300'
        self.assertEqual(scenes_diagram.check_data([s], {}, turns), [])

    def test_engine_pins_three(self):
        for p in ('engine/package.json', 'newsreel/engine/package.json'):
            deps = json.loads((Path(__file__).parents[1] / p).read_text(encoding='utf-8'))['dependencies']
            self.assertEqual(deps.get('three'), '0.187.0')


if __name__ == '__main__':
    unittest.main()
