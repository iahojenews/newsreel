"""Social publishers (newsreel/social/) against fake transports: nothing reaches a real platform."""
import json
import shutil
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

from newsreel import pubqueue, social, vault
from newsreel.social import bluesky, linkedin, threads, x

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / 'examples/demo/shorts/demo/short.json'


class Text(unittest.TestCase):
    def setUp(self):
        self.unit = json.loads(DEMO.read_text(encoding='utf-8'))
        self.ep = json.loads((ROOT / 'examples/demo/episode.json').read_text(encoding='utf-8'))

    def test_link_has_platform_utm(self):
        url = social.link(self.unit, self.ep, 'threads')
        self.assertIn('utm_medium=threads', url); self.assertIn('utm_source=', url)

    def test_episode_link_wins_when_published(self):
        ep = {**self.ep, 'youtube': {'url': 'https://youtu.be/abc?utm_source=old'}}
        url = social.link(self.unit, ep, 'bluesky')
        self.assertTrue(url.startswith('https://youtu.be/abc?')); self.assertIn('utm_medium=bluesky', url); self.assertNotIn('old', url)

    def test_long_caption_is_cut_but_link_kept(self):
        unit = {**self.unit, 'caption': 'word ' * 200}
        text = social.compose(unit, self.ep, 'bluesky', 300, count=social.graphemes)
        self.assertLessEqual(social.graphemes(text), 300); self.assertIn('utm_medium=bluesky', text); self.assertIn('…', text)

    def test_own_text_too_long_is_refused(self):
        unit = {**self.unit, 'threads': {'text': 'x' * 501}}
        with self.assertRaises(ValueError):
            social.compose(unit, self.ep, 'threads', 500)

    def test_graphemes_count_emoji_sequences_once(self):
        self.assertEqual(social.graphemes('a\U0001F469‍\U0001F4BBb'), 3)
        self.assertEqual(social.graphemes('é'), 1)

    def test_x_weight_counts_urls_as_23(self):
        self.assertEqual(x.weight('hi https://example.com/a/very/long/path/that/goes/on'), 3 + 23)
        self.assertEqual(x.weight('日本'), 4)

    def test_linkedin_escapes_reserved_but_not_urls(self):
        out = linkedin.little_text('AI (new) #tag https://ex.com/a_b?x=1')
        self.assertEqual(out, 'AI \\(new\\) \\#tag https://ex.com/a_b?x=1')

    def test_bluesky_facets_use_byte_offsets(self):
        text = 'ç https://ex.com/x'
        f = bluesky.facets(text)[0]
        self.assertEqual(f['index'], {'byteStart': 3, 'byteEnd': len(text.encode())})

    def test_ai_label_follows_metadata(self):
        self.assertTrue(social.ai_generated({}, {}))
        self.assertFalse(social.ai_generated({'ai_generated': False}, {'ai_generated': True}))
        self.assertFalse(social.ai_generated({}, {'ai_generated': False}))


class Fake:
    """Records calls and answers from a list of (match, status, body, headers) rules; first match wins."""
    def __init__(self, rules):
        self.rules, self.calls = rules, []

    def __call__(self, method, url, headers, data=None):
        self.calls.append((method, url, headers, data))
        for match, status, body, *hdrs in self.rules:
            if match(method, url):
                return status, body() if callable(body) else body, (hdrs[0] if hdrs else {})
        raise AssertionError(f'unexpected call {method} {url}')


def has(*parts, method=None):
    return lambda m, u: all(p in u for p in parts) and (method is None or m == method)


class Flow(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        shutil.copytree(ROOT / 'examples/demo', self.tmp / 'demo')
        self.unit = self.tmp / 'demo/shorts/demo/short.json'
        (self.unit.parent / 'demo-short.mp4').write_bytes(b'v' * 1000)
        self.patches = [mock.patch.object(social, 'validate', lambda *a, **k: {'ok': True, 'errors': []}),
                        mock.patch.object(social, 'seconds', lambda p: 30.0),
                        mock.patch.object(threads, 'public_url', lambda p: 'https://cdn.example/demo-short.mp4')]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def go(self, platform, secret, fake, dry_run=False):
        with mock.patch.dict('os.environ', {f'NEWSREEL_{platform.upper()}_TOKEN': json.dumps(secret)}):
            return social.publish(platform, self.unit, dry_run=dry_run, send=fake, wait=lambda s: None)

    def saved(self, platform):
        return json.loads(self.unit.read_text(encoding='utf-8')).get(platform, {})

    def test_dry_run_is_default_and_sends_nothing(self):
        fake = Fake([])
        r = social.publish('threads', self.unit, send=fake)
        self.assertTrue(r['dry_run'], r); self.assertEqual(fake.calls, [])
        self.assertEqual(r['request']['video_url'], 'https://cdn.example/demo-short.mp4')

    def test_threads_without_public_url_is_refused(self):
        with mock.patch.object(threads, 'public_url', lambda p: None):
            r = social.publish('threads', self.unit, send=Fake([]))
        self.assertEqual(r['stage'], 'build'); self.assertIn('public_video_base', r['errors'][0])

    def test_staging_never_publishes(self):
        with mock.patch.dict('os.environ', {'NEWSREEL_ENV': 'staging'}):
            r = social.publish('x', self.unit, dry_run=False, send=Fake([]))
        self.assertEqual(r['stage'], 'environment')

    def test_threads_flow_and_duplicate(self):
        fake = Fake([(has('/threads_publish'), 200, {'id': 'post1'}), (has('/u1/threads'), 200, {'id': 'c1'}),
                     (has('/c1?'), 200, {'status': 'FINISHED'}), (has('/post1?'), 200, {'permalink': 'https://threads.net/p/1'})])
        r = self.go('threads', {'access_token': 't', 'user_id': 'u1'}, fake)
        self.assertTrue(r['ok'], r); self.assertEqual(r['post_id'], 'post1')
        body = dict(p.split('=', 1) for p in fake.calls[0][3].decode().split('&'))
        self.assertEqual(body['media_type'], 'VIDEO'); self.assertEqual(body['is_made_with_ai'], 'true')
        self.assertEqual(self.saved('threads')['url'], 'https://threads.net/p/1')
        self.assertEqual(self.go('threads', {'access_token': 't', 'user_id': 'u1'}, fake)['stage'], 'duplicate')

    def test_instagram_resumable_upload(self):
        fake = Fake([(has('/media_publish'), 200, {'id': 'm1'}), (has('/ig1/media'), 200, {'id': 'c1', 'uri': 'https://rupload.facebook.com/ig-api-upload/v27.0/c1'}),
                     (has('rupload.facebook.com'), 200, {'success': True}), (has('/c1?'), 200, {'status_code': 'FINISHED'}),
                     (has('/m1?'), 200, {'permalink': 'https://instagram.com/reel/1'})])
        r = self.go('instagram', {'access_token': 't', 'ig_user_id': 'ig1'}, fake)
        self.assertTrue(r['ok'], r)
        up = next(c for c in fake.calls if 'rupload' in c[1])
        self.assertEqual(up[2]['file_size'], '1000'); self.assertEqual(up[2]['offset'], '0'); self.assertEqual(len(up[3]), 1000)
        create = fake.calls[0][3].decode()
        self.assertIn('media_type=REELS', create); self.assertIn('is_ai_generated=true', create); self.assertNotIn('utm_source', create)

    def test_meta_rate_limit_is_temporary(self):
        fake = Fake([(has('/ig1/media'), 400, {'error': {'code': 4, 'message': 'Application request limit reached'}})])
        r = self.go('instagram', {'access_token': 't', 'ig_user_id': 'ig1'}, fake)
        self.assertFalse(r['ok']); self.assertTrue(r['error']['retry_later'])
        self.assertEqual(pubqueue.classify(r)[0], 'temporary'); self.assertEqual(self.saved('instagram'), {})

    def test_meta_expired_token_is_permanent(self):
        fake = Fake([(has('/ig1/media'), 400, {'error': {'code': 190, 'message': 'expired'}})])
        r = self.go('instagram', {'access_token': 't', 'ig_user_id': 'ig1'}, fake)
        self.assertEqual(pubqueue.classify(r)[0], 'permanent'); self.assertIn('Connect the account again', r['error']['hint'])

    def test_facebook_reel_flow(self):
        fake = Fake([(has('/p1/video_reels'), 200, lambda: {'video_id': 'v1', 'upload_url': 'https://rupload.facebook.com/video-upload/v27.0/v1', 'success': True}),
                     (has('rupload.facebook.com'), 200, {'success': True}),
                     (has('/v1?'), 200, {'status': {'video_status': 'ready', 'publishing_phase': {'status': 'complete'}}})])
        r = self.go('facebook', {'page_token': 't', 'page_id': 'p1'}, fake)
        self.assertTrue(r['ok'], r); self.assertEqual(r['url'], 'https://www.facebook.com/reel/v1')
        finish = [c for c in fake.calls if 'upload_phase=finish' in (c[3] or b'').decode('utf-8', 'ignore')]
        self.assertEqual(len(finish), 1); self.assertIn('video_state=PUBLISHED', finish[0][3].decode())

    def test_facebook_refuses_long_teaser(self):
        with mock.patch.object(social, 'seconds', lambda p: 120.0):
            r = social.publish('facebook', self.unit, send=Fake([]))
        self.assertEqual(r['stage'], 'build'); self.assertIn('90 s', r['errors'][0])

    def test_bluesky_flow(self):
        sess = {'accessJwt': 'jwt', 'did': 'did:plc:abc', 'handle': 'me.bsky.social',
                'didDoc': {'service': [{'id': '#atproto_pds', 'serviceEndpoint': 'https://pds.example'}]}}
        blob = {'$type': 'blob', 'ref': {'$link': 'bafy'}, 'mimeType': 'video/mp4', 'size': 1000}
        fake = Fake([(has('createSession'), 200, sess), (has('getServiceAuth', 'aud=did%3Aweb%3Apds.example'), 200, {'token': 'svc'}),
                     (has('uploadVideo'), 200, {'jobId': 'j1', 'state': 'JOB_STATE_CREATED'}),
                     (has('getJobStatus'), 200, {'jobStatus': {'jobId': 'j1', 'state': 'JOB_STATE_COMPLETED', 'blob': blob}}),
                     (has('createRecord'), 200, {'uri': 'at://did:plc:abc/app.bsky.feed.post/3k', 'cid': 'c'})])
        r = self.go('bluesky', {'handle': 'me.bsky.social', 'app_password': 'abcd-efgh-ijkl-mnop'}, fake)
        self.assertTrue(r['ok'], r); self.assertEqual(r['url'], 'https://bsky.app/profile/me.bsky.social/post/3k')
        rec = json.loads(fake.calls[-1][3])['record']
        self.assertEqual(rec['embed']['video'], blob); self.assertEqual(rec['facets'][0]['features'][0]['$type'], 'app.bsky.richtext.facet#link')
        up = next(c for c in fake.calls if 'uploadVideo' in c[1])
        self.assertEqual(up[2]['Authorization'], 'Bearer svc')

    def test_bluesky_refuses_account_password(self):
        r = self.go('bluesky', {'handle': 'me', 'app_password': 'my real password'}, Fake([]))
        self.assertEqual(r['error']['code'], 'not_an_app_password')

    def test_x_posts_without_link_then_replies_with_it(self):
        fake = Fake([(has('/media/upload/initialize'), 200, {'data': {'id': 'm1'}}), (has('/append'), 200, {}),
                     (has('/finalize'), 200, {'data': {'processing_info': {'state': 'pending'}}}),
                     (has('command=STATUS'), 200, {'data': {'processing_info': {'state': 'succeeded'}}}),
                     (has('/2/tweets'), 201, lambda: {'data': {'id': f't{len(fake.calls)}'}})])
        r = self.go('x', {'access_token': 't'}, fake)
        self.assertTrue(r['ok'], r)
        posts = [json.loads(c[3]) for c in fake.calls if c[1].endswith('/2/tweets')]
        self.assertNotIn('http', posts[0]['text']); self.assertEqual(posts[0]['media']['media_ids'], ['m1'])
        self.assertIn('utm_medium=x', posts[1]['text']); self.assertEqual(posts[1]['reply']['in_reply_to_tweet_id'], r['post_id'])
        self.assertEqual(self.saved('x')['write_calls'], 5)

    def test_x_reply_failure_keeps_the_post(self):
        n = {'k': 0}

        def tweets():
            n['k'] += 1
            return {'data': {'id': 't1'}} if n['k'] == 1 else {'title': 'Forbidden'}
        fake = Fake([(has('/media/upload/initialize'), 200, {'data': {'id': 'm1'}}), (has('/append'), 200, {}), (has('/finalize'), 200, {'data': {}}),
                     (has('/2/tweets'), 201, tweets)])

        def send(method, url, headers, data=None):
            st, body, h = fake(method, url, headers, data)
            return (403 if 'title' in body else st), body, h
        r = self.go('x', {'access_token': 't'}, send)
        self.assertTrue(r['ok'], r); self.assertIn('link reply failed', r['warning']); self.assertEqual(self.saved('x')['post_id'], 't1')

    def test_linkedin_flow(self):
        init = {'value': {'video': 'urn:li:video:V1', 'uploadToken': '', 'uploadInstructions': [
            {'uploadUrl': 'https://up.example/1', 'firstByte': 0, 'lastByte': 599}, {'uploadUrl': 'https://up.example/2', 'firstByte': 600, 'lastByte': 999}]}}
        fake = Fake([(has('initializeUpload'), 200, init), (has('up.example'), 200, {}, {'etag': '"e1"'}), (has('finalizeUpload'), 200, {}),
                     (has('/rest/videos/urn'), 200, {'status': 'AVAILABLE'}), (has('/rest/posts'), 201, {}, {'x-restli-id': 'urn:li:share:9'})])
        r = self.go('linkedin', {'access_token': 't', 'person_urn': 'urn:li:person:me'}, fake)
        self.assertTrue(r['ok'], r); self.assertEqual(r['post_id'], 'urn:li:share:9')
        parts = [c for c in fake.calls if 'up.example' in c[1]]
        self.assertEqual([len(c[3]) for c in parts], [600, 400])
        fin = json.loads(next(c for c in fake.calls if 'finalizeUpload' in c[1])[3])
        self.assertEqual(fin['finalizeUploadRequest']['uploadedPartIds'], ['e1', 'e1'])
        post = json.loads(fake.calls[-1][3])
        self.assertEqual(post['author'], 'urn:li:person:me'); self.assertEqual(post['lifecycleState'], 'PUBLISHED')
        self.assertIn('utm_medium=linkedin', post['commentary'])
        self.assertTrue(all(c[2].get('LinkedIn-Version') for c in fake.calls if urllib.parse.urlparse(c[1]).hostname == 'api.linkedin.com'))

    def test_connect_reports_the_account_and_posts_nothing(self):
        fake = Fake([(has('/v2/userinfo'), 200, {'sub': 'abc', 'name': 'Ana'})])
        with mock.patch.dict('os.environ', {'NEWSREEL_LINKEDIN_TOKEN': 'tok'}):
            r = social.connect('linkedin', send=fake)
        self.assertEqual(r['account'], {'id': 'urn:li:person:abc', 'name': 'Ana'}); self.assertEqual(len(fake.calls), 1)


class Vault(unittest.TestCase):
    def test_env_token_json_or_plain(self):
        with mock.patch.dict('os.environ', {'NEWSREEL_X_TOKEN': 'plain', 'NEWSREEL_THREADS_TOKEN': '{"access_token": "a", "user_id": "1"}'}):
            self.assertEqual(vault.load('x')[0], {'access_token': 'plain'})
            self.assertEqual(vault.load('threads')[0]['user_id'], '1')

    def test_connect_saves_only_known_fields_outside_the_repo(self):
        home = Path(tempfile.mkdtemp())
        try:
            with mock.patch.dict('os.environ', {'NEWSREEL_HOME': str(home)}):
                where = vault.connect('bluesky', {'handle': 'me', 'app_password': 'abcd-efgh-ijkl-mnop', 'evil': 'x'})
                saved = json.loads(Path(where).read_text())
            self.assertEqual(set(saved), {'handle', 'app_password'}); self.assertTrue(where.startswith(str(home)))
            with self.assertRaises(SystemExit):
                vault.connect('linkedin', {'access_token': 'a'})
        finally:
            shutil.rmtree(home, ignore_errors=True)


class Plan(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        shutil.copytree(ROOT / 'examples/demo', self.tmp / 'demo')
        self.unit = self.tmp / 'demo/shorts/demo/short.json'

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_each_platform_gets_its_own_slot(self):
        from datetime import datetime, timezone
        conf = {'platforms.bluesky.slots': ['20:00'], 'platforms.x.slots': ['09:00'], 'channel.timezone': 'UTC'}
        with mock.patch('newsreel.util.cfg', lambda k, d=None: conf.get(k, d)), \
             mock.patch('newsreel.pubqueue.data_dir', lambda: self.tmp):
            r = pubqueue.plan(self.unit, ['bluesky', 'x'], now=datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc))
        at = {j['platform']: j['not_before'] for j in r['jobs']}
        self.assertTrue(at['bluesky'].startswith('2026-12-12T20:00')); self.assertTrue(at['x'].startswith('2026-12-13T09:00'))


if __name__ == '__main__':
    unittest.main()


class UtmSource(unittest.TestCase):
    def test_source_is_newsreel_and_platform_is_the_medium(self):
        from unittest import mock

        from newsreel import manifest
        with mock.patch.object(manifest, 'cfg', return_value=None):
            url = social.utm('https://example.com/a?utm_source=threads&x=1', 'tiktok')
        self.assertIn('utm_source=newsreel.iahoje.news', url); self.assertIn('utm_medium=tiktok', url); self.assertIn('x=1', url)
