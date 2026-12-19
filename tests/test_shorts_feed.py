"""The Short edited for the feed (issue #181): safe areas defined once, the vertical layout and arrangements, the loop
ending, the progress cue, the length with the tail and the variety of the day's openings."""
import json
import re

import numpy as np
import pytest

from newsreel import check_edit as ce
from newsreel import checks, experiment_plans, motion, scenes, sound
from newsreel import scenes_short as ss

W, H = 1080, 1920


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setattr(scenes.ml, 'icon', lambda name, size=64, color='currentColor': '<svg></svg>')
    yield
    scenes.USED.clear(); sound.CUES.clear()


def _cfg(monkeypatch, **values):
    from newsreel import util
    real = util.cfg
    monkeypatch.setattr(util, 'cfg', lambda k, d=None: values[k] if k in values else real(k, d))


# ---------- safe areas: one table, the layout outside it
def test_the_check_reads_the_union_of_the_platform_masks():
    from newsreel import master
    assert ce.DEFAULTS['short']['safe_areas'] == ce.union_masks() == master.safe_union()
    u = ce.union_masks()
    for areas in master.SAFE_AREAS.values():
        for name, (x0, y0, x1, y1) in areas.items():
            a = u[name]
            assert a[0] <= x0 and a[1] <= y0 and a[2] >= x1 and a[3] >= y1


def test_no_element_of_the_short_sits_under_a_platform_mask():
    assert ce.boxes_under_masks(ss.BOX, W, H) == []
    from newsreel import master
    for areas in master.SAFE_AREAS.values():  # nor under any single platform's
        assert ce.boxes_under_masks(ss.BOX, W, H, areas) == []


def test_the_object_area_takes_the_safe_width_and_most_of_the_safe_height():
    _, top, _, bottom = ce.safe_box(W, H)
    x, y, w, h = ss.BOX['stage']
    assert .55 <= h / (bottom - top) <= .65 and ss.BOX['cam'][1] + ss.BOX['cam'][3] == y + h
    column = ce.union_masks()['right_buttons'][0] * W
    assert x <= 60 and column - (x + w) < 30  # from the left margin to the button column
    first = min(b[1] for b in ss.BOX.values()); last = max(b[1] + b[3] for b in ss.BOX.values())
    assert (last - first) / (bottom - top) >= .8  # the layout spans the safe height


def test_layout_css_places_the_boxes():
    css = ss.layout_css()
    x, y, w, h = ss.BOX['cam']
    assert f'#cam{{position:absolute;left:{x}px;top:{y}px;width:{w}px;height:{h}px' in css
    assert scenes.LAYOUT['short']['css'] == css
    from newsreel import kinetic
    c = kinetic.CAPTION_SHORT
    assert f'.cap{{position:absolute;z-index:4;left:{c["left"]}px;width:{c["width"]}px;top:{c["top"]}px' in css


def test_masks_are_drawn_on_a_snapshot():
    img = np.zeros((192, 108, 3), np.uint8)
    out = ce.draw_masks(img)
    assert out.shape == img.shape and out[1, 50].sum() > 0 and out[100, 50].sum() == 0  # the header shaded, the middle not


def test_content_height_measures_the_span_of_the_content():
    g = np.full((960, 540), 20, np.uint8)
    g[100:130, 60:480] = 230; g[600:640, 60:480] = 230  # two blocks of text
    _, top, _, bottom = ce.safe_box(540, 960)
    assert ce.content_height(g, top, bottom) == pytest.approx((640 - 100) / (bottom - top), abs=.01)
    rng = np.random.default_rng(1)
    for _ in range(30):  # stars alone are no content
        y, x = rng.integers(top, bottom - 3), rng.integers(0, 530); g[y:y + 3, x:x + 3] = 200
    g[100:130] = 20; g[600:640] = 20
    assert ce.content_height(g, top, bottom) == 0.0


def test_text_inside_the_layout_passes_the_safe_area_check():
    lines = [{'x': x, 'y': y, 'w': w, 'h': h} for x, y, w, h in ss.BOX.values()]
    assert ce.safe_area_hits(lines, W, H, ce.DEFAULTS['short']['safe_areas']) == []


# ---------- flags and experiments
def test_ending_and_progress_flags(monkeypatch):
    _cfg(monkeypatch, **{'shorts.end_card': False, 'shorts.progress_cue': False})
    assert ss.ending_style({}) == 'loop' and ss.progress_style({}) == 'off'
    assert ss.ending_style({'ending': {'style': 'end_card'}}) == 'end_card'
    assert ss.progress_style({'progress_cue': {'style': 'on'}}) == 'on'
    _cfg(monkeypatch, **{'shorts.end_card': True, 'shorts.progress_cue': True})
    assert ss.ending_style({}) == 'end_card' and ss.progress_style({}) == 'on'
    assert ss.ending_style({'ending': {'style': 'loop'}}) == 'loop'


def test_the_experiment_plans_read_the_flags():
    for pid, field, styles in (('short-loop-vs-end-card', 'ending', ('end_card', 'loop')), ('short-progress-cue', 'progress_cue', ('off', 'on'))):
        for variant, style in zip(('control', 'treatment'), styles):
            assert experiment_plans.validate_unit(pid, {field: {'style': style}}, variant) == []
            assert experiment_plans.validate_unit(pid, {field: {'style': style}}, 'treatment' if variant == 'control' else 'control')


def test_the_length_counts_the_tail(monkeypatch):
    _cfg(monkeypatch, **{'shorts.end_card': False})
    assert ss.tail_least({}, scenes.CTA) == ss.LOOP_LEAST
    assert ss.tail_least({'ending': {'style': 'end_card'}}, scenes.CTA) == scenes.CTA


# ---------- music and the loop
def test_a_loop_ends_on_a_strong_beat_after_the_last_word():
    assert sound.loop_end(40.0, None) == 40.8
    g = sound.grid('bright')  # 120 bpm: a 2 s bar
    end = sound.loop_end(40.3, g)
    assert end - 40.3 >= .5 and end - 40.3 <= 2.6 and abs(end / g['bar'] - round(end / g['bar'])) < 1e-3
    g = sound.grid('calm')  # a 3.3 s bar: a half bar keeps the tail short
    end = sound.loop_end(40.3, g)
    assert .5 <= end - 40.3 <= 2.6 and abs(end / (g['bar'] / 2) - round(end / (g['bar'] / 2))) < 1e-3


def test_a_loop_rings_the_intro_chord_to_the_end():
    plan, marks = sound.arrange(20.0, 2.0, loop=True)
    assert plan[0] == 'intro' and plan[-1] == 'outro' and marks[-1]['cause'] == 'ending'
    assert sound.arrange(20.0, 2.0)[0].count('outro') <= plan.count('outro')


def test_last_sentence_and_follow_overlay():
    aligned = [{'words': [{'text': 'Um', 'start': 0.0}, {'text': 'fato.', 'start': .4}, {'text': 'Siga', 'start': 5.0},
                          {'text': 'o', 'start': 5.4}, {'text': 'canal.', 'start': 5.6}]}]
    assert ss.last_sentence(aligned, 9.0) == 5.0
    assert ss.last_sentence(aligned, 6.0) == pytest.approx(6.0 - ss.FOLLOW_LEAST)
    js = scenes.Js()
    html = ss.follow(js, aligned, 9.0, 'Siga para entender a IA')
    assert 'id="follow"' in html and 'Siga para entender a IA' in html
    code = ''.join(js)
    assert 'tl.set("#follow",{autoAlpha:1},5.000)' in code and ',9.000);' in code


def test_shifted_moves_every_position():
    code = 'tl.fromTo("#a",{x:0},{...{"x":1},ease:"nr-enter"},0.500);tl.set("#b",{autoAlpha:1},0);tl.to(o,{v:3,onUpdate:draw},1.25);'
    out = ss.shifted(code, 10)
    assert re.findall(r'\},(\d+\.\d+)\)', out) == ['10.500', '10.000', '11.250']


def _stage(kinds, speech=12.0):
    sc = [dict(sample(k), t=round(i * 3.0, 3), marks=[round(i * 3.0 + .5 + .4 * j, 3) for j in range(5)]) for i, k in enumerate(kinds)]
    js = scenes.Js()
    body, heads = scenes.stage(js, sc, speech, scenes.LAYOUT['short']['hd'], 'short', 1080)
    return sc, js, body


def sample(kind):
    side = {'icon': 'lucide:star', 'label': 'Side', 'value': '10', 'tone': 'good', 'n': 1}
    items = [{'icon': 'lucide:star', 'label': f'Item {k}', 'value': f'{20 + 10 * k}%', 'tone': 'good', 'note': 'n'} for k in range(3)]
    return dict(type=kind, title='Title', icon='lucide:star', name='Name', to='42', label='Label', pct='60%', pct_label='of all',
                lines=[{'text': 'npm i x'}], items=items, left=side, right=side, badge='Badge', src='assets/photos/a.jpg', credit='Acme',
                beat_marks=[])


def test_the_loop_brings_the_opening_shot_back():
    sc, js, body = _stage(['counter', 'towers', 'versus', 'split'])
    duration = 13.0
    html = ss.loop_back(js, sc, 12.0, duration, scenes.SCENES['counter'], scenes.Js, scenes.SETTLE, ['src0', 'src2'])
    code = ''.join(js)
    assert html.startswith('<section class="sc" id="sz">') and 'szc' in html
    # the copy's own tweens all start after the video ends: only its frame-0 state shows
    pos = [float(x) for x in re.findall(r'tl\.(?:fromTo|to|set)\("#sz[a-z][^"]*",.*?\},(\d+(?:\.\d+)?)\)', code)]
    assert pos and min(pos) > duration
    assert f'tl.set("#sz",{{autoAlpha:1}},12.000)' in code and f'"scale": {scenes.SETTLE}' in code
    assert 'tl.set("#src0",{autoAlpha:1},12.000)' in code and 'tl.set("#src2",{autoAlpha:0},12.000)' in code
    assert 'tl.set("#s3",{autoAlpha:0},12.300)' in code  # the last shot leaves
    assert scenes.first_motion(code) is not None and scenes.first_motion(code) <= .3


def test_scene_timeline_marks_the_loop_tail():
    sc = [dict(type='counter', t=0.0, title='A', marks=[]), dict(type='towers', t=5.0, title='B', marks=[])]
    tl = ce.scene_timeline(sc, 10.0, 10.8, 'loop')
    assert tl[-1]['entrance'] == 'loop' and not tl[-1]['hold'] and tl[-2]['end'] == 10.0
    assert ce.scene_timeline(sc, 10.0, 12.6)[-1]['entrance'] == 'end'


def test_loop_difference():
    a = np.full((10, 10), 100, np.uint8)
    assert ce.loop_difference(a, a) == 0 and ce.loop_difference(a, a + 51) == pytest.approx(.2)


# ---------- vertical arrangements
def test_row_kinds_stack_in_the_short_with_the_same_family():
    for kind in ('towers', 'phones', 'split', 'versus', 'timeline', 'price'):
        fn = ss.VERTICAL[kind]
        assert fn.family == scenes.SCENES[kind].family, kind
        js = scenes.Js(); js.family = fn.family
        s = dict(sample(kind), marks=[1.0, 1.6, 2.2, 2.8, 3.4])
        html = fn('s1', s, .5, 6.0, js)
        assert html and fn.family in [r[1] for r in js.used if r[0] == 'arrive'], kind
        assert set(re.findall(r'ease:"([^"]+)"', ''.join(js))) <= {f'nr-{k}' for k in motion.CURVES} | set(motion.BUILTIN.values())
        tops = [float(y) for y in re.findall(r'top:(-?\d+(?:\.\d+)?)px', html)]
        assert max(tops) < scenes.BH, kind


def test_stage_uses_the_vertical_arrangement_only_in_the_short():
    sc = [dict(sample('towers'), t=0.0, marks=[.5, 1, 1.5])]
    js = scenes.Js(); body, _ = scenes.stage(js, [dict(sc[0])], 4.0, scenes.LAYOUT['short']['hd'], 'short', 1080)
    assert 'transform-origin:0% 50%' in body  # bars that grow from the left
    js = scenes.Js(); body, _ = scenes.stage(js, [dict(sc[0])], 4.0, scenes.LAYOUT['episode']['hd'], 'episode', 1920)
    assert 'transform-origin:0% 50%' not in body


def test_official_photos_fill_the_frame_cropped_on_the_face():
    s = dict(sample('photo'), t=0.0, marks=[1.0], _wh=[2000, 1000], _focus=[.7, .2, .1, .2])
    assert ss.variant(s) is ss.photo and ss.variant({**s, '_look': 'depth'}) is None
    js = scenes.Js(); js.family = 'grow'
    html = ss.photo('s0', s, 0.0, 4.0, js)
    x, y = ss.BOX['cam'][:2]
    assert f'left:{-x}px;top:{-y}px;width:{W}px;height:{H}px' in html and 'class="scrim"' in html
    pos = re.search(r'object-position:([\d.]+)% ', html).group(1)
    assert float(pos) > 60  # the crop moved toward the face on the right
    js = scenes.Js(); js.family = 'grow'
    html = ss.photo('s0', {**s, '_focus': None}, 0.0, 4.0, js)
    assert 'object-position:50% 50%' in html


def test_progress_cue_bar_and_steps():
    turns = [{'id': 't1', 'start': 0.0}, {'id': 't2', 'start': 4.0}, {'id': 't3', 'start': 8.0}]
    js = scenes.Js(); html = ss.progress(js, {}, turns, 12.0)
    assert html.count('class="pseg"') == 1 and '"duration": 12.0' in ''.join(js)
    js = scenes.Js(); html = ss.progress(js, {'progress_cue': {'style': 'on', 'steps': ['t2', 't3']}}, turns, 12.0)
    assert html.count('class="pseg"') == 2 and ',4.000);' in ''.join(js) and ',8.000);' in ''.join(js)


# ---------- variety across the day's Shorts
def test_opening_shot_and_the_days_variety(tmp_path):
    a = ss.opening_of([dict(type='photo', title='x')], [{'at': 0.0, 'sound': 'riser:0.5'}, {'at': .4, 'sound': 'pop'}, {'at': 3, 'sound': 'tick'}])
    assert a == {'composition': 'photo:full-bleed', 'sound': ['pop', 'riser:0.5']}
    assert ss.opening_of([dict(type='counter')])['composition'] == 'counter:staged'
    for slug, comp, snd in (('news-1', 'counter:staged', ['riser']), ('news-2', 'counter:staged', ['pop']), ('news-3', 'towers:stacked', ['riser'])):
        (tmp_path / slug / 'video').mkdir(parents=True)
        (tmp_path / slug / 'video' / 'scene-report.json').write_text(json.dumps({'opening_shot': {'composition': comp, 'sound': snd}}))
    out = checks.short_variety(tmp_path / 'news-1')
    assert len(out) == 2 and 'news-2' in out[0] and 'news-3' in out[1]
    assert checks.short_variety(tmp_path / 'missing') == []
