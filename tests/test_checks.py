import unittest

from newsreel import checks, i18n
from newsreel.manifest import link_problems, with_utm
from newsreel.util import cfg, norm_words


class NaturalSpeechPortuguese(unittest.TestCase):
    def setUp(self):
        i18n.use('pt-BR')

    def test_short_sentence_passes(self):
        hard, _ = checks.check_sentence('A empresa lançou um modelo novo hoje.')
        self.assertEqual(hard, [])

    def test_written_connective_fails(self):
        hard, _ = checks.check_sentence('Entretanto, o modelo ainda erra.')
        self.assertTrue(hard)

    def test_parentheses_fail(self):
        hard, _ = checks.check_sentence('O modelo (versão dois) saiu.')
        self.assertTrue(hard)

    def test_long_sentence_fails(self):
        hard, _ = checks.check_sentence(' '.join(['palavra'] * 30) + '.')
        self.assertTrue(hard)


class NaturalSpeechEnglish(unittest.TestCase):
    def setUp(self):
        i18n.use('en-US')

    def test_short_sentence_passes(self):
        hard, soft = checks.check_sentence('The company released a new model today.')
        self.assertEqual((hard, soft), ([], []))

    def test_written_connective_fails(self):
        hard, _ = checks.check_sentence('Furthermore, the model still makes mistakes.')
        self.assertTrue(hard)

    def test_passive_with_agent_is_flagged(self):
        _, soft = checks.check_sentence('The model was released by the lab.')
        self.assertTrue(any('passive' in s for s in soft))

    def test_counts_numbers_in_words(self):
        self.assertEqual(checks.count_numbers('It costs twenty dollars and has three plans and 5 seats.'), 3)


class NaturalSpeechSpanish(unittest.TestCase):
    def setUp(self):
        i18n.use('es')

    def test_short_sentence_passes(self):
        hard, soft = checks.check_sentence('La empresa lanzó un modelo nuevo hoy.')
        self.assertEqual((hard, soft), ([], []))

    def test_written_connective_fails(self):
        hard, _ = checks.check_sentence('Sin embargo, el modelo todavía comete errores.')
        self.assertTrue(hard)

    def test_passive_with_agent_is_flagged(self):
        _, soft = checks.check_sentence('El modelo fue lanzado por el laboratorio.')
        self.assertTrue(any('passive' in s for s in soft))

    def test_counts_numbers_in_words(self):
        self.assertEqual(checks.count_numbers('Cuesta veinte dólares y tiene tres planes y 5 puestos.'), 3)


class VoiceTextPortuguese(unittest.TestCase):
    def setUp(self):
        i18n.use('pt-BR')

    def turn(self, **kw):
        t = dict(id='t1', text='A empresa lançou dois modelos.', voice_text='Olha, a empresa lançou dois modelos.',
                 emotion='curious', pause_after_ms=200)
        t.update(kw); return t

    def test_faithful_voice_passes(self):
        errs, fill = checks.check_voice_turn(self.turn())
        self.assertEqual(errs, []); self.assertEqual(fill, 1)

    def test_changed_number_fails(self):
        errs, _ = checks.check_voice_turn(self.turn(voice_text='A empresa lançou três modelos.'))
        self.assertTrue(errs)

    def test_invalid_emotion_fails(self):
        errs, _ = checks.check_voice_turn(self.turn(emotion='angry'))
        self.assertTrue(errs)

    def test_missing_voice_text_fails(self):
        errs, _ = checks.check_voice_turn(self.turn(voice_text=None))
        self.assertTrue(errs)


class VoiceTextEnglish(unittest.TestCase):
    def setUp(self):
        i18n.use('en')

    def test_contraction_matches_full_form(self):
        t = dict(id='t1', text='It is not free.', voice_text="It's not free.", emotion='neutral', pause_after_ms=100)
        self.assertEqual(checks.check_voice_turn(t), ([], 0))

    def test_changed_number_fails(self):
        t = dict(id='t1', text='They launched two models.', voice_text='They launched three models.', emotion='neutral', pause_after_ms=100)
        self.assertTrue(checks.check_voice_turn(t)[0])


class VoiceTextSpanish(unittest.TestCase):
    def setUp(self):
        i18n.use('es')

    def test_contraction_matches_full_form(self):
        t = dict(id='t1', text='El modelo del año llegó.', voice_text='El modelo de el año llegó.', emotion='neutral', pause_after_ms=100)
        self.assertEqual(checks.check_voice_turn(t), ([], 0))

    def test_changed_number_fails(self):
        t = dict(id='t1', text='Lanzaron dos modelos.', voice_text='Lanzaron tres modelos.', emotion='neutral', pause_after_ms=100)
        self.assertTrue(checks.check_voice_turn(t)[0])


class Locales(unittest.TestCase):
    def test_shipped_locales_have_the_same_keys(self):
        locs, problems = i18n.check_locales()
        self.assertIn('es', locs)
        self.assertEqual(problems, {})

    def test_region_falls_back_to_language(self):
        self.assertEqual(i18n.load('en-GB')['name'], 'English')

    def test_unknown_language_is_a_clear_error(self):
        with self.assertRaises(SystemExit):
            i18n.load('xx-YY')

    def test_percent_word_follows_language(self):
        i18n.use('en'); self.assertIn('percent', norm_words('40%'))
        i18n.use('pt-BR'); self.assertIn('cento', norm_words('40%'))
        i18n.use('es'); self.assertIn('ciento', norm_words('40%'))


class Links(unittest.TestCase):
    def test_utm(self):
        src = cfg('links.utm_source')
        if not src:
            self.skipTest('links.utm_source is empty')
        url = with_utm('https://example.com/a?x=1')
        self.assertIn(f'utm_source={src}', url)
        self.assertEqual(link_problems(url), [])
        self.assertTrue(link_problems('see https://example.com/b'))


if __name__ == '__main__':
    unittest.main()
