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


def _opener(tag):
    def op(req, timeout=10):
        return io.BytesIO(json.dumps({'tag_name': tag}).encode())
    return op


def _fail(req, timeout=10):
    raise OSError('offline')


def test_check_update_states(tmp_path, monkeypatch):
    monkeypatch.setattr(desktop, 'data_dir', lambda: tmp_path)
    monkeypatch.setattr(desktop, 'version', lambda: '0.2.1.post79+gabc')
    assert desktop.check_update(force=True, opener=_opener('v0.3.0'), now=lambda: 100)['state'] == 'new'
    assert desktop.check_update(force=True, opener=_opener('v0.2.1'), now=lambda: 200)['state'] == 'current'
    # within a day the saved answer is used; the button (force) asks again
    assert desktop.check_update(opener=_fail, now=lambda: 300)['state'] == 'current'
    assert desktop.check_update(force=True, opener=_fail, now=lambda: 300)['state'] == 'error'
    assert desktop.newer_release(opener=_fail, now=lambda: 400) is None


def test_desktop_lang():
    assert desktop.desktop_lang(['pt_BR.UTF-8']) == 'pt-BR'
    assert desktop.desktop_lang(['Portuguese_Brazil']) == 'pt-BR'
    assert desktop.desktop_lang(['en-US', '']) == 'en'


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
