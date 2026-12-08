"""setup-engine, init-project and demo-media, without npm or the network."""

import io
import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

from newsreel import project

ROOT = Path(__file__).resolve().parents[1]


class SetupEngine(unittest.TestCase):
    def test_copies_engine_and_runs_npm_ci(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            calls = []
            def fake_run(cmd, cwd=None, check=None):
                calls.append((cmd, Path(cwd)))
                (Path(cwd) / 'node_modules').mkdir(exist_ok=True)
            r = project.setup_engine(tmp / 'engine', run=fake_run)
            self.assertTrue(r['installed'])
            self.assertTrue((tmp / 'engine/package.json').exists())
            self.assertTrue((tmp / 'engine/package-lock.json').exists())
            self.assertEqual(calls[0][0], ['npm', 'ci'])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_no_install_only_copies(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            r = project.setup_engine(tmp / 'engine', install=False)
            self.assertFalse(r['installed'])
            self.assertTrue((tmp / 'engine/package.json').exists())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class InitProject(unittest.TestCase):
    def test_copies_skill_config_and_agents(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            r = project.init_project(tmp / 'canal')
            dest = tmp / 'canal'
            self.assertTrue((dest / '.claude/skills/newsreel/SKILL.md').exists())
            self.assertTrue((dest / 'config/channel.json').exists())
            self.assertTrue((dest / 'AGENTS.md').exists())
            json.loads((dest / 'config/channel.json').read_text(encoding='utf-8'))
            self.assertIn(str(dest / 'config/channel.json'), r['files'])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_refuses_to_overwrite_channel_json(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            dest = tmp / 'canal'
            (dest / 'config').mkdir(parents=True)
            (dest / 'config/channel.json').write_text('{}', encoding='utf-8')
            with self.assertRaises(SystemExit):
                project.init_project(dest)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class DemoMedia(unittest.TestCase):
    def test_downloads_and_extracts(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, 'w') as z:
                z.writestr('demo.txt', 'demo')
            data = buf.getvalue()
            def fake_opener(url):
                self.assertIn('demo-media.zip', url)
                return io.BytesIO(data)
            r = project.download_demo_media(tmp / 'demo', opener=fake_opener)
            self.assertEqual((tmp / 'demo/demo.txt').read_text(encoding='utf-8'), 'demo')
            self.assertIn('demo.txt', r['files'])
            self.assertFalse((tmp / 'demo/demo-media.zip').exists())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_default_destination_is_where_demo_reads(self):
        from unittest import mock
        tmp = Path(tempfile.mkdtemp())
        try:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, 'w') as z:
                z.writestr('shorts/github/short.json', '{}')
            with mock.patch.object(project, 'ROOT', tmp):
                project.download_demo_media(opener=lambda url: io.BytesIO(buf.getvalue()))
            self.assertTrue((tmp / 'examples/openui/shorts/github/short.json').exists())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_release_zips_the_real_demo(self):
        release = (Path(__file__).resolve().parents[1] / '.github/workflows/release.yml').read_text(encoding='utf-8')
        self.assertIn('cd examples/openui', release)
        self.assertTrue((Path(__file__).resolve().parents[1] / 'examples/openui/shorts/github/audio/final.wav').exists())

    def test_bad_zip_is_a_clear_error(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            with self.assertRaises(SystemExit):
                project.download_demo_media(tmp / 'demo', opener=lambda url: io.BytesIO(b'not a zip'))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def _text(path):
    """File bytes with CRLF folded to LF: a Windows checkout may convert one copy and not the other."""
    return path.read_bytes().replace(b'\r\n', b'\n')


class PackageDataInSync(unittest.TestCase):
    """The files shipped with the wheel must match the sources (see scripts/sync_package_data.py)."""

    def test_engine_copies_match(self):
        for name in ('package.json', 'package-lock.json'):
            src = ROOT / 'engine' / name
            packaged = project.PKG / 'engine' / name
            self.assertTrue(packaged.exists(), f'{packaged} is missing; run scripts/sync_package_data.py')
            self.assertEqual(_text(packaged), _text(src), name)

    def test_template_copies_match(self):
        pairs = [
            ('AGENTS.md', 'AGENTS.md'),
            ('config/channel.example.json', 'channel.example.json'),
        ]
        for src_rel, dst_rel in pairs:
            src = ROOT / src_rel
            packaged = project.PKG / 'templates' / dst_rel
            self.assertTrue(packaged.exists(), f'{packaged} is missing; run scripts/sync_package_data.py')
            self.assertEqual(_text(packaged), _text(src), dst_rel)
        for src_file in sorted((ROOT / '.claude/skills/newsreel').rglob('*')):
            if not src_file.is_file():
                continue
            rel = src_file.relative_to(ROOT / '.claude/skills/newsreel')
            packaged = project.PKG / 'templates' / 'skills' / 'newsreel' / rel
            self.assertTrue(packaged.exists(), f'{packaged} is missing; run scripts/sync_package_data.py')
            self.assertEqual(_text(packaged), _text(src_file), str(rel))


if __name__ == '__main__':
    unittest.main()
