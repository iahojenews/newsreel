import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('release_notes', ROOT / 'scripts' / 'release_notes.py')
rn = importlib.util.module_from_spec(spec); spec.loader.exec_module(rn)

LOG = """# Changelog

## [Unreleased]

### Fixed
- Waiting fix.

## [0.3.5] — 2026-12-18

### Added
- Delta updates.

### Changed
- New icon.

### Fixed
- Voice step
  no longer sticks.

### Security
- Pinned actions.

## [0.3.4] — 2026-12-18

### Fixed
- Shorts titles.

[0.3.4]: https://github.com/iahojenews/newsreel/releases/tag/v0.3.4
"""


class Notes(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.root = Path(self.t.name)
        (self.root / 'changelog.d').mkdir()
        (self.root / 'CHANGELOG.md').write_text(LOG, encoding='utf-8')

    def tearDown(self):
        self.t.cleanup()

    def test_groups_by_kind_in_order(self):
        body = rn.notes('v0.3.5', self.root)
        order = [body.index(h) for h in ('## New features', '## Changes', '## Bug fixes', '## Security')]
        self.assertEqual(order, sorted(order))
        self.assertIn('- Voice step no longer sticks.', body)
        self.assertNotIn('Waiting fix', body)
        self.assertNotIn('Shorts titles', body)
        self.assertIn('compare/v0.3.4...v0.3.5', body)

    def test_link_references_are_not_entries(self):
        body = rn.notes('0.3.4', self.root)
        self.assertIn('## Bug fixes\n\n- Shorts titles.', body)
        self.assertNotIn('releases/tag/v0.3.4', body)
        self.assertIn('commits/v0.3.4', body)

    def test_missing_version_fails(self):
        with self.assertRaises(SystemExit):
            rn.notes('v9.9.9', self.root)

    def test_prerelease_takes_unreleased_and_fragments(self):
        (self.root / 'changelog.d' / '12.added.md').write_text('- Release notes by kind.\n', encoding='utf-8')
        body = rn.notes('v0.3.6-beta.1', self.root)
        self.assertIn('## New features\n\n- Release notes by kind.', body)
        self.assertIn('## Bug fixes\n\n- Waiting fix.', body)
        self.assertIn('compare/v0.3.5...v0.3.6-beta.1', body)

    def test_release_workflow_uses_the_notes(self):
        wf = (ROOT / '.github' / 'workflows' / 'release.yml').read_text(encoding='utf-8')
        self.assertIn('scripts/release_notes.py', wf)
        self.assertIn('body_path: release-notes.md', wf)


if __name__ == '__main__':
    unittest.main()
