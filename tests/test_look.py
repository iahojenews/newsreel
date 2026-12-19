"""The look of the frame (newsreel/look.py, #188): sets, story accents, materials, light, depth and texture."""
import re

import numpy as np
import pytest

from newsreel import camera, check_edit, look, onboard, scenes, styles


@pytest.fixture(autouse=True)
def _clean():
    from newsreel import sound
    yield
    scenes.USED.clear(); sound.CUES.clear()


@pytest.fixture
def icons(monkeypatch):
    monkeypatch.setattr(scenes.ml, 'icon', lambda name, size=64, color='currentColor': '<svg></svg>')


def _colors(style='newsroom'):
    return styles.get(style)['colors']


def _episode():
    """Three stories, the opening before the first, a chapter turn at each new story."""
    kinds = [('counter', None), ('bars', 'a'), ('price', 'a'), ('quote', 'b'), ('receipt', 'b'), ('envelope', 'b'),
             ('device', 'c'), ('terminal', 'c'), ('chat', 'c')]
    out, prev = [], None
    for k, (kind, story) in enumerate(kinds):
        s = {'type': kind, 't': 2.0 * k, 'marks': [], 'beat_marks': [], '_story': [story] if story else []}
        if story and prev and story != prev:
            s['cut'] = True
        prev = story or prev
        out.append(s)
    return out


def test_three_stories_get_three_accents_and_the_turn_changes_the_set():
    sc = _episode()
    stories = look.plan(sc, look.profile({'style': 'newsroom'}), _colors(), order=['a', 'b', 'c'])
    assert [s['story'] for s in stories] == [['a'], ['b'], ['c']]
    assert len({tuple(s['accent']) for s in stories}) == 3
    assert len({s['set'] for s in stories}) >= 2
    assert all(a['set'] != b['set'] for a, b in zip(stories, stories[1:]))
    assert sc[0]['_set'] == sc[1]['_set'] and sc[0]['_accent'] == sc[1]['_accent']  # the opening joins the first story
    for s in sc:
        if s.get('cut'):
            prev = sc[sc.index(s) - 1]
            assert s['_set'] != prev['_set'] and s['_accent'] != prev['_accent']
    assert stories[1]['set'] == 'paper'  # a story of documents leans to the paper set
    assert stories[0]['accent'] == [_colors()['primary'], _colors()['accent']]  # the brand stays the brand


def test_scene_and_story_overrides_and_materials():
    sc = _episode(); sc[4]['backdrop'] = 'plain'; sc[2]['material'] = 'glass'
    look.plan(sc, look.profile({'style': 'newsroom'}), _colors(), order=['a', 'b', 'c'], backdrops={'a': 'night-city'})
    assert sc[1]['_set'] == 'night-city' and sc[4]['_set'] == 'plain'
    assert sc[2]['_material'] == 'glass' and sc[3]['_material'] == 'paper' and sc[8]['_material'] == 'glass'
    assert sc[1]['_material'] == 'solid'  # the style's material where the kind declares none


def test_profile_follows_the_style_and_the_config():
    assert look.profile(False) is None and look.profile({'enabled': False}) is None
    neon = look.profile({'style': 'neon'})
    assert neon['sets'][0] == 'grid-floor' and neon['material'] == 'glass'
    own = look.profile({'style': 'neon', 'grain': 0, 'sets': ['plain', 'nope']})
    assert own['grain'] == 0 and own['sets'] == ['plain']


def test_each_builtin_style_has_its_own_world():
    staged = [k for k in styles.BUILTIN if styles.get(k)['look'] != 'minimal']  # the minimal look draws no sets
    looks = [look.profile({'style': k}) for k in staged]
    assert len({x['sets'][0] for x in looks}) == len(looks)  # the demo opens on a different set in each style
    assert {x['material'] for x in looks} == set(look.MATERIALS)
    assert set(styles.LOOKS) == set(staged)
    p = styles.patch(styles.get('magazine'))
    assert p['video']['look']['material'] == 'paper'


@pytest.mark.parametrize('sid', sorted(styles.BUILTIN))
def test_text_on_every_set_and_material_keeps_aa_contrast(sid):
    prof = look.profile({'style': sid, 'sets': list(look.SETS)})
    bad = [x for x in look.legibility(prof, _colors(sid)) if not x['ok']]
    assert not bad, bad


def test_accents_are_distinct_and_read_on_every_palette():
    for _, cols in onboard.PALETTES.values():
        pairs = look.accents(cols, 6)
        assert len({a for a, _ in pairs}) == 6
        assert all(look.contrast(a, cols['background']) >= look.AA_LARGE for a, _ in pairs[1:])


def test_stage_draws_light_depth_and_materials(icons):
    sc = _episode()
    for s in sc:
        s.update(title='A *title*', icon='lucide:star', name='N', to='42', label='L', items=[{'label': 'x', 'value': '1', 'icon': 'lucide:star'}] * 3,
                 lines=[{'text': 'a'}] * 3, text='a quote', marks=[s['t'] + .5, s['t'] + .9, s['t'] + 1.3, s['t'] + 1.6])
    sc[3]['beat_marks'] = [sc[3]['t'] + 1.0]
    prof = look.profile({'style': 'newsroom'})
    look.plan(sc, prof, _colors(), order=['a', 'b', 'c'])
    js = scenes.Js(); js.look = prof
    rig = camera.Rig('episode', 'full'); rig.on = False  # with the camera on, its rig moves the whole backdrop (#far)
    body, _ = scenes.stage(js, sc, 20.0, dict(width=820, lines=3, base=70), 'episode', 1920, rig=rig)
    look.switches(js, sc); look.drift(js, 20.0); look.grain(js, 20.0)
    code = ''.join(js)
    assert 'class="sc m-paper" id="s3"' in body and 'class="sc m-glass" id="s8"' in body
    assert '"--lift":1' in code and '"--mx-sweep":"160%"' in code  # long shadow on arrival, light runs over the cards
    assert re.search(r'\.dz-far",\{filter:"blur\(0px\)"\},\{filter:"blur\(3px\)"', code)  # depth of field on the accent
    assert '.dz-near",{x:-36.0' in code  # the background follows the object to its side (parallax)
    cut = next(i for i, s in enumerate(sc) if s.get('cut'))
    assert f'tl.set("#set-{sc[cut]["_set"]}",{{autoAlpha:1}},{sc[cut]["t"] - .02:.3f})' in code
    assert '"--acc": "rgb(' in code
    assert 'modifiers' in code and 'Math.random' not in code
    used = set(re.findall(r'ease:"([^"]+)"', code))
    assert used <= set(scenes.motion.BUILTIN.values()) | {f'nr-{k}' for k in scenes.motion.CURVES}
    css = look.scene_css(sc)
    assert '#s3,#h3{--acc:rgb(' in css and scenes.recolor(css) == css  # recolor leaves the story's accent alone


def test_backdrop_keeps_the_disc_as_a_prop_of_soft_studio():
    html = look.backdrop(['grid-floor', 'paper'], 1920, 1080, 'x', '', 'grid-floor')
    assert 'id="set-grid-floor" style="visibility:inherit' in html and 'id="set-paper"' in html
    assert '<div id="disc" style="display:none">' in html
    html = look.backdrop(['soft-studio'], 1080, 1920, 'x', '', 'soft-studio')
    assert html.count('id="disc"') == 1 and 'display:none' not in html
    assert look.backdrop(['night-city'], 1920, 1080, 'x', '', None) == look.backdrop(['night-city'], 1920, 1080, 'x', '', None)


def test_grain_tile_is_the_same_every_time(tmp_path):
    a = look.grain_tile(tmp_path / 'a.png').read_bytes(); b = look.grain_tile(tmp_path / 'b.png').read_bytes()
    assert a == b and a.startswith(b'\x89PNG')


def test_flat_frames_fail_and_grain_is_not_motion():
    rng = np.random.default_rng(1)
    flat = np.full((540, 304), 20, np.uint8)
    grainy = np.clip(20 + rng.normal(0, 2.5, flat.shape), 0, 255).astype(np.uint8)
    assert check_edit.flat_share(flat) == 1.0 and check_edit.flat_share(grainy) < .05
    assert 'flat' in check_edit.CODES and check_edit.DEFAULTS['flat_share'] == .4
    frames = np.stack([np.clip(60 + rng.integers(-1, 2, (72, 40)), 0, 255) for _ in range(6)]).astype(np.uint8)
    assert check_edit.frame_diffs(frames).max() == 0  # +-1 level of grain (a diff of 2 at most) is not motion


def test_texture_cost_is_capped_and_keeps_the_contract(monkeypatch):
    from newsreel import master
    sizes = {'plain': 100 * master.MB, 'ok': 112 * master.MB, 'big': 120 * master.MB}

    def fake(path):
        b = sizes[str(path)]
        return {'seconds': 60.0, 'bytes': b, 'mb': b / master.MB, 'mbps': b * 8 / 60 / 1e6, 'width': 1080, 'height': 1920,
                'video_codec': 'h264', 'audio_codec': 'aac', 'faststart': True}
    monkeypatch.setattr(master, 'measure', fake)
    monkeypatch.setattr(master, 'burned', lambda fmt: True)
    ok = master.texture_cost('plain', 'ok', 'short')
    assert ok['ok'] and ok['increase'] == .12 and ok['fits']['tiktok']['ok']
    big = master.texture_cost('plain', 'big', 'short')
    assert not big['ok'] and 'grain' in big['problems'][0]
