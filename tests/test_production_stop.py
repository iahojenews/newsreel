"""A stop belongs to the step that stopped: later steps clear it, and a run finished later is not shown as stopped."""
import json

from newsreel import appcore, make, util


def test_a_later_step_clears_the_stop(tmp_path, monkeypatch):
    f = tmp_path / 'production.json'
    monkeypatch.setattr(make, 'progress_file', lambda: f)
    monkeypatch.setattr('newsreel.ledger.start', lambda *_: None)
    monkeypatch.setattr('newsreel.ledger.stage', lambda *_: None)
    make.progress('voice', 'Stopped', ok=False, stop='voice', detail='0, 3')
    make.progress('render', 'Done', done=True, ok=True)
    p = json.loads(f.read_text(encoding='utf-8'))
    assert 'stop' not in p and p['ok'] is True and p['detail'] == ''


def test_finished_by_a_later_run_is_done(tmp_path, monkeypatch):
    monkeypatch.setattr(appcore, 'data_dir', lambda: tmp_path)
    job = {'action': 'first-episode', 'state': 'failed', 'started': 100.0, 'ended': 200.0, 'output': ''}
    monkeypatch.setattr(appcore, '_jobs', lambda: [job])
    util.write(tmp_path / 'production.json', {'stage': 'render', 'step': 'Done', 'started': 100.0, 'updated': 900.0,
                                              'done': True, 'ok': True, 'stop': 'voice'})
    prod = appcore.production_state()
    assert prod['job']['state'] == 'done' and prod['stop'] is None
    assert all(s['state'] == 'done' for s in prod['stages'])


def test_the_example_channel_uses_the_model_voice():
    from newsreel import config_model as cm
    assert cm.defaults()['voice']['reference_wav'] == ''
