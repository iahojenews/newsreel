"""The wheel must be releasable: version from the tag, templates as package data."""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Packaging(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / 'pyproject.toml').read_text(encoding='utf-8')

    def test_version_comes_from_the_tag(self):
        self.assertIn('dynamic = ["version"]', self.text)
        self.assertIn('setuptools-scm', self.text)
        self.assertNotRegex(self.text, r'(?m)^version\s*=')  # fallback_version is fine

    def test_entry_point(self):
        self.assertIn('newsreel = "newsreel.cli:main"', self.text)

    def test_package_data_ships_locales_engine_and_templates(self):
        self.assertIn('"locales/*.json"', self.text)
        self.assertIn('"engine/*.json"', self.text)
        self.assertIn('"templates/**/*"', self.text)

    def test_spanish_is_listed(self):
        self.assertIn('Natural Language :: Spanish', self.text)

    def test_release_workflow_publishes_with_oidc(self):
        text = (ROOT / '.github/workflows/release.yml').read_text(encoding='utf-8')
        self.assertIn('id-token: write', text)
        self.assertIn('pypa/gh-action-pypi-publish', text)
        self.assertIn('demo-media.zip', text)

    def test_docker_workflow_publishes_to_ghcr(self):
        text = (ROOT / '.github/workflows/docker.yml').read_text(encoding='utf-8')
        self.assertIn('ghcr.io', text)
        self.assertIn("tags: 'v*'", text)


if __name__ == '__main__':
    unittest.main()
