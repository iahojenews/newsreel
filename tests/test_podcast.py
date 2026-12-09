import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from newsreel import podcast

ROOT = Path(__file__).resolve().parents[1]
FEED = """<?xml version="1.0"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel><title>My Show</title>
<item><title>OpenUI: AI that answers with screens</title><guid>g1</guid><pubDate>Tue, 08 Dec 2026 11:00:00 GMT</pubDate>
<enclosure url="https://cdn.example/e1.mp4" type="video/mp4" length="123"/><itunes:season>2026</itunes:season><itunes:episode>342</itunes:episode>
<itunes:episodeType>full</itunes:episodeType></item>
<item><title>Older one</title><guid>g0</guid></item></channel></rss>"""


class Feed(unittest.TestCase):
    def test_parse_and_find(self):
        feed = podcast.parse_feed(FEED)
        self.assertEqual(feed['show'], 'My Show'); self.assertEqual(len(feed['items']), 2)
        it = podcast.find_item(feed, 'OpenUI: AI that answers with screens!')
        self.assertEqual(it['guid'], 'g1')
        self.assertEqual(podcast.check_item(it, 2026, 342), [])

    def test_problems(self):
        feed = podcast.parse_feed(FEED)
        self.assertTrue(podcast.check_item(None))
        self.assertTrue(podcast.check_item(podcast.find_item(feed, 'Older one')))
        self.assertTrue(podcast.check_item(feed['items'][0], 2026, 1))

    def test_apple_lookup(self):
        data = {'results': [{'wrapperType': 'track', 'kind': 'podcast'},
                            {'wrapperType': 'podcastEpisode', 'trackName': 'OpenUI: AI that answers with screens', 'trackViewUrl': 'https://apple.example/e'}]}
        r = podcast.parse_apple(data, 'OpenUI: AI that answers with screens')
        self.assertTrue(r['listed']); self.assertEqual(r['url'], 'https://apple.example/e')
        self.assertFalse(podcast.parse_apple(data, 'Something else')['listed'])

    def test_podcast_index_lookup(self):
        data = {'items': [{'title': 'OpenUI: AI that answers with screens', 'link': 'https://pi.example/e1'}, {'title': 'Older one'}]}
        r = podcast.parse_podcast_index(data, 'OpenUI: AI that answers with screens')
        self.assertTrue(r['listed']); self.assertEqual(r['url'], 'https://pi.example/e1')
        self.assertFalse(podcast.parse_podcast_index(data, 'Something else')['listed'])


class Check(unittest.TestCase):
    def test_check_writes_result_without_network(self):
        tmp = Path(tempfile.mkdtemp()).resolve()  # long name: a Windows runner's TEMP may be 8.3 (RUNNER~1)
        try:
            shutil.copytree(ROOT / 'examples/demo', tmp / 'demo')
            ep = tmp / 'demo/episode.json'; d = json.loads(ep.read_text(encoding='utf-8'))
            d['youtube'] = {'title': 'OpenUI: AI that answers with screens'}; ep.write_text(json.dumps(d), encoding='utf-8')
            conf = {'platforms.substack.rss_url': 'https://feed.example/rss', 'platforms.directories': {'spotify': {'url': 'https://open.spotify.example/show/x'}}}
            with mock.patch.object(podcast, 'cfg', lambda k, default=None: conf.get(k, default)):
                r = podcast.check(ep, get=lambda url: FEED)
            self.assertTrue(r['platforms']['rss']['ok'], r)
            self.assertTrue(r['platforms']['spotify']['manual'])
            self.assertIn('check', json.loads(ep.read_text(encoding='utf-8'))['podcast'])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class PodcastIndex(unittest.TestCase):
    def _episode(self, tmp):
        shutil.copytree(ROOT / 'examples/demo', tmp / 'demo')
        ep = tmp / 'demo/episode.json'; d = json.loads(ep.read_text(encoding='utf-8'))
        d['youtube'] = {'title': 'OpenUI: AI that answers with screens'}; ep.write_text(json.dumps(d), encoding='utf-8')
        return ep

    def test_check_uses_podcast_index_when_configured(self):
        tmp = Path(tempfile.mkdtemp()).resolve()  # long name: a Windows runner's TEMP may be 8.3 (RUNNER~1)
        try:
            ep = self._episode(tmp)
            calls = []
            def fake_get(url, headers=None):
                calls.append((url, headers))
                if 'podcastindex' in url:
                    return json.dumps({'items': [{'title': 'OpenUI: AI that answers with screens', 'link': 'https://pi.example/e1'}]})
                return FEED
            conf = {'platforms.substack.rss_url': 'https://feed.example/rss', 'platforms.directories': {'podcast_index': {'feed_id': '123'}}}
            with mock.patch.object(podcast, 'cfg', lambda k, default=None: conf.get(k, default)):
                with mock.patch.dict(os.environ, {'PODCAST_INDEX_API_KEY': 'test-key', 'PODCAST_INDEX_API_SECRET': 'test-secret'}):
                    r = podcast.check(ep, get=fake_get)
            self.assertTrue(r['platforms']['podcast_index']['ok'], r)
            self.assertEqual(r['platforms']['podcast_index']['url'], 'https://pi.example/e1')
            pi_calls = [c for c in calls if 'podcastindex' in c[0]]
            self.assertEqual(len(pi_calls), 1)
            self.assertEqual(pi_calls[0][1]['X-Auth-Key'], 'test-key')
            h = pi_calls[0][1]
            self.assertIn('X-Auth-Date', h)
            import hashlib  # the API's own signature format: sha1(key + secret + date), hex
            self.assertEqual(h['Authorization'], hashlib.sha1(f"test-keytest-secret{h['X-Auth-Date']}".encode()).hexdigest())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_check_without_key_reports_problem(self):
        tmp = Path(tempfile.mkdtemp()).resolve()  # long name: a Windows runner's TEMP may be 8.3 (RUNNER~1)
        try:
            ep = self._episode(tmp)
            conf = {'platforms.substack.rss_url': 'https://feed.example/rss', 'platforms.directories': {'podcast_index': {'feed_id': '123'}}}
            with mock.patch.object(podcast, 'cfg', lambda k, default=None: conf.get(k, default)):
                with mock.patch.dict(os.environ, {}, clear=True):
                    r = podcast.check(ep, get=lambda url: FEED)
            self.assertFalse(r['platforms']['podcast_index']['ok'])
            self.assertIn('PODCAST_INDEX_API_SECRET must both be set', r['platforms']['podcast_index']['problems'][0])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class Audio(unittest.TestCase):
    def _episode(self, tmp):
        (tmp / 'deliverables').mkdir()
        (tmp / 'deliverables/demo.mp4').write_bytes(b'fake video')
        ep = tmp / 'episode.json'
        ep.write_text(json.dumps({'episode': {'title': 'Demo'}, 'outputs': {'video': 'deliverables/demo.mp4'}}), encoding='utf-8')
        return ep

    def test_podcast_audio_writes_m4a_and_records_output(self):
        tmp = Path(tempfile.mkdtemp()).resolve()  # long name: a Windows runner's TEMP may be 8.3 (RUNNER~1)
        try:
            ep = self._episode(tmp)
            calls = []
            def fake_run(argv, check=None):
                calls.append(argv)
                Path(argv[-1]).touch()
            with mock.patch.object(podcast, 'tool', lambda name: name):  # no ffmpeg needed with a fake run
                r = podcast.podcast_audio(ep, run=fake_run)
            self.assertEqual(r['audio'], 'deliverables/demo.m4a')
            self.assertEqual(calls[0][1:4], ['-y', '-i', str(tmp / 'deliverables/demo.mp4')])
            self.assertEqual(calls[0][4:], ['-vn', '-c:a', 'aac', '-b:a', '128k', str(tmp / 'deliverables/demo.m4a')])
            self.assertEqual(json.loads(ep.read_text(encoding='utf-8'))['outputs']['podcast_audio'], 'deliverables/demo.m4a')
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_podcast_audio_with_real_ffmpeg(self):
        """A 2 s generated clip (tone + color) becomes an AAC m4a with no video and the same length."""
        import subprocess
        from newsreel.util import tool
        try:
            ffmpeg, ffprobe = tool('ffmpeg'), tool('ffprobe')
        except FileNotFoundError:
            self.skipTest('ffmpeg not installed')
        tmp = Path(tempfile.mkdtemp()).resolve()  # long name: a Windows runner's TEMP may be 8.3 (RUNNER~1)
        try:
            (tmp / 'deliverables').mkdir()
            video = tmp / 'deliverables/demo.mp4'
            subprocess.run([ffmpeg, '-v', 'error', '-f', 'lavfi', '-i', 'sine=frequency=440:duration=2', '-f', 'lavfi', '-i', 'color=c=blue:s=64x64:d=2',
                            '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-shortest', str(video)], check=True)
            ep = tmp / 'episode.json'
            ep.write_text(json.dumps({'outputs': {'video': 'deliverables/demo.mp4'}}), encoding='utf-8')
            r = podcast.podcast_audio(ep)
            out = tmp / r['audio']
            probe = json.loads(subprocess.run([ffprobe, '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(out)],
                                              capture_output=True, text=True, check=True).stdout)
            self.assertEqual([s['codec_type'] for s in probe['streams']], ['audio'])
            self.assertEqual(probe['streams'][0]['codec_name'], 'aac')
            self.assertAlmostEqual(float(probe['format']['duration']), 2.0, delta=0.15)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_podcast_audio_missing_video(self):
        tmp = Path(tempfile.mkdtemp()).resolve()  # long name: a Windows runner's TEMP may be 8.3 (RUNNER~1)
        try:
            ep = tmp / 'episode.json'
            ep.write_text(json.dumps({'episode': {'title': 'Demo'}, 'outputs': {}}), encoding='utf-8')
            with self.assertRaises(SystemExit):
                podcast.podcast_audio(ep, run=lambda *a, **k: None)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
