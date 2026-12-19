"""The local model writes less: the accent pass names only the words to fix, and a short draft gets the missing turns
instead of a whole new script."""
import json

from newsreel import llm, make


def _unit(tmp_path, turns):
    unit = tmp_path / 'e' / 'episode.json'; unit.parent.mkdir()
    unit.write_text(json.dumps({'language': 'pt-BR', 'script_turns': turns, 'script_draft': {'script_turns': turns}}), encoding='utf-8')
    return unit


def test_accents_come_back_as_a_word_list(tmp_path, monkeypatch):
    unit = _unit(tmp_path, [{'id': 't1', 'text': 'Voce nao sabe.', 'voice_text': 'Voce nao sabe.'}])
    fixes = [{'id': 't1', 'word': 'Voce', 'fixed': 'você'}, {'id': 't1', 'word': 'nao', 'fixed': 'não'},
             {'id': 't1', 'word': 'sabe', 'fixed': 'sab'}]  # a lost letter is not an accent: refused
    monkeypatch.setattr(make, '_ask', lambda *a, **k: {'fixes': fixes})
    assert make.fix_accents(unit, None) == 2
    assert json.loads(unit.read_text(encoding='utf-8'))['script_turns'][0]['text'] == 'Você não sabe.'


def test_short_draft_gets_new_turns_in_place(tmp_path, monkeypatch):
    unit = _unit(tmp_path, [{'id': 't1', 'text': 'Um.'}, {'id': 't2', 'text': 'Dois.'}])
    monkeypatch.setattr(make.hybrid, '_fill', lambda p, d: ''); monkeypatch.setattr(make.hybrid, 'prompt', lambda n: '')
    new = [{'id': 'n1', 'after': 't1', 'text': 'Um e meio.'}, {'id': 'n2', 'after': 't1', 'text': 'Quase dois.'},
           {'id': 'n3', 'after': 'zz', 'text': 'Perdida.'}]
    monkeypatch.setattr(llm, 'chat', lambda *a, **k: {'data': {'turns': new}})
    assert make._add_turns(unit, None, 100)
    got = [t['text'] for t in json.loads(unit.read_text(encoding='utf-8'))['script_draft']['script_turns']]
    assert got == ['Um.', 'Um e meio.', 'Quase dois.', 'Dois.']


def test_spread_times_each_word_inside_the_turn():
    from newsreel import audio
    w = audio.spread('um dois três', 10.0, 13.0)
    assert [x['text'] for x in w] == ['um', 'dois', 'três'] and w[0]['start'] == 10.0 and abs(w[-1]['end'] - 13.0) < 1e-9


def test_scene_word_the_turn_no_longer_says_is_left_out():
    from newsreel import scenes
    turn = {'id': 't1', 'start': 0.0, 'scenes': [{'type': 'flow', 'on': ['agora', 'está']}]}
    aligned = [{'turn_id': 't1', 'words': [{'text': 'Ouça', 'start': 0.0}, {'text': 'agora.', 'start': 0.5}]}]
    got = scenes.resolve({'lines': [turn]}, [turn], aligned, zero_first=False)
    assert got[0]['marks'] == [0.5]


def test_app_made_edition_is_held_only_by_what_breaks_the_upload(tmp_path, monkeypatch):
    from newsreel import manifest
    errs = [{'code': 'qa_pending', 'message': 'Review pending'}, {'code': 'voice_check', 'message': 'failed'}]
    monkeypatch.setattr(manifest, 'load_unit', lambda p: ({'production_pending': []}, {}, p))
    v = manifest.publishable(tmp_path, lambda p, release: {'ok': False, 'errors': errs})
    assert not v['ok'] and [e['code'] for e in v['errors']] == ['voice_check'] and v['waived'] == ['qa_pending']
    monkeypatch.setattr(manifest, 'load_unit', lambda p: ({}, {}, p))  # not made by the app: the full check
    assert manifest.publishable(tmp_path, lambda p, release: {'ok': False, 'errors': errs})['errors'] == errs
