"""In-place updates: only the files that changed are downloaded, checked and installed; anything unsafe falls back
to the full installer."""
import hashlib
import io
import json
import types

import pytest

from newsreel import delta, desktop


def _tree(root, files):
    for n, text in files.items():
        (root / n).parent.mkdir(parents=True, exist_ok=True)
        (root / n).write_bytes(text.encode())
    return root


def _manifest(src, names, git=None, version='0.4.0'):
    tracked = set(names) if git is None else set(git)
    return delta.build_manifest(src, sorted(names), version, 'iahojenews/newsreel', 'abc123', tracked)


def _raw_opener(src, seen):
    """Serves raw.githubusercontent.com/<repo>/<commit>/<path> from the new tree."""
    def op(req, timeout=60):
        url = req.full_url
        assert url.startswith('https://raw.githubusercontent.com/iahojenews/newsreel/abc123/')
        name = url.split('/abc123/', 1)[1]
        seen.append(name)
        return io.BytesIO((src / name).read_bytes())
    return op


OLD = {'newsreel/a.py': 'a = 1\n', 'newsreel/b.py': 'b = 1\n', 'newsreel/gone.py': 'x\n', 'pyproject.toml': '[p]\n'}
NEW = {'newsreel/a.py': 'a = 2\n', 'newsreel/b.py': 'b = 1\n', 'newsreel/c.py': 'c = 1\n', 'pyproject.toml': '[p]\n'}


@pytest.fixture
def installed(tmp_path):
    app = _tree(tmp_path / 'app', OLD)
    (app / 'VERSION').write_text('0.3.4\n')
    (app / delta.FILES).write_text(json.dumps(_manifest(app, list(OLD), version='0.3.4')))
    _tree(app, {'config/channel.json': '{"mine": true}', 'episodes/2026-12-18/episode.json': '{}'})  # the channel's data
    _tree(app, {'packaging/requirements.lock': 'pkg==1 --hash=sha256:x\n'})
    new = _tree(tmp_path / 'new', NEW)
    return app, new


def test_only_changed_files_are_downloaded_and_installed(installed):
    app, new = installed
    m = _manifest(new, list(NEW))
    p = delta.plan(m, app, installer=lambda _r: None)
    assert p['ok'], p['why']
    assert p['fetch'] == ['newsreel/a.py', 'newsreel/c.py']
    assert p['delete'] == ['newsreel/gone.py']
    assert p['deps'] is False and p['bytes'] == len('a = 2\n') + len('c = 1\n') < p['total']
    seen = []
    r = delta.apply(m, p, app, opener=_raw_opener(new, seen), installer=lambda _r: None)
    assert seen == ['newsreel/a.py', 'newsreel/c.py']
    assert r == {'files': 3, 'bytes': p['bytes'], 'deps': False}
    assert (app / 'newsreel/a.py').read_text() == 'a = 2\n' and (app / 'newsreel/c.py').exists()
    assert not (app / 'newsreel/gone.py').exists()
    assert (app / 'VERSION').read_text() == '0.4.0\n'
    assert json.loads((app / delta.FILES).read_text())['version'] == '0.4.0'
    assert (app / 'config/channel.json').read_text() == '{"mine": true}'  # never touched
    assert (app / 'episodes/2026-12-18/episode.json').exists()
    assert delta.plan(m, app, installer=lambda _r: None)['fetch'] == []  # nothing left to do


def test_a_bad_download_changes_nothing(installed):
    app, new = installed
    m = _manifest(new, list(NEW))
    p = delta.plan(m, app, installer=lambda _r: None)
    (new / 'newsreel/c.py').write_text('tampered\n')
    with pytest.raises(OSError, match='hash'):
        delta.apply(m, p, app, opener=_raw_opener(new, []), installer=lambda _r: None)
    assert (app / 'newsreel/a.py').read_text() == 'a = 1\n'
    assert (app / 'VERSION').read_text() == '0.3.4\n'


def test_changed_packages_are_reinstalled(installed):
    app, new = installed
    (new / 'pyproject.toml').write_text('[p]\nnew = 1\n')
    _tree(app, {'packaging/requirements.lock': 'pkg==1 --hash=sha256:x\n'})
    m = _manifest(new, list(NEW))
    p = delta.plan(m, app, installer=lambda _r: ['uv', 'pip', 'install'])
    assert p['ok'] and p['deps']
    runs = []

    def run(cmd, **kw):
        runs.append((cmd, kw['env']['SETUPTOOLS_SCM_PRETEND_VERSION'], kw['cwd']))
        return types.SimpleNamespace(returncode=0, stderr='', stdout='')
    delta.apply(m, p, app, opener=_raw_opener(new, []), installer=lambda _r: ['uv', 'pip', 'install'], run=run)
    assert runs == [(['uv', 'pip', 'install', '--require-hashes', '-r', 'packaging/requirements.lock'], '0.4.0', app),
                    (['uv', 'pip', 'install', '--no-deps', '-e', '.'], '0.4.0', app)]
    assert not delta.plan(m, app, installer=lambda _r: None)['deps']  # the plan is on the files, now current
    p2 = delta.plan({**m, 'files': {**m['files'], 'pyproject.toml': {**m['files']['pyproject.toml'], 'sha256': 'x'}}},
                    app, installer=lambda _r: None)
    assert not p2['ok'] and 'uv nor pip' in p2['why']


def test_unsafe_cases_fall_back_to_the_installer(installed, tmp_path):
    app, new = installed
    m = _manifest(new, list(NEW), git=['newsreel/b.py', 'pyproject.toml'])  # a.py and c.py changed but are not in Git
    p = delta.plan(m, app, installer=lambda _r: None)
    assert not p['ok'] and 'only comes with the installer' in p['why']
    bad = {**_manifest(new, list(NEW)), 'files': {'../evil.py': {'size': 1, 'sha256': 'x', 'git': True}}}
    assert not delta.plan(bad, app, installer=lambda _r: None)['ok']
    (app / '.git').mkdir()
    assert 'clone' in delta.plan(_manifest(new, list(NEW)), app, installer=lambda _r: None)['why']


def test_mac_bundle_is_kept_in_step(installed, tmp_path):
    app, new = installed
    bundle = _tree(tmp_path / 'bundle', OLD)
    (bundle / 'VERSION').write_text('0.3.4\n')
    m = _manifest(new, list(NEW))
    p = delta.plan(m, app, bundle=bundle, installer=lambda _r: None)
    delta.apply(m, p, app, bundle=bundle, opener=_raw_opener(new, []), installer=lambda _r: None)
    assert (bundle / 'VERSION').read_text() == '0.4.0\n'  # the launcher sees the same version: no copy back
    assert (bundle / 'newsreel/a.py').read_text() == 'a = 2\n' and (bundle / 'newsreel/c.py').exists()


def test_check_update_finds_the_file_list_and_update_in_place(installed, tmp_path, monkeypatch):
    app, new = installed
    monkeypatch.setattr(desktop, 'data_dir', lambda: tmp_path)
    monkeypatch.setattr(desktop, 'version', lambda: '0.3.4')
    m = _manifest(new, list(NEW))
    listing = json.dumps(m).encode()
    gh = 'https://github.com/iahojenews/newsreel/releases/download/v0.4.0'
    rel = {'tag_name': 'v0.4.0', 'prerelease': False, 'html_url': 'https://x/v0.4.0', 'assets': [
        {'name': 'newsreel-0.4.0-windows-setup.exe', 'browser_download_url': f'{gh}/newsreel-0.4.0-windows-setup.exe',
         'size': 6_000_000, 'digest': 'sha256:' + 'a' * 64},
        {'name': 'newsreel-0.4.0-files.json', 'browser_download_url': f'{gh}/newsreel-0.4.0-files.json', 'size': 30_000,
         'digest': 'sha256:' + hashlib.sha256(listing).hexdigest()}]}
    u = desktop.check_update(force=True, opener=lambda req, timeout=10: io.BytesIO(json.dumps([rel]).encode()),
                             now=lambda: 1, platform_key='nt')
    assert u['state'] == 'new' and u['files_url'] == f'{gh}/newsreel-0.4.0-files.json' and u['tag'] == '0.4.0'
    raw = _raw_opener(new, [])

    def op(req, timeout=60):
        return io.BytesIO(listing) if req.full_url == u['files_url'] else raw(req, timeout)
    monkeypatch.setattr(delta, 'mac_bundle', lambda: None)
    r = desktop.update_in_place(u, opener=op, log=lambda _m: None, root=app)
    assert r and r['version'] == '0.4.0' and (app / 'VERSION').read_text() == '0.4.0\n'
    assert desktop.update_in_place({**u, 'files_url': None}) is None
    assert desktop.update_in_place({**u, 'tag': '0.5.0'}, opener=op, log=lambda _m: None, root=app) is None  # list of another version
    assert desktop.update_in_place({**u, 'files_digest': 'sha256:' + 'b' * 64}, opener=op, log=lambda _m: None, root=app) is None


def test_a_file_list_from_another_repository_or_ref_is_refused():
    def op(m):
        return lambda req, timeout=30: io.BytesIO(json.dumps(m).encode())
    def sha(m):
        return 'sha256:' + hashlib.sha256(json.dumps(m).encode()).hexdigest()
    good = {'version': '0.4.0', 'repo': 'iahojenews/newsreel', 'commit': 'abc123', 'files': {}}
    assert delta.fetch_manifest('https://x/files.json', op(good), digest=sha(good))['commit'] == 'abc123'
    for bad in ({**good, 'repo': 'someone/else'}, {**good, 'commit': 'main'}, {**good, 'commit': '../../x/y/main'}):
        with pytest.raises(ValueError):
            delta.fetch_manifest('https://x/files.json', op(bad), digest=sha(bad))
    for digest in (None, sha({**good, 'commit': 'def456'})):  # no checksum, or the list changed
        with pytest.raises(ValueError):
            delta.fetch_manifest('https://x/files.json', op(good), digest=digest)


def test_mac_update_also_replaces_the_bundle_icon_and_name(installed, tmp_path):
    """The launcher only copies Resources/app: an in-place update brings the bundle's own icon, launcher and
    Info.plist too, and tells macOS (Launch Services, the Dock) to read the bundle again."""
    import plistlib
    app, new = installed
    _tree(new, {'packaging/mac/newsreel.icns': 'new icon', 'packaging/mac/launcher.sh': '#!/bin/bash\n# new\n'})
    names = [*NEW, 'packaging/mac/newsreel.icns', 'packaging/mac/launcher.sh']
    contents = tmp_path / 'newsreel.app' / 'Contents'
    bundle = _tree(contents / 'Resources' / 'app', OLD)
    (bundle / 'VERSION').write_text('0.3.4\n')
    _tree(contents, {'Resources/newsreel.icns': 'old green icon', 'MacOS/newsreel': '#!/bin/bash\n# old\n'})
    (contents / 'Info.plist').write_bytes(plistlib.dumps({'CFBundleName': 'newsreel', 'CFBundleVersion': '0.3.4', 'Other': 1}))
    m = _manifest(new, names)
    calls = []
    p = delta.plan(m, app, bundle=bundle, installer=lambda _r: None)
    delta.apply(m, p, app, bundle=bundle, opener=_raw_opener(new, []), installer=lambda _r: None,
                run=lambda cmd, **_k: calls.append(cmd))
    assert (contents / 'Resources' / 'newsreel.icns').read_text() == 'new icon'
    assert (contents / 'MacOS' / 'newsreel').read_text().endswith('# new\n')
    info = plistlib.loads((contents / 'Info.plist').read_bytes())
    assert info['CFBundleName'] == info['CFBundleDisplayName'] == 'Newsreel' and info['CFBundleVersion'] == '0.4.0'
    assert info['Other'] == 1  # keys the app did not write are kept
    assert any(c[0].endswith('lsregister') and c[1] == '-f' for c in calls) and ['killall', 'Dock'] in calls
    import os
    insensitive = (tmp_path / 'NEWSREEL.APP').exists()  # macOS and Windows disks: renamed; Linux: left as it was
    assert ('Newsreel.app' in os.listdir(tmp_path)) == insensitive
    calls.clear()
    assert delta.mac_refresh(app, bundle, '0.4.0', run=lambda cmd, **_k: calls.append(cmd)) == [] and calls == []


def test_the_installer_and_an_update_write_the_same_info_plist():
    info = delta.mac_info_plist('0.4.0.post3+gabc')
    assert info['CFBundleName'] == 'Newsreel' and info['CFBundleShortVersionString'] == '0.4.0.post3'
    from pathlib import Path
    src = (Path(__file__).resolve().parent.parent / 'packaging' / 'build_installers.py').read_text(encoding='utf-8')
    assert 'mac_info_plist(ver)' in src and "'Newsreel.app'" in src


def _deps_changed(app, new):
    (new / 'pyproject.toml').write_text('[p]\nnew = 1\n')
    m = _manifest(new, list(NEW))
    return m, delta.plan(m, app, installer=lambda _r: ['uv', 'pip', 'install'])


def test_a_failed_package_step_undoes_the_whole_update(installed):  # #202
    app, new = installed
    m, p = _deps_changed(app, new)
    runs = []

    def run(cmd, **kw):
        runs.append((kw['env']['SETUPTOOLS_SCM_PRETEND_VERSION'], (app / 'pyproject.toml').read_text()))
        return types.SimpleNamespace(returncode=1 if len(runs) == 1 else 0, stderr='no network', stdout='')
    with pytest.raises(OSError, match='undone'):
        delta.apply(m, p, app, opener=_raw_opener(new, []), installer=lambda _r: ['uv', 'pip', 'install'], run=run)
    for n, text in OLD.items():  # every file as it was, the new one gone, VERSION and the file list untouched
        assert (app / n).read_text() == text
    assert not (app / 'newsreel/c.py').exists()
    assert (app / 'VERSION').read_text() == '0.3.4\n' and json.loads((app / delta.FILES).read_text())['version'] == '0.3.4'
    # new packages tried (the locked ones failed), then the old ones put back: the lock, then newsreel itself
    assert runs == [('0.4.0', '[p]\nnew = 1\n'), ('0.3.4', '[p]\n'), ('0.3.4', '[p]\n')]
    assert not (app / delta.PENDING).exists()
    again = delta.plan(m, app, installer=lambda _r: ['uv', 'pip', 'install'])  # the next check offers the same update
    assert again['ok'] and again['deps'] and 'pyproject.toml' in again['fetch']


def test_an_update_that_died_midway_runs_the_package_step_again(installed):  # #202
    app, new = installed
    m = _manifest(new, list(NEW))
    p = delta.plan(m, app, installer=lambda _r: None)
    delta.apply(m, p, app, opener=_raw_opener(new, []), installer=lambda _r: None)
    (app / 'VERSION').write_text('0.3.4\n')
    (app / delta.PENDING).write_text('{"version": "0.4.0"}')  # the files went in, then the app stopped
    p = delta.plan(m, app, installer=lambda _r: ['uv', 'pip', 'install'])
    assert p['ok'] and p['fetch'] == [] and p['deps']
    runs = []
    delta.apply(m, p, app, opener=_raw_opener(new, []), installer=lambda _r: ['uv', 'pip', 'install'],
                run=lambda cmd, **kw: runs.append(cmd) or types.SimpleNamespace(returncode=0, stderr='', stdout=''))
    assert runs and (app / 'VERSION').read_text() == '0.4.0\n' and not (app / delta.PENDING).exists()


def test_version_is_written_only_after_the_packages(installed):  # #202
    app, new = installed
    m, p = _deps_changed(app, new)
    seen = []

    def run(cmd, **kw):
        seen.append((app / 'VERSION').read_text())
        return types.SimpleNamespace(returncode=0, stderr='', stdout='')
    delta.apply(m, p, app, opener=_raw_opener(new, []), installer=lambda _r: ['uv', 'pip', 'install'], run=run)
    assert seen == ['0.3.4\n', '0.3.4\n'] and (app / 'VERSION').read_text() == '0.4.0\n'  # the lock, then newsreel
