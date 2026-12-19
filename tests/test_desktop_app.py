"""The installed app's own pieces: no console windows, About and updates, its language, Claude Code lookup."""
import io
import json
import subprocess

from newsreel import desktop, serve, util, winproc


class FakePopen:
    def __init__(self, *args, **kwargs):
        self.kwargs = kwargs


def test_hide_consoles_adds_no_window_on_windows_only():
    cls = type('P', (FakePopen,), {})
    assert winproc.hide_consoles(os_name='posix', popen=cls) is False
    assert cls(['x']).kwargs == {}
    assert winproc.hide_consoles(os_name='nt', popen=cls) is True
    assert winproc.hide_consoles(os_name='nt', popen=cls) is True  # once
    flag = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000)
    assert cls(['x']).kwargs['creationflags'] == flag
    assert cls(['x'], creationflags=0x200).kwargs['creationflags'] == 0x200 | flag
    detached = getattr(subprocess, 'DETACHED_PROCESS', 0x08)
    assert cls(['x'], creationflags=detached).kwargs['creationflags'] == detached  # never combined


def _opener(*releases):
    def op(req, timeout=10):
        return io.BytesIO(json.dumps(list(releases)).encode())
    return op


GH = 'https://github.com/iahojenews/newsreel/releases/download'


def _rel(tag, asset_ver, pre=False):
    name = f'newsreel-{asset_ver}-windows-setup.exe'
    return {'tag_name': tag, 'prerelease': pre, 'html_url': f'https://x/{tag}',
            'assets': [{'name': name, 'browser_download_url': f'{GH}/{tag}/{name}', 'size': 1, 'digest': 'sha256:' + 'a' * 64}]}


def _fail(req, timeout=10):
    raise OSError('offline')


def test_check_update_states(tmp_path, monkeypatch):
    monkeypatch.setattr(desktop, 'data_dir', lambda: tmp_path)
    monkeypatch.setattr(desktop, 'version', lambda: '0.2.1.post79+gabc')
    u = desktop.check_update(force=True, opener=_opener(_rel('v0.3.0', '0.3.0')), now=lambda: 100, platform_key='nt')
    assert u['state'] == 'new' and u['url'].endswith('0.3.0-windows-setup.exe')
    assert desktop.check_update(force=True, opener=_opener(_rel('v0.2.1', '0.2.1')), now=lambda: 200, platform_key='nt')['state'] == 'current'
    # updates come from main: a beta build does not follow the pre-releases either
    u = desktop.check_update(force=True, opener=_opener(_rel('desktop-beta', '0.2.1.post81+gdef', pre=True)), now=lambda: 210, platform_key='nt')
    assert u['state'] == 'current'
    u = desktop.check_update(force=True, opener=_opener(_rel('v0.3.0', '0.3.0')), now=lambda: 220, platform_key='nt')
    # within a day the saved answer is used; the button (force) asks again
    assert desktop.check_update(opener=_fail, now=lambda: 300, platform_key='nt')['state'] == 'new'
    assert desktop.check_update(force=True, opener=_fail, now=lambda: 300)['state'] == 'error'


def test_released_build_ignores_prereleases(tmp_path, monkeypatch):
    monkeypatch.setattr(desktop, 'data_dir', lambda: tmp_path)
    monkeypatch.setattr(desktop, 'version', lambda: '0.2.1')
    u = desktop.check_update(force=True, opener=_opener(_rel('beta', '0.2.1.post90+gx', pre=True)), now=lambda: 1, platform_key='nt')
    assert u['state'] == 'current'


def test_versions_compare_with_post_numbers():
    assert desktop._num('0.2.1') < desktop._num('0.2.1.post80+g5c6de73') < desktop._num('0.2.1.post81+gx') < desktop._num('v0.3.0')


def test_desktop_lang():
    assert desktop.desktop_lang(['pt_BR.UTF-8']) == 'pt-BR'
    assert desktop.desktop_lang(['Portuguese_Brazil']) == 'pt-BR'
    assert desktop.desktop_lang(['en-US', '']) == 'en'


def test_desktop_lang_reads_macos_languages_without_lang(monkeypatch):
    """Opened from Finder there is no LANG: the language comes from macOS's AppleLanguages."""
    out = '(\n    "pt-BR",\n    "en-US"\n)\n'
    monkeypatch.setattr(subprocess, 'run', lambda *a, **k: subprocess.CompletedProcess(a, 0, out, ''))
    monkeypatch.delenv('LC_ALL', raising=False)
    monkeypatch.delenv('LANG', raising=False)
    monkeypatch.setattr(desktop.sys, 'platform', 'darwin')
    monkeypatch.setattr(desktop.os, 'name', 'posix')
    import locale
    monkeypatch.setattr(locale, 'getlocale', lambda *a: (None, None))
    assert desktop.mac_language() == 'pt-BR'
    assert desktop.desktop_lang() == 'pt-BR'
    out = '(\n    "en-US",\n    "pt-BR"\n)\n'
    assert desktop.desktop_lang() == 'en'


def test_mac_language_without_defaults(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError('defaults')
    monkeypatch.setattr(subprocess, 'run', boom)
    assert desktop.mac_language() == ''


def test_window_icon_only_on_windows():
    assert desktop.window_icon('posix') == {}


def test_brand_form_patch_palette_or_colors():
    from newsreel import onboard
    typed = {'color_primary': '#112233', 'color_background': '#000000', 'color_bad': 'nope', 'palette': 'night', 'palette_was': 'night',
             'fonts': 'modern', 'fonts_was': 'modern', 'font_display': 'Sora', 'font_body': 'Inter'}
    p = serve.brand_form_patch(typed)
    assert p['colors'] == {'primary': '#112233', 'background': '#000000'}  # invalid colors are dropped
    assert p['fonts'] == {'display': 'Sora', 'body': 'Inter'}
    p = serve.brand_form_patch({**typed, 'palette': 'ocean', 'fonts': 'technical'})
    assert p['colors'] == onboard.PALETTES['ocean'][1]
    assert p['fonts'] == {'display': 'Space Grotesk', 'body': 'Inter'}


def test_claude_exe_finds_the_desktop_apps_copy(tmp_path):
    exe = tmp_path / 'Local' / 'Claude-Data' / 'claude_x' / 'claude-code' / '2.1.0' / 'abc' / 'claude.exe'
    exe.parent.mkdir(parents=True); exe.write_text('')
    env = {'PATH': '', 'LOCALAPPDATA': str(tmp_path / 'Local'), 'APPDATA': str(tmp_path / 'Roaming')}
    assert util.claude_exe(home=tmp_path, env=env) == str(exe)
    exe.unlink()
    assert util.claude_exe(home=tmp_path, env=env) is None


def test_shortcut_app_id_only_on_windows_and_matches_the_script():
    from newsreel import desktop
    from newsreel.util import ROOT
    assert desktop.shortcut_app_id('posix') is False
    script = (ROOT / 'packaging' / 'windows' / 'set-appid.ps1').read_text(encoding='utf-8')
    assert f"$AppId = '{desktop.APP_ID}'" in script
    assert 'set-appid.ps1' in (ROOT / 'packaging' / 'windows' / 'install.ps1').read_text(encoding='utf-8')


def test_mac_bundle_refresh_runs_at_start_on_a_mac_only(monkeypatch, tmp_path):
    """The update to a version is run by the version before it, so each start finishes the bundle (icon, name),
    but only for the copy the bundle's launcher opened: a clone or staging folder never touches the installed app."""
    from newsreel import delta
    seen = []
    monkeypatch.setattr(delta, 'mac_refresh', lambda root, bundle, v: seen.append((root, bundle, v)) or ['newsreel.icns'])
    app, bundle = tmp_path / 'app', tmp_path / 'Newsreel.app' / 'Contents' / 'Resources' / 'app'
    for d in (app, bundle):
        d.mkdir(parents=True); (d / 'VERSION').write_text('0.4.0\n')
    monkeypatch.setattr(desktop, 'ROOT', app)
    assert desktop.mac_bundle_refresh('win32') == []
    monkeypatch.delenv('NEWSREEL_BUNDLE_APP', raising=False)
    assert desktop.mac_bundle_refresh('darwin') == [] and seen == []  # not opened by the bundle
    monkeypatch.setenv('NEWSREEL_BUNDLE_APP', str(bundle))
    (app / '.git').mkdir()
    assert desktop.mac_bundle_refresh('darwin') == [] and seen == []  # a clone
    (app / '.git').rmdir()
    assert desktop.mac_bundle_refresh('darwin') == ['newsreel.icns'] and seen == [(app, bundle, '0.4.0')]
    from newsreel.util import ROOT
    assert 'desktop.mac_bundle_refresh' in (ROOT / 'newsreel' / 'gui' / 'app.py').read_text(encoding='utf-8')


def test_an_update_comes_only_from_this_projects_releases_with_its_checksum(tmp_path, monkeypatch):
    import hashlib

    import pytest
    monkeypatch.setattr(desktop, 'data_dir', lambda: tmp_path)
    monkeypatch.setattr(desktop, 'version', lambda: '0.1.0')
    good = _rel('v0.3.0', '0.3.0')
    for bad_url in ('https://evil.example/newsreel-0.3.0-windows-setup.exe',
                    'https://github.com/someone/else/releases/download/v1/newsreel-0.3.0-windows-setup.exe'):
        r = {**good, 'assets': [{**good['assets'][0], 'browser_download_url': bad_url}]}
        assert desktop.check_update(force=True, opener=_opener(r), now=lambda: 1, platform_key='nt')['url'] is None
    no_digest = {**good, 'assets': [{k: v for k, v in good['assets'][0].items() if k != 'digest'}]}
    assert desktop.check_update(force=True, opener=_opener(no_digest), now=lambda: 2, platform_key='nt')['url'] is None
    saved = tmp_path / 'update-check.json'  # a saved answer changed on disk is checked again
    desktop.check_update(force=True, opener=_opener(good), now=lambda: 3, platform_key='nt')
    d = json.loads(saved.read_text()); d['url'] = 'https://evil.example/x.exe'; saved.write_text(json.dumps(d))
    assert desktop.check_update(opener=_fail, now=lambda: 4, platform_key='nt')['url'] is None

    body = b'installer bytes'
    url = f'{GH}/v0.3.0/newsreel-0.3.0-windows-setup.exe'
    op = lambda req, timeout=60: io.BytesIO(body)  # noqa: E731
    path = desktop.download_update(url, opener=op, digest='sha256:' + hashlib.sha256(body).hexdigest())
    assert path.read_bytes() == body and path.name == 'newsreel-setup.exe'
    for kw in ({'digest': 'sha256:' + 'b' * 64}, {'digest': None}):
        with pytest.raises(OSError):
            desktop.download_update(url, opener=op, **kw)
    with pytest.raises(OSError):
        desktop.download_update('https://evil.example/../../newsreel-x.exe', opener=op, digest='sha256:' + 'a' * 64)
