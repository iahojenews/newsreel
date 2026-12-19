"""The new edit checks follow who approves (#193): `auto` warns when the channel publishes without a person and stops
for a person otherwise, who fixes the edition or accepts it (`nr make --resume <unit> --accept-checks`)."""
import pytest

from newsreel import appcore, checks, cli, make, rhythm
from newsreel.util import read, write

MODES = ('auto', 'block', 'warn', 'off')


def _cfg(approve):
    return lambda k, d=None: approve if k == 'schedule.approve_before_publishing' else d


def test_auto_follows_the_approval_setting(monkeypatch):
    monkeypatch.setattr(checks, 'cfg', _cfg(None))  # default: a person approves each episode
    assert checks.gate('x', None, MODES) == 'block' and checks.gate('x', 'auto', MODES, stop='fail') == 'fail'
    monkeypatch.setattr(checks, 'cfg', _cfg(False))  # publishes on its own: only a warning
    assert checks.gate('x', 'auto', MODES) == 'warn'
    for v in ('block', 'warn', 'off'):  # an explicit value is kept either way
        assert checks.gate('x', v, MODES) == v
    with pytest.raises(SystemExit):
        checks.gate('x', 'strict', MODES)


def test_a_person_accepts_the_edition_and_a_short_inherits_it(tmp_path, monkeypatch):
    monkeypatch.setattr(checks, 'cfg', _cfg(True))
    ep = tmp_path / 'episode.json'; write(ep, {'format': 'episode', 'title': 'x'})
    short = tmp_path / 'shorts' / 's1' / 'short.json'; short.parent.mkdir(parents=True)
    write(short, {'format': 'short', 'parent': '../../episode.json'})
    assert checks.gate('x', 'auto', MODES, short) == 'block'
    make.accept_checks(ep, 'looked at the rhythm')
    assert read(ep)['review']['accepted_checks'] is True
    assert checks.gate('x', 'auto', MODES, ep) == 'warn' and checks.gate('x', 'auto', MODES, short) == 'warn'
    assert checks.gate('x', 'block', MODES, ep) == 'block'  # an explicit block stays a block


def test_rhythm_gate_stops_for_a_person_and_says_how_to_go_on(tmp_path, monkeypatch):
    unit = tmp_path / 'episode.json'; write(unit, {'format': 'episode'})
    monkeypatch.setattr(rhythm, 'check', lambda u: {'ok': False, 'problems': [{'message': 'the hook is slow'}], 'timeline': ''})
    monkeypatch.setattr(checks, 'cfg', _cfg(True))
    r = cli.rhythm_gate(unit)
    assert r['stop'] and '--accept-checks' in r['stop']
    make.accept_checks(unit)
    assert cli.rhythm_gate(unit)['stop'] is None
    monkeypatch.setattr(checks, 'cfg', _cfg(False))
    write(unit, {'format': 'episode'})
    assert cli.rhythm_gate(unit)['stop'] is None  # publishing without a person: listed, production goes on


def test_resume_carries_the_acceptance(monkeypatch):
    cmd = appcore.resume_cmd('episodes/x/episode.json', accept=True)
    assert cmd[-1] == '--accept-checks' and '--approve' not in cmd
    seen = []
    monkeypatch.setattr(make, 'resume', lambda u, p=False: seen.append(('resume', str(u))) or {'ok': True})
    monkeypatch.setattr(make, 'accept_checks', lambda u, note='': seen.append(('accept', str(u))))
    monkeypatch.setattr(make, 'progress_file', lambda: __import__('pathlib').Path('/nonexistent/progress.json'))
    assert make.main(['--resume', 'u.json', '--accept-checks']) == 0
    assert seen == [('accept', 'u.json'), ('resume', 'u.json')]
