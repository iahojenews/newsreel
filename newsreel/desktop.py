"""The installed app: the same local UI as `newsreel serve`, in a window of its own.

    newsreel desktop            (the Mac app and the Windows shortcut run this)

It serves on 127.0.0.1 only (port 8766, or a free one when that is taken; 8765 stays free for the sign-in answers) with the persisted token, opens a
window (pywebview; the default browser when no window toolkit is available) and stops the server when the window
closes. It puts the app's own tools on PATH (a portable Node.js under tools/node, ffmpeg from the static-ffmpeg
package) and looks for a newer release on GitHub once a day: it only asks, and never updates by itself. When the
user says yes, it downloads only the files that changed (newsreel.delta), or the full installer when it cannot.
"""
from __future__ import annotations

import json
import os
import socket
import sys
import threading
import time
import urllib.parse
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
    """A version to compare: (release numbers, post number). 0.2.1 < 0.2.1.post80+g5c6de73 < 0.2.1.post81 < 0.3.0."""
    v = (v or '').strip().lstrip('v').split('+')[0].split('-')[0]
    base, _, post = v.partition('.post')
    nums = tuple(int(x) for x in base.split('.') if x.isdigit())
    return nums, int(post) if post.isdigit() else -1


def is_beta(v: str) -> bool:
    """Built from a branch (0.2.1.post80+g5c6de73) rather than a released tag: it follows the pre-releases too."""
    return '.post' in v or '+g' in v or 'dev' in v


ASSET_ENDS = {'nt': '-windows-setup.exe', 'darwin': '-mac.dmg'}
# An update comes only from this project's own release files, each checked against the SHA-256 GitHub's release API
# lists for it (the asset's `digest`): a changed address, a changed file or a missing digest stops the update.
ASSET_URL = __import__('re').compile(r'https://github\.com/' + __import__('re').escape(REPO) + r'/releases/download/[A-Za-z0-9._+-]+/'
                                     r'newsreel-[A-Za-z0-9._+-]+$')


def release_asset(url) -> bool:
    """Is `url` one of this project's release files on GitHub (never another host, repository or path)?"""
    return isinstance(url, str) and bool(ASSET_URL.fullmatch(url))


def _sha256(digest) -> str | None:
    """'sha256:<hex>' as GitHub lists it -> '<hex>'; anything else -> None."""
    m = __import__('re').fullmatch(r'sha256:([0-9a-f]{64})', str(digest or ''))
    return m.group(1) if m else None


def _asset_version(name: str) -> str | None:
    m = __import__('re').match(r'newsreel-(.+?)-(windows-setup\.exe|windows\.zip|mac\.dmg|files\.json)$', name)
    return m.group(1) if m else None


def _newest(releases: list, have: str, platform_key: str) -> dict:
    """The newest installer for this system among the stable releases (vX.Y.Z tags cut from main). Pre-releases,
    such as the desktop-beta builds, never come as an update, a beta build included: the user decided on 17/12/2026
    that updates come from main."""
    end = ASSET_ENDS.get(platform_key, '-windows-setup.exe')
    best = {}
    for r in releases:
        if r.get('draft') or r.get('prerelease'):
            continue
        for a in r.get('assets') or []:
            ver = _asset_version(a.get('name', '')) if a.get('name', '').endswith(end) else None
            if ver and (not best or _num(ver) > _num(best['tag'])):
                fl = next((x for x in r.get('assets') or [] if x.get('name') == f'newsreel-{ver}-files.json'), {})
                ok = release_asset(a.get('browser_download_url')) and _sha256(a.get('digest'))
                files_ok = release_asset(fl.get('browser_download_url')) and _sha256(fl.get('digest'))
                best = {'tag': ver, 'url': a.get('browser_download_url') if ok else None, 'digest': a.get('digest') if ok else None,
                        'page': r.get('html_url'), 'size': a.get('size'),
                        'files_url': fl.get('browser_download_url') if files_ok else None,
                        'files_digest': fl.get('digest') if files_ok else None}
        if not r.get('assets') and r.get('tag_name') and not best:
            best = {'tag': r['tag_name'], 'url': None, 'page': r.get('html_url'), 'size': None}
    return best


def check_update(force=False, opener=urllib.request.urlopen, now=time.time, platform_key=None) -> dict:
    """What About and the daily check show: {'state': 'new'|'current'|'error', 'tag', 'have', 'at', 'url', 'page'}.
    The newest stable installer for this system on GitHub (never a pre-release). Asks GitHub at
    most once a day unless force (the "Check for updates" button)."""
    f = data_dir() / 'update-check.json'
    try:
        last = json.loads(f.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        last = {}
    have = version()
    platform_key = platform_key or ('darwin' if sys.platform == 'darwin' else os.name)
    if not force and now() - last.get('at', 0) < 86400 and 'files_digest' in last:
        found, at = last, last.get('at')
    else:
        try:
            req = urllib.request.Request(f'https://api.github.com/repos/{REPO}/releases?per_page=20',
                                         headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'newsreel-desktop'})
            with opener(req, timeout=10) as r:
                data = json.loads(r.read())
        except (OSError, ValueError):
            return {'state': 'error', 'tag': None, 'have': have, 'at': None, 'url': None, 'page': RELEASES}
        found = _newest(data if isinstance(data, list) else [data], have, platform_key)
        at = now()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({**found, 'at': at, 'url': found.get('url'), 'files_url': found.get('files_url'),
                                 'files_digest': found.get('files_digest')}), encoding='utf-8')
    tag = found.get('tag')
    state = 'new' if tag and _num(tag) > _num(have) else 'current'
    url, files = found.get('url'), found.get('files_url')  # the saved answer is read again as untrusted as the first
    return {'state': state, 'tag': tag, 'have': have, 'at': at, 'page': found.get('page') or RELEASES, 'size': found.get('size'),
            'url': url if release_asset(url) and _sha256(found.get('digest')) else None, 'digest': found.get('digest'),
            'files_url': files if release_asset(files) and _sha256(found.get('files_digest')) else None,
            'files_digest': found.get('files_digest')}


def update_in_place(u: dict, progress=None, opener=urllib.request.urlopen, log=print, root: Path | None = None) -> dict | None:
    """Updates this install by downloading only the files that changed (newsreel.delta). None when the release
    has no file list or an in-place update is not safe here: the caller then downloads the full installer. Raises
    OSError when it started and failed (the full installer is the way out then too)."""
    from . import delta
    if not u.get('files_url'):
        return None
    try:
        m = delta.fetch_manifest(u['files_url'], opener, digest=u.get('files_digest'))
    except (OSError, ValueError) as e:
        log(f'update: no file list ({e}); using the installer'); return None
    if m['version'] != u.get('tag'):
        log('update: the file list is for another version; using the installer'); return None
    root = root or ROOT
    bundle = delta.mac_bundle()
    p = delta.plan(m, root, bundle=bundle)
    if not p['ok']:
        log(f"update: {p['why']}; using the installer"); return None
    return {**delta.apply(m, p, root, bundle=bundle, progress=progress, opener=opener), 'version': m['version']}


def download_update(url: str, progress=None, opener=urllib.request.urlopen, digest: str | None = None) -> Path:
    """Downloads the installer into a new private temporary folder and checks it against `digest` (the SHA-256 the
    release lists for it); progress(done_bytes, total_bytes) while it comes. Raises OSError for an address outside
    this project's releases, a missing digest or a file that does not match: nothing is ever run then."""
    import hashlib
    import tempfile
    want = _sha256(digest)
    if not release_asset(url):
        raise OSError('the update is not one of this project\'s release files')
    if not want:
        raise OSError('the release does not list a checksum for this installer')
    ext = '.dmg' if url.endswith('.dmg') else '.exe'
    out = Path(tempfile.mkdtemp(prefix='newsreel-update-')) / f'newsreel-setup{ext}'  # never a name from the address
    part = out.with_suffix(ext + '.part')
    req = urllib.request.Request(url, headers={'User-Agent': 'newsreel-desktop'})
    h = hashlib.sha256()
    with opener(req, timeout=60) as r, open(part, 'wb') as w:
        total = int(r.headers.get('Content-Length') or 0) if hasattr(r, 'headers') else 0
        done = 0
        while True:
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            w.write(chunk); h.update(chunk); done += len(chunk)
            if progress:
                progress(done, total)
    if h.hexdigest() != want:
        part.unlink(missing_ok=True)
        raise OSError('the downloaded installer does not match its checksum; nothing was installed')
    os.replace(part, out)
    return out


def run_installer(path: Path) -> None:
    """Starts the downloaded installer on its own: on Windows the setup closes this app, updates it and opens it
    again; on macOS the disk image opens for the app to be dragged to Applications."""
    import subprocess
    if os.name == 'nt':
        subprocess.Popen([str(path)], close_fds=True,
                         creationflags=getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0))
    else:
        subprocess.Popen(['open', str(path)])


def restart_app() -> None:
    """Opens the app again once this one has closed, after an in-place update."""
    from . import delta
    delta.restart()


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


def free_port(preferred: int = 8766) -> int:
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
    msg = t('Version {tag} of Newsreel is available (you have {have}). Open the download page?', tag=tag, have=version())
    try:
        if window.create_confirmation_dialog('Newsreel', msg):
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


def shortcut_app_id(os_name=os.name) -> bool:
    """Writes APP_ID into the Start menu and Desktop shortcuts (packaging/windows/set-appid.ps1), in the background
    at each start: an install made before the shortcuts carried it gets its taskbar icon without reinstalling."""
    script = ROOT / 'packaging' / 'windows' / 'set-appid.ps1'
    if os_name != 'nt' or not script.exists():
        return False
    from . import delta
    delta.windows_name()  # Installed apps says Newsreel even after an update made by an older version
    import subprocess
    try:
        subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', str(script),
                        '-AppId', APP_ID], capture_output=True, timeout=60, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except Exception:  # noqa: BLE001 - only the taskbar icon is at stake
        return False
    return True


def mac_bundle_refresh(platform=sys.platform) -> list[str]:
    """Brings the Mac app bundle's icon, launcher and Info.plist up to date (delta.mac_refresh), in the background at
    each start. The update that installs a version is still run by the version before it, so the first update to
    0.4 only replaces the app folder; the next start finishes the bundle. Nothing happens once it matches."""
    if platform != 'darwin':
        return []
    from . import delta
    try:
        # only the copy that the bundle's own launcher opened: a clone or a staging folder on the same Mac must never
        # write its files into the installed app
        given = os.environ.get('NEWSREEL_BUNDLE_APP')
        if not given or (ROOT / '.git').exists() or not (ROOT / 'VERSION').is_file():
            return []
        bundle = Path(given)
        if not (bundle / 'VERSION').is_file() or not os.access(bundle, os.W_OK):
            return []
        return delta.mac_refresh(ROOT, bundle, (ROOT / 'VERSION').read_text(encoding='utf-8').strip() or version())
    except Exception:  # noqa: BLE001 - only the icon and the name in Finder are at stake
        return []


def mac_language() -> str:
    """The first language in macOS's Language & Region list ('' when it can't be read).

    An app opened from Finder or the Dock gets no LANG and Python's locale reads 'C' there,
    so the system's language has to come from the user's AppleLanguages preference."""
    import subprocess
    try:
        out = subprocess.run(['defaults', 'read', '-g', 'AppleLanguages'], capture_output=True,
                             text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return ''
    for line in out.splitlines():
        line = line.strip().strip(',').strip('"')
        if line and line not in ('(', ')'):
            return line
    return ''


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
        elif sys.platform == 'darwin':
            names.append(mac_language())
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
            msg = (t('Newsreel {have} is up to date.', have=r['have']) if r['state'] == 'current'
                   else t('Could not reach GitHub to check for updates. Try again later.'))
            window.create_confirmation_dialog('Newsreel', msg)

    return [Menu('Newsreel', [MenuAction(t('About Newsreel'), about), MenuAction(t('Check for updates'), check),
                              MenuSeparator(), MenuAction(t('Quit'), window.destroy)])]


LOADING = """<!doctype html><html><head><meta charset="utf-8"><style>
html,body{height:100%;margin:0;background:#0b0e14;color:#f8f9fa;font:15px 'Segoe UI',system-ui,-apple-system,sans-serif}
body{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px}
b{font-size:30px;letter-spacing:.5px}span{color:#b8c4cc}
i{width:34px;height:34px;border:3px solid #1f3b4d;border-top-color:#2ec4b6;border-radius:50%;animation:r .9s linear infinite}
@keyframes r{to{transform:rotate(360deg)}}</style></head><body><i></i><b>Newsreel</b><span>{text}</span></body></html>"""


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
        threading.Thread(target=mac_bundle_refresh, daemon=True).start()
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

    window = webview.create_window('Newsreel', html=LOADING.replace('{text}', t('Opening...')), width=1320, height=880,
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
    window_menu = app_menu(webview, window, lambda: f"http://127.0.0.1:{state.get('port', 8766)}", t)
    # private_mode=False keeps the language picked in the UI between starts
    webview.start(boot, menu=window_menu, private_mode=False, storage_path=str(storage), **window_icon())
    if state.get('server'):
        state['server'].should_exit = True
        state['thread'].join(timeout=5)
    return 0

if __name__ == '__main__':
    sys.exit(main())
