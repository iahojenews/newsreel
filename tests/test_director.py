"""The shot list (#183): a subject per story, more than one shot per long turn, shot sizes, the new variety rules and
the coherence check. Measured on the real example Short (examples/openui: its script and its aligned voice)."""
import copy
import json
import statistics
from pathlib import Path

import pytest

from newsreel import director, i18n, make, scenes, scenes_hero

ROOT = Path(__file__).resolve().parents[1]
OPENUI = ROOT / 'examples' / 'openui'


@pytest.fixture(autouse=True)
def _no_icon_sets(monkeypatch):
    # CI has no icon sets installed (engine/node_modules): the drawing of an icon is not what these tests check.
    monkeypatch.setattr(scenes.ml, 'icon', lambda name, size=64, color='currentColor': f'<svg data-icon="{name}"></svg>')
    monkeypatch.setattr(scenes, '_iconset', lambda prefix: {'icons': {'github': {}}, 'width': 24, 'height': 24})


def _copy(tmp_path, fmt='short'):
    dst = tmp_path / 'openui'
    import shutil
    shutil.copytree(OPENUI, dst)
    unit = dst / 'shorts' / 'github' / 'short.json'
    if fmt == 'episode':  # the same script and voice, read as an episode
        d = json.loads(unit.read_text(encoding='utf-8'))
        d['format'] = 'episode'
        ep = json.loads((dst / 'episode.json').read_text(encoding='utf-8'))
        d['stories'], d['sources'] = ep['stories'], ep['sources']
        unit.write_text(json.dumps(d, ensure_ascii=False), encoding='utf-8')
    return unit


def _aligned(unit):
    return json.loads((unit.parent / 'audio' / 'captions-aligned.json').read_text(encoding='utf-8'))


def _lengths(shots, opening=director.OPENING):
    head = [s['end'] - s['start'] for s in shots if s['start'] < opening]
    body = [s['end'] - s['start'] for s in shots if s['start'] >= opening]
    return statistics.median(head), statistics.median(body)


def test_the_story_subject_is_the_repository_and_its_number(tmp_path):
    plan = director.build_plan(_copy(tmp_path))
    sub = plan['subjects']['openui']
    assert sub['kind'] == 'repo' and sub['name'] == 'OpenUI' and sub['repo'] == 'thesysdev/openui'
    assert sub['value'] == '1.300' and sub['icon'] == 'simple-icons:github'


def test_a_photo_makes_the_subject_media():
    sub = director.subject({'id': 'a', 'title': 'Samsung lança o Galaxy S26', 'photo': {'file': 'images/a.jpg', 'credit': 'Samsung'}},
                           ['A Samsung lançou o Galaxy S26 hoje.', 'O Galaxy S26 custa 7.999 reais.'])
    assert sub['kind'] == 'media' and sub['image'] == 'images/a.jpg' and sub['name'] == 'Galaxy S26' and sub['value'] == '7.999'
    sc = director.hero_scene(sub, 'close', 'x', said='Outra frase sem número.')
    assert 'value' not in sc and sc['image'] == 'images/a.jpg'  # the number only under a sentence that says it


@pytest.mark.parametrize('fmt', ['short', 'episode'])
def test_long_turns_get_more_than_one_shot_and_shots_are_short(tmp_path, fmt):
    unit = _copy(tmp_path, fmt)
    plan = director.build_plan(unit)
    shots = plan['shots']
    d = json.loads(unit.read_text(encoding='utf-8'))
    for t in d['script_turns']:
        if t['duration'] > 5:
            assert sum(1 for s in shots if s['turn'] == t['id']) >= 2, t['id']
    head, body = _lengths(shots)
    assert head < 2.5 and body < 4.0, (head, body)
    assert {s['size'] for s in shots} >= {'wide', 'medium', 'close'}
    assert set(s['size'] for s in shots) <= set(director.SIZES) and set(s['mode'] for s in shots) <= set(director.MODES)
    assert director.build_plan(unit)['shots'] == shots  # a function of the script and the voice
    assert director.variety([_row(s['start'], s['kind'], s['size'], s['story']) for s in shots]) == []


def test_each_story_shows_its_subject_in_half_its_shots(tmp_path):
    plan = director.build_plan(_copy(tmp_path))
    mine = [s for s in plan['shots'] if s['story'] == 'openui']
    assert sum(1 for s in mine if s['subject']) >= len(mine) / 2
    assert director.coherence(plan) == []
    bad = copy.deepcopy(plan)
    for s in bad['shots']:
        s['subject'] = None
    assert any('show its subject' in p for p in director.coherence(bad))


def test_every_shot_starts_on_a_spoken_word(tmp_path):
    unit = _copy(tmp_path)
    plan = director.build_plan(unit)
    aligned = _aligned(unit)
    d = json.loads(unit.read_text(encoding='utf-8'))
    turns = {t['id']: t for t in d['script_turns']}
    for s in plan['shots']:
        if s['from_word']:
            words = [w for c in aligned if c['turn_id'] == s['turn'] for w in c['words']]
            assert abs(scenes.find(words, s['from_word'], turns[s['turn']]['start'], s['id']) - s['start']) < .02, s


def test_the_build_follows_the_shot_list(tmp_path):
    unit = _copy(tmp_path)
    shotlist = make.direct(unit)
    assert (unit.parent / 'video' / 'shots.json').exists() and shotlist['problems'] == []
    d = json.loads(unit.read_text(encoding='utf-8'))
    turns = director.apply(d['script_turns'], director.load(unit))
    aligned = _aligned(unit)
    got = [sc for t in turns if t.get('scenes') for sc in scenes.resolve(dict(lines=[t]), [t], aligned, zero_first=False)]
    starting = [s for s in shotlist['shots'] if not s.get('reframe')]
    assert [g['type'] for g in got] == [s['kind'] for s in starting]
    assert [g['size'] for g in got] == [s['size'] for s in starting]
    assert all(abs(g['t'] - s['start']) < .02 for g, s in zip(got, starting) if s['from_word'])
    for g in got:  # every action of a scene still falls inside its own shot
        assert all(m >= g['t'] - .01 for m in g['marks'])
    assert sum(len(t.get('reframes') or []) for t in turns) == sum(1 for s in shotlist['shots'] if s.get('reframe'))


def test_an_old_script_without_a_shot_list_is_unchanged(tmp_path):
    unit = _copy(tmp_path)
    d = json.loads(unit.read_text(encoding='utf-8'))
    assert director.load(unit) is None
    assert director.apply(d['script_turns'], None) == d['script_turns']


def test_an_edited_list_is_kept_and_a_changed_script_asks_again(tmp_path):
    unit = _copy(tmp_path)
    plan = make.direct(unit)
    f = unit.parent / 'video' / 'shots.json'
    edited = json.loads(f.read_text(encoding='utf-8'))
    edited['shots'][0]['size'] = 'wide'
    f.write_text(json.dumps(edited), encoding='utf-8')
    assert make.direct(unit)['shots'][0]['size'] == 'wide'  # a person's edit stays
    assert make.direct(unit, force=True)['shots'][0]['size'] == plan['shots'][0]['size']
    d = json.loads(unit.read_text(encoding='utf-8'))
    d['script_turns'][0]['text'] += ' Mais.'
    unit.write_text(json.dumps(d, ensure_ascii=False), encoding='utf-8')
    with pytest.raises(SystemExit, match='shot list'):
        director.load(unit)


def _row(t, kind, size, story='a', layout='center'):
    return {'t': t, 'kind': kind, 'size': size, 'story': story, 'layout': layout}


def test_the_new_variety_rules():
    ok = [_row(0, 'counter', 'medium'), _row(2, 'hero', 'wide'), _row(4, 'device', 'medium'), _row(6, 'photo', 'media')]
    assert director.variety(ok) == []
    same_size = [_row(0, 'counter', 'medium'), _row(2, 'device', 'medium'), _row(4, 'flow', 'medium')]
    assert any('size medium' in p for p in director.variety(same_size))
    same_comp = [_row(0, 'device', 'medium'), _row(2, 'device', 'close'), _row(4, 'device', 'wide')]
    assert any('same composition' in p for p in director.variety(same_comp))
    two_modes = [_row(0, 'device', 'medium'), _row(2, 'flow', 'wide'), _row(4, 'counter', 'close'), _row(6, 'switches', 'medium')]
    assert any('visual mode' in p for p in director.variety(two_modes))
    # an edit of many kinds but one size and one mode fails: changing the object is not variety
    widgets = [_row(k, kind, 'medium') for k, kind in enumerate(('device', 'flow', 'switches', 'network'))]
    assert director.variety(widgets)


def test_the_plan_passes_its_own_variety_rules(tmp_path):
    plan = director.build_plan(_copy(tmp_path))
    rows = []
    for s in plan['shots']:
        rows.append(_row(s['start'], s['kind'], s['size'], s['story']))
    assert director.variety(rows) == []


def test_an_icon_must_match_its_label():
    assert director.icon_problems({'type': 'flow', 'items': [{'icon': 'simple-icons:apple', 'label': 'Google'}]})
    assert director.icon_problems({'type': 'flow', 'items': [{'icon': 'lucide:banknote', 'label': 'Nova lei'}]})
    assert not director.icon_problems({'type': 'flow', 'items': [{'icon': 'simple-icons:apple', 'label': 'Apple Store'},
                                                                 {'icon': 'lucide:banknote', 'label': 'Preço'},
                                                                 {'icon': 'lucide:star', 'label': 'Qualquer coisa'}]})


def test_a_metaphor_the_sentence_does_not_make_shows_the_subject():
    i18n.use('pt-BR')
    sub = director.subject({'id': 'a', 'title': 'OpenAI corta preço'}, ['A OpenAI cortou o preço.'])
    weigh = {'type': 'weigh', 'title': 'Preço', 'left': {'label': 'Antes'}, 'right': {'label': 'Agora'}, 'on': ['cortou', 'preço']}
    t = {'id': 't1', 'text': 'A OpenAI cortou o preço do modelo para todos hoje.', 'story_ids': ['a'], 'scenes': [weigh]}
    t0 = {'id': 't0', 'text': 'Abertura com a OpenAI.', 'story_ids': ['a'], 'scenes': [{'type': 'counter', 'title': 'OpenAI', 'to': '80%'}]}
    words = director.turn_words([t0, t], None)
    shots = director.plan([t0, t], {'a': sub}, words)
    assert 'weigh' not in [s['kind'] for s in shots] and any(s['kind'] == 'hero' for s in shots if s['turn'] == 't1')
    t['text'] = 'A OpenAI agora cobra menos que o Google, como uma balança que virou.'
    shots = director.plan([t0, t], {'a': sub}, director.turn_words([t0, t], None))
    assert 'weigh' in [s['kind'] for s in shots]


def test_the_writer_can_direct():
    sub = director.subject({'id': 'a', 'title': 'OpenUI'}, ['O OpenUI ganhou 1.300 estrelas.'])
    t0 = {'id': 't0', 'text': 'O OpenUI ganhou 1.300 estrelas num dia no GitHub ontem à noite, um recorde.', 'story_ids': ['a'],
          'scenes': [{'type': 'counter', 'title': 'x', 'to': '1.300', 'size': 'close'},
                     {'type': 'hero', 'title': 'x', 'size': 'full-type', 'at': 'GitHub'}]}
    shots = director.plan([t0], {'a': sub}, director.turn_words([t0], None))
    assert [(s['kind'], s['size']) for s in shots] == [('counter', 'close'), ('hero', 'full-type')]
    assert shots[1]['scene']['name'] == 'OpenUI' and shots[1]['subject'] == 'a'


@pytest.mark.parametrize('size', director.SIZES)
def test_the_hero_draws_every_size(size):
    js = scenes.Js()
    s = {'subject': 'a', 'name': 'OpenUI', 'icon': 'simple-icons:github', 'value': '1.300', 'size': size, 'marks': [1.0],
         'items': [{'label': 'Grátis'}], 'title': 'x'}
    html = scenes_hero.hero('s2', s, .5, 3.0, js)
    assert 'data-subject="a"' in html and js
    assert 'hero' in scenes.SCENES and 'hero' in scenes.SOUND


def test_sizes_and_reframes_are_cuts_on_the_timeline():
    js = scenes.Js()
    director.frame(js, {'type': 'device', 't': 4.0, 'size': 'wide', 'reframes': [(5.5, 'close')]}, 's3')
    code = ''.join(js)
    assert 'tl.set("#s3",{scale:0.76' in code and 'tl.set("#s3",{scale:1.3,transformOrigin:"50% 40%"},5.500)' in code
    js = scenes.Js()
    director.frame(js, {'type': 'hero', 't': 4.0, 'size': 'close'}, 's3')
    assert not js  # the hero draws its own sizes


def test_an_insert_keeps_the_shot_under_it():
    sc = [{'type': 'device', 'title': 'a', 't': 0.0, 'marks': [], 'layout': 'left'},
          {'type': 'hero', 'title': 'b', 't': 2.0, 'marks': [], 'size': 'insert'},
          {'type': 'flow', 'title': 'c', 't': 4.0, 'marks': []}]
    scenes.layouts(sc)
    assert sc[1]['layout'] == 'left' and sc[2]['layout'] != 'left'


def test_rows_and_stats():
    sc = [{'type': 'counter', 't': 0.0, 'size': 'medium', 'reframes': [(2.0, 'close')]}, {'type': 'hero', 't': 4.0, 'size': 'wide'}]
    rs = director.rows(sc)
    assert [(r['kind'], r['size']) for r in rs] == [('counter', 'medium'), ('counter', 'close'), ('hero', 'wide')]
    st = director.stats(rs, 20.0, opening=3)
    assert st['median_opening'] == 2.0 and st['median_body'] == 16.0 and st['shots'] == 3


def test_the_scene_timeline_carries_the_shot_traits():
    sc = [{'type': 'counter', 't': 0.0, 'size': 'medium', 'beat': 'show', '_story': 'a', 'shot': 't1.1', 'subject_shown': True,
           'reframes': [(2.0, 'close')]},
          {'type': 'hero', 't': 4.0, 'size': 'full-type', 'beat': 'detail', '_story': 'a', 'shot': 't2.1'},
          {'type': 'flow', 't': 6.0}]
    tl = [{'t': 0.0, 'end': 4.0, 'type': 'counter', 'transition': None}, {'t': 4.0, 'end': 6.0, 'type': 'hero', 'transition': 'push'},
          {'t': 6.0, 'end': 8.0, 'type': 'flow', 'transition': 'push'}, {'t': 8.0, 'end': 9.0, 'type': 'end', 'hold': True}]
    out = director.timeline(tl, sc)
    assert [(x['t'], x['type'], x.get('size'), x.get('transition')) for x in out] == [
        (0.0, 'counter', 'medium', None), (2.0, 'counter', 'close', 'reframe'), (4.0, 'hero', 'full-type', 'push'),
        (6.0, 'flow', 'medium', 'push'), (8.0, 'end', None, None)]
    assert out[0]['end'] == 2.0 and out[0]['subject'] and out[2]['mode'] == 'type' and out[2]['beat'] == 'detail'
    assert out[3]['beat'] is None and out[0]['hero_3d'] is False
