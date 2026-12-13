"""Thumbnail archetype taxonomy (#80) and #76-#79 gates. Synthetic specs only."""
import tempfile
import unittest
from pathlib import Path

from newsreel import archetypes as ar
from newsreel import art

OPT_IN = {'experiments': {'third_party_logo_opt_in': True}}
OPT_OUT = {'experiments': {'third_party_logo_opt_in': False}}


class Taxonomy(unittest.TestCase):
    def test_defaults_fill_layout_colour_composition(self):
        spec = ar.normalize({'archetype': 'big_number_hero', 'number': '10x'})
        self.assertEqual((spec['layout'], spec['colour'], spec['composition']),
                         ('number_hero', 'high_contrast_dark', 'big_number'))
        self.assertEqual(spec['issue'], 78)

    def test_closed_vocabulary(self):
        for bad in ({'layout': 'diagonal'}, {'colour': 'neon'}, {'composition': 'collage'},
                    {'archetype': 'mystery'}):
            self.assertTrue(ar.problems(bad, OPT_OUT), bad)

    def test_parameters_are_validated(self):
        self.assertTrue(ar.problems({'archetype': 'big_number_hero', 'number': 'many'}, OPT_OUT))
        self.assertTrue(ar.problems({'archetype': 'face_emotion', 'face_file': 'f.png',
                                     'emotion': 'rage'}, OPT_OUT))
        self.assertEqual(ar.problems({'archetype': 'face_emotion', 'face_file': 'f.png',
                                      'emotion': 'surprise'}, OPT_OUT), [])
        self.assertTrue(ar.problems({'archetype': 'brand_name_text'}, OPT_OUT))
        self.assertEqual(ar.problems({'archetype': 'brand_name_text', 'brand_name': 'Acme'},
                                     OPT_OUT), [])


class LogoGate76(unittest.TestCase):
    SPEC = {'archetype': 'cited_company_logo', 'cited_company': 'Acme',
            'logo_file': 'brand/acme-logo.png'}

    def test_off_by_default(self):
        self.assertTrue(any('opt_in' in p for p in ar.problems(self.SPEC, OPT_OUT)))
        self.assertTrue(any('opt_in' in p for p in ar.problems(self.SPEC, {})))
        self.assertTrue(any('opt_in' in p for p in ar.problems(
            self.SPEC, {'experiments': {'third_party_logo_opt_in': 'yes'}})))  # explicit bool only

    def test_opt_in_and_logo_required(self):
        self.assertEqual(ar.problems(self.SPEC, OPT_IN), [])
        no_logo = {k: v for k, v in self.SPEC.items() if k != 'logo_file'}
        self.assertTrue(any('logo_file' in p for p in ar.problems(no_logo, OPT_IN)))
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(any('does not exist' in p
                                for p in ar.problems(self.SPEC, OPT_IN, root=Path(tmp))))
            logo = Path(tmp) / 'brand' / 'acme-logo.png'
            logo.parent.mkdir(); logo.write_bytes(b'synthetic')
            self.assertEqual(ar.problems(self.SPEC, OPT_IN, root=Path(tmp)), [])


class Rendering(unittest.TestCase):
    def test_each_archetype_renders_its_composition(self):
        cases = [
            ({'archetype': 'big_number_hero', 'number': '42'}, '42'),
            ({'archetype': 'brand_name_text', 'brand_name': 'Acme'}, 'Acme'),
            ({'archetype': 'cited_company_logo', 'cited_company': 'Acme',
              'logo_file': 'acme.png'}, 'assets/logo_file.png'),
            ({'archetype': 'face_emotion', 'face_file': 'face.png', 'emotion': 'joy'},
             'assets/face_file.png'),
        ]
        for spec, needle in cases:
            arch = ar.normalize(spec, OPT_IN)
            html = art.thumb_inner({'lines': ['Big', 'news']}, arch,
                                   {'logo_file': 'logo_file.png', 'face_file': 'face_file.png'})
            self.assertIn(needle, html, spec)

    def test_layout_and_colour_parameters_move_the_design(self):
        arch = ar.normalize({'layout': 'text_right_object_left', 'colour': 'light'})
        html = art.thumb_inner({'lines': ['Big']}, arch)
        self.assertIn('left:870px', html)          # text on the right
        self.assertIn(ar.COLOURS['light']['background'], html)

    def test_user_text_is_escaped(self):
        arch = ar.normalize({'archetype': 'brand_name_text', 'brand_name': '<b>Acme</b>'})
        self.assertNotIn('<b>Acme</b>', art.thumb_inner({'lines': ['x']}, arch))


if __name__ == '__main__':
    unittest.main()
