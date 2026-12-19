"""The wheel must be releasable: version from the tag, templates as package data."""

import json
import re
import shutil
import subprocess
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

    def test_every_subpackage_is_listed(self):
        for init in (ROOT / 'newsreel').glob('*/__init__.py'):
            name = f'newsreel.{init.parent.name}'
            self.assertIn(f'"{name}"', self.text, f'{name} is missing from [tool.setuptools] packages')

    def test_entry_point(self):
        self.assertIn('newsreel = "newsreel.cli:main"', self.text)

    def test_package_data_ships_locales_engine_and_templates(self):
        self.assertIn('"locales/*.json"', self.text)
        self.assertIn('"engine/*.json"', self.text)
        self.assertIn('"templates/**/*"', self.text)

    def test_spanish_is_listed(self):
        self.assertIn('Natural Language :: Spanish', self.text)

    def test_release_publishes_only_the_installers(self):
        text = (ROOT / '.github/workflows/release.yml').read_text(encoding='utf-8')
        self.assertNotIn('pypi', text.lower().replace('nothing goes to pypi', ''))
        self.assertIn('build_installers.py windows', text)
        self.assertIn('build_installers.py mac', text)
        self.assertIn('macos-latest', text)
        self.assertIn('scripts/pack_examples.py', text)  # the installers carry the ready examples
        self.assertIn('-windows-setup.exe', text)
        self.assertIn('-mac.dmg', text)

    def test_installer_names_match_what_the_updater_looks_for(self):
        from newsreel import desktop
        build = (ROOT / 'packaging/build_installers.py').read_text(encoding='utf-8')
        for end in desktop.ASSET_ENDS.values():
            self.assertIn(end, build)

    def test_docker_image_is_built_by_hand_only(self):
        text = (ROOT / '.github/workflows/docker.yml').read_text(encoding='utf-8')
        self.assertIn('ghcr.io', text)
        self.assertNotIn("tags: 'v*'", text)
        self.assertIn('workflow_dispatch', text)

if __name__ == '__main__':
    unittest.main()


class WorkflowPermissions(unittest.TestCase):
    """CodeQL actions/missing-workflow-permissions: every workflow limits its GITHUB_TOKEN."""

    def test_every_workflow_declares_permissions(self):
        import re
        for wf in sorted((ROOT / '.github/workflows').glob('*.yml')):
            text = wf.read_text(encoding='utf-8')
            self.assertRegex(text, re.compile(r'^permissions:', re.M), f'{wf.name} has no top-level permissions block')

    def test_ci_only_reads(self):
        text = (ROOT / '.github/workflows/ci.yml').read_text(encoding='utf-8')
        block = text.split('permissions:', 1)[1].split('\njobs:', 1)[0]
        self.assertEqual([line.strip() for line in block.strip().splitlines()], ['contents: read'])

    def test_ci_runs_once_per_change(self):
        # docs/branching.md, "CI runs once": PRs only (no rerun on the push after the merge), a new
        # push cancels the run before it, and the release PR skips the tests.
        for name in ('ci.yml', 'security.yml'):
            text = (ROOT / '.github/workflows' / name).read_text(encoding='utf-8')
            triggers = text.split('\non:', 1)[1].split('\n\n', 1)[0]
            self.assertNotIn('push:', triggers, name)
            self.assertIn('cancel-in-progress: true', text, name)
            self.assertIn("release-please--", text, name)

    def test_dependabot_opens_prs_into_release_beta(self):
        text = (ROOT / '.github/dependabot.yml').read_text(encoding='utf-8')
        self.assertEqual(text.count('target-branch: release-beta'), text.count('package-ecosystem:'))

    def _release_pr_outside(self, files):
        """Runs ci.yml's own jq filter and allow-list on a PR file list; returns the paths it rejects."""
        jq = shutil.which('jq')
        if not jq:
            self.skipTest('jq is not installed (the GitHub runners have it)')
        ci = (ROOT / '.github/workflows/ci.yml').read_text(encoding='utf-8')
        jq_filter = re.search(r"pulls/\$PR/files\?per_page=100\" --jq '([^']+)'", ci).group(1)
        allowed = re.search(r"grep -vxE '([^']+)'", ci).group(1)
        out = subprocess.run([jq, '-r', jq_filter], input=json.dumps(files), capture_output=True,
                             text=True, check=True).stdout
        return [path for path in out.splitlines() if path and not re.fullmatch(allowed, path)]

    def test_release_pr_check_allows_the_changelog_and_the_version(self):
        files = [{'filename': 'CHANGELOG.md'}, {'filename': '.release-please-manifest.json'},
                 {'filename': 'version.txt'}]
        self.assertEqual(self._release_pr_outside(files), [])

    def test_release_pr_check_rejects_other_files_and_renames_into_the_list(self):
        self.assertEqual(self._release_pr_outside([{'filename': 'newsreel/serve.py'}]),
                         ['newsreel/serve.py'])
        rename = [{'filename': 'version.txt', 'previous_filename': 'packaging/build_installers.py'}]
        self.assertEqual(self._release_pr_outside(rename), ['packaging/build_installers.py'])


class ActionVersions(unittest.TestCase):
    """GitHub is removing Node.js 20 from Actions: every action runs on a Node 24 major (issue #14)."""

    NODE24_MAJORS = {  # first major of each action that runs on Node 24
        'actions/checkout': 5, 'actions/setup-python': 6, 'docker/login-action': 4,
        'docker/metadata-action': 6, 'docker/build-push-action': 7, 'softprops/action-gh-release': 3,
        'devcontainers/ci': 0,
    }

    def test_actions_are_on_node24_majors(self):
        import re
        for wf in sorted((ROOT / '.github/workflows').glob('*.yml')):
            for name, ref, tag in re.findall(r'uses:\s*([\w.-]+/[\w.-]+)@(\S+)(?:[ \t]*#[ \t]*(v[\d.]+))?', wf.read_text(encoding='utf-8')):
                if name not in self.NODE24_MAJORS:
                    continue
                major = int(re.match(r'v(\d+)', tag or ref).group(1))  # a commit pin says its version in a comment
                self.assertGreaterEqual(major, self.NODE24_MAJORS[name], f'{wf.name}: {name}@{ref} still runs on Node 20')

    def test_every_action_is_pinned_to_a_commit(self):
        """A tag can be moved to other code; a commit cannot. GitHub's own actions/* too (zizmor, Scorecard)."""
        import re
        for wf in sorted((ROOT / '.github/workflows').glob('*.yml')):
            text = wf.read_text(encoding='utf-8')
            for name, ref in re.findall(r'uses:\s*([\w.-]+/[\w.-]+)(?:/[\w./-]+)?@(\S+)', text):
                self.assertRegex(ref, r'^[0-9a-f]{40}$', f'{wf.name}: pin {name} to a commit (with "# vN" after it)')
            if wf.name != 'scorecard.yml':  # Scorecard signs its published result with OIDC; nothing else may
                self.assertNotIn('id-token: write', text, f'{wf.name}: no workflow signs with OIDC')


class UvPinned(unittest.TestCase):
    def test_installers_fetch_one_uv_version_from_its_release(self):
        import re
        sh = (ROOT / 'packaging/mac/launcher.sh').read_text(encoding='utf-8')
        ps = (ROOT / 'packaging/windows/install.ps1').read_text(encoding='utf-8-sig')
        for text in (sh, ps):
            self.assertNotIn('astral.sh/uv/install', text)
            self.assertIn('github.com/astral-sh/uv/releases/download/', text)
        self.assertEqual(re.search(r'UV_VERSION=([\d.]+)', sh).group(1), re.search(r"\$UvVersion = '([\d.]+)'", ps).group(1))

    def test_the_uv_installer_runs_only_after_its_checksum_matches(self):
        import re
        sh = (ROOT / 'packaging/mac/launcher.sh').read_text(encoding='utf-8')
        ps = (ROOT / 'packaging/windows/install.ps1').read_text(encoding='utf-8-sig')
        self.assertRegex(sh, r'UV_INSTALLER_SHA256=[0-9a-f]{64}')
        self.assertRegex(ps, r"\$UvInstallerSha256 = '[0-9a-f]{64}'")
        for text in (sh, ps):
            self.assertNotRegex(text, r'\| *(env [^|]*)?sh\b|\| *iex')  # never piped straight into a shell
        self.assertIn('shasum -a 256', sh); self.assertIn('Get-FileHash', ps)
        self.assertTrue(re.search(r'sh "\$UVI"', sh))


class LockedPackages(unittest.TestCase):
    """The installers and the in-place update install pinned packages, each checked against its hash."""

    def test_installers_use_the_lock_with_hashes(self):
        sh = (ROOT / 'packaging/mac/launcher.sh').read_text(encoding='utf-8')
        ps = (ROOT / 'packaging/windows/install.ps1').read_text(encoding='utf-8-sig')
        for text in (sh, ps):
            self.assertIn('--require-hashes -r packaging', text)
            self.assertIn('--no-deps -e .', text)

    def test_every_dependency_of_the_app_is_locked_with_a_hash(self):
        import re
        try:
            import tomllib
        except ImportError:  # Python 3.10: the 3.12 run checks it
            self.skipTest('tomllib needs Python 3.11')
        lock = (ROOT / 'packaging/requirements.lock').read_text(encoding='utf-8')
        pinned = {}
        for block in re.split(r'\n(?=[A-Za-z0-9])', lock):
            m = re.match(r'([A-Za-z0-9._-]+)==\S+', block)
            if m:
                pinned[re.sub(r'[-_.]+', '-', m.group(1).lower())] = '--hash=sha256:' in block
        self.assertTrue(pinned and all(pinned.values()), 'every pinned package carries its hash')
        project = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['project']
        deps = list(project.get('dependencies') or [])
        for extra in ('ui', 'research', 'desktop', 'gui', 'api'):
            deps += project['optional-dependencies'][extra]
        for d in deps:
            name = re.sub(r'[-_.]+', '-', re.match(r'[A-Za-z0-9._-]+', d).group(0).lower())
            self.assertIn(name, pinned, f'{name} is not in packaging/requirements.lock: run scripts/lock_requirements.py')


class Devcontainer(unittest.TestCase):
    """Issue #13: Codespaces / VS Code get Python 3.12, Node 22.19+, FFmpeg and the deps."""

    def test_devcontainer_has_the_toolchain(self):
        import json
        d = json.loads((ROOT / '.devcontainer/devcontainer.json').read_text(encoding='utf-8'))
        self.assertIn('python:1-3.12', d['image'])
        self.assertEqual(d['features']['ghcr.io/devcontainers/features/node:1']['version'], '22')
        for part in ('ffmpeg', "pip install -e '.[dev,ui]'", 'npm ci'):
            self.assertIn(part, d['postCreateCommand'])
        # the base image's Yarn apt source has no signing key: apt-get update fails unless it is removed first
        cmd = d['postCreateCommand']
        self.assertLess(cmd.index('yarn.list'), cmd.index('apt-get update'))

    def test_ci_builds_it(self):
        self.assertIn('devcontainers/ci@', (ROOT / '.github/workflows/ci.yml').read_text(encoding='utf-8'))
