"""The installed HyperFrames must be the one engine/package.json pins (an app update leaves node_modules behind)."""
import json

from newsreel import util


def _engine(tmp_path, monkeypatch, pinned, installed):
    eng = tmp_path / 'engine'
    (eng / 'node_modules' / 'hyperframes').mkdir(parents=True)
    (eng / 'package.json').write_text(json.dumps({'dependencies': {'hyperframes': pinned}}), encoding='utf-8')
    if installed:
        (eng / 'node_modules' / 'hyperframes' / 'package.json').write_text(json.dumps({'version': installed}), encoding='utf-8')
    monkeypatch.setattr(util, 'ENGINE', eng)


def test_current_when_installed_matches_the_pin(tmp_path, monkeypatch):
    _engine(tmp_path, monkeypatch, '0.10.49', '0.10.49')
    assert util.engine_versions() == ('0.10.49', '0.10.49')
    assert util.engine_current()


def test_stale_after_an_update_replaced_package_json_only(tmp_path, monkeypatch):
    _engine(tmp_path, monkeypatch, '0.10.49', '0.10.23')
    assert not util.engine_current()


def test_missing_install_is_not_current(tmp_path, monkeypatch):
    _engine(tmp_path, monkeypatch, '0.10.49', None)
    assert util.engine_versions() == ('0.10.49', None)
    assert not util.engine_current()


def test_the_pin_is_exact_and_both_copies_agree():
    root = util.ROOT
    a = json.loads((root / 'engine' / 'package.json').read_text(encoding='utf-8'))
    b = json.loads((root / 'newsreel' / 'engine' / 'package.json').read_text(encoding='utf-8'))
    assert a == b
    assert a['dependencies']['hyperframes'].replace('.', '').isdigit()  # no ^ or ~: the version stays pinned
