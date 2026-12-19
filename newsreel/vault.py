"""Secrets: where each platform token lives, when it expires, renewing it and never letting one into Git.

Tokens are never in the repository. Each one lives in, in this order of precedence:

1. an environment variable (`NEWSREEL_TIKTOK_TOKEN`, `NEWSREEL_YOUTUBE_TOKEN_FILE`, ...), for
   schedulers and CI-like runs;
2. the operating system's credential store (Windows Credential Manager, macOS Keychain, Secret
   Service) when `secrets.backend` is `keyring` and the optional `keyring` package is installed;
3. a JSON file outside the repository (default `~/.newsreel/`), written with owner-only permissions.

`newsreel secrets-status` says where each token was found, when it expires and alerts 7 days before
(`secrets.alert_days`). `newsreel secrets-refresh` renews what can be renewed without a person
(TikTok with its refresh token, Google with its refresh token); a token that needs the person to
sign in again is reported, never automated. `newsreel secrets-scan` fails if a token-looking string
is in a file tracked by Git (CI runs it).
"""
from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .util import ROOT, cfg

SERVICE = 'newsreel'
STORES = {
    'youtube': {'env': 'NEWSREEL_YOUTUBE_TOKEN_FILE', 'config': 'platforms.youtube.api.token', 'default': '~/.newsreel/youtube-token.json', 'kind': 'google'},
    'youtube_analytics': {'env': 'NEWSREEL_YOUTUBE_ANALYTICS_TOKEN_FILE', 'config': 'platforms.youtube.api.analytics_token',
                          'default': '~/.newsreel/youtube-analytics-token.json', 'kind': 'google'},
    'google_client': {'env': 'NEWSREEL_GOOGLE_CLIENT_SECRETS', 'config': 'platforms.youtube.api.client_secrets', 'default': '~/.newsreel/client_secret.json', 'kind': 'client'},
    'tiktok': {'env': 'NEWSREEL_TIKTOK_TOKEN', 'config': 'platforms.tiktok.api.token', 'default': '~/.newsreel/tiktok-token.json', 'kind': 'tiktok'},
    'tiktok_app': {'env': 'NEWSREEL_TIKTOK_CLIENT_SECRET', 'config': 'platforms.tiktok.api.app', 'default': '~/.newsreel/tiktok-app.json', 'kind': 'client'},
    # the developer apps the app signs in with (newsreel/oauth.py)
    'x_app': {'env': 'NEWSREEL_X_APP', 'config': 'platforms.x.api.app', 'default': '~/.newsreel/x-app.json', 'kind': 'client'},
    'meta_app': {'env': 'NEWSREEL_META_APP', 'config': 'platforms.facebook.api.app', 'default': '~/.newsreel/meta-app.json', 'kind': 'client'},
    'threads_app': {'env': 'NEWSREEL_THREADS_APP', 'config': 'platforms.threads.api.app', 'default': '~/.newsreel/threads-app.json', 'kind': 'client'},
    'linkedin_app': {'env': 'NEWSREEL_LINKEDIN_APP', 'config': 'platforms.linkedin.api.app', 'default': '~/.newsreel/linkedin-app.json', 'kind': 'client'},
}
# keys of the cloud language models chosen per production stage (newsreel/llm.py CLOUDS): {"openai": "sk-...", ...}
STORES['llm_keys'] = {'env': 'NEWSREEL_LLM_KEYS', 'config': 'llm.keys_file', 'default': '~/.newsreel/llm-keys.json', 'kind': 'client'}
# the social publishers (newsreel/social/): NEWSREEL_<NAME>_TOKEN holds the JSON (or just the access token)
SOCIAL = ('threads', 'instagram', 'facebook', 'bluesky', 'x', 'linkedin')
STORES.update({n: {'env': f'NEWSREEL_{n.upper()}_TOKEN', 'config': f'platforms.{n}.api.token', 'default': f'~/.newsreel/{n}-token.json',
                    'kind': 'social'} for n in SOCIAL})
FIELDS = {'threads': ('access_token', 'user_id'), 'instagram': ('access_token', 'ig_user_id'), 'facebook': ('page_token', 'page_id'),
          'bluesky': ('handle', 'app_password', 'pds'), 'x': ('access_token', 'refresh_token'), 'linkedin': ('access_token', 'person_urn')}
TIKTOK_OAUTH = 'https://open.tiktokapis.com/v2/oauth/token/'
GOOGLE_TESTING_DAYS = 7  # refresh tokens of a Google OAuth app in "Testing" status expire after 7 days


def _now():
    return datetime.now(timezone.utc)


def _expand(p):
    try:
        from .env import expand  # staging keeps its own token folder
        return expand(p)
    except ImportError:
        return Path(str(p)).expanduser()


def path_of(name):
    s = STORES[name]
    if s['kind'] not in ('tiktok', 'social') and os.environ.get(s['env']):
        return Path(os.environ[s['env']]).expanduser()
    return _expand(cfg(s['config'], s['default']))


def backend():
    return cfg('secrets.backend', 'file')


def _keyring():
    try:
        import keyring
        return keyring
    except ImportError:
        raise SystemExit('secrets.backend is "keyring": pip install keyring') from None


def load(name):
    """(value dict or None, where it came from)."""
    s = STORES[name]
    if s['kind'] == 'tiktok' and os.environ.get(s['env']):
        return {'access_token': os.environ[s['env']]}, f'env {s["env"]}'
    if s['kind'] == 'social' and os.environ.get(s['env']):
        raw = os.environ[s['env']].strip()
        try:
            return (json.loads(raw) if raw.startswith('{') else {'access_token': raw}), f'env {s["env"]}'
        except ValueError:
            raise SystemExit(f'{s["env"]} is not valid JSON.') from None
    if s['kind'] == 'client' and name == 'tiktok_app' and os.environ.get(s['env']) and os.environ.get('NEWSREEL_TIKTOK_CLIENT_KEY'):
        return {'client_key': os.environ['NEWSREEL_TIKTOK_CLIENT_KEY'], 'client_secret': os.environ[s['env']]}, 'env'
    if backend() == 'keyring':
        raw = _keyring().get_password(SERVICE, name)
        if raw:
            return json.loads(raw), 'keyring'
    f = path_of(name)
    if f.exists():
        return json.loads(f.read_text(encoding='utf-8-sig')), str(f)
    return None, None


def save(name, value: dict):
    if backend() == 'keyring':
        _keyring().set_password(SERVICE, name, json.dumps(value)); return 'keyring'
    f = path_of(name)
    inside = str(f.resolve()).startswith(str(ROOT.resolve()) + os.sep)
    if inside:
        raise SystemExit(f'Refusing to write a token inside the repository ({f}). Point {STORES[name]["config"]} outside it.')
    write_private(f, json.dumps(value, indent=2))
    return str(f)


def private_dir(folder: Path) -> None:
    """A folder only its owner can open (0700), made so or fixed if it already exists."""
    folder = Path(folder)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name != 'nt':
        try:
            if stat.S_IMODE(folder.stat().st_mode) & 0o077:
                os.chmod(folder, 0o700)
        except OSError:
            pass


def write_private(f: Path, text: str) -> None:
    """Writes `text` to `f` readable by its owner only from the first byte: the file is created with mode 0600 (never
    written first and restricted afterwards), in a 0700 folder, then moved into place."""
    f = Path(f)
    private_dir(f.parent)
    tmp = f.with_name(f.name + '.tmp')
    try:
        tmp.unlink()
    except FileNotFoundError:
        pass
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), stat.S_IRUSR | stat.S_IWUSR)
    with os.fdopen(fd, 'wb') as w:
        w.write(text.encode('utf-8'))
    os.replace(tmp, f)


def connect(name, form: dict):
    """Saves a social platform's secret from the setup wizard's form: only the known fields, never echoed back."""
    if name not in SOCIAL:
        raise SystemExit(f'unknown platform {name}')
    old, _ = load(name)
    value = {**(old or {}), **{k: form[k].strip() for k in FIELDS[name] if (form.get(k) or '').strip()}}
    required = [k for k in FIELDS[name][:2] if not value.get(k)]
    if name == 'x':
        required = [] if value.get('access_token') else ['access_token']
    if required:
        raise SystemExit(f'{name}: missing {", ".join(required)}')
    if form.get('expires_in_days', '').strip().isdigit():
        value['expires_at'] = (_now() + timedelta(days=int(form['expires_in_days']))).isoformat(timespec='seconds')
    saved = save(name, value)
    from .oauth import _learn
    _learn(name)  # import the account's past posts in the background (channel_import.after_connect)
    return saved


def _when(v):
    if not v:
        return None
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(v, timezone.utc)
    t = datetime.fromisoformat(str(v).replace('Z', '+00:00'))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def expiries(name, value: dict):
    """[(what, when)] for the parts of a secret that expire."""
    if not value:
        return []
    kind = STORES[name]['kind']
    out = []
    if kind == 'social':
        if value.get('expires_at'): out.append(('access_token', _when(value['expires_at'])))
    elif kind == 'tiktok':
        if value.get('expires_at'): out.append(('access_token', _when(value['expires_at'])))
        if value.get('refresh_expires_at'): out.append(('refresh_token', _when(value['refresh_expires_at'])))
    elif kind == 'google':
        if value.get('expiry'): out.append(('access_token', _when(value['expiry'])))
        if cfg('platforms.youtube.api.app_in_testing', False) and value.get('issued_at'):
            out.append(('refresh_token (app in Testing)', _when(value['issued_at']) + timedelta(days=GOOGLE_TESTING_DAYS)))
    return out


def renewable(name, value):
    return bool(value and value.get('refresh_token'))


def status(now=None):
    now = now or _now(); days = int(cfg('secrets.alert_days', 7)); rows = []
    for name, s in STORES.items():
        value, where = load(name)
        row = {'name': name, 'found': bool(value), 'where': where, 'expires': [], 'alert': []}
        for what, when in expiries(name, value):
            left = (when - now).total_seconds() / 86400
            row['expires'].append({'what': what, 'at': when.isoformat(), 'days_left': round(left, 1)})
            # an access token is renewed automatically while its refresh token lives; alert on what a person must redo
            if what.startswith('refresh_token') or not renewable(name, value):
                if left <= days:
                    row['alert'].append(f'{what} expires in {left:.1f} days: ' + ('sign in again (newsreel secrets-refresh says how)' if left > 0 else 'expired'))
        if value and where and where.startswith(str(ROOT)):
            row['alert'].append('stored inside the repository folder: move it out')
        rows.append(row)
    wanted = {'youtube'} if cfg('platforms.youtube.publish_via') == 'api' else set()
    if cfg('platforms.tiktok.publish_via') == 'api': wanted.add('tiktok')
    wanted |= {n for n in SOCIAL if cfg(f'platforms.{n}.enabled') and cfg(f'platforms.{n}.publish_via', 'api') == 'api'}
    missing = [r['name'] for r in rows if r['name'] in wanted and not r['found']]
    alerts = [f'{r["name"]}: {a}' for r in rows for a in r['alert']] + [f'{m}: missing (needed by publish_via = api)' for m in missing]
    return {'ok': not alerts, 'backend': backend(), 'alert_days': days, 'secrets': rows, 'alerts': alerts}


# ---------------- renewing ----------------
def tiktok_refresh(post=None, now=None):
    now = now or _now()
    tok, _ = load('tiktok'); app, _ = load('tiktok_app')
    if not tok or not tok.get('refresh_token'):
        raise SystemExit('No TikTok refresh token: authorize the app again (docs/tiktok.md) and save the token JSON with refresh_token.')
    if tok.get('broker'):  # connected with the project's app: only the broker holds the secret
        url = tok['broker'].rstrip('/') + '/refresh/tiktok'
        body = urllib.parse.urlencode({'refresh_token': tok['refresh_token'], 'client_key': tok.get('client_key') or ''}).encode()
    elif not app or not app.get('client_key') or not app.get('client_secret'):
        raise SystemExit('No TikTok app credentials: NEWSREEL_TIKTOK_CLIENT_KEY + NEWSREEL_TIKTOK_CLIENT_SECRET, or ~/.newsreel/tiktok-app.json.')
    else:
        url = TIKTOK_OAUTH
        body = urllib.parse.urlencode({'client_key': app['client_key'], 'client_secret': app['client_secret'],
                                       'grant_type': 'refresh_token', 'refresh_token': tok['refresh_token']}).encode()
    post = post or _post
    r = post(url, body)
    if 'access_token' not in r:
        raise SystemExit(f'TikTok refused the refresh: {r.get("error") or r}. Connect TikTok again in Publishing > Accounts.')
    new = {**tok, 'access_token': r['access_token'], 'refresh_token': r.get('refresh_token', tok['refresh_token']),
           'expires_at': (now + timedelta(seconds=int(r.get('expires_in', 86400)))).isoformat(),
           'refresh_expires_at': (now + timedelta(seconds=int(r['refresh_expires_in']))).isoformat() if r.get('refresh_expires_in') else tok.get('refresh_expires_at'),
           'scope': r.get('scope', tok.get('scope')), 'refreshed_at': now.isoformat()}
    where = save('tiktok', new)
    return {'name': 'tiktok', 'saved_to': where, 'expires_at': new['expires_at'], 'refresh_expires_at': new['refresh_expires_at']}


def _post(url, body):
    req = urllib.request.Request(url, data=body, method='POST', headers={'Content-Type': 'application/x-www-form-urlencoded'})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read() or b'{}')
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read() or b'{}')
        except ValueError:
            return {'error': f'http_{e.code}'}


def google_refresh(name):
    value, _ = load(name)
    if not value or not value.get('refresh_token'):
        raise SystemExit(f'No {name} refresh token: run the command that uses it to sign in again.')
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
    except ImportError as e:
        raise SystemExit('pip install -e ".[api]"') from e
    creds = Credentials.from_authorized_user_info(value)
    creds.refresh(Request())
    new = {**json.loads(creds.to_json()), 'issued_at': value.get('issued_at')}
    return {'name': name, 'saved_to': save(name, new), 'expiry': new.get('expiry')}


def refresh(name=None):
    out = []
    for n in [name] if name else ['tiktok', 'youtube', 'youtube_analytics']:
        value, _ = load(n)
        if not value:
            if name: raise SystemExit(f'{n}: not found')
            continue
        if n in SOCIAL:
            out.append({'name': n, 'error': 'renewed by connecting the account again in the setup wizard'}); continue
        try:
            out.append(tiktok_refresh() if n == 'tiktok' else google_refresh(n))
        except SystemExit as e:
            out.append({'name': n, 'error': str(e)})
    return {'ok': not any('error' in r for r in out), 'refreshed': out}


# ---------------- keeping them out of Git ----------------
PATTERNS = {
    'google_access_token': re.compile(r'ya29\.[0-9A-Za-z_\-]{20,}'),
    'google_refresh_token': re.compile(r'\b1//0[0-9A-Za-z_\-]{30,}'),
    'google_client_secret': re.compile(r'GOCSPX-[0-9A-Za-z_\-]{20,}'),
    'tiktok_token': re.compile(r'\b(?:act|rft)\.[0-9A-Za-z]{30,}'),
    'json_secret_value': re.compile(r'"(?:refresh_token|client_secret|access_token|page_token|app_password)"\s*:\s*"(?!\.\.\.|<|\$|example)[^"\s]{16,}"'),
    'private_key': re.compile(r'-----BEGIN (?:RSA |EC )?PRIVATE KEY-----'),
}
ALLOW = re.compile(r'example|placeholder|xxxx|act\.example', re.I)


def scan(root: Path | None = None, files=None):
    root = root or ROOT
    if files is None:
        try:
            files = subprocess.run(['git', 'ls-files'], cwd=root, capture_output=True, text=True, check=True).stdout.splitlines()
        except (OSError, subprocess.CalledProcessError):
            files = [str(p.relative_to(root)) for p in root.rglob('*') if p.is_file() and '.git' not in p.parts]
    hits = []
    for rel in files:
        p = root / rel
        if not p.is_file() or p.stat().st_size > 2_000_000 or p.suffix in ('.png', '.jpg', '.mp4', '.wav', '.gif', '.ttf', '.zip', '.m4a'):
            continue
        try:
            text = p.read_text(encoding='utf-8', errors='ignore')
        except OSError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            for kind, pat in PATTERNS.items():
                m = pat.search(line)
                if m and not ALLOW.search(m.group(0)):
                    hits.append({'file': rel, 'line': n, 'kind': kind})
    return {'ok': not hits, 'files': len(files), 'hits': hits}
