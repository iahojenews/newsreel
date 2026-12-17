import json
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from newsreel import master

DEMO = Path(__file__).resolve().parents[1] / 'examples' / 'demo'


def atoms(*kinds):
    return b''.join(struct.pack('>I4s', 16, k.encode()) + b'\0' * 8 for k in kinds)


class Atoms(unittest.TestCase):
    def test_order(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / 'a.mp4'
            f.write_bytes(atoms('ftyp', 'moov', 'mdat')); self.assertTrue(master.moov_first(f))
            f.write_bytes(atoms('ftyp', 'mdat', 'moov')); self.assertFalse(master.moov_first(f))
            f.write_bytes(b'not an mp4 at all'); self.assertIsNone(master.moov_first(f))


def measured(**kw):
    m = {'seconds': 75.0, 'bytes': 80 * master.MB, 'mb': 80.0, 'width': 1080, 'height': 1920,
         'video_codec': 'h264', 'audio_codec': 'aac', 'faststart': True}
    m.update(kw); return m


class Contract(unittest.TestCase):
    def test_short_passes_and_fits(self):
        r = master.check(measured(), 'short')
        self.assertTrue(r['ok'], r['problems'])
        self.assertTrue(r['fits']['youtube_shorts']['ok']); self.assertTrue(r['fits']['tiktok']['ok'])

    def test_short_over_limits(self):
        r = master.check(measured(bytes=301 * master.MB, mb=301.0, seconds=200, faststart=False, width=720), 'short')
        self.assertFalse(r['ok'])
        self.assertEqual(len(r['problems']), 3)
        self.assertFalse(r['fits']['youtube_shorts']['ok'])
        self.assertTrue(r['fits']['tiktok']['ok'])  # 200 s is within TikTok's 10 minutes

    def test_episode(self):
        r = master.check(measured(width=1920, height=1080, seconds=800, bytes=500 * master.MB, mb=500.0), 'episode')
        self.assertTrue(r['ok'], r['problems']); self.assertIn('youtube', r['fits']); self.assertNotIn('tiktok', r['fits'])


class Metadata(unittest.TestCase):
    def test_episode_metadata_file(self):
        with tempfile.TemporaryDirectory() as t:
            dst = Path(t) / 'demo'; shutil.copytree(DEMO, dst)
            r = master.metadata(dst / 'episode.json')
            doc = json.loads(Path(r['file']).read_text(encoding='utf-8'))
            self.assertIn('youtube', doc['platforms'])
            self.assertTrue(doc['platforms']['youtube']['ai_generated'])
            self.assertEqual(doc['format'], 'episode')


class RealClip(unittest.TestCase):
    def test_faststart_detected_on_real_files(self):
        if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
            self.skipTest('ffmpeg not installed')
        with tempfile.TemporaryDirectory() as t:
            base = ['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', 'color=c=black:s=1080x1920:d=1', '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo',
                    '-t', '1', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac']
            fast, slow = Path(t) / 'fast.mp4', Path(t) / 'slow.mp4'
            subprocess.run(base + ['-movflags', '+faststart', str(fast)], check=True)
            subprocess.run(base + [str(slow)], check=True)
            m = master.measure(fast)
            self.assertTrue(m['faststart']); self.assertEqual((m['width'], m['height']), (1080, 1920))
            self.assertFalse(master.measure(slow)['faststart'])
            self.assertTrue(master.check(m, 'short')['ok'])


if __name__ == '__main__':
    unittest.main()
