"""Connecting an account with OAuth from the app: the person signs in on the platform's own page and the app
gets the token back on this computer (a loopback address, RFC 8252). No password ever passes through newsreel.

Each platform needs a developer app of the channel's owner (a client ID, and a secret for some), saved once
with `save_app()`. Then `connect(platform)` opens the platform's sign-in page, waits for the answer on
http://127.0.0.1:8765/callback (Google, whose Desktop clients take any loopback port, on a free port picked for each
sign-in), trades the code for the token and keeps it in the vault (newsreel/vault.py),
where the publishers already look for it.

Platforms that sign in this way: YouTube (Google), TikTok, X and LinkedIn straight to the loopback address;
Facebook, Instagram and Threads (Meta) only answer to https addresses, so their answer goes to a static page of the
project (RELAY, GitHub Pages: docs/oauth/callback.html) that hands it on to the same loopback address. One Meta
sign-in fills Facebook (the Page) and Instagram (the professional account linked to it). Bluesky uses an app
password, typed in the app.
"""
from __future__ import annotations

import base64
import hashlib
import http.server
import json
import re
import secrets
import threading
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import vault

PORT = 8765
REDIRECT = f'http://127.0.0.1:{PORT}/callback'
RELAY = 'https://iahojenews.github.io/newsreel/oauth/callback.html'  # https page that hands Meta's answer to REDIRECT
GRAPH = 'https://graph.facebook.com/v23.0'

PROVIDERS = {
    'youtube': {
        'label': 'YouTube', 'app': 'google_client',
        'authorize': 'https://accounts.google.com/o/oauth2/v2/auth', 'token': 'https://oauth2.googleapis.com/token',
        'scopes': ['https://www.googleapis.com/auth/youtube.upload', 'https://www.googleapis.com/auth/youtube.force-ssl',
                   'https://www.googleapis.com/auth/yt-analytics.readonly'],
        'extra': {'access_type': 'offline', 'prompt': 'consent'}, 'pkce': 'S256', 'any_port': True,  # a Desktop client: any loopback port
        'console': 'https://console.cloud.google.com/apis/credentials',
        'fields': ('client_id', 'client_secret'),
        'steps': ['Create a project in Google Cloud and turn on "YouTube Data API v3".',
                  'OAuth consent screen: External, add your own Google account as a test user.',
                  'Credentials > Create credentials > OAuth client ID > type "Desktop app".',
                  'Copy the client ID and the client secret here.'],
        'review': 'Until Google audits the project, videos sent through it stay private; the sign-in lasts 7 days while '
                  'the consent screen is in "Testing". Publish the consent screen and ask for the YouTube API audit to lift both.'},
    'tiktok': {
        'label': 'TikTok', 'app': 'tiktok_app',
        'authorize': 'https://www.tiktok.com/v2/auth/authorize/', 'token': 'https://open.tiktokapis.com/v2/oauth/token/',
        'scopes': ['user.info.basic', 'video.publish', 'video.upload'], 'sep': ',', 'id_name': 'client_key', 'pkce': 'hex',
        'console': 'https://developers.tiktok.com/apps',
        'fields': ('client_key', 'client_secret'),
        'steps': ['Create an app in TikTok for Developers, platform "Desktop".',
                  'Add the products Login Kit and Content Posting API (Direct Post).',
                  'In Login Kit, add the redirect address below.',
                  'Copy the client key and the client secret here.'],
        'review': 'Until TikTok audits the app, posts go out as private (only you see them). Ask for the audit in the app page.'},
    'x': {
        'label': 'X', 'app': 'x_app',
        'authorize': 'https://x.com/i/oauth2/authorize', 'token': 'https://api.x.com/2/oauth2/token',
        'scopes': ['tweet.read', 'tweet.write', 'users.read', 'media.write', 'offline.access'], 'pkce': 'S256', 'basic': True,
        'console': 'https://developer.x.com/en/portal/dashboard',
        'fields': ('client_id', 'client_secret'),
        'steps': ['In the X developer portal, open your app > User authentication settings.',
                  'App permissions "Read and write", type "Native App", and the redirect address below.',
                  'Copy the OAuth 2.0 client ID (and the secret, if X shows one) here.'],
        'review': 'Posting through the X API is paid by use; check your plan in the developer portal.'},
    'linkedin': {
        'label': 'LinkedIn', 'app': 'linkedin_app',
        'authorize': 'https://www.linkedin.com/oauth/v2/authorization', 'token': 'https://www.linkedin.com/oauth/v2/accessToken',
        'scopes': ['openid', 'profile', 'w_member_social'], 'pkce': None,
        'console': 'https://www.linkedin.com/developers/apps',
        'fields': ('client_id', 'client_secret'),
        'steps': ['Create an app in LinkedIn Developers (it asks for a company page).',
                  'Products: add "Sign In with LinkedIn using OpenID Connect" and "Share on LinkedIn".',
                  'Auth > Authorized redirect URLs: add the redirect address below.',
                  'Copy the client ID and the client secret here.'],
        'review': 'The LinkedIn sign-in lasts 60 days; connect again when the app warns.'},
    'meta': {
        'label': 'Facebook and Instagram', 'app': 'meta_app', 'redirect': RELAY,
        'authorize': 'https://www.facebook.com/v23.0/dialog/oauth', 'token': GRAPH + '/oauth/access_token',
        'scopes': ['pages_show_list', 'pages_read_engagement', 'pages_manage_posts', 'business_management',
                   'instagram_basic', 'instagram_content_publish'], 'sep': ',', 'pkce': None,
        'console': 'https://developers.facebook.com/apps',
        'fields': ('client_id', 'client_secret', 'config_id'),
        'steps': ['Create an app in Meta for Developers, use case "Manage everything on your Page" and Instagram.',
                  'Facebook Login for Business > Settings > Valid OAuth Redirect URIs: add the redirect address below.',
                  'Facebook Login for Business > Configurations: create one with a user access token and these permissions; copy its ID here.',
                  'App settings > Basic: copy the App ID (client ID) and the App secret here.',
                  'Your Instagram must be a professional account linked to the Facebook Page.'],
        'review': 'While the Meta app is in development mode it only works for people with a role in the app; '
                  'App Review is needed for anyone else.'},
    'threads': {
        'label': 'Threads', 'app': 'threads_app', 'redirect': RELAY,
        'authorize': 'https://www.threads.com/oauth/authorize', 'token': 'https://graph.threads.net/oauth/access_token',
        'scopes': ['threads_basic', 'threads_content_publish'], 'sep': ',', 'pkce': None,
        'console': 'https://developers.facebook.com/apps',
        'fields': ('client_id', 'client_secret'),
        'steps': ['In Meta for Developers, add the use case "Access the Threads API" to your app.',
                  'Threads > Settings: add the redirect address below to Redirect Callback URLs.',
                  'Copy the Threads app ID and the Threads app secret here.',
                  'Add your Threads account as a Threads tester and accept the invitation in Threads.'],
        'review': 'Until Meta reviews the app, only its testers can connect. The sign-in lasts 60 days.'},
}
# Read scopes that let a connected account's past posts teach the channel more than views and likes
# (channel_import.py). The project's own apps have them turned on, so a sign-in with them asks for them; a sign-in
# with the person's own developer app asks for them only with learning.history_scopes: true, because a platform
# refuses a sign-in that asks for a scope its app does not have (false never asks). Meta's Facebook Login for
# Business takes its permissions from the configuration (config_id): add instagram_manage_insights there.
HISTORY_SCOPES = {'tiktok': ['video.list'], 'meta': ['instagram_manage_insights'], 'threads': ['threads_manage_insights']}


def history_scopes(platform, app: dict) -> list[str]:
    from .util import cfg
    want = cfg('learning.history_scopes', None)
    return HISTORY_SCOPES.get(provider(platform), []) if (want is True or (want is None and app.get('official'))) else []
OF = {'facebook': 'meta', 'instagram': 'meta'}  # one Meta sign-in fills both
PASTE = {  # what to type instead of signing in, and where to get it
    'threads': 'Meta for Developers > your app > Threads API > generate a token for your account.',
    'instagram': 'Graph API Explorer > your Page > Get Page Access Token, and the Instagram account ID.',
    'facebook': 'Graph API Explorer > your Page > Get Page Access Token (with pages_manage_posts).',
    'bluesky': 'Bluesky > Settings > Privacy and security > App passwords > Add. Use your handle and that password.',
}


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b'=').decode()


def pkce(kind):
    """(verifier, challenge). TikTok wants the hex of the SHA-256, everyone else base64url (RFC 7636)."""
    verifier = _b64(secrets.token_bytes(48))
    digest = hashlib.sha256(verifier.encode()).digest()
    return verifier, (digest.hex() if kind == 'hex' else _b64(digest))


def provider(platform):
    return OF.get(platform, platform)


def redirect_of(prov, port: int | None = None):
    """Where the platform sends its answer. A platform that takes any loopback port (any_port) answers on the free port
    this sign-in listens on; the others on the fixed address registered with them (REDIRECT) or the relay page."""
    if port and PROVIDERS[prov].get('any_port'):
        return f'http://127.0.0.1:{port}/callback'
    return PROVIDERS[prov].get('redirect', REDIRECT)


OFFICIAL_FILE = Path(__file__).with_name('official_apps.json')


def _json(f):
    try:
        return json.loads(f.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def official(platform):
    """The project's own app for this platform, when this version carries one that works: its public ID and, when the
    platform needs the app secret for the token trade, the broker (broker/, a Cloudflare Worker that keeps the secret;
    no secret ever ships in the app). Else {}."""
    data = _json(OFFICIAL_FILE); prov = provider(platform)
    app = dict((data.get('apps') or {}).get(prov) or {})
    if not app.get(PROVIDERS[prov]['fields'][0]) or (app.get('via_broker') and not data.get('broker')):
        return {}
    return {**app, 'official': True, 'broker': data.get('broker') if app.get('via_broker') else None}


def own_app(platform):
    value, _ = vault.load(PROVIDERS[provider(platform)]['app'])
    if value and 'installed' in value:  # a client_secret.json downloaded from Google Cloud
        value = value['installed']
    return value or {}


def app_of(platform):
    """The developer app a sign-in uses: the person's own (advanced) when saved, else the project's."""
    own = own_app(platform)
    return own if own.get(PROVIDERS[provider(platform)]['fields'][0]) else official(platform)


def ready(platform):
    """True when Connect can sign in with one button."""
    return bool(app_of(platform).get(PROVIDERS[provider(platform)]['fields'][0]))


def save_app(platform, form: dict):
    """Keeps the developer app's ID and secret in the vault (a Google client as client_secret.json, as youtube_api reads it)."""
    platform = provider(platform); p = PROVIDERS[platform]; old = own_app(platform)
    value = {**old, **{k: (form.get(k) or '').strip() for k in p['fields'] if (form.get(k) or '').strip()}}
    if not value.get(p['fields'][0]):
        raise SystemExit(f'{p["label"]}: missing {p["fields"][0]}')
    if platform == 'youtube':
        value = {'installed': {**value, 'auth_uri': p['authorize'], 'token_uri': p['token'], 'redirect_uris': ['http://localhost']}}
    return vault.save(p['app'], value)


def authorize_url(platform, app: dict, state: str, challenge: str | None, port: int | None = None):
    platform = provider(platform); p = PROVIDERS[platform]
    scopes = p['scopes'] + history_scopes(platform, app)
    q = {p.get('id_name', 'client_id'): app[p['fields'][0]], 'response_type': 'code', 'redirect_uri': redirect_of(platform, port),
         'scope': p.get('sep', ' ').join(scopes), 'state': state, **p.get('extra', {})}
    if app.get('config_id'):  # Facebook Login for Business: the configuration carries the permissions
        q.pop('scope'); q['config_id'] = app['config_id']
    if challenge:
        q.update(code_challenge=challenge, code_challenge_method='S256')
    return p['authorize'] + '?' + urllib.parse.urlencode(q)


def _ua() -> str:
    """A name of our own: Cloudflare in front of the sign-in broker refuses Python's default "Python-urllib/3.x"
    (error 1010, browser_signature_banned), and the code would be lost after the person approved."""
    from . import __version__
    return f'newsreel/{__version__} (+https://github.com/iahojenews/newsreel)'


def _post(url, data: dict, headers=None):
    import urllib.error
    import urllib.request
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method='POST',
                                 headers={'Content-Type': 'application/x-www-form-urlencoded', 'Accept': 'application/json',
                                          'User-Agent': _ua(), **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 - fixed https endpoints
            return json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read() or b'{}')
        except ValueError:
            return {'error': f'http_{e.code}'}


def exchange(platform, app: dict, code: str, verifier: str | None, post=_post, now=None, port: int | None = None):
    """Trades the code for the token and returns what the vault keeps for that platform."""
    platform = provider(platform); p = PROVIDERS[platform]; now = now or datetime.now(timezone.utc)
    body = {'grant_type': 'authorization_code', 'code': code, 'redirect_uri': redirect_of(platform, port), p.get('id_name', 'client_id'): app[p['fields'][0]]}
    if verifier:
        body['code_verifier'] = verifier
    if app.get('broker'):  # the broker adds the secret, makes the trade (and, for Meta and Threads, the long-lived token)
        r = post(app['broker'].rstrip('/') + f'/token/{platform}', body, {})
        return _keep(platform, p, app, r, now)
    headers = {}
    if p.get('basic') and app.get('client_secret'):
        headers['Authorization'] = 'Basic ' + base64.b64encode(f"{app['client_id']}:{app['client_secret']}".encode()).decode()
    elif app.get('client_secret'):
        body['client_secret'] = app['client_secret']
    r = post(p['token'], body, headers)
    return _keep(platform, p, app, r, now)


def _keep(platform, p, app, r, now):
    if not r.get('access_token'):
        raise SystemExit(f'{p["label"]} refused the sign-in: {r.get("error_description") or r.get("error") or r}')
    expires = now + timedelta(seconds=int(r.get('expires_in') or 3600))
    if platform == 'youtube':
        out = {'token': r['access_token'], 'refresh_token': r.get('refresh_token'), 'token_uri': p['token'],
               'client_id': app['client_id'], 'client_secret': app.get('client_secret'), 'scopes': p['scopes'],
               'expiry': expires.strftime('%Y-%m-%dT%H:%M:%SZ'), 'issued_at': now.isoformat()}
        if app.get('broker'):  # the project's app: the secret stays in the broker, which also renews the token
            out['broker'] = app['broker']; out.pop('client_secret')
        return out
    out = {'access_token': r['access_token'], 'refresh_token': r.get('refresh_token'), 'expires_at': expires.isoformat(timespec='seconds'),
           'scope': r.get('scope'), 'connected_at': now.isoformat(timespec='seconds')}
    if platform == 'threads':
        out['user_id'] = str(r.get('user_id') or '')
    if platform == 'tiktok':
        out['open_id'] = r.get('open_id')
        if app.get('broker'):  # the project's app: the broker keeps the secret and renews the token
            out['broker'] = app['broker']; out['client_key'] = app.get('client_key')
        if r.get('refresh_expires_in'):
            out['refresh_expires_at'] = (now + timedelta(seconds=int(r['refresh_expires_in']))).isoformat(timespec='seconds')
    return {k: v for k, v in out.items() if v is not None}


def _linkedin_urn(token):
    import urllib.request
    req = urllib.request.Request('https://api.linkedin.com/v2/userinfo', headers={'Authorization': f'Bearer {token}', 'User-Agent': _ua()})
    with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 - fixed https endpoint
        return 'urn:li:person:' + json.loads(r.read())['sub']


class _Answer(http.server.BaseHTTPRequestHandler):
    """The sign-in's answer. Only a request that carries this sign-in's `state` ends it: any other request to the
    address (another page, another program on this computer) is refused and the sign-in keeps waiting."""
    got: dict = {}
    expect: str = ''

    def do_GET(self):  # noqa: N802 - http.server's name
        import hmac
        u = urllib.parse.urlparse(self.path)
        if u.path != '/callback':
            self.send_response(404); self.end_headers(); return
        answer = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        if not type(self).expect or not hmac.compare_digest(str(answer.get('state', '')), type(self).expect):
            self.send_response(400); self.send_header('Content-Type', 'text/plain; charset=utf-8'); self.end_headers()
            self.wfile.write(b'Not an answer to this sign-in.'); return
        type(self).got.update(answer)
        ok = 'code' in type(self).got
        page = ('<h2>Newsreel</h2><p>' + ('Account connected. You can close this tab and go back to Newsreel.' if ok
                                          else 'The sign-in did not finish. Go back to Newsreel and try again.') + '</p>')
        self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.end_headers()
        self.wfile.write(f'<!doctype html><meta charset="utf-8"><body style="font-family:sans-serif;margin:3em">{page}'.encode())
        threading.Thread(target=self.server.shutdown, daemon=True).start()

    def log_message(self, *a):
        pass


THREADS_BLOCKED = ('Threads is refusing connections from this computer or network (error 429), so its sign-in page '
                   'does not open here. Connect Threads on another computer, or on this one over another network '
                   '(a phone hotspot, for example). Newsreel cannot lift that block.')
THREADS_TIMEOUT = ('Nobody signed in within 5 minutes. If the Threads page showed error 429 or did not load, Threads is '
                   'refusing this computer or network.')


def threads_refused(opener=None) -> bool:
    """Does www.threads.com answer this computer with 429? Meta refuses some machines or networks outright (the Windows
    PC that hit it got 429 on every page, in any browser, while a Mac on another network signed in). The browser would
    show only the error page and the app would wait 5 minutes for nothing, so this asks first."""
    import urllib.error
    import urllib.request
    req = urllib.request.Request('https://www.threads.com/', headers={'User-Agent': 'Mozilla/5.0', 'Accept': 'text/html'})
    try:
        (opener or urllib.request.urlopen)(req, timeout=10).close()
    except urllib.error.HTTPError as e:
        return e.code == 429
    except Exception:  # noqa: BLE001 - offline or another error: the browser shows it, the check says nothing
        return False
    return False


def connect(platform, open_url=None, timeout=300, cancel: threading.Event | None = None, refused=threads_refused):
    """Opens the sign-in page, waits for the answer and saves the token. Returns {'ok', 'account', 'saved_to'}."""
    asked = platform; platform = provider(platform); p = PROVIDERS[platform]; app = app_of(platform)
    if not app.get(p['fields'][0]):
        raise SystemExit(f'Save the {p["label"]} developer app first.')
    if platform == 'threads' and refused():
        raise SystemExit(THREADS_BLOCKED)
    state = secrets.token_urlsafe(24)
    verifier, challenge = pkce(p['pkce']) if p.get('pkce') else (None, None)
    handler = type('Answer', (_Answer,), {'got': {}, 'expect': state})
    want = 0 if p.get('any_port') else PORT  # a free port nobody can aim at in advance, where the platform allows it
    try:
        server = http.server.HTTPServer(('127.0.0.1', want), handler)
    except OSError:
        raise SystemExit(f'Port {PORT} is busy: close the other sign-in and try again.') from None
    server.timeout = 1
    port = server.server_address[1] if p.get('any_port') else None
    url = authorize_url(platform, app, state, challenge, port)
    if open_url:
        open_url(url)
    else:
        import webbrowser
        webbrowser.open(url)
    end = datetime.now() + timedelta(seconds=timeout)
    try:
        while not handler.got and datetime.now() < end and not (cancel and cancel.is_set()):
            server.handle_request()
    finally:
        server.server_close()
    got = handler.got
    if not got:
        if cancel and cancel.is_set():
            raise SystemExit('Cancelled.')
        raise SystemExit(THREADS_TIMEOUT if platform == 'threads' else 'Nobody signed in within 5 minutes.')
    if got.get('state') != state:
        raise SystemExit('The answer did not match this sign-in (state). Try again.')
    if 'code' not in got:
        raise SystemExit(f'{p["label"]} did not authorize: {got.get("error_description") or got.get("error") or "no code"}')
    value = exchange(platform, app, got['code'], verifier, port=port)
    if platform == 'linkedin':
        value['person_urn'] = _linkedin_urn(value['access_token'])
    if platform == 'meta':
        r = meta_pages(app, value['access_token'], asked)
        _learn(*r['account'])
        return r
    if platform == 'threads' and not app.get('broker'):
        value = threads_long(app, value)
    saved = vault.save(platform, value)
    remember_handle(asked)
    _learn(asked)
    return {'ok': True, 'platform': asked, 'saved_to': saved, 'account': account(asked)}


def _learn(*platforms):
    """A channel that already existed should not start learning from zero: import the past posts of the account just
    connected, in the background (newsreel/channel_import.py, after_connect). Never stops the sign-in."""
    from . import channel_import
    for p in platforms:
        try:
            channel_import.after_connect(p)
        except Exception:  # noqa: BLE001
            pass


def _get(url, params: dict):
    import urllib.request
    req = urllib.request.Request(url + '?' + urllib.parse.urlencode(params), headers={'User-Agent': _ua()})
    with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 - fixed https endpoints
        return json.loads(r.read() or b'{}')


def meta_pages(app, user_token, asked='facebook', get=_get, now=None):
    """From a Meta user token: a long-lived one, then the Page token (Facebook) and the Instagram account linked to the Page.
    A Page token made from a long-lived user token does not expire. Saves both; returns what it found."""
    now = now or datetime.now(timezone.utc)
    if app.get('broker') or not app.get('client_secret'):
        token = user_token  # the broker already made it long-lived
    else:
        long = get(GRAPH + '/oauth/access_token', {'grant_type': 'fb_exchange_token', 'client_id': app['client_id'],
                                                   'client_secret': app['client_secret'], 'fb_exchange_token': user_token})
        token = long.get('access_token') or user_token
    pages = get(GRAPH + '/me/accounts', {'fields': 'id,name,access_token,instagram_business_account{id,username}', 'access_token': token}).get('data') or []
    if not pages:
        raise SystemExit('Meta returned no Facebook Page for this account: pick at least one Page when signing in.')
    want = str(__import__('newsreel.util', fromlist=['cfg']).cfg('platforms.facebook.page_id') or '')
    page = next((x for x in pages if x['id'] == want), pages[0])
    vault.save('facebook', {'page_token': page['access_token'], 'page_id': page['id'], 'page_name': page.get('name'),
                            'connected_at': now.isoformat(timespec='seconds')})
    found = {'facebook': page.get('name')}
    ig = page.get('instagram_business_account') or {}
    if ig.get('id'):
        vault.save('instagram', {'access_token': page['access_token'], 'ig_user_id': ig['id'], 'username': ig.get('username'),
                                 'connected_at': now.isoformat(timespec='seconds')})
        found['instagram'] = ig.get('username') or ig['id']
        remember_handle('instagram')
    return {'ok': True, 'platform': asked, 'saved_to': 'vault', 'account': found, 'pages': [x.get('name') for x in pages]}


def threads_long(app, value, get=_get, now=None):
    """Trades the 1-hour Threads token for the 60-day one."""
    now = now or datetime.now(timezone.utc)
    try:
        r = get('https://graph.threads.net/access_token', {'grant_type': 'th_exchange_token', 'client_secret': app.get('client_secret', ''),
                                                          'access_token': value['access_token']})
    except OSError:
        return value
    if not r.get('access_token'):
        return value
    return {**value, 'access_token': r['access_token'],
            'expires_at': (now + timedelta(seconds=int(r.get('expires_in') or 5184000))).isoformat(timespec='seconds')}


def account(platform):
    """Who the saved token belongs to, asked to the platform (never posts); None when it cannot tell."""
    try:
        if platform in ('youtube', 'tiktok'):
            value, _ = vault.load(platform)
            return ({'connected': True, 'expires': value.get('expiry') or value.get('expires_at')} if value else None)
        from . import social
        r = social.connect(platform)
        return r.get('account') if r.get('ok') else None
    except (SystemExit, OSError, ValueError, KeyError):
        return None


AT = ('youtube', 'tiktok', 'instagram', 'threads', 'x', 'bluesky')  # networks with a public @name
HANDLE = re.compile(r'^@[\w.\-]{1,60}$')


def _name_in(value: dict | None) -> str:
    """The account's name kept with the token, when the sign-in gave one (Instagram, Facebook, Bluesky)."""
    v = value or {}
    return str(v.get('username') or v.get('handle') or v.get('page_name') or '').strip()


def _lookup_name(platform, value: dict) -> str:
    """The account's public name, asked to the platform (reads only)."""
    if platform == 'youtube':
        r = _get_auth('https://www.googleapis.com/youtube/v3/channels', {'part': 'snippet', 'mine': 'true'}, value.get('token'))
        snip = ((r.get('items') or [{}])[0]).get('snippet') or {}
        return snip.get('customUrl') or ''
    if platform == 'tiktok':
        r = _get_auth('https://open.tiktokapis.com/v2/user/info/', {'fields': 'username,display_name'}, value.get('access_token'))
        return ((r.get('data') or {}).get('user') or {}).get('username') or ''
    return ((account(platform) or {}).get('name')) or ''


def _get_auth(url, params: dict, token):
    import urllib.request
    req = urllib.request.Request(url + '?' + urllib.parse.urlencode(params), headers={'User-Agent': _ua(), 'Authorization': f'Bearer {token}'})
    with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 - fixed https endpoints
        return json.loads(r.read() or b'{}')


def remember_handle(platform, lookup=None) -> str:
    """The @ of the connected account becomes the channel's @ on that network (channel.handles): the person does not
    type it. Returns the name ('' when the platform does not tell). Never stops a sign-in."""
    try:
        value, _ = vault.load(platform)
        if not value:
            return ''
        name = _name_in(value) or (lookup or _lookup_name)(platform, value)
    except Exception:  # noqa: BLE001 - a name we cannot read is only not shown
        return ''
    name = str(name or '').strip()
    if platform in AT and name:
        at = name if name.startswith('@') else '@' + name
        if HANDLE.match(at):
            _set_handle(platform, at)
            return at
    return name


def _set_handle(platform, at: str | None):
    from . import config_model as cm
    from .util import cfg
    handles = dict(cfg('channel.handles') or {})
    if at:
        handles[platform] = at
    else:
        handles.pop(platform, None)
    main = handles.get('youtube') or next(iter(handles.values()), '')
    if handles == (cfg('channel.handles') or {}) and main == (cfg('channel.handle') or ''):
        return
    cm.save({'channel': {**(cfg('channel') or {}), 'handles': handles, 'handle': main}}, replace=('channel',))


def disconnect(platform):
    """Forgets the token on this computer (the platform keeps the app authorized until revoked there), and the @ that
    came from it."""
    if platform in AT:
        try:
            _set_handle(platform, None)
        except Exception:  # noqa: BLE001 - the token still goes
            pass
    if vault.backend() == 'keyring':
        try:
            vault._keyring().delete_password(vault.SERVICE, platform)
        except Exception:  # noqa: BLE001 - nothing stored is fine
            pass
    f = vault.path_of(platform)
    if f.exists():
        f.unlink()
    return {'ok': True, 'platform': platform}


def state():
    """Per platform: connected or not, how it connects, and whether its developer app is saved."""
    out = {}
    for name in ('youtube', 'tiktok', 'threads', 'instagram', 'facebook', 'bluesky', 'x', 'linkedin'):
        try:
            value, where = vault.load(name)
        except SystemExit:
            value, where = None, None
        how = 'oauth' if provider(name) in PROVIDERS else 'paste'
        v = value or {}
        ends = v.get('expiry') or v.get('expires_at')
        renews = bool(v.get('refresh_token'))  # X, YouTube, TikTok: the short token is renewed by itself before each use
        out[name] = {'connected': bool(value), 'where': where, 'how': how,
                     'app_saved': ready(name) if how == 'oauth' else None,
                     'expires': None if renews else ends, 'renews': renews,
                     'expired': bool(value) and not renews and _past(ends), 'name': _name_in(value)}
    return out


def _past(when) -> bool:
    try:
        ends = datetime.fromisoformat(str(when).replace('Z', '+00:00'))
    except ValueError:
        return False
    return (ends if ends.tzinfo else ends.replace(tzinfo=timezone.utc)) < datetime.now(timezone.utc)


def google_fresh(value: dict, post=_post, now=None):
    """A YouTube token from the project's app (no secret here): renewed through the broker when it ends within 10
    minutes, and saved. Returns the value as it is when it is still good or the broker cannot renew it."""
    now = now or datetime.now(timezone.utc)
    try:
        ends = datetime.strptime(value.get('expiry') or '', '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    except ValueError:
        ends = now
    if ends > now + timedelta(minutes=10) or not value.get('refresh_token') or not value.get('broker'):
        return value
    r = post(value['broker'].rstrip('/') + '/refresh/youtube', {'refresh_token': value['refresh_token'], 'client_id': value.get('client_id', '')}, {})
    if not r.get('access_token'):
        raise SystemExit(f'YouTube: the sign-in could not be renewed ({r.get("error") or r}). Connect YouTube again in Publishing > Accounts.')
    new = {**value, 'token': r['access_token'],
           'expiry': (now + timedelta(seconds=int(r.get('expires_in') or 3600))).strftime('%Y-%m-%dT%H:%M:%SZ')}
    vault.save('youtube', new)
    return new


def fresh(platform, value: dict, post=_post, now=None):
    """An X token lasts 2 hours: renewed here with its refresh token (and saved) when it ends within 10 minutes."""
    now = now or datetime.now(timezone.utc)
    if platform != 'x' or not value.get('refresh_token') or not value.get('expires_at'):
        return value
    try:
        ends = datetime.fromisoformat(value['expires_at'])
    except ValueError:
        return value
    if ends > now + timedelta(minutes=10):
        return value
    app = app_of('x')
    if not app.get('client_id'):
        return value
    headers = {}
    body = {'grant_type': 'refresh_token', 'refresh_token': value['refresh_token'], 'client_id': app['client_id']}
    if app.get('client_secret'):
        headers['Authorization'] = 'Basic ' + base64.b64encode(f"{app['client_id']}:{app['client_secret']}".encode()).decode()
    r = post(PROVIDERS['x']['token'], body, headers)
    if not r.get('access_token'):
        return value  # the call that follows reports the expired token; connecting again fixes it
    new = {**value, 'access_token': r['access_token'], 'refresh_token': r.get('refresh_token', value['refresh_token']),
           'expires_at': (now + timedelta(seconds=int(r.get('expires_in') or 7200))).isoformat(timespec='seconds')}
    vault.save('x', new)
    return new
