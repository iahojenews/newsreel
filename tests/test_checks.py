import unittest

from newsreel import checks
from newsreel.manifest import with_utm, link_problems
from newsreel.util import cfg


class FalaNatural(unittest.TestCase):
    def test_frase_curta_passa(self):
        hard, soft = checks.check_sentence('A empresa lançou um modelo novo hoje.')
        self.assertEqual(hard, [])

    def test_conectivo_escrito_reprova(self):
        hard, _ = checks.check_sentence('Entretanto, o modelo ainda erra.')
        self.assertTrue(hard)

    def test_parenteses_reprova(self):
        hard, _ = checks.check_sentence('O modelo (versão dois) saiu.')
        self.assertTrue(hard)

    def test_frase_longa_reprova(self):
        hard, _ = checks.check_sentence(' '.join(['palavra'] * 30) + '.')
        self.assertTrue(hard)


class TextoDaVoz(unittest.TestCase):
    def turn(self, **kw):
        t = dict(id='t1', text='A empresa lançou dois modelos.', voice_text='Olha, a empresa lançou dois modelos.',
                 emotion='curiosidade', pause_after_ms=200)
        t.update(kw); return t

    def test_voz_fiel_passa(self):
        errs, fill = checks.check_voice_turn(self.turn())
        self.assertEqual(errs, []); self.assertEqual(fill, 1)

    def test_numero_trocado_reprova(self):
        errs, _ = checks.check_voice_turn(self.turn(voice_text='A empresa lançou três modelos.'))
        self.assertTrue(errs)

    def test_emocao_invalida_reprova(self):
        errs, _ = checks.check_voice_turn(self.turn(emotion='raiva'))
        self.assertTrue(errs)

    def test_sem_voice_text_reprova(self):
        errs, _ = checks.check_voice_turn(self.turn(voice_text=None))
        self.assertTrue(errs)


class Links(unittest.TestCase):
    def test_utm(self):
        src = cfg('links.utm_source')
        if not src:
            self.skipTest('links.utm_source vazio')
        url = with_utm('https://exemplo.com/a?x=1')
        self.assertIn(f'utm_source={src}', url)
        self.assertEqual(link_problems(url), [])
        self.assertTrue(link_problems('veja https://exemplo.com/b'))


if __name__ == '__main__':
    unittest.main()
