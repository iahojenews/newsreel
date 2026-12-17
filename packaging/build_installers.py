"""Builds the installers of the app (newsreel desktop) into dist/:

    python packaging/build_installers.py            both
    python packaging/build_installers.py mac        dist/newsreel-<version>-mac.dmg   (needs macOS: hdiutil)
    python packaging/build_installers.py windows    dist/newsreel-<version>-windows.zip

Each one carries a snapshot of this repository (the files Git tracks plus the new ones it does not ignore; never
the channel's data, which .gitignore and packaging/keep.txt list) and a launcher. On the user's machine the
launcher copies the app into the user's folder, keeps the channel's data on an update, installs the Python
environment with uv (no administrator rights) and opens the window; the setup screen installs the rest
(the local model, the voice, the render engine with a portable Node.js when there is none).
"""
from __future__ import annotations

import os
import plistlib
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / 'packaging'
DIST = ROOT / 'dist'
NEVER = ('config/backups/', 'channels/', 'dist/', 'build/')  # channel data or outputs that .gitignore may not list


def version() -> str:
    v = subprocess.run(['git', 'describe', '--tags', '--match', 'v*', '--always'], cwd=ROOT, capture_output=True, text=True).stdout.strip().lstrip('v')
    tag, _, rest = v.partition('-')
    n, _, sha = rest.partition('-')
    return f'{tag}.post{n}+{sha}' if n.isdigit() else (tag or '0.0.0')  # PEP 440: 0.2.1.post76+g2f8457d


def files() -> list[str]:
    out = subprocess.run(['git', 'ls-files', '-co', '--exclude-standard', '-z'], cwd=ROOT, capture_output=True, check=True).stdout
    keep = [line.strip() for line in (PKG / 'keep.txt').read_text(encoding='utf-8').splitlines() if line.strip()]
    names = [n for n in out.decode().split('\0') if n]
    return sorted(n for n in names if (ROOT / n).is_file() and not n.startswith(NEVER)
                  and not any(('/' + n).startswith(k) if k.endswith('/') else '/' + n == k for k in keep))


READY_URL = 'https://github.com/iahojenews/newsreel/releases/download/examples/newsreel-examples.zip'


def ready_examples() -> list[str]:
    """The examples already made (videos, thumbnails), so the app shows them at once: examples/ready from
    scripts/pack_examples.py, or the newsreel-examples.zip of the "examples" release when it is not here."""
    ready = ROOT / 'examples' / 'ready'
    if not ready.exists():
        import io
        import urllib.request
        try:
            with urllib.request.urlopen(READY_URL, timeout=120) as r:  # noqa: S310 - fixed https address
                zipfile.ZipFile(io.BytesIO(r.read())).extractall(ready)
        except OSError as e:
            print(f'no ready examples in the installer ({e}); run scripts/pack_examples.py or publish {READY_URL}')
            return []
    return sorted(p.relative_to(ROOT).as_posix() for p in ready.rglob('*') if p.is_file())


# The project's app secrets, from the environment (GitHub Actions: the repository's secrets, .github/workflows/installers.yml).
# Never in Git: written only into the installer's copy as newsreel/official_secrets.json (newsreel/oauth.py reads it).
SECRET_ENV = {'meta': {'client_secret': 'NEWSREEL_META_APP_SECRET'},
              'threads': {'client_secret': 'NEWSREEL_THREADS_APP_SECRET'},
              'youtube': {'client_id': 'NEWSREEL_GOOGLE_CLIENT_ID', 'client_secret': 'NEWSREEL_GOOGLE_CLIENT_SECRET'},
              'tiktok': {'client_key': 'NEWSREEL_TIKTOK_CLIENT_KEY', 'client_secret': 'NEWSREEL_TIKTOK_CLIENT_SECRET'},
              'linkedin': {'client_id': 'NEWSREEL_LINKEDIN_CLIENT_ID', 'client_secret': 'NEWSREEL_LINKEDIN_CLIENT_SECRET'}}


def official_secrets(dest: Path) -> list[str]:
    import json
    found = {app: {k: os.environ[v] for k, v in keys.items() if os.environ.get(v)} for app, keys in SECRET_ENV.items()}
    found = {k: v for k, v in found.items() if v}
    if found:
        (dest / 'newsreel' / 'official_secrets.json').write_text(json.dumps(found), encoding='utf-8')
    print('official app secrets in this build: ' + (', '.join(sorted(found)) or 'none (those sign-ins need the advanced setup)'))
    return sorted(found)


def snapshot(dest: Path, ver: str) -> int:
    names = sorted(set(files()) | set(ready_examples()))
    for n in names:
        (dest / n).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / n, dest / n)
    (dest / 'VERSION').write_text(ver + '\n', encoding='utf-8')
    official_secrets(dest)
    return len(names)


def mac(ver: str) -> Path:
    work = DIST / 'mac'; shutil.rmtree(work, ignore_errors=True)
    app = work / 'newsreel.app' / 'Contents'
    (app / 'MacOS').mkdir(parents=True); (app / 'Resources').mkdir()
    n = snapshot(app / 'Resources' / 'app', ver)
    shutil.copy2(PKG / 'mac' / 'launcher.sh', app / 'MacOS' / 'newsreel'); os.chmod(app / 'MacOS' / 'newsreel', 0o755)
    shutil.copy2(PKG / 'keep.txt', app / 'Resources' / 'keep.txt')
    # uv is not bundled (it would triple the size): the launcher uses the one installed, or downloads it
    icon = PKG / 'mac' / 'newsreel.icns'
    if icon.exists():
        shutil.copy2(icon, app / 'Resources' / 'newsreel.icns')
    plistlib.dump({'CFBundleName': 'newsreel', 'CFBundleDisplayName': 'newsreel', 'CFBundleIdentifier': 'org.newsreel.app',
                   'CFBundleVersion': ver, 'CFBundleShortVersionString': ver.split('+')[0], 'CFBundleExecutable': 'newsreel',
                   'CFBundlePackageType': 'APPL', 'CFBundleIconFile': 'newsreel.icns', 'LSMinimumSystemVersion': '12.0',
                   'NSHighResolutionCapable': True, 'NSMicrophoneUsageDescription': 'To record the host\'s voice samples.'},
                  (app / 'Info.plist').open('wb'))
    (work / 'Applications').symlink_to('/Applications')
    out = DIST / f'newsreel-{ver}-mac.dmg'
    out.unlink(missing_ok=True)
    subprocess.run(['hdiutil', 'create', '-volname', 'newsreel', '-srcfolder', str(work), '-ov', '-format', 'UDZO', str(out)],
                   check=True, capture_output=True)
    print(f'{out} ({n} files, {out.stat().st_size / 1e6:.1f} MB)')
    return out


def windows(ver: str) -> Path:
    work = DIST / 'windows'; shutil.rmtree(work, ignore_errors=True)
    top = work / 'newsreel'
    n = snapshot(top / 'app', ver)
    for f in ('install.ps1', 'Instalar newsreel.cmd'):
        shutil.copy2(PKG / 'windows' / f, top / f)
    shutil.copy2(PKG / 'keep.txt', top / 'keep.txt')
    out = DIST / f'newsreel-{ver}-windows.zip'
    out.unlink(missing_ok=True)
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for p in sorted(top.rglob('*')):
            if p.is_file():
                z.write(p, p.relative_to(work))
    print(f'{out} ({n} files, {out.stat().st_size / 1e6:.1f} MB)')
    makensis = shutil.which('makensis')  # the setup .exe (brew install makensis, apt install nsis, or NSIS on Windows)
    if makensis:
        exe = DIST / f'newsreel-{ver}-windows-setup.exe'
        subprocess.run([makensis, '-V2', f'-DVERSION={ver}', f'-DSRC={top}', f'-DOUT={exe}', str(PKG / 'windows' / 'newsreel.nsi')],
                       check=True)
        print(f'{exe} ({exe.stat().st_size / 1e6:.1f} MB)')
    else:
        print('makensis not found: the Windows setup .exe was not built (the .zip was)')
    return out


def main(argv=None) -> int:
    which = (argv if argv is not None else sys.argv[1:]) or ['mac', 'windows']
    ver = version(); DIST.mkdir(exist_ok=True)
    if 'mac' in which:
        if sys.platform != 'darwin':
            print('the Mac installer is built on macOS (hdiutil): skipped');
        else:
            mac(ver)
    if 'windows' in which:
        windows(ver)
    return 0


if __name__ == '__main__':
    sys.exit(main())
