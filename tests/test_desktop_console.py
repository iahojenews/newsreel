"""The Windows shortcut runs pythonw.exe: no console, so sys.stdout and sys.stderr are None."""
from types import SimpleNamespace

from newsreel import desktop


def test_no_console_goes_to_log(tmp_path, monkeypatch):
    monkeypatch.setattr(desktop, 'data_dir', lambda: tmp_path)
    fake = SimpleNamespace(stdout=None, stderr=None)
    log = desktop.console_or_log(fake)
    try:
        assert fake.stdout is log and fake.stderr is log
        assert fake.stdout.isatty() is False  # what uvicorn's formatter calls
        print('hello', file=fake.stderr, flush=True)
        assert 'hello' in (tmp_path / 'desktop.log').read_text(encoding='utf-8')
    finally:
        log.close()


def test_console_left_alone(tmp_path, monkeypatch):
    monkeypatch.setattr(desktop, 'data_dir', lambda: tmp_path)
    out, err = object(), object()
    fake = SimpleNamespace(stdout=out, stderr=err)
    assert desktop.console_or_log(fake) is None
    assert fake.stdout is out and fake.stderr is err
    assert not (tmp_path / 'desktop.log').exists()
