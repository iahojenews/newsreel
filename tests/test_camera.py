"""One continuous camera over a stage (newsreel/camera.py, issue #185): the plan of moves, the stage it writes, the
targets of the lens and the depth layers."""
import re

import pytest

from newsreel import camera, scenes


@pytest.fixture(autouse=True)
def _clean():
    from newsreel import sound
    yield
    scenes.USED.clear(); sound.CUES.clear()


@pytest.fixture
def icons(monkeypatch):
    monkeypatch.setattr(scenes.ml, 'icon', lambda name, size=64, color='currentColor': '<svg></svg>')


def _items(n=3):
    return [{'icon': 'lucide:star', 'label': f'Item {k}', 'value': f'{20 + 10 * k}', 'tone': 'good'} for k in range(n)]


def scene(kind, t, n_marks, **more):
    base = dict(type=kind, title='Title', icon='lucide:star', name='Name', to='42', label='Label', items=_items(),
                lines=[{'text': 'npm i x'}] * 3, into='All', beat_marks=[])
    return {**base, 't': t, 'marks': [round(t + .6 + .7 * k, 3) for k in range(n_marks)], **more}


def story(start=0.0):
    """Seven scenes of one story, 4 s apart (kinds that animate one element per word)."""
    kinds = [('counter', 1), ('price', 3), ('switches', 3), ('towers', 3), ('flow', 3), ('terminal', 3), ('price', 2)]
    out = [scene(k, start + 4 * i, n, items=_items(max(n, 1))) for i, (k, n) in enumerate(kinds)]
    for s in out[1:]:  # the items share their numbers, which would make every change a match (transitions.py)
        s['transition'] = 'move'
    return out


def staged(sc, fmt='short', quality='full', on=True, speech=None):
    js = scenes.Js(); rig = camera.Rig(fmt, quality); rig.on = on
    body, _ = scenes.stage(js, sc, speech or sc[-1]['t'] + 4, dict(width=900, lines=2, base=72), fmt, rig=rig)
    return js, body, rig


# ---------- the plan ----------
def test_inside_a_story_scene_changes_are_camera_moves_never_the_same_twice():
    sc = story()
    camera.plan(sc, 'short')
    moves = [s['_move'] for s in sc]
    assert moves[0] == 'first' and all(m in camera.MOVES for m in moves[1:])
    assert all(a != b for a, b in zip(moves[1:], moves[2:]))
    assert camera.share_of_moves(sc) >= .6
    assert len(set(moves[1:])) >= 5  # the rotation uses the vocabulary, not one move
    assert [s['transition'] for s in sc[1:]] == moves[1:]  # what the sound and the edit check read


def test_a_story_change_the_sting_and_the_teaser_cut():
    sc = story() + [scene('brand', 28.0, 0), scene('counter', 30.0, 1)] + story(34.0)
    sc[9]['cut'] = True  # the next story
    camera.plan(sc, 'episode', scenes.FRAMES)
    assert sc[7]['_move'] == 'cut' and sc[8]['_move'] == 'cut' and sc[9]['_move'] == 'cut'
    assert sc[9]['_slot']['x'] == sc[8]['_slot']['x']  # a cut does not move the world
    assert camera.share_of_moves(sc) >= .6  # the story change is not counted: it is not inside a story


def test_pushes_and_pulls_stay_within_their_levels():
    sc = [scene('price', 4 * i, 1, camera='push') for i in range(12)]
    camera.plan(sc, 'short')
    level = 0
    for s in sc[1:]:
        level += 1 if s['_move'] == 'push' else -1 if s['_move'] == 'pull' else 0
        assert camera.LEVELS[0] <= level <= camera.LEVELS[1]
    assert {s['_move'] for s in sc[1:]} >= {'push'}


def test_the_shot_list_steers_the_move():
    """video/shots.json (director.py): camera push-in or a close size asks for a push, a wide size for a pull, an
    official photo for a rack; a scene may name its move or ask for a cut."""
    assert camera.wish({'type': 'price', 'camera': 'push-in'}) == 'push'
    assert camera.wish({'type': 'price', 'size': 'close'}) == 'push'
    assert camera.wish({'type': 'price', 'size': 'wide', 'camera': 'static'}) == 'pull'
    assert camera.wish({'type': 'photo'}) == 'rack'
    assert camera.wish({'type': 'price', 'camera': 'orbit'}) == 'orbit'
    assert camera.wish({'type': 'price'}) is None
    sc = [scene('price', 0, 1), scene('towers', 4, 1, size='wide'), scene('flow', 8, 1, size='insert'), scene('terminal', 12, 1, camera='cut')]
    camera.plan(sc, 'short')
    assert [s['_move'] for s in sc] == ['first', 'pull', 'cut', 'cut']


def test_scenes_too_close_for_a_slow_move_get_a_quick_one():
    sc = [scene('price', 0, 1), scene('towers', 1.0, 1), scene('flow', 2.0, 1), scene('terminal', 6, 1)]
    camera.plan(sc, 'short')
    assert sc[1]['_move'] in ('whip', 'rack') and sc[2]['_move'] in ('whip', 'rack') and sc[1]['_move'] != sc[2]['_move']


def test_a_shorts_stage_is_vertical_and_the_episode_horizontal():
    P = dict(x=0, y=0, w=880, h=800, k=1.0)
    down = camera.slot_after(P, 'pan', 880, 800, 'short', 0)
    side = camera.slot_after(P, 'pan', 880, 800, 'episode', 0)
    assert down['x'] == 0 and down['y'] > 800 and side['y'] == 0 and side['x'] > 880
    push = camera.slot_after(P, 'push', 880, 800, 'short', 0)
    assert push['k'] == pytest.approx(camera.PUSH_K) and 0 < push['x'] < 880  # a detail inside the previous object
    pull = camera.slot_after(P, 'pull', 880, 800, 'short', 0)
    assert pull['k'] > 1
    assert camera.view(dict(x=100, y=50, w=880, h=800, k=.5)) == dict(x=-200.0, y=-100.0, scale=2.0)


# ---------- the stage it writes ----------
def test_the_previous_object_stays_in_view_while_the_camera_moves(icons):
    sc = story()
    js, body, rig = staged(sc)
    code = ''.join(js)
    assert body.count('class="stg"') == len(sc) and 'tl.to("#world"' in code
    moved = [i for i in range(1, len(sc)) if sc[i]['_move'] in camera.MOVES]  # the transition plan leaves most changes to the camera
    assert len(moved) >= .6 * (len(sc) - 1)
    for i in moved:
        a = sc[i]['_move_at']
        # dimmed (not gone) from the start of the move, hidden only after the camera has landed
        assert re.search(rf'tl\.fromTo\("#s{i - 1}",\{{opacity:1.*?"opacity": {camera.DIM}.*?\}},{a:.3f}\);', code)
        hide = float(re.search(rf'tl\.set\("#s{i - 1}",\{{autoAlpha:0[^}}]*\}},(\d+\.\d+)\)', code).group(1))
        assert hide > a + sc[i]['_move_d'] - .05
    assert camera.problems(sc) == []
    leaves = [r[2] for r in js.used if r[0] == 'leave']  # no card flies away before a camera move
    assert not any(f'#s{i - 1}' in leaves for i in moved)


def test_every_scene_with_two_actions_pushes_to_a_target(icons):
    sc = story()
    js, body, rig = staged(sc)
    multi = [s for s in sc if len(s['marks']) >= 2]
    assert multi and all(s.get('_push') for s in multi)
    pushes = rig.report()['pushes']
    assert len(pushes) == len(multi)
    # the price tags and the switch rows declare their targets (data-shot), the push goes to one of them
    assert 'data-shot="0"' in body and any(p['target'] and re.fullmatch(r's\d+[tr]\d', p['target']) for p in pushes)
    assert all(1.12 <= p['zoom'] <= 1.5 for p in pushes)


def test_targets_prefer_data_shot_then_what_moves_on_the_word():
    html = (scenes.box('s1a', 0, 0, 400, 300) + scenes.box('s1b', 400, 0, 400, 300, shot=1)
            + '<div class="free" id="s1x" style="left:0;top:0">x</div>')
    code = 'tl.fromTo("#s1a .t",{"opacity":0},{...{"opacity":1,"duration":0.2},ease:"nr-enter"},1.000);'
    tg = camera.targets(html, code, [1.05, 2.0, 3.0])
    assert tg[0]['id'] == 's1a' and tg[1]['id'] == 's1b' and tg[2] is None
    assert camera.boxes(html)['s1b'] == dict(x=400.0, y=0.0, w=400.0, h=300.0, shot=1)


def test_lite_quality_dims_without_blur(icons):
    js, _, _ = staged(story(), quality='lite')
    cam = [x for x in js if '"#s' in x and f'"opacity": {camera.DIM}' in x]
    assert cam and not any('blur' in x for x in cam)
    full, _, _ = staged(story(), quality='full')
    assert any('filter' in x and 'blur(' in x for x in full)
    with pytest.raises(SystemExit):
        camera.settings(lambda k, d=None: 'ultra' if k == 'video.camera_quality' else d)


def test_the_camera_off_keeps_the_card_swap(icons):
    sc = story()
    js, _, _ = staged(sc, on=False)
    assert all(s['_move'] in ('first', 'cut') for s in sc)
    assert not any('tl.to("#world"' in x for x in js)
    assert sum(r[0] == 'leave' for r in js.used) == len(sc) - 1


def test_depth_layers_follow_the_camera_not_the_clock(icons):
    js, _, _ = staged(story())
    code = ''.join(js)
    assert 'tl.to("#far"' in code and 'tl.to("#near"' in code
    far = re.findall(r'tl\.to\("#far",\{\.\.\.\{"x": (-?[\d.]+)', code)
    near = re.findall(r'tl\.to\("#near",\{\.\.\.\{"x": (-?[\d.]+)', code)
    assert any(abs(float(n)) > abs(float(f)) for f, n in zip(far, near))  # the near layer moves more than the far one


def test_the_stage_is_deterministic(icons):
    a, b = ''.join(staged(story())[0]), ''.join(staged(story())[0])
    assert a == b
    for bad in ('Math.random', 'Date.now', 'setTimeout', 'requestAnimationFrame'):
        assert bad not in a


def test_an_accent_waits_for_the_lens():
    js = scenes.Js(); rig = camera.Rig()
    camera.push_to(js, rig, dict(x=0, y=0, w=300, h=200, id='a'), 2.0, 3.6)
    assert camera.accent(js, rig, 2.5) is False  # the lens is pushed in
    assert camera.accent(js, rig, 6.0) is True and 'tl.to("#lens",{scale:1.05' in js[-1]


def test_a_move_any_transition_can_call():
    """The transitions issue (#186) calls camera.move with two slots."""
    js = scenes.Js(); rig = camera.Rig('episode')
    P = dict(x=0, y=0, w=880, h=800, k=1.0); N = camera.slot_after(P, 'whip', 880, 800, 'episode', 0)
    a, b = camera.move(js, rig, 'whip', 5.0, P, N, '#s0', '#s1')
    assert a < 5.0 < b and b - a == pytest.approx(.4)
    code = ''.join(js)
    assert 'blur(10px)' in code and 'scaleX' in code
    with pytest.raises(SystemExit):
        camera.move(js, rig, 'zoom', 5.0, P, N)


def test_each_move_sounds_like_itself():
    from newsreel import sound
    sc = story()
    camera.plan(sc, 'short')
    log = sound.plan(sc, scenes.SOUND, set(), [], [], .17, .7, 9)
    heard = {e['cause'].split()[-1] for e in log if e['cause'].startswith('transition')}
    moved = {s['_move'] for s in sc[1:]}
    assert heard == moved - {'rack'}  # a focus pull is quiet; every other move whooshes its way


def test_home_returns_the_camera_to_the_opening_slot_for_a_loop(icons):
    sc = story()
    js, _, rig = staged(sc)
    camera.home(js, rig, sc[0]['_slot'], 30.0, .6)
    code = ''.join(js)
    tail = code[code.rindex('tl.to("#world"'):]
    v = camera.view(sc[0]['_slot'])
    assert f'"x": {v["x"]}' in tail and f'"scale": {v["scale"]}' in tail and ',30.000)' in tail
    assert 'tl.to("#lens",{...{"scale": 1, "x": 0, "y": 0' in code[code.rindex('tl.to("#lens"'):]
    assert rig.lens_until == 0.0 and rig.log[-1]['kind'] == 'home'
