"""Updates the installed app in place, downloading only the files that changed.

Each release carries newsreel-<version>-files.json beside the installers: every file of the app (the same snapshot
the installers carry) with its size and SHA-256, and the commit it was built from. The app hashes its own files,
downloads only the ones that differ (from raw.githubusercontent.com at that commit, each checked against its hash),
removes the ones the new version no longer has, reinstalls the Python packages only when pyproject.toml changed,
and opens again. A typical update is a few hundred kilobytes instead of the whole installer.

Whenever this cannot be done safely (a clone of the repository, a changed file that is not in Git, a hash that does
not match, no way to reinstall the packages, a Mac app bundle that cannot be written), plan() says why and the app
downloads the full installer as before. Nothing in the app folder changes until every file has arrived and passed
its check. The channel's data (packaging/keep.txt) is never in the list, so it is never touched.

The update is applied whole or not at all (#202). The files it replaces or removes are kept aside first; the new
files go in, then the Python packages are reinstalled (pip reads the new pyproject.toml), and only after that are
FILES.json and VERSION written. If the package step (or copying the files) fails, the kept files are put back,
the files it added are removed, the old packages are reinstalled from the old pyproject.toml when it had changed,
and VERSION still names the old version, so the next check offers the update again. A marker
(`.update-pending.json`) is written before the switch and removed at the end: when the app died in the middle,
plan() sees it and runs the package step again.
"""
from __future__ import annotations

import hashlib
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

from .util import ROOT

FILES = 'FILES.json'  # the installed app's own list (written by packaging/build_installers.py)
RAW = 'https://raw.githubusercontent.com/{repo}/{commit}/'
REPO = 'iahojenews/newsreel'
LOCK = 'packaging/requirements.lock'  # the packages pinned with their hashes, as the installers install them
DEPS = ('pyproject.toml', LOCK)  # a change here reinstalls the Python packages
PENDING = '.update-pending.json'  # written before the switch, removed when files, packages and VERSION are all in


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def build_manifest(root: Path, names: list[str], version: str, repo: str, commit: str, tracked: set[str]) -> dict:
    """The list a release publishes: {version, repo, commit, files: {path: {size, sha256, git}}}. git says the file
    can be fetched from the commit; the others (the ready examples) only come with the full installer."""
    files = {n: {'size': (root / n).stat().st_size, 'sha256': sha256(root / n), 'git': n in tracked} for n in names}
    return {'version': version, 'repo': repo, 'commit': commit, 'files': files}


def fetch_manifest(url: str, opener=urllib.request.urlopen, digest: str | None = None) -> dict:
    """The release's file list, checked against the SHA-256 the release lists for it (`digest`, 'sha256:<hex>')."""
    import hashlib
    m = re.fullmatch(r'sha256:([0-9a-f]{64})', str(digest or ''))
    if not m:
        raise ValueError('the release does not list a checksum for its file list')
    req = urllib.request.Request(url, headers={'User-Agent': 'newsreel-desktop'})
    with opener(req, timeout=30) as r:
        raw = r.read()
    if hashlib.sha256(raw).hexdigest() != m.group(1):
        raise ValueError('the file list does not match its checksum')
    m = json.loads(raw)
    if not isinstance(m, dict) or not isinstance(m.get('files'), dict) or not m.get('commit') or not m.get('version'):
        raise ValueError('not a newsreel file list')
    # files come only from this project's repository, at a commit named by its hash (never a branch or a path)
    if m.get('repo', REPO) != REPO or not re.fullmatch(r'[0-9a-f]{6,40}', str(m['commit'])):
        raise ValueError('the file list points outside this project')
    return m


def _safe(name: str) -> bool:
    p = Path(name)
    return bool(name) and not p.is_absolute() and '..' not in p.parts and ':' not in name and not name.startswith(('/', '\\'))


def mac_bundle(env=os.environ) -> Path | None:
    """The app folder inside newsreel.app on a Mac. Its launcher copies that folder over the installed one whenever
    the two VERSION files differ, so an in-place update must update it too or the next start would undo it."""
    if sys.platform != 'darwin':
        return None
    for c in (env.get('NEWSREEL_BUNDLE_APP'), *(f'{top}/{name}.app/Contents/Resources/app' for top in
                                                ('/Applications', str(Path.home() / 'Applications')) for name in ('Newsreel', 'newsreel'))):
        if c and (Path(c) / 'VERSION').exists():
            return Path(c)
    return None


def mac_info_plist(version: str) -> dict:
    """The Info.plist of Newsreel.app. packaging/build_installers.py writes it into a new bundle and an in-place
    update writes it over the installed one (mac_refresh), so both say the same name and version."""
    return {'CFBundleName': 'Newsreel', 'CFBundleDisplayName': 'Newsreel', 'CFBundleIdentifier': 'org.newsreel.app',
            'CFBundleVersion': version, 'CFBundleShortVersionString': version.split('+')[0], 'CFBundleExecutable': 'newsreel',
            'CFBundlePackageType': 'APPL', 'CFBundleIconFile': 'newsreel.icns', 'LSMinimumSystemVersion': '12.0',
            'NSHighResolutionCapable': True, 'NSMicrophoneUsageDescription': 'To record the host\'s voice samples.'}


LSREGISTER = '/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister'


def mac_refresh(root: Path, bundle: Path, version: str, run=subprocess.run) -> list[str]:
    """The rest of the Mac app bundle, which mirror() does not cover: its icon, its launcher and its Info.plist come
    from the app folder that was just updated. Then the bundle is named Newsreel.app (it was newsreel.app before
    0.4) and, when anything changed, macOS is told to read it again: the bundle is touched, registered with Launch
    Services and the Dock restarted, or Finder and the Dock keep showing the old icon. Returns what changed."""
    contents = bundle.parent.parent  # <name>.app/Contents/Resources/app -> Contents
    if contents.name != 'Contents' or not contents.parent.name.lower().endswith('.app'):
        return []
    changed = []
    for src, dst, mode in ((root / 'packaging' / 'mac' / 'newsreel.icns', contents / 'Resources' / 'newsreel.icns', None),
                           (root / 'packaging' / 'mac' / 'launcher.sh', contents / 'MacOS' / 'newsreel', 0o755)):
        if src.is_file() and not (dst.is_file() and sha256(dst) == sha256(src)):
            _put(src, dst)
            if mode:
                os.chmod(dst, mode)
            changed.append(dst.name)
    info = contents / 'Info.plist'
    try:
        old = plistlib.loads(info.read_bytes())
    except (OSError, ValueError, plistlib.InvalidFileException):
        old = {}
    new = {**old, **mac_info_plist(version)}
    if new != old:
        tmp = info.with_name(info.name + '.newsreel-update')
        tmp.write_bytes(plistlib.dumps(new)); os.replace(tmp, info)
        changed.append('Info.plist')
    app = contents.parent
    if app.name.lower() == 'newsreel.app' and 'newsreel.app' in os.listdir(app.parent):  # the name on disk, not as spelled
        target = app.with_name('Newsreel.app')
        # only on a case-insensitive disk (the default on macOS), where the old path still finds the renamed bundle,
        # so NEWSREEL_BUNDLE_APP and the Dock keep working until the next start
        if target.exists() and target.samefile(app):
            try:
                os.rename(app, target); app = target; changed.append('Newsreel.app')
            except OSError:
                pass
    if changed:
        os.utime(app)
        for cmd in ([LSREGISTER, '-f', str(app)], ['killall', 'Dock']):
            try:
                run(cmd, capture_output=True, timeout=30)
            except (OSError, subprocess.SubprocessError):
                pass
    return changed


def find_installer(root: Path = ROOT) -> list[str] | None:
    """How to install Python packages here: uv (as the installers do), or the environment's own pip. The packages
    come from LOCK with --require-hashes, then newsreel itself without dependencies (reinstall_packages)."""
    exe = 'uv.exe' if os.name == 'nt' else 'uv'
    for uv in (shutil.which('uv'), str(Path.home() / '.local' / 'bin' / exe)):
        if uv and Path(uv).exists():
            return [uv, 'pip', 'install', '--python', sys.executable]
    try:
        import pip  # noqa: F401 - the environments are made with --seed
        return [sys.executable, '-m', 'pip', 'install']
    except ImportError:
        return None


def plan(manifest: dict, root: Path = ROOT, bundle: Path | None = None, installer=find_installer) -> dict:
    """What an in-place update would do: {'ok', 'why', 'fetch': [paths], 'delete': [paths], 'bytes', 'deps',
    'total'}. ok False means: download the full installer instead (why says the reason, for the log)."""
    out = {'ok': False, 'why': '', 'fetch': [], 'delete': [], 'bytes': 0, 'deps': False, 'total': 0}
    if (root / '.git').exists():
        out['why'] = 'a clone of the repository is updated with git'; return out
    if not (root / 'VERSION').exists():
        out['why'] = 'not an installed app (no VERSION file)'; return out
    files = manifest.get('files') or {}
    if not files or not all(_safe(n) for n in files):
        out['why'] = 'the file list is empty or names a path outside the app'; return out
    for name, f in sorted(files.items()):
        out['total'] += int(f.get('size') or 0)
        p = root / name
        if p.is_file() and sha256(p) == f.get('sha256'):
            continue
        if not f.get('git'):
            out['why'] = f'{name} changed and only comes with the installer'; return out
        out['fetch'].append(name); out['bytes'] += int(f.get('size') or 0)
    try:
        old = json.loads((root / FILES).read_text(encoding='utf-8')).get('files') or {}
    except (OSError, ValueError):
        old = {}  # installed before the list existed: nothing is removed, as the Windows installer does
    out['delete'] = sorted(n for n in old if n not in files and _safe(n) and (root / n).is_file())
    out['deps'] = any(n in out['fetch'] for n in DEPS) or (root / PENDING).exists()  # an update that died midway: again
    if out['deps'] and not installer(root):
        out['why'] = 'the Python packages changed and neither uv nor pip is available'; return out
    if bundle is not None and not os.access(bundle, os.W_OK):
        out['why'] = f'the app bundle ({bundle}) cannot be written'; return out
    out['ok'] = True
    return out


def download(manifest: dict, names: list[str], dest: Path, progress=None, opener=urllib.request.urlopen):
    """Downloads each file into dest and checks its hash; progress(done_bytes, total_bytes)."""
    base = RAW.format(repo=REPO, commit=manifest['commit'])
    total = sum(int(manifest['files'][n].get('size') or 0) for n in names); done = 0
    for n in names:
        want = manifest['files'][n]
        req = urllib.request.Request(base + urllib.request.quote(n), headers={'User-Agent': 'newsreel-desktop'})
        out = dest / n; out.parent.mkdir(parents=True, exist_ok=True)
        with opener(req, timeout=60) as r, open(out, 'wb') as w:
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                w.write(chunk); done += len(chunk)
                if progress:
                    progress(done, total)
        if sha256(out) != want.get('sha256'):
            raise OSError(f'{n} arrived different from the release (hash does not match)')


def _put(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + '.newsreel-update')
    shutil.copy2(src, tmp)
    os.replace(tmp, dst)


def switch_files(root: Path, p: dict, staged: Path, backup: Path) -> list[str]:
    """Puts the downloaded files in and removes the ones that went away, keeping every file it replaces or removes
    in `backup`. Returns the files that did not exist before (removed again by roll_back)."""
    added = []
    for n in [*p['fetch'], *p['delete']]:
        if (root / n).is_file():
            (backup / n).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / n, backup / n)
        elif n in p['fetch']:
            added.append(n)
    for n in p['fetch']:
        _put(staged / n, root / n)
    for n in p['delete']:
        try:
            (root / n).unlink()
        except OSError:
            pass
    return added


def roll_back(root: Path, p: dict, backup: Path, added: list[str]):
    """Puts the app folder back as it was before switch_files."""
    for n in [*p['fetch'], *p['delete']]:
        if (backup / n).is_file():
            _put(backup / n, root / n)
    for n in added:
        try:
            (root / n).unlink()
        except OSError:
            pass


def finish(root: Path, manifest: dict):
    """The last step: the app folder now says it is the new version."""
    (root / FILES).write_text(json.dumps(manifest), encoding='utf-8')
    (root / 'VERSION').write_text(manifest['version'] + '\n', encoding='utf-8')


def install_into(root: Path, manifest: dict, p: dict, staged: Path):
    """Copies the downloaded files into an app folder, removes the ones that went away and writes VERSION last
    (no package step: apply() is the whole update)."""
    with tempfile.TemporaryDirectory(prefix='newsreel-backup-') as keep:
        switch_files(root, p, staged, Path(keep))
    finish(root, manifest)


def mirror(root: Path, bundle: Path, manifest: dict):
    """Makes the Mac app bundle's copy match the app folder that was just updated (it may be older still)."""
    try:
        old = json.loads((bundle / FILES).read_text(encoding='utf-8')).get('files') or {}
    except (OSError, ValueError):
        old = {}
    for n, f in manifest['files'].items():
        b = bundle / n
        if not (b.is_file() and sha256(b) == f.get('sha256')) and (root / n).is_file():
            _put(root / n, b)
    for n in old:
        if n not in manifest['files'] and _safe(n):
            try:
                (bundle / n).unlink()
            except OSError:
                pass
    (bundle / FILES).write_text(json.dumps(manifest), encoding='utf-8')
    (bundle / 'VERSION').write_text(manifest['version'] + '\n', encoding='utf-8')


def reinstall_packages(root: Path, version: str, installer=find_installer, run=subprocess.run):
    base = installer(root)
    env = {**os.environ, 'SETUPTOOLS_SCM_PRETEND_VERSION': version}
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0) if os.name == 'nt' else 0
    if not (Path(root) / LOCK).is_file():
        raise OSError(f'{LOCK} is missing: the full installer brings it')
    for cmd in ([*base, '--require-hashes', '-r', LOCK], [*base, '--no-deps', '-e', '.']):
        r = run(cmd, cwd=root, env=env, capture_output=True, text=True, creationflags=flags)
        if r.returncode:
            raise OSError('the Python packages did not install: ' + (r.stderr or r.stdout or '')[-600:])


def windows_version(version: str):
    """The version and name Windows shows in Installed apps (the setup .exe writes them the first time; an install
    made before 0.4 still says "newsreel")."""
    if os.name != 'nt':
        return
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Uninstall\newsreel',
                            0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, 'DisplayVersion', 0, winreg.REG_SZ, version)
            winreg.SetValueEx(k, 'DisplayName', 0, winreg.REG_SZ, 'Newsreel')
            winreg.SetValueEx(k, 'Publisher', 0, winreg.REG_SZ, 'Newsreel')
    except OSError:
        pass


def windows_name():
    """The name Installed apps shows, written at each start too (desktop.shortcut_app_id): the update to 0.4 runs
    the updater of the version before it, which only wrote the version."""
    if os.name != 'nt':
        return
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Uninstall\newsreel',
                            0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, 'DisplayName', 0, winreg.REG_SZ, 'Newsreel')
            winreg.SetValueEx(k, 'Publisher', 0, winreg.REG_SZ, 'Newsreel')
    except OSError:
        pass


def apply(manifest: dict, p: dict, root: Path = ROOT, bundle: Path | None = None, progress=None,
          opener=urllib.request.urlopen, installer=find_installer, run=subprocess.run) -> dict:
    """Downloads and installs what plan() listed, whole or not at all. Returns {'files', 'bytes', 'deps'}.
    Raises OSError when it failed; the app folder is then as it was before (see the module notes)."""
    with tempfile.TemporaryDirectory(prefix='newsreel-update-') as tmp:
        staged, backup = Path(tmp) / 'new', Path(tmp) / 'old'
        staged.mkdir(); backup.mkdir()
        download(manifest, p['fetch'], staged, progress, opener)  # nothing changes until all of it is here and checked
        marker = root / PENDING
        marker.write_text(json.dumps({'version': manifest['version']}), encoding='utf-8')
        added = []
        try:
            added = switch_files(root, p, staged, backup)
            if p['deps']:
                reinstall_packages(root, manifest['version'], installer, run)
        except BaseException as e:
            roll_back(root, p, backup, added)
            restored = ''
            if p['deps'] and any(n in p['fetch'] for n in DEPS):  # pip may have changed some packages already
                try:
                    old = (root / 'VERSION').read_text(encoding='utf-8').strip()
                    reinstall_packages(root, old, installer, run); restored = ' The previous packages were reinstalled.'
                except (OSError, subprocess.SubprocessError):  # VERSION is still the old one: the update is offered again
                    restored = ' The previous packages could not be reinstalled; the next update installs them again.'
            marker.unlink(missing_ok=True)
            if not isinstance(e, Exception):
                raise
            raise OSError(f'The update did not finish and was undone ({e}).{restored}') from e
        finish(root, manifest)
        marker.unlink(missing_ok=True)
    if bundle is not None:
        mirror(root, bundle, manifest)
        mac_refresh(root, bundle, manifest['version'], run)
    windows_version(manifest['version'])
    return {'files': len(p['fetch']) + len(p['delete']), 'bytes': p['bytes'], 'deps': p['deps']}


def restart(root: Path = ROOT):
    """Opens the app again a few seconds after this one closes (it holds the single-instance lock until then)."""
    exe = sys.executable
    if os.name == 'nt' and exe.lower().endswith('python.exe'):
        exe = exe[:-len('python.exe')] + 'pythonw.exe'
    waiter = 'import subprocess,sys,time;time.sleep(3);subprocess.Popen(sys.argv[1:])'
    kw = {'cwd': str(root), 'close_fds': True}
    if os.name == 'nt':
        kw['creationflags'] = getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
    else:
        kw['start_new_session'] = True
    subprocess.Popen([exe, '-c', waiter, exe, '-m', 'newsreel', 'app'], **kw)
