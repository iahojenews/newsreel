import csv
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from newsreel import channel_import as ci

NOW = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)

DESC_SECTION = """Hoje: três notícias.

Fontes:
- OpenAI anuncia modelo: https://openai.com/index/news?utm_source=x&id=3
- Reuters https://www.reuters.com/tech/a
https://openai.com/index/news?id=3

Assista também: https://youtu.be/abc
Newsletter: https://iahoje.substack.com/?utm_source=youtube
"""


class References(unittest.TestCase):
    def test_section(self):
        r = ci.references(DESC_SECTION)
        self.assertEqual(r['status'], 'recovered'); self.assertEqual(r['source'], 'description_section')
        self.assertEqual([i['url'] for i in r['items']], ['https://openai.com/index/news?id=3', 'https://www.reuters.com/tech/a'])
        self.assertEqual(r['items'][0]['label'], 'OpenAI anuncia modelo')
        self.assertEqual(r['items'][0]['type'], 'unknown'); self.assertIsNone(r['items'][0]['published_at'])

    def test_links_without_section_skip_own_links(self):
        r = ci.references('Veja https://example.com/a. Canal: https://youtube.com/@x e https://site.com/?utm_source=yt')
        self.assertEqual(r['source'], 'description_links'); self.assertEqual([i['url'] for i in r['items']], ['https://example.com/a'])

    def test_nothing_is_unknown(self):
        for d in (None, '', 'Sem links aqui. Inscreva-se: https://youtube.com/@canal'):
            self.assertEqual(ci.references(d), {'status': 'unknown', 'source': None, 'items': []})


class Import(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); root = Path(self.t.name)
        self.eps = root / 'episodes'; ep = self.eps / '2026-11-01'; ep.mkdir(parents=True)
        (ep / 'episode.json').write_text(json.dumps({'youtube': {'video_id': 'v1'}, 'experiment': {'id': 'E1', 'variant': 'B'}}))
        for p in (mock.patch.object(ci, 'data_dir', lambda: root / 'data'), mock.patch.object(ci, 'episodes_dir', lambda: self.eps)):
            p.start(); self.addCleanup(p.stop)
        self.root = root

    def tearDown(self):
        self.t.cleanup()

    def test_youtube(self):
        items = [{'id': 'v1', 'snippet': {'title': 'A', 'publishedAt': '2026-11-02T02:00:00Z', 'description': DESC_SECTION,
                                          'thumbnails': {'high': {'url': 'h'}, 'default': {'url': 'd'}}},
                  'contentDetails': {'duration': 'PT10M5S'}, 'statistics': {'viewCount': '120', 'likeCount': '9'}},
                 {'id': 'v2', 'snippet': {'title': 'B', 'publishedAt': '2026-12-01T12:00:00Z'}, 'contentDetails': {'duration': 'PT45S'}, 'statistics': {}}]
        r = ci.run('youtube', now=NOW, fetch=lambda: items)
        self.assertEqual(r['videos'], 2); self.assertEqual(r['references_recovered'], 1); self.assertEqual(r['references_unknown'], 1)
        self.assertEqual(r['variant_known'], 1); self.assertEqual(r['linked_to_manifest'], 1)
        rows = {v['id']: v for v in ci.load('youtube')}
        self.assertEqual(rows['v1']['duration_s'], 605); self.assertEqual(rows['v1']['thumbnail_url'], 'h')
        self.assertEqual(rows['v1']['counts'], {'views': 120, 'likes': 9, 'comments': None})
        self.assertEqual(rows['v1']['variant'], 'B'); self.assertEqual(rows['v2']['variant'], 'unknown'); self.assertEqual(rows['v2']['experiment'], 'unknown')
        self.assertEqual(rows['v2']['age_days'], 11.0); self.assertIsNone(rows['v2']['window'])
        with open(r['csv'], encoding='utf-8') as f:
            table = list(csv.DictReader(f))
        self.assertEqual([t['id'] for t in table], ['v1', 'v2']); self.assertEqual(table[0]['references_count'], '2')

    def test_tiktok_offline_file(self):
        src = self.root / 'tt.json'
        src.write_text(json.dumps([{'id': 7001, 'create_time': 1764590400, 'duration': 58, 'title': '', 'video_description': 'Fonte: https://a.com/x',
                                    'cover_image_url': 'c', 'view_count': 1000, 'like_count': 50, 'comment_count': 3, 'share_count': 2}]))
        r = ci.run('tiktok', now=NOW, source=src)
        v = ci.load('tiktok')[0]
        self.assertEqual(r['videos'], 1); self.assertEqual(v['id'], '7001'); self.assertIsNone(v['title'])
        self.assertEqual(v['counts'], {'views': 1000, 'likes': 50, 'comments': 3, 'shares': 2})
        self.assertEqual(v['references']['items'][0]['url'], 'https://a.com/x')

    def test_youtube_paging(self):
        class Req:
            def __init__(self, r): self.r = r
            def execute(self): return self.r

        class YT:
            calls = []
            def channels(self): return self
            def playlistItems(self): return self
            def videos(self): return self

            def list(self, **kw):
                self.calls.append(kw)
                if 'mine' in kw:
                    return Req({'items': [{'contentDetails': {'relatedPlaylists': {'uploads': 'UU'}}}]})
                if 'playlistId' in kw:
                    page = kw.get('pageToken')
                    return Req({'items': [{'contentDetails': {'videoId': f'v{page or 0}'}}], **({'nextPageToken': '1'} if not page else {})})
                return Req({'items': [{'id': i} for i in kw['id'].split(',')]})
        self.assertEqual([v['id'] for v in ci.youtube_videos(YT())], ['v0', 'v1'])

    def test_tiktok_paging_and_error(self):
        pages = [(200, {'data': {'videos': [{'id': 1}], 'cursor': 5, 'has_more': True}, 'error': {'code': 'ok'}}),
                 (200, {'data': {'videos': [{'id': 2}], 'has_more': False}, 'error': {'code': 'ok'}})]
        sent = []

        def send(method, url, headers, data):
            sent.append(json.loads(data)); return pages.pop(0)
        self.assertEqual([v['id'] for v in ci.tiktok_videos(send, 'tok')], [1, 2]); self.assertEqual(sent[1]['cursor'], 5)
        with self.assertRaises(SystemExit):
            ci.tiktok_videos(lambda *a: (401, {'error': {'code': 'scope_not_authorized'}}), 'tok')


if __name__ == '__main__':
    unittest.main()
