"""The installed app: the same local UI as `newsreel serve`, in a window of its own.

    newsreel desktop            (the Mac app and the Windows shortcut run this)

It serves on 127.0.0.1 only (port 8765, or a free one when that is taken) with the persisted token, opens a
window (pywebview; the default browser when no window toolkit is available) and stops the server when the window
closes. It puts the app's own tools on PATH (a portable Node.js under tools/node, ffmpeg from the static-ffmpeg
package) and looks for a newer release on GitHub once a day: it only asks, and never updates by itself.
"""
from __future__ import annotations

import json
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

from .util import ROOT, data_dir

REPO = 'iahojenews/newsreel'
RELEASES = f'https://github.com/{REPO}/releases/latest'


def version() -> str:
    f = ROOT / 'VERSION'  # written by packaging/build_installers.py
    if f.exists():
        return f.read_text(encoding='utf-8').strip()
    try:
        from importlib.metadata import version as v
        return v('newsreel')
    except Exception:  # noqa: BLE001
        return '0'


def _num(v: str) -> tuple:
    return tuple(int(x) for x in v.lstrip('v').split('-')[0].split('.') if x.isdigit())


def check_update(force=False, opener=urllib.request.urlopen, now=time.time) -> dict:
    """What the About page and the daily check show: {'state': 'new'|'current'|'error', 'tag', 'have', 'at'}.
    Asks GitHub at most once a day unless force (the "Check for updates" button)."""
    f = data_dir() / 'update-check.json'
    try:
        last = json.loads(f.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        last = {}
    have = version()
    if not force and now() - last.get('at', 0) < 86400:
        tag, at = last.get('tag'), last.get('at')
    else:
        try:
            req = urllib.request.Request(f'https://api.github.com/repos/{REPO}/releases/latest',
                                         headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'newsreel-desktop'})
            with opener(req, timeout=10) as r:
                tag = json.loads(r.read()).get('tag_name')
        except (OSError, ValueError):
            return {'state': 'error', 'tag': None, 'have': have, 'at': None}
        at = now()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({'at': at, 'tag': tag}), encoding='utf-8')
    state = 'new' if tag and _num(tag) > _num(have) else 'current'
    return {'state': state, 'tag': tag, 'have': have, 'at': at}


def newer_release(opener=urllib.request.urlopen, now=time.time) -> str | None:
    """The latest release's tag when it is newer than this install (checked at most once a day)."""
    r = check_update(opener=opener, now=now)
    return r['tag'] if r['state'] == 'new' else None


def tools_on_path(env=os.environ):
    """The app's own Node.js and ffmpeg, for machines that have neither installed."""
    node = ROOT / 'tools' / 'node'
    extra = [str(node if os.name == 'nt' else node / 'bin')] if node.exists() else []
    import shutil
    if not shutil.which('ffmpeg') and not env.get('NEWSREEL_FFMPEG'):
        try:
            from static_ffmpeg import run
            ff, fp = run.get_or_fetch_platform_executables_else_raise()
            env['NEWSREEL_FFMPEG'], env['NEWSREEL_FFPROBE'] = ff, fp
            extra.append(str(Path(ff).parent))
        except Exception as e:  # noqa: BLE001 - the setup screen says what is missing
            print(f'ffmpeg not available: {e}', flush=True)
    if extra:
        env['PATH'] = os.pathsep.join([*extra, env.get('PATH', '')])


def free_port(preferred: int = 8765) -> int:
    for port in (preferred, 0):
        with socket.socket() as s:
            try:
                s.bind(('127.0.0.1', port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise SystemExit('No free port on 127.0.0.1.')


def _ask_update(window, tag: str, t=None):
    if t is None:
        from .serve import t
    msg = t('Version {tag} of newsreel is available (you have {have}). Open the download page?', tag=tag, have=version())
    try:
        if window.create_confirmation_dialog('newsreel', msg):
            webbrowser.open(RELEASES)
    except Exception:  # noqa: BLE001 - no dialog support: say it in the log only
        print(msg, flush=True)


def console_or_log(sys_=sys):
    """The Windows shortcut runs pythonw.exe, which has no console: sys.stdout and sys.stderr are None, and
    uvicorn's log setup calls isatty() on them and the app dies before any window opens. Send both to
    data/desktop.log instead, so a failure leaves a trace there."""
    if sys_.stdout is not None and sys_.stderr is not None:
        return None
    f = data_dir() / 'desktop.log'
    f.parent.mkdir(parents=True, exist_ok=True)
    log = open(f, 'a', encoding='utf-8', buffering=1)  # noqa: SIM115 - lives as long as the app
    log.write(f'\n--- {time.strftime("%Y-%m-%d %H:%M:%S")} newsreel {version()}\n')
    if sys_.stdout is None:
        sys_.stdout = log
    if sys_.stderr is None:
        sys_.stderr = log
    return log


APP_ID = 'newsreel.desktop'


def window_icon(os_name=os.name) -> dict:
    """The app's own icon on its window and taskbar button. Without it Windows shows pythonw.exe's icon and
    groups the window with any other Python program."""
    if os_name != 'nt':
        return {}
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except Exception:  # noqa: BLE001 - only the taskbar grouping is lost
        pass
    ico = ROOT / 'packaging' / 'windows' / 'newsreel.ico'
    return {'icon': str(ico)} if ico.exists() else {}


def desktop_lang(names=None) -> str:
    """The language of the app's own menu and dialogs: the system's (the pages follow the window's)."""
    if names is None:
        import locale
        names = [os.environ.get('LC_ALL', ''), os.environ.get('LANG', '')]
        try:
            names.append(locale.getlocale()[0] or '')
        except ValueError:
            pass
        if os.name == 'nt':
            try:
                import ctypes
                buf = ctypes.create_unicode_buffer(85)
                ctypes.windll.kernel32.GetUserDefaultLocaleName(buf, 85)
                names.append(buf.value)
            except Exception:  # noqa: BLE001
                pass
    return 'pt-BR' if any(n.lower().startswith(('pt', 'portuguese')) for n in names if n) else 'en'


BACKGROUND = '#0b0e14'  # the UI's --bg: no white flash while the first page loads


def app_menu(webview, window, base_url, t):
    """The window's own menu (the menu bar on macOS): About, Check for updates, Quit."""
    from webview.menu import Menu, MenuAction, MenuSeparator

    def about():
        window.load_url((base_url() if callable(base_url) else base_url) + '/about')

    def check():
        r = check_update(force=True)
        if r['state'] == 'new':
            _ask_update(window, r['tag'], t)
        else:
            msg = (t('newsreel {have} is up to date.', have=r['have']) if r['state'] == 'current'
                   else t('Could not reach GitHub to check for updates. Try again later.'))
            window.create_confirmation_dialog('newsreel', msg)

    return [Menu('newsreel', [MenuAction(t('About newsreel'), about), MenuAction(t('Check for updates'), check),
                              MenuSeparator(), MenuAction(t('Quit'), window.destroy)])]


LOADING = """<!doctype html><html><head><meta charset="utf-8"><style>
html,body{height:100%;margin:0;background:#0b0e14;color:#f8f9fa;font:15px 'Segoe UI',system-ui,-apple-system,sans-serif}
body{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px}
b{font-size:30px;letter-spacing:.5px}span{color:#b8c4cc}
i{width:34px;height:34px;border:3px solid #1f3b4d;border-top-color:#2ec4b6;border-radius:50%;animation:r .9s linear infinite}
@keyframes r{to{transform:rotate(360deg)}}</style></head><body><i></i><b>newsreel</b><span>{text}</span></body></html>"""


def main(argv=None) -> int:
    """The window opens first, with a loading screen; the local server starts behind it and the window moves to it
    as soon as it answers. Clicking the icon always shows something within about a second."""
    os.chdir(ROOT)
    console_or_log()
    from . import winproc
    winproc.hide_consoles()
    from .appcore import _LANG, t as _t
    _LANG.set(desktop_lang())
    lang = _LANG.get()

    def t(text, **kw):  # the menu and dialogs run on other threads: pin the language
        tok = _LANG.set(lang)
        try:
            return _t(text, **kw)
        finally:
            _LANG.reset(tok)
    try:
        import webview
    except ImportError:
        webview = None
    state = {}

    def serve_in_background():
        import uvicorn

        from . import serve
        serve._LANG.set(lang)
        threading.Thread(target=tools_on_path, daemon=True).start()  # ffmpeg may be downloaded: never blocks
        port = free_port()
        token = serve.serve_token('127.0.0.1')
        url = f'http://127.0.0.1:{port}/?token={token}'
        server = uvicorn.Server(uvicorn.Config(serve.create_app(token, '127.0.0.1', port), host='127.0.0.1', port=port,
                                               log_level='warning', proxy_headers=False, server_header=False))
        th = threading.Thread(target=server.run, daemon=True); th.start()
        for _ in range(200):
            if server.started:
                break
            time.sleep(.05)
        state.update(server=server, thread=th, port=port)
        print(json.dumps({'url': url, 'version': version()}), flush=True)
        return url

    if webview is None:
        webbrowser.open(serve_in_background())
        state['thread'].join(); return 0

    window = webview.create_window('newsreel', html=LOADING.replace('{text}', t('Opening...')), width=1320, height=880,
                                   min_size=(900, 600), background_color=BACKGROUND)
    asked = []

    def loaded():  # once, after the first real page: a slow network never delays the window
        if asked or not state.get('port'):
            return
        asked.append(1)

        def check():
            tag = newer_release()
            if tag:
                _ask_update(window, tag, t)
        threading.Thread(target=check, daemon=True).start()
    window.events.loaded += loaded

    def boot():
        url = serve_in_background()
        window.load_url(url)

    storage = data_dir() / 'window'
    storage.mkdir(parents=True, exist_ok=True)
    window_menu = app_menu(webview, window, lambda: f"http://127.0.0.1:{state.get('port', 8765)}", t)
    # private_mode=False keeps the language picked in the UI between starts
    webview.start(boot, menu=window_menu, private_mode=False, storage_path=str(storage), **window_icon())
    if state.get('server'):
        state['server'].should_exit = True
        state['thread'].join(timeout=5)
    return 0

if __name__ == '__main__':
    sys.exit(main())
