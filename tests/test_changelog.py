import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('collect_changelog', ROOT / 'scripts' / 'collect_changelog.py')
cc = importlib.util.module_from_spec(spec); spec.loader.exec_module(cc)

LOG = """# Changelog

## [Unreleased]

### Added
- Old line.

## [0.2.1] — 2026-12-08

### Added
- Earlier.
"""


class Collect(unittest.TestCase):
    def test_fragments_move_into_a_new_version(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t); (root / 'changelog.d').mkdir()
            (root / 'CHANGELOG.md').write_text(LOG, encoding='utf-8')
            (root / 'changelog.d' / '25.added.md').write_text('- YouTube metrics.\n', encoding='utf-8')
            (root / 'changelog.d' / '33.fixed.md').write_text('Queue retries.\n', encoding='utf-8')
            (root / 'changelog.d' / 'README.md').write_text('not a fragment', encoding='utf-8')
            r = cc.collect('0.3.0', '2026-12-20', root)
            text = (root / 'CHANGELOG.md').read_text(encoding='utf-8')
            self.assertEqual(r['fragments'], ['25.added.md', '33.fixed.md'])
            self.assertIn('## [Unreleased]\n\n## [0.3.0] — 2026-12-20', text)
            self.assertIn('### Added\n- Old line.\n- YouTube metrics.', text)
            self.assertIn('### Fixed\n- Queue retries.', text)
            self.assertIn('## [0.2.1]', text)
            self.assertEqual(sorted(p.name for p in (root / 'changelog.d').iterdir()), ['README.md'])

    def test_wrapped_bullet_stays_one_line(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t); (root / 'changelog.d').mkdir()
            (root / 'CHANGELOG.md').write_text(LOG, encoding='utf-8')
            (root / 'changelog.d' / 'app.changed.md').write_text(
                '- First bullet that\n  wraps here.\n- Second bullet.\n', encoding='utf-8')
            cc.collect('0.3.0', '2026-12-20', root)
            text = (root / 'CHANGELOG.md').read_text(encoding='utf-8')
            self.assertIn('### Changed\n- First bullet that wraps here.\n- Second bullet.', text)

    def test_repository_fragments_are_well_named(self):
        for f in (ROOT / 'changelog.d').glob('*.md'):
            if f.name != 'README.md':
                self.assertRegex(f.name, cc.FRAGMENT, f.name)


if __name__ == '__main__':
    unittest.main()
