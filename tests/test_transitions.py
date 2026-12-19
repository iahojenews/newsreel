"""Cuts with meaning (#186): the transition planner, shared elements, the chapter card, direction continuity and the
sound and edit-check sides of it."""
import re

import pytest

from newsreel import camera
from newsreel import check_edit as ce
from newsreel import i18n, scenes, sound
from newsreel import transitions as tx

HD = dict(width=900, lines=2, base=72)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    # CI has no icon sets (engine/node_modules): the drawing of an icon is not what these tests check
    monkeypatch.setattr(scenes.ml, 'icon', lambda name, size=64, color='currentColor': '<svg></svg>')
    i18n.use('en')
    yield
    scenes.USED.clear(); sound.CUES.clear()


def counter(t, to='1,306'):
    return dict(type='counter', t=t, marks=[t + .8], beat_marks=[], title='Stars', icon='lucide:github', name='repo', to=to, label='stars')


def towers(t, first='1306'):
    return dict(type='towers', t=t, marks=[t + .5, t + 1.0], beat_marks=[], title='Compare',
                items=[{'value': first, 'label': 'A', 'icon': 'lucide:box'}, {'value': '900', 'label': 'B', 'icon': 'lucide:box'}])


def varied(n, step=4.0):
    kinds = [dict(type='terminal', lines=[{'text': 'x'}], name='a'), dict(type='quote', text='a b c'),
             dict(type='switches', items=[{'icon': 'lucide:wifi', 'label': 'x'}]), dict(type='flow', items=[{'icon': 'lucide:cpu', 'label': 'y'}])]
    return [dict(kinds[i % len(kinds)], t=i * step, marks=[i * step + .5], beat_marks=[], title=f'S{i}') for i in range(n)]


# ---------- the plan ----------
def test_a_counter_followed_by_towers_on_the_same_number_is_a_match():
    sc = [counter(0.0), towers(4.0)]
    assert tx.shared(sc[0], sc[1]) == 'number:1306'
    assert scenes.plan_transitions(sc) == ['match'] and sc[1]['_match'] == 'number:1306'


def test_shared_icon_media_and_subject_and_what_is_not_shared():
    a = dict(type='device', icon='simple-icons:whatsapp', items=[]); b = dict(type='phones', items=[{'icon': 'simple-icons:whatsapp'}])
    assert tx.shared(a, b) == 'icon:simple-icons:whatsapp'
    assert tx.shared(dict(type='photo', image='images/a.jpg'), dict(type='device', src='assets/photos/a.jpg')) == 'media:a.jpg'
    assert tx.shared(dict(type='hero', subject='openai', icon='lucide:x'), dict(type='hero', subject='openai')) == 'subject:openai'
    assert tx.shared(dict(type='x', icon='lucide:star', to='3'), dict(type='y', icon='lucide:star', value='3')) is None  # neutral, single digit
    assert tx.shared(dict(type='x', to='80 thousand'), dict(type='y', value='80')) is None  # 80 thousand is not 80
    assert tx.shared(dict(type='x', to='45%'), dict(type='y', value='45 %')) == 'number:45%'


@pytest.mark.parametrize('n', [4, 6, 9, 14, 25])
def test_no_kind_over_40_percent_nor_three_in_a_row(n):
    sc = varied(n)
    for k in range(0, n, 5):  # a burst of short shots, and a few shared numbers
        if k + 3 < n:
            for j in (1, 2, 3):
                sc[k + j]['t'] = sc[k]['t'] + j * 1.2
    sc.sort(key=lambda s: s['t'])
    kinds = scenes.plan_transitions(sc, speech=sc[-1]['t'] + 4, camera=False)
    assert len(kinds) == n - 1 and set(kinds) <= set(tx.KINDS)
    assert max(kinds.count(k) for k in kinds) <= tx.cap_of(n - 1)
    assert not any(a == b == c for a, b, c in zip(kinds, kinds[1:], kinds[2:]))
    assert tx.problems(sc) == []


def test_hard_cuts_cluster_in_bursts():
    sc = varied(12)
    for j in range(1, 5):  # scenes 4..7 are 1 s long
        sc[3 + j]['t'] = sc[3]['t'] + j * 1.0
    for j in range(8, 12):
        sc[j]['t'] = sc[7]['t'] + (j - 7) * 4.0
    kinds = scenes.plan_transitions(sc, speech=sc[-1]['t'] + 4)
    cuts = [i + 1 for i, k in enumerate(kinds) if k == 'cut']
    assert cuts and all(3 <= i <= 8 for i in cuts)  # only around the short shots


def test_a_story_change_is_a_chapter_and_a_scene_can_ask_for_a_kind():
    sc = varied(6)
    sc[3]['cut'] = True; sc[2]['transition'] = 'morph'
    kinds = scenes.plan_transitions(sc)
    assert kinds[2] == 'chapter' and kinds[1] == 'morph'
    sc[4]['transition'] = 'chapter'  # only a story change is a chapter
    assert scenes.plan_transitions(sc)[3] != 'chapter'


def test_three_shared_elements_in_a_row_do_not_make_three_matches():
    sc = [counter(0.0), towers(4.0), counter(8.0), towers(12.0), counter(16.0), towers(20.0)]
    kinds = scenes.plan_transitions(sc)
    assert kinds.count('match') == tx.cap_of(5) and not any(a == b == c for a, b, c in zip(kinds, kinds[1:], kinds[2:]))
    assert all(k in ('match', 'morph') for k in kinds[:4])  # a shared element the cap refuses still morphs


# ---------- the HTML ----------
def test_tags_are_in_the_html_and_the_rect_is_found():
    js = scenes.Js()
    html = tx.tag_html(scenes.towers('s1', towers(1.0), 1.0, 5.0, js))
    assert 'data-el="number:1306"' in html and 'data-el="icon:lucide:box"' in html
    rect, look = tx.locate(html, 'number:1306')
    assert rect and 0 <= rect[0] < scenes.BW and 0 <= rect[1] < scenes.BH and look['font']
    assert tx.locate(html, 'number:777') == (None, None)
    media = tx.tag_html('<div class="card" style="left:10px;top:20px;width:300px;height:200px"><img class="pim" id="x" src="assets/photos/a.jpg"></div>')
    assert 'data-el="media:a.jpg"' in media and tx.locate(media, 'media:a.jpg')[0] == (10, 20, 300, 200)


def test_stage_carries_the_shared_number_across_the_cut():
    sc = [counter(0.0), towers(4.0)]
    js = scenes.Js(); _body, heads = scenes.stage(js, sc, 8.0, HD, 'short')
    code = ''.join(js)
    assert 'class="tx" id="tx1"' in heads
    assert "#s0 [data-el='number:1306']\",{visibility:\"hidden\"}" in code and "#s1 [data-el='number:1306']\",{visibility:\"visible\"}" in code
    assert re.search(r'tl\.fromTo\("#tx1",\{"x": 0, "y": 0, "scale": 1', code)
    assert any(r[0] == 'match' for r in js.used)


def test_direction_continuity_the_entrance_moves_the_way_the_exit_went():
    sc = varied(3); sc[1]['transition'] = 'match'; sc[2]['transition'] = 'match'
    for s in sc:
        s['layout'] = None
    sc[0]['layout'], sc[1]['layout'], sc[2]['layout'] = 'right', 'left', 'center'
    js = scenes.Js(); scenes.stage(js, sc, 12.0, HD, 'episode')
    d = sc[1]['_dir']
    assert d == -1  # the object moves from the right of the frame to the left
    code = ''.join(js)
    ex = re.search(r'tl\.to\("#s0",\{\.\.\.\{[^}]*"x": (-?\d+)', code)
    en = re.search(r'tl\.fromTo\("#s1",\{[^}]*"x": (-?\d+)', code)
    assert ex and en and int(ex.group(1)) * d > 0 and int(en.group(1)) * d < 0  # out goes left, in comes from the right moving left


@pytest.mark.parametrize('n', [9, 25])
def test_with_the_camera_most_free_changes_are_camera_moves(n):
    sc = varied(n)
    kinds = scenes.plan_transitions(sc, speech=sc[-1]['t'] + 4, camera=True)
    other = [k for k in kinds if k != 'move']
    assert kinds.count('move') > max(other.count(k) for k in set(other)) if other else kinds
    assert all(other.count(k) <= tx.cap_of(n - 1) for k in set(other))
    camera.plan(sc, 'short')  # the camera turns each move into one of its moves, never the same twice in a row
    named = [s['transition'] for s in sc[1:]]
    assert 'move' not in named and all(a != b for a, b in zip(named, named[1:]) if a in camera.MOVES)


def test_a_hard_cut_has_no_animation_and_the_other_kinds_draw_theirs():
    sc = varied(6)
    for s, k in zip(sc[1:], ('cut', 'morph', 'wipe-by-object', 'move', 'cut')):
        s['transition'] = k; s['_asked'] = k
    js = scenes.Js(); scenes.stage(js, sc, 26.0, HD, 'short')
    code = ''.join(js)
    assert 'tl.set("#s0",{autoAlpha:0},4.000)' in code and not re.search(r'tl\.fromTo\("#s1",[^;]*\},3\.98\d\);', code)
    assert 'round 420px' in code  # morph
    assert 'inset(0% 0% 0% 100%)' in code or 'inset(0% 100% 0% 0%)' in code  # the object's wipe reveals the next scene
    assert sc[4]['_move'] in camera.MOVES and sc[4]['transition'] == sc[4]['_move'] and 'tl.to("#world"' in code  # the camera travels


def test_move_is_the_camera_or_a_pan_when_the_camera_is_off():
    sc = varied(2); sc[1]['transition'] = 'move'; sc[1]['_asked'] = 'move'
    rig = camera.Rig('short', 'full'); rig.on = False
    js = scenes.Js(); scenes.stage(js, sc, 8.0, HD, 'short', rig=rig)
    assert sc[1]['_camera'] == 'motion' and re.search(r'tl\.to\("#s0",\{\.\.\.\{"x": -?1100', ''.join(js))
    sc = varied(2); sc[1]['transition'] = 'move'; sc[1]['_asked'] = 'move'
    js = scenes.Js(); scenes.stage(js, sc, 8.0, HD, 'short', rig=camera.Rig('short', 'full'))
    assert sc[1]['_move'] in camera.MOVES and sc[1]['transition'] == sc[1]['_move'] and 'tl.to("#world"' in ''.join(js)


def test_the_chapter_card_names_the_story_and_lasts_about_a_second():
    sc = varied(3); sc[2]['cut'] = True; sc[2]['_chapter'] = {'n': 2, 'total': 3, 'label': 'Gemini goes wide'}
    js = scenes.Js(); _b, heads = scenes.stage(js, sc, 14.0, HD, 'episode')
    assert sc[2]['transition'] == 'chapter' and '2 of 3' in heads and 'Gemini goes wide' in heads
    code = ''.join(js)
    on = float(re.search(r'tl\.set\("#chap2",\{autoAlpha:1\},([\d.]+)\)', code).group(1))
    off = float(re.search(r'tl\.set\("#chap2",\{autoAlpha:0\},([\d.]+)\)', code).group(1))
    assert .8 <= off - on <= 1.2 and on < sc[2]['t'] < off
    assert '"--story":' in code
    i18n.use('pt-BR')
    assert i18n.label('story_of', n=2, total=3) == '2 de 3'


def test_chapter_labels_come_from_the_stories():
    assert tx.label_of({'label': 'Price cut'}) == 'Price cut'
    assert tx.label_of({'title': 'OpenAI cuts the price of its model by 80%'}) == 'OpenAI cuts the price'
    assert tx.label_of({'title': 'Google opens the doors'}) == 'Google opens the doors'
    turns = [{'id': 'a', 'story_ids': ['x'], 'scenes': [1]}, {'id': 'b', 'story_ids': ['y'], 'scenes': [1]}, {'id': 'c', 'story_ids': ['z'], 'scenes': [1]}]
    sc = [dict(t=0.0, title='A'), dict(t=4.0, title='B', cut=True, _chapter={'key': ('y',)})]
    scenes._chapters(sc, turns, {'stories': [{'id': 'y', 'title': 'Gemini reaches every user today'}]}, None, 'episode')
    assert sc[1]['_chapter'] == {'key': ('y',), 'n': 2, 'total': 3, 'label': 'Gemini reaches every user'}


# ---------- sound and the edit check ----------
def test_each_kind_has_its_own_sound_and_the_log_names_every_change():
    sc = varied(5)
    for s, k in zip(sc[1:], ('cut', 'match', 'chapter', 'morph')):
        s['transition'] = k
    sc[3]['cut'] = True
    log = sound.plan(sc, scenes.SOUND, set(), gain=.2)
    tr = {e['transition']: e['family'] for e in log if e.get('transition')}
    assert 'cut' not in tr and tr['match'] == 'shimmer' and tr['chapter'] == 'sub-drop' and tr['morph'] == 'paper'
    ent = tx.sound_entries(sc)
    assert [e['transition'] for e in ent] == ['cut', 'match', 'chapter', 'morph'] and all(e['sound'] is None for e in ent)
    assert ce.effect_repetition(ent)['effects'] == 0  # the markers are not effects


def test_hard_cuts_snap_to_the_beat():
    sc = [dict(t=0.0, marks=[.5]), dict(t=4.03, marks=[4.5], transition='cut'), dict(t=8.03, marks=[8.5], transition='move')]
    sound.snap_cuts(sc, {'beat': .5, 'offset': 0.0})
    assert sc[1]['t'] == 4.0 and sc[2]['t'] == 8.03  # a hard cut lands on the beat; a camera move keeps its word


def test_the_edit_check_fails_three_of_a_kind_in_a_row_and_40_percent():
    assert ce.DEFAULTS['transition_cap'] == tx.CAP and ce.DEFAULTS['transition_run'] == tx.RUN + 1
    S = ce.settings('episode', {'transition_cap': tx.CAP, 'transition_run': 3})
    shots = [{'type': f'k{i}', 'start': i * 4.0, 'end': i * 4.0 + 4, 'length': 4.0, 'entrance': 'x' if i % 2 else 'y',
              'transition': None if i == 0 else t, 'words': 1} for i, t in enumerate([None, 'cut', 'move', 'move', 'move', 'match', 'morph', 'cut', 'match'])]
    msgs = [p['message'] for p in ce.variety_problems(shots, S)]
    assert any('"move" 3 times in a row' in m for m in msgs)
    shots[3]['transition'] = 'cut'
    assert not any('times in a row' in m for m in ce.variety_problems(shots, S))
