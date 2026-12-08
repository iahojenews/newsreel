"""Locales --check: a missing key must fail, not be masked by the fallback."""

import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from newsreel import i18n


class CheckLocales(unittest.TestCase):
    def _write(self, directory, code, data):
        (directory / f'{code}.json').write_text(json.dumps(data), encoding='utf-8')

    def test_missing_key_is_a_problem(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            base = i18n.load_raw('en')
            self._write(tmp, 'en', base)
            broken = json.loads(json.dumps(base))
            del broken['labels']['follow']
            self._write(tmp, 'es', broken)
            locs, problems = i18n.check_locales(tmp)
            self.assertIn('es', locs)
            self.assertEqual(problems['es']['missing'], ['labels.follow'])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_complete_locale_has_no_problems(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            base = i18n.load_raw('en')
            self._write(tmp, 'en', base)
            self._write(tmp, 'es', base)
            _locs, problems = i18n.check_locales(tmp)
            self.assertEqual(problems, {})
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_word_lists_are_per_language(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            base = i18n.load_raw('en')
            self._write(tmp, 'en', base)
            other = json.loads(json.dumps(base))
            other['voice']['contractions'] = {'pra': 'para'}
            self._write(tmp, 'pt-BR', other)
            del other['voice']['contractions']
            self._write(tmp, 'es', other)
            _locs, problems = i18n.check_locales(tmp)
            self.assertNotIn('pt-BR', problems)  # different words, same section: fine
            self.assertEqual(problems['es']['missing'], ['voice.contractions'])  # section gone: a problem
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_shipped_locales_pass(self):
        locs, problems = i18n.check_locales()
        self.assertIn('es', locs)
        self.assertEqual(problems, {})


class CliCheck(unittest.TestCase):
    def test_locales_check_ok(self):
        from newsreel import cli
        with mock.patch.object(i18n, 'check_locales', return_value=(['en', 'es', 'pt-BR'], {})):
            with redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(['locales', '--check']), 0)

    def test_locales_check_fails(self):
        from newsreel import cli
        problems = {'es': {'missing': ['labels.follow'], 'extra': []}}
        with mock.patch.object(i18n, 'check_locales', return_value=(['en', 'es', 'pt-BR'], problems)):
            with redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(['locales', '--check']), 1)


if __name__ == '__main__':
    unittest.main()
