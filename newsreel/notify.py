"""Notices on the phone (#23) and approving a script from the phone (#24), through ntfy.

ntfy (https://ntfy.sh, open source; it can also run on your own server) delivers a message posted to a topic to every
phone subscribed to that topic in the free ntfy app. There is no account: the topic name is the password, so newsreel
makes a long random one. Settings (`notify` in the channel's settings):

    {"enabled": true, "server": "https://ntfy.sh", "topic": "nr-<random>", "approve_from_phone": true}

When a script waits for review, the notice carries an "Approve" button. Pressing it makes the phone post
"approve <edition> <code>" to the topic's reply channel (<topic>-r); the app (or `newsreel approvals`) reads that
channel, checks the one-time code and goes on with the voice and the video. Nothing is published by an approval.
Only what is in the notice (the step and the edition's name or title) leaves this computer.
"""
from __future__ import annotations

import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .util import ROOT, cfg, data_dir, read, write

TIMEOUT = 15


def settings() -> dict:
    s = cfg('notify') or {}
    return {'enabled': bool(s.get('enabled') and s.get('topic')), 'server': (s.get('server') or 'https://ntfy.sh').rstrip('/'),
            'topic': s.get('topic') or '', 'approve': s.get('approve_from_phone', True) is not False}


def new_topic() -> str:
    return 'nr-' + secrets.token_urlsafe(18).replace('_', '').replace('-', '')[:24].lower()


def _state_file() -> Path:
    return data_dir() / 'approvals.json'


def _state() -> dict:
    f = _state_file()
    return read(f) if f.exists() else {'pending': {}, 'since': 'all'}


def _post(url: str, body: bytes, headers: dict, opener=urllib.request.urlopen):
    req = urllib.request.Request(url, data=body, method='POST', headers=headers)
    with opener(req, timeout=TIMEOUT) as r:
        return r.status


def _header(s: str) -> str:
    """HTTP headers carry Latin-1 only: ntfy reads RFC 2047 encoded words for the rest."""
    try:
        s.encode('latin-1'); return s
    except UnicodeEncodeError:
        import base64
        return '=?UTF-8?B?' + base64.b64encode(s.encode('utf-8')).decode() + '?='


def _t(text: str) -> str:
    """In the app's language; in a production run (no app), in the channel's language."""
    from . import appcore
    lang = appcore._LANG.get()
    if lang == 'en':
        lang = cfg('channel.language') or 'en'
    return appcore.messages(lang).get(text, text) if (appcore.UI / 'i18n' / f'{lang}.json').exists() else text


def send(title: str, detail: str = '', unit: Path | None = None, opener=urllib.request.urlopen) -> dict:
    """Posts a notice; with `unit` waiting for review and approving from the phone on, it carries the Approve button."""
    s = settings()
    if not s['enabled']:
        return {'ok': False, 'skipped': 'notices are off'}
    t = _t
    headers = {'Title': _header(t(title)), 'Tags': 'clapper', 'Priority': '4' if unit else '3'}
    if unit is not None and s['approve']:
        unit = Path(unit).resolve(); code = secrets.token_hex(4); st = _state()
        st['pending'][unit.parent.name] = {'unit': unit.relative_to(ROOT).as_posix() if unit.is_relative_to(ROOT) else str(unit),
                                           'code': code, 'at': time.time()}
        write(_state_file(), st)
        reply = f"{s['server']}/{s['topic']}-r"
        headers['Actions'] = _header(f"http, {t('Approve')}, {reply}, method=POST, body=approve {unit.parent.name} {code}, clear=true")
    try:
        status = _post(f"{s['server']}/{urllib.parse.quote(s['topic'])}", (detail or ' ').encode('utf-8'), headers, opener)
    except (urllib.error.URLError, OSError) as e:
        return {'ok': False, 'error': str(e)}
    return {'ok': 200 <= status < 300, 'status': status}


def poll(opener=urllib.request.urlopen, start=None) -> list[dict]:
    """Reads the replies sent from the phone since the last look; approved editions go on to voice and video."""
    s = settings()
    if not (s['enabled'] and s['approve']):
        return []
    st = _state()
    if not st['pending']:
        return []
    url = f"{s['server']}/{urllib.parse.quote(s['topic'])}-r/json?poll=1&since={urllib.parse.quote(str(st.get('since') or 'all'))}"
    try:
        with opener(urllib.request.Request(url), timeout=TIMEOUT) as r:
            lines = r.read().decode('utf-8').splitlines()
    except (urllib.error.URLError, OSError):
        return []
    done = []
    for line in lines:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get('event') != 'message':
            continue
        st['since'] = ev.get('id') or st.get('since')
        parts = (ev.get('message') or '').split()
        if len(parts) == 3 and parts[0] == 'approve':
            p = st['pending'].get(parts[1])
            if p and secrets.compare_digest(p['code'], parts[2]):
                st['pending'].pop(parts[1])
                unit = ROOT / p['unit'] if not Path(p['unit']).is_absolute() else Path(p['unit'])
                (start or _start)(unit)
                done.append({'edition': parts[1], 'unit': str(unit)})
    write(_state_file(), st)
    return done


def _start(unit: Path):
    from . import appcore
    appcore.resume_production(str(unit.relative_to(ROOT)) if unit.is_relative_to(ROOT) else str(unit), approve=True)


def forget(edition: str):
    """The script was approved here: the button on the phone no longer does anything."""
    st = _state()
    if st['pending'].pop(edition, None) is not None:
        write(_state_file(), st)
