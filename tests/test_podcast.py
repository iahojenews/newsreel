import json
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


class Check(unittest.TestCase):
    def test_check_writes_result_without_network(self):
        tmp = Path(tempfile.mkdtemp())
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


if __name__ == '__main__':
    unittest.main()
