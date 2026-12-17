"""Feedback from inside the app: read the open issues of newsreel on GitHub and open a new one.

Reading needs no account (the repository is public). Opening an issue needs the owner's GitHub token, kept in the
system's keychain (Windows Credential Manager, macOS Keychain), never in a file of the project. Nothing about the
channel goes in the issue unless the owner leaves "include app details" on, and then only the version and the system.
"""
from __future__ import annotations

import json
import platform
import urllib.error
import urllib.request

from .desktop import REPO, version

API = f'https://api.github.com/repos/{REPO}'
KINDS = {'bug': ('Something does not work', 'bug'), 'idea': ('An idea or improvement', 'enhancement'),
         'question': ('A question', 'question')}
_KEY = ('newsreel', 'github-feedback-token')


def _req(url, data=None, token=None, method=None, opener=urllib.request.urlopen):
    h = {'Accept': 'application/vnd.github+json', 'User-Agent': 'newsreel-app', 'X-GitHub-Api-Version': '2022-11-28'}
    if token:
        h['Authorization'] = f'Bearer {token}'
    body = json.dumps(data).encode() if data is not None else None
    if body:
        h['Content-Type'] = 'application/json'
    with opener(urllib.request.Request(url, data=body, headers=h, method=method), timeout=20) as r:
        return json.loads(r.read().decode() or 'null')


def issues(state='open', opener=urllib.request.urlopen) -> list[dict]:
    rows = _req(f'{API}/issues?state={state}&per_page=50&sort=updated', opener=opener)
    return [{'number': i['number'], 'title': i['title'], 'state': i['state'], 'comments': i.get('comments', 0),
             'labels': [lb['name'] for lb in i.get('labels', [])], 'body': i.get('body') or '', 'updated': i.get('updated_at', '')[:10],
             'user': (i.get('user') or {}).get('login', ''), 'url': i.get('html_url', '')}
            for i in rows or [] if 'pull_request' not in i]


def comments(number: int, opener=urllib.request.urlopen) -> list[dict]:
    rows = _req(f'{API}/issues/{number}/comments?per_page=50', opener=opener)
    return [{'user': (c.get('user') or {}).get('login', ''), 'body': c.get('body') or '', 'at': c.get('created_at', '')[:10]} for c in rows or []]


def details() -> str:
    return f'newsreel {version()} · {platform.system()} {platform.release()} · Python {platform.python_version()}'


def compose(kind: str, title: str, text: str, include_details=True) -> dict:
    label = KINDS.get(kind, KINDS['idea'])[1]
    body = text.strip()
    if include_details:
        body += f'\n\n---\n<sub>{details()} · sent from the app</sub>'
    return {'title': title.strip(), 'body': body, 'labels': [label]}


def token():
    try:
        import keyring
        return keyring.get_password(*_KEY)
    except Exception:  # noqa: BLE001 - no keychain: the owner types it each time
        return None


def save_token(value: str | None) -> bool:
    try:
        import keyring
        if value:
            keyring.set_password(*_KEY, value)
        else:
            try:
                keyring.delete_password(*_KEY)
            except Exception:  # noqa: BLE001
                pass
        return True
    except Exception:  # noqa: BLE001
        return False


def send(kind: str, title: str, text: str, tok: str, include_details=True, opener=urllib.request.urlopen) -> dict:
    if not title.strip() or not text.strip():
        return {'ok': False, 'error': 'title and description are needed'}
    issue = compose(kind, title, text, include_details)
    try:
        r = _req(f'{API}/issues', issue, token=tok, method='POST', opener=opener)
    except urllib.error.HTTPError as e:
        if e.code == 422 and issue.get('labels'):  # labels need triage rights: send without them
            issue.pop('labels')
            try:
                r = _req(f'{API}/issues', issue, token=tok, method='POST', opener=opener)
            except urllib.error.HTTPError as e2:
                return {'ok': False, 'code': e2.code}
        else:
            return {'ok': False, 'code': e.code}
    except (urllib.error.URLError, OSError) as e:
        return {'ok': False, 'error': str(e)}
    return {'ok': True, 'number': r['number'], 'url': r.get('html_url', '')}
