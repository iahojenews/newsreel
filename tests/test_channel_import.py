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


class Social(unittest.TestCase):
    """Instagram, Facebook, Threads, Bluesky and X through injected HTTP answers."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); root = Path(self.t.name)
        for p in (mock.patch.object(ci, 'data_dir', lambda: root / 'data'), mock.patch.object(ci, 'episodes_dir', lambda: root / 'episodes')):
            p.start(); self.addCleanup(p.stop)

    def tearDown(self):
        self.t.cleanup()

    def test_instagram_without_insights_scope_keeps_counts_and_notes_it(self):
        calls = []

        def send(method, url, headers, data=None):
            calls.append(url)
            if '/insights' in url:
                return 403, {'error': {'code': 10, 'message': 'needs instagram_manage_insights'}}, {}
            if 'after=2' in url:
                return 200, {'data': [{'id': '2', 'caption': 'Segundo', 'timestamp': '2026-11-01T10:00:00+0000', 'like_count': 3,
                                       'comments_count': 0, 'media_product_type': 'FEED'}]}, {}
            return 200, {'data': [{'id': '1', 'caption': 'Primeiro post\nmais texto', 'timestamp': '2026-12-01T10:00:00+0000',
                                   'like_count': 10, 'comments_count': 2, 'media_product_type': 'REELS', 'permalink': 'https://ig/p/1'}],
                         'paging': {'next': 'https://graph.facebook.com/v27.0/9/media?after=2'}}, {}
        with mock.patch('newsreel.social.secret', lambda p: {'access_token': 'T', 'ig_user_id': '9'}):
            r = ci.run('instagram', now=NOW, send=send)
        self.assertEqual(r['videos'], 2); self.assertEqual(r['notes'][0]['missing_scope'], 'instagram_manage_insights')
        self.assertEqual(sum('/insights' in u for u in calls), 1)  # stops asking after the first refusal
        v = {x['id']: x for x in ci.load('instagram')}
        self.assertEqual(v['1']['title'], 'Primeiro post'); self.assertEqual(v['1']['kind'], 'reels')
        self.assertEqual(v['1']['counts']['likes'], 10); self.assertIsNone(v['1']['counts']['views'])
        self.assertEqual(v['1']['published_at'], '2026-12-01T10:00:00+00:00'); self.assertEqual(v['1']['age_days'], 11.1)

    def test_facebook_threads_bluesky_x_shapes(self):
        now, local = NOW, {}
        fb = ci.from_facebook([{'id': 'p_1', 'message': 'Olá', 'created_time': '2026-12-01T12:00:00+0000', 'shares': {'count': 4},
                                'reactions': {'summary': {'total_count': 7}}, 'comments': {'summary': {'total_count': 1}}}], now, local)[0]
        self.assertEqual(fb['counts'], {'likes': 7, 'comments': 1, 'shares': 4})
        th = ci.from_threads([{'id': 't1', 'text': 'Oi', 'timestamp': '2026-12-01T12:00:00+0000', 'media_type': 'TEXT_POST',
                               'insights': {'views': 50, 'likes': 5, 'replies': 1, 'reposts': 2, 'quotes': 1}}], now, local)[0]
        self.assertEqual(th['counts'], {'views': 50, 'likes': 5, 'comments': 1, 'shares': 3}); self.assertEqual(th['kind'], 'text_post')
        bs = ci.from_bluesky([{'uri': 'at://did:plc:a/app.bsky.feed.post/xyz', 'author': {'handle': 'a.bsky.social'}, 'likeCount': 4,
                               'replyCount': 0, 'repostCount': 1, 'quoteCount': 1, 'record': {'text': 'Post', 'createdAt': '2026-12-01T12:00:00Z'}}],
                             now, local)[0]
        self.assertEqual(bs['url'], 'https://bsky.app/profile/a.bsky.social/post/xyz'); self.assertEqual(bs['counts']['shares'], 2)
        xx = ci.from_x([{'id': '5', 'text': 'Tweet', 'created_at': '2026-12-01T12:00:00.000Z',
                         'public_metrics': {'impression_count': 900, 'like_count': 9, 'reply_count': 0, 'retweet_count': 1, 'quote_count': 0}}],
                       now, local)[0]
        self.assertEqual(xx['counts']['views'], 900)

    def test_bluesky_pages_with_cursor_and_drops_reposts(self):
        def send(method, url, headers, data=None):
            if 'cursor=c2' in url:
                return 200, {'feed': [{'post': {'uri': 'at://x/app.bsky.feed.post/2', 'author': {'handle': 'me.bsky.social'}, 'record': {}}}]}, {}
            return 200, {'cursor': 'c2', 'feed': [{'post': {'uri': 'at://x/app.bsky.feed.post/1', 'author': {'handle': 'me.bsky.social'}, 'record': {}}},
                                                  {'reason': {'$type': 'repost'}, 'post': {'uri': 'at://y/p/9', 'author': {'handle': 'other'}}}]}, {}
        got = ci.bluesky_posts(send, {'handle': 'me.bsky.social'})
        self.assertEqual([p['uri'][-1] for p in got], ['1', '2'])

    def test_youtube_watch_numbers_join_the_counts(self):
        items = [{'id': 'v1', 'snippet': {'title': 'A', 'publishedAt': '2026-11-02T02:00:00Z'}, 'contentDetails': {'duration': 'PT50S'},
                  'statistics': {'viewCount': '100'}}]
        ci.run('youtube', now=NOW, fetch=lambda: items, watch=lambda: {'v1': {'average_view_percentage': 71.5, 'shares': 3}})
        self.assertEqual(ci.load('youtube')[0]['counts']['average_view_percentage'], 71.5)

    def test_youtube_details_retention_and_sources(self):
        class Q:
            def __init__(self, rows): self.rows = rows
            def execute(self): return {'rows': self.rows}

        class Reports:
            def query(self, **kw):
                if kw.get('dimensions') == 'elapsedVideoTimeRatio':
                    return Q([[x / 100, 1 - x / 200] for x in range(1, 101)])
                return Q([['SHORTS', 600], ['YT_SEARCH', 300], ['EXT_URL', 100]])

        client = type('C', (), {'reports': lambda self: Reports()})()
        d = ci.youtube_details(client, 'v1', '2026-12-18', seconds=60)
        self.assertEqual(d['traffic_sources'], {'SHORTS': .6, 'YT_SEARCH': .3, 'EXT_URL': .1})
        self.assertEqual(d['retention_50'], .75); self.assertEqual(d['retention_30s'], .75); self.assertAlmostEqual(d['retention_3s'], .975)
        items = [{'id': 'v1', 'snippet': {'title': 'A', 'publishedAt': '2026-11-02T02:00:00Z'}, 'contentDetails': {'duration': 'PT60S'},
                  'statistics': {'viewCount': '100'}}]
        ci.run('youtube', now=NOW, fetch=lambda: items, watch=lambda: {'v1': {'subscribers_gained': 4, 'subscribers_lost': 1}},
               details=lambda: {'v1': d})
        v = ci.load('youtube')[0]
        self.assertEqual((v['counts']['subscribers_gained'], v['counts']['subscribers_lost'], v['counts']['retention_30s']), (4, 1, .75))
        self.assertEqual(v['traffic_sources']['SHORTS'], .6)

    def test_instagram_asks_reels_and_feed_metrics_and_falls_back(self):
        asked = []

        def send(method, url, headers, data=None):
            if '/insights' in url:
                asked.append(url)
                if 'ig_reels_avg_watch_time' in url:
                    return 200, {'data': [{'name': 'views', 'values': [{'value': 900}]}, {'name': 'ig_reels_avg_watch_time', 'values': [{'value': 7300}]}]}, {}
                if 'follows' in url:
                    return 400, {'error': {'code': 100, 'message': 'metric not supported'}}, {}
                return 200, {'data': [{'name': 'reach', 'values': [{'value': 300}]}]}, {}
            return 200, {'data': [{'id': 'r', 'media_product_type': 'REELS', 'timestamp': '2026-12-01T10:00:00+0000'},
                                  {'id': 'f', 'media_product_type': 'FEED', 'timestamp': '2026-12-01T10:00:00+0000'}]}, {}
        with mock.patch('newsreel.social.secret', lambda p: {'access_token': 'T', 'ig_user_id': '9'}):
            ci.run('instagram', now=NOW, send=send)
        v = {x['id']: x for x in ci.load('instagram')}
        self.assertEqual(v['r']['counts']['average_view_duration_s'], 7.3); self.assertEqual(v['f']['counts']['reach'], 300)
        self.assertEqual(len(asked), 3)  # reels, feed refused one metric, feed again without it

    def test_linkedin_is_refused(self):
        with self.assertRaises(SystemExit):
            ci.run('linkedin', now=NOW, fetch=lambda: [])


class AfterConnect(unittest.TestCase):
    def test_off_in_tests_and_by_config(self):
        self.assertFalse(ci.after_connect('youtube', start=lambda job: self.fail('must not run')))
        with mock.patch.dict('os.environ', {'NEWSREEL_IMPORT_ON_CONNECT': '1'}), \
                mock.patch('newsreel.util.cfg', lambda k, d=None: False if k == 'learning.import_on_connect' else d):
            self.assertFalse(ci.after_connect('youtube', start=lambda job: self.fail('must not run')))

    def test_runs_the_import_and_records_the_state(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(ci, 'data_dir', lambda: Path(t)), \
                mock.patch.dict('os.environ', {'NEWSREEL_IMPORT_ON_CONNECT': '1'}), \
                mock.patch.object(ci, 'run_all', lambda ps: {'imports': {ps[0]: {'ok': True, 'videos': 12}}}):
            self.assertFalse(ci.after_connect('linkedin', start=lambda job: job()))  # nothing to read there
            ci.after_connect('bluesky', start=lambda job: job())
            self.assertEqual(ci.status()['bluesky']['state'], 'done'); self.assertEqual(ci.status()['bluesky']['videos'], 12)


def test_youtube_watch_top_200_then_by_id():
    from newsreel import channel_import as ci
    calls = []

    class Q:
        def __init__(self, kw): self.kw = kw

        def execute(self):
            if 'sort' in self.kw:
                return {'rows': [['a', 1, 2, 3, 4, 5, 6, 7, 8]]}
            return {'rows': [[i, 1, 2, 3, 4, 5, 6, 7, 8] for i in self.kw['filters'][7:].split(',')]}

    class C:
        def reports(self): return self

        def query(self, **kw):
            calls.append(kw); return Q(kw)
    got = ci.youtube_watch(C(), '2026-12-18', ids=['a', 'b', 'c'])
    assert set(got) == {'a', 'b', 'c'} and 'startIndex' not in calls[0] and calls[1]['filters'] == 'video==b,c'


def test_youtube_watch_asks_the_rest_in_batches_of_50():
    from newsreel import channel_import as ci
    calls = []
    top = [f'v{i}' for i in range(200)]
    rest = [f'w{i}' for i in range(120)]

    class Q:
        def __init__(self, kw): self.kw = kw

        def execute(self):
            ids = top if 'sort' in self.kw else self.kw['filters'][7:].split(',')
            return {'rows': [[i, 1, 2, 3, 4, 5, 6, 7, 8] for i in ids]}

    class C:
        def reports(self): return self

        def query(self, **kw):
            calls.append(kw); return Q(kw)
    got = ci.youtube_watch(C(), '2026-12-18', ids=top + rest)
    assert len(got) == 320
    sizes = [len(c['filters'][7:].split(',')) for c in calls[1:]]
    assert sizes == [50, 50, 20] and not any('startIndex' in c for c in calls)
