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
        window.load_url(base_url + '/about')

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


def main(argv=None) -> int:
    import uvicorn

    from . import serve, winproc
    os.chdir(ROOT)
    console_or_log()
    winproc.hide_consoles()
    serve._LANG.set(desktop_lang())
    # ffmpeg may be downloaded on the first start: never before the window shows
    threading.Thread(target=tools_on_path, daemon=True).start()
    port = free_port()
    token = serve.serve_token('127.0.0.1')
    url = f'http://127.0.0.1:{port}/?token={token}'
    server = uvicorn.Server(uvicorn.Config(serve.create_app(token, '127.0.0.1', port), host='127.0.0.1', port=port,
                                           log_level='warning', proxy_headers=False, server_header=False))
    th = threading.Thread(target=server.run, daemon=True); th.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(.1)
    print(json.dumps({'url': url, 'version': version()}), flush=True)
    try:
        import webview
    except ImportError:
        webview = None
    if webview is None:
        webbrowser.open(url)
        th.join(); return 0
    lang = serve._LANG.get()

    def t(text, **kw):  # the menu and dialogs run on other threads: pin the language
        tok = serve._LANG.set(lang)
        try:
            return serve.t(text, **kw)
        finally:
            serve._LANG.reset(tok)

    window = webview.create_window('newsreel', url, width=1320, height=880, min_size=(900, 600),
                                   background_color=BACKGROUND)
    window_menu = app_menu(webview, window, f'http://127.0.0.1:{port}', t)

    asked = []

    def loaded():  # once, after the first page: a slow network never delays the window
        if asked:
            return
        asked.append(1)

        def check():
            tag = newer_release()
            if tag:
                _ask_update(window, tag, t)
        threading.Thread(target=check, daemon=True).start()
    window.events.loaded += loaded
    storage = data_dir() / 'window'
    storage.mkdir(parents=True, exist_ok=True)
    # private_mode=False keeps the language picked in the UI between starts
    webview.start(menu=window_menu, private_mode=False, storage_path=str(storage), **window_icon())
    server.should_exit = True
    th.join(timeout=5)
    return 0


if __name__ == '__main__':
    sys.exit(main())
