"""Connecting accounts with OAuth (newsreel/oauth.py): the sign-in address, PKCE, the code exchange, the loopback
answer and the X token renewal, with the platform calls faked. Nothing is sent to any platform."""
import hashlib
import threading
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import pytest

from newsreel import oauth, vault


@pytest.fixture()
def store(tmp_path, monkeypatch):
    saved = {}
    monkeypatch.setattr(vault, 'load', lambda name: (saved.get(name), 'test' if name in saved else None))
    monkeypatch.setattr(vault, 'save', lambda name, value: (saved.__setitem__(name, value), f'mem:{name}')[1])
    monkeypatch.setattr(vault, 'path_of', lambda name: tmp_path / f'{name}.json')
    return saved


def test_pkce_is_hex_for_tiktok_and_base64url_elsewhere():
    v, hexed = oauth.pkce('hex'); assert hexed == hashlib.sha256(v.encode()).hexdigest()
    v, b64 = oauth.pkce('S256'); assert '=' not in b64 and len(b64) == 43 and 43 <= len(v) <= 128


def test_authorize_url_carries_the_loopback_address_and_the_challenge(store):
    oauth.save_app('tiktok', {'client_key': 'ck', 'client_secret': 's'})
    q = urllib.parse.parse_qs(urllib.parse.urlparse(oauth.authorize_url('tiktok', oauth.app_of('tiktok'), 'st', 'ch')).query)
    assert q['client_key'] == ['ck'] and q['redirect_uri'] == [oauth.REDIRECT] and q['scope'] == ['user.info.basic,video.publish,video.upload']
    assert q['code_challenge'] == ['ch'] and q['state'] == ['st']
    oauth.save_app('youtube', {'client_id': 'id.apps', 'client_secret': 'x'})
    assert store['google_client']['installed']['client_id'] == 'id.apps'  # the client_secret.json shape youtube_api reads
    q = urllib.parse.parse_qs(urllib.parse.urlparse(oauth.authorize_url('youtube', oauth.app_of('youtube'), 's', 'c')).query)
    assert q['access_type'] == ['offline'] and ' ' in q['scope'][0]


def test_exchange_keeps_the_shape_each_publisher_reads(store):
    now = datetime(2026, 12, 17, tzinfo=timezone.utc); seen = {}

    def post(url, body, headers):
        seen.update(url=url, body=body, headers=headers)
        return {'access_token': 'a', 'refresh_token': 'r', 'expires_in': 3600}
    yt = oauth.exchange('youtube', {'client_id': 'i', 'client_secret': 's'}, 'c', 'v', post=post, now=now)
    assert yt['token'] == 'a' and yt['refresh_token'] == 'r' and yt['expiry'] == '2026-12-17T01:00:00Z' and seen['body']['code_verifier'] == 'v'
    x = oauth.exchange('x', {'client_id': 'i', 'client_secret': 's'}, 'c', 'v', post=post, now=now)
    assert x['access_token'] == 'a' and seen['headers']['Authorization'].startswith('Basic ') and 'client_secret' not in seen['body']
    with pytest.raises(SystemExit):
        oauth.exchange('x', {'client_id': 'i'}, 'c', 'v', post=lambda *a: {'error': 'invalid_grant'})


def test_connect_gets_the_answer_on_the_loopback_address(store, monkeypatch):
    monkeypatch.setattr(oauth, 'PORT', 0)
    oauth.save_app('x', {'client_id': 'i'})
    monkeypatch.setattr(oauth, 'exchange', lambda p, app, code, verifier, port=None: {'access_token': code})
    monkeypatch.setattr(oauth, 'account', lambda p: {'username': 'me'})
    real = oauth.http.server.HTTPServer
    ports = {}

    class Server(real):
        def __init__(self, addr, handler):
            super().__init__(('127.0.0.1', 0), handler); ports['p'] = self.server_address[1]

    def browser(url):
        st = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)['state'][0]
        threading.Timer(.2, lambda: urllib.request.urlopen(f'http://127.0.0.1:{ports["p"]}/callback?code=xyz&state={st}', timeout=5).read()).start()
    with mock.patch.object(oauth.http.server, 'HTTPServer', Server):
        r = oauth.connect('x', open_url=browser, timeout=10)
    assert r['ok'] and store['x'] == {'access_token': 'xyz'} and r['account'] == {'username': 'me'}


def test_a_request_without_this_sign_ins_state_does_not_end_it(store, monkeypatch):
    oauth.save_app('x', {'client_id': 'i'})
    monkeypatch.setattr(oauth, 'exchange', lambda p, app, code, verifier, port=None: {'access_token': code})
    monkeypatch.setattr(oauth, 'account', lambda p: {'username': 'me'})
    real = oauth.http.server.HTTPServer; ports = {}; refused = []

    class Server(real):
        def __init__(self, addr, handler):
            super().__init__(('127.0.0.1', 0), handler); ports['p'] = self.server_address[1]

    def browser(url):
        st = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)['state'][0]

        def answer():
            for q in ('x=1', 'code=x&state=forged', 'error=access_denied'):  # another page aiming at the address
                try:
                    urllib.request.urlopen(f'http://127.0.0.1:{ports["p"]}/callback?{q}', timeout=5).read()
                except urllib.error.HTTPError as e:
                    refused.append(e.code)
            urllib.request.urlopen(f'http://127.0.0.1:{ports["p"]}/callback?code=real&state={st}', timeout=5).read()
        threading.Timer(.2, answer).start()
    with mock.patch.object(oauth.http.server, 'HTTPServer', Server):
        r = oauth.connect('x', open_url=browser, timeout=10)
    assert refused == [400, 400, 400] and r['ok'] and store['x'] == {'access_token': 'real'}


def test_x_token_is_renewed_before_it_ends(store):
    oauth.save_app('x', {'client_id': 'i'})
    now = datetime(2026, 12, 17, 12, tzinfo=timezone.utc)
    old = {'access_token': 'a', 'refresh_token': 'r', 'expires_at': (now + timedelta(minutes=5)).isoformat()}
    new = oauth.fresh('x', old, post=lambda url, body, h: {'access_token': 'b', 'refresh_token': 'r2', 'expires_in': 7200}, now=now)
    assert new['access_token'] == 'b' and store['x']['refresh_token'] == 'r2'
    later = {**old, 'expires_at': (now + timedelta(hours=1)).isoformat()}
    assert oauth.fresh('x', later, post=lambda *a: 1 / 0, now=now) is later


def test_disconnect_forgets_the_file(store, tmp_path, monkeypatch):
    monkeypatch.setattr(vault, 'backend', lambda: 'file')
    f = Path(vault.path_of('linkedin')); f.write_text('{}')
    oauth.disconnect('linkedin'); assert not f.exists()


def test_one_meta_sign_in_fills_facebook_and_instagram(store):
    calls = []

    def get(url, params):
        calls.append(url)
        if url.endswith('/oauth/access_token'):
            return {'access_token': 'long'}
        assert params['access_token'] == 'long'
        return {'data': [{'id': '9', 'name': 'Tech Today', 'access_token': 'page',
                          'instagram_business_account': {'id': '17', 'username': 'techtoday'}}]}
    r = oauth.meta_pages({'client_id': 'a', 'client_secret': 'b'}, 'short', 'instagram', get=get)
    assert store['facebook']['page_token'] == 'page' and store['facebook']['page_id'] == '9'
    assert store['instagram'] == {**store['instagram'], 'access_token': 'page', 'ig_user_id': '17'}
    assert r['account'] == {'facebook': 'Tech Today', 'instagram': 'techtoday'}
    q = urllib.parse.parse_qs(urllib.parse.urlparse(oauth.authorize_url('facebook', {'client_id': 'a'}, 's', None)).query)
    assert q['redirect_uri'] == [oauth.RELAY] and 'instagram_content_publish' in q['scope'][0]
    q = urllib.parse.parse_qs(urllib.parse.urlparse(oauth.authorize_url('instagram', {'client_id': 'a', 'config_id': '166'}, 's', None)).query)
    assert q['config_id'] == ['166'] and 'scope' not in q


def test_relay_page_hands_the_answer_to_the_loopback_address():
    html = (Path(__file__).resolve().parents[1] / 'docs' / 'oauth' / 'callback.html').read_text(encoding='utf-8')
    assert oauth.REDIRECT in html and oauth.RELAY.endswith('/oauth/callback.html')


def test_official_apps_need_no_setup_and_never_carry_a_secret(store, tmp_path, monkeypatch):
    import json
    data = json.loads(oauth.OFFICIAL_FILE.read_text(encoding='utf-8'))
    assert not any('secret' in k for a in data['apps'].values() for k in a)
    assert oauth.ready('x') and oauth.app_of('x')['official'] and not oauth.app_of('x')['broker']  # public PKCE client
    f = tmp_path / 'apps.json'
    f.write_text(json.dumps({**data, 'broker': ''})); monkeypatch.setattr(oauth, 'OFFICIAL_FILE', f)
    assert not oauth.ready('threads')  # needs the broker, which keeps the secret
    f.write_text(json.dumps({**data, 'broker': 'https://auth.example'}))
    assert oauth.ready('threads') and oauth.ready('instagram') and oauth.app_of('facebook')['config_id']
    seen = {}
    oauth.exchange('threads', oauth.app_of('threads'), 'c', None,
                   post=lambda url, body, h: (seen.update(url=url, body=body), {'access_token': 'long', 'user_id': 5})[1])
    assert seen['url'] == 'https://auth.example/token/threads' and 'client_secret' not in seen['body']
    oauth.save_app('x', {'client_id': 'mine'})
    assert oauth.app_of('x')['client_id'] == 'mine'  # the person's own app, when saved, wins


def test_requests_carry_our_own_user_agent(monkeypatch):
    """Cloudflare in front of the sign-in broker refuses "Python-urllib" (error 1010): the code was lost after approval."""
    import io
    import urllib.request
    seen = []

    def urlopen(req, timeout=None):
        seen.append(req.get_header('User-agent')); return io.BytesIO(b'{"ok": true}')
    monkeypatch.setattr(urllib.request, 'urlopen', urlopen)
    oauth._post('https://broker.example/token/meta', {'code': 'c'}); oauth._get('https://graph.example/me', {'a': 1})
    assert len(seen) == 2 and all(ua.startswith('newsreel/') for ua in seen)


def test_youtube_through_the_broker_keeps_no_secret_and_renews(store, tmp_path, monkeypatch):
    import json
    from datetime import datetime, timezone
    data = json.loads(oauth.OFFICIAL_FILE.read_text(encoding='utf-8'))
    data['apps']['youtube'] = {'client_id': 'g.apps', 'via_broker': True}; data['broker'] = 'https://auth.example'
    f = tmp_path / 'apps.json'; f.write_text(json.dumps(data)); monkeypatch.setattr(oauth, 'OFFICIAL_FILE', f)
    assert oauth.ready('youtube')
    seen = {}
    now = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)
    v = oauth.exchange('youtube', oauth.app_of('youtube'), 'c', 'ver', now=now,
                       post=lambda url, body, h: (seen.update(url=url, body=body), {'access_token': 'a', 'refresh_token': 'r', 'expires_in': 3600})[1])
    assert seen['url'] == 'https://auth.example/token/youtube' and seen['body']['code_verifier'] == 'ver'
    assert v['broker'] == 'https://auth.example' and 'client_secret' not in v
    later = datetime(2026, 12, 18, 12, 55, tzinfo=timezone.utc)
    new = oauth.google_fresh(v, now=later, post=lambda url, body, h: (seen.update(url=url, body=body), {'access_token': 'b', 'expires_in': 3600})[1])
    assert seen['url'] == 'https://auth.example/refresh/youtube' and seen['body']['refresh_token'] == 'r' and new['token'] == 'b'
    assert oauth.google_fresh(new, now=later, post=None)['token'] == 'b'  # still good: no call


def test_tiktok_through_the_broker(store, tmp_path, monkeypatch):
    import json
    import urllib.parse
    from datetime import datetime, timezone
    from newsreel import vault
    data = json.loads(oauth.OFFICIAL_FILE.read_text(encoding='utf-8'))
    data['apps']['tiktok'] = {'client_key': 'ck', 'via_broker': True}; data['broker'] = 'https://auth.example'
    f = tmp_path / 'apps.json'; f.write_text(json.dumps(data)); monkeypatch.setattr(oauth, 'OFFICIAL_FILE', f)
    seen = {}
    now = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)
    v = oauth.exchange('tiktok', oauth.app_of('tiktok'), 'c', 'ver', now=now,
                       post=lambda url, body, h: (seen.update(url=url, body=body), {'access_token': 'a', 'refresh_token': 'r', 'open_id': 'o', 'expires_in': 86400})[1])
    assert seen['url'] == 'https://auth.example/token/tiktok' and seen['body']['client_key'] == 'ck' and 'client_secret' not in seen['body']
    assert v['broker'] == 'https://auth.example' and v['open_id'] == 'o'
    vault.save('tiktok', v)
    vault.tiktok_refresh(now=now, post=lambda url, body: (seen.update(url=url, body=urllib.parse.parse_qs(body.decode())), {'access_token': 'b', 'expires_in': 86400})[1])
    assert seen['url'] == 'https://auth.example/refresh/tiktok' and seen['body']['refresh_token'] == ['r'] and 'client_secret' not in seen['body']
    assert vault.load('tiktok')[0]['access_token'] == 'b'


def test_threads_refusing_this_computer_is_said_before_the_browser_opens(monkeypatch):
    import io
    import urllib.error

    import pytest

    from newsreel import oauth

    def refuse(req, timeout=0):
        raise urllib.error.HTTPError(req.full_url, 429, 'Too Many Requests', {}, io.BytesIO(b''))
    assert oauth.threads_refused(refuse)
    assert not oauth.threads_refused(lambda req, timeout=0: io.BytesIO(b'ok'))
    assert not oauth.threads_refused(lambda req, timeout=0: (_ for _ in ()).throw(OSError('offline')))
    monkeypatch.setattr(oauth, 'app_of', lambda p: {'client_id': '1', 'broker': 'https://b'})
    opened = []
    with pytest.raises(SystemExit) as e:
        oauth.connect('threads', open_url=opened.append, refused=lambda: True)
    assert str(e.value) == oauth.THREADS_BLOCKED and not opened


def test_the_threads_block_reads_as_a_next_step_in_the_app():
    from newsreel import oauth
    try:
        from newsreel.gui import forms
    except ImportError:  # Qt, or its system libraries, not on this machine
        pytest.skip('no Qt here')
    what, todo = forms.explain(oauth.THREADS_BLOCKED)
    assert '429' in what and 'another' in todo


def test_youtube_signs_in_on_a_free_port_and_hands_that_address_to_google(store, monkeypatch):
    oauth.save_app('youtube', {'client_id': 'g', 'client_secret': 's'})
    seen = {}
    monkeypatch.setattr(oauth, 'exchange', lambda p, app, code, verifier, port=None: (seen.update(port=port), {'token': code})[1])
    monkeypatch.setattr(oauth, 'account', lambda p: {})

    def browser(url):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        seen['redirect'] = q['redirect_uri'][0]
        threading.Timer(.2, lambda: urllib.request.urlopen(f"{seen['redirect']}?code=c&state={q['state'][0]}", timeout=5).read()).start()
    r = oauth.connect('youtube', open_url=browser, timeout=10)
    port = int(urllib.parse.urlparse(seen['redirect']).port)
    assert r['ok'] and port != oauth.PORT and seen['port'] == port
    assert seen['redirect'] == f'http://127.0.0.1:{port}/callback' == oauth.redirect_of('youtube', port)
    assert oauth.redirect_of('x', port) == oauth.REDIRECT  # an app registered on the fixed address keeps it


def test_the_broker_takes_any_loopback_port_for_google_only():
    import shutil
    import subprocess
    if not shutil.which('node'):
        import pytest
        pytest.skip('node is not installed')
    from pathlib import Path
    worker = (Path(__file__).resolve().parents[1] / 'broker' / 'worker.js').as_uri()
    script = f"""
const w = (await import({worker!r})).default;
const env = {{GOOGLE_CLIENT_ID: 'g', TIKTOK_CLIENT_KEY: 't', META_APP_ID: 'm', REDIRECT_URI: 'https://site/cb'}};
globalThis.fetch = async () => new Response('{{"access_token":"a"}}');
const ask = async (path, uri) => (await w.fetch(new Request('https://b' + path, {{method: 'POST',
  body: new URLSearchParams({{code: 'c', redirect_uri: uri}})}}), env)).status;
console.log(JSON.stringify([
  await ask('/token/youtube', 'http://127.0.0.1:53124/callback'),
  await ask('/token/youtube', 'http://127.0.0.1:8765/callback'),
  await ask('/token/youtube', 'https://evil.example/callback'),
  await ask('/token/youtube', 'http://127.0.0.1:53124/callback/x'),
  await ask('/token/tiktok', 'http://127.0.0.1:53124/callback'),
]));
"""
    out = subprocess.run(['node', '--input-type=module', '-e', script], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    assert oauth.json.loads(out.stdout) == [200, 200, 400, 400, 400]
