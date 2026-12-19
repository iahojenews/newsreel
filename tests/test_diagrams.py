"""Full-frame diagrams that build across shots, type and number shots, the data rule and the minimal look (#195)."""
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from newsreel import i18n, motion, scenes, util
from newsreel import scenes_diagram as dg

ROOT = Path(__file__).resolve().parents[1]
ENGINE_OK = (ROOT / 'engine' / 'node_modules' / 'hyperframes').is_dir() and (ROOT / 'engine' / 'node_modules' / 'gsap').is_dir()

SERIES = [{'label': 'Stars', 'points': [['2022', '120'], ['2023', '480'], ['2024', '1,300']]},
          {'label': 'Forks', 'points': [['2022', '40'], ['2023', '900'], ['2024', '2,600']]}]
DOSSIER = {'stories': {'st1': {
    'what_it_is': {'text': 'A chart library. Stars went from 120 in 2022 to 480 in 2023 and 1,300 in 2024; forks from 40 to 900 '
                           'and 2,600.', 'source_ids': ['s1']},
    'cost': {'text': '37% of the 100 teams surveyed pay for it; 12 of 100 left.', 'source_ids': ['s1']},
    'edge': {'text': 'A laptop draws 60 watts, a server 600 and a data centre 60,000,000.', 'source_ids': ['s1']},
    'data': [{'id': 'growth', 'label': 'Stars', 'points': [['2022', '120'], ['2023', '480'], ['2024', '1,300']], 'source_ids': ['s1']},
             {'id': 'forks', 'label': 'Forks', 'points': [['2022', '40'], ['2023', '900'], ['2024', '2,600']], 'source_ids': ['s1']}]}}}

# (turn text, scenes): every diagram kind with 3 steps, the plot across 3 turns in a row, a stamp and a figure
TURNS = [
    ('Stars grew from 120 to 480 and then to 1,300 last year alone.',
     [{'type': 'plot', 'id': 'growth', 'title': 'Stars by year', 'unit': 'stars', 'series': SERIES,
       'steps': [{'series': [0]}, {'mark': [[0, 2]]}, {'series': [0, 1]}], 'on': ['grew']}]),
    ('The peak came in 2024 with 1,300 of them on the chart.', [{'type': 'plot', 'id': 'growth', 'step': 2, 'title': 'The peak', 'on': ['peak']}]),
    ('Forks then passed them, at 2,600 by the end of the year.', [{'type': 'plot', 'id': 'growth', 'step': 3, 'title': 'Forks passed them', 'on': ['Forks']}]),
    ('Requests go from the app to the gateway and then to the model before an answer.',
     [{'type': 'pipeline', 'title': 'How a request travels', 'stages': [{'label': 'App'}, {'label': 'Gateway'}, {'label': 'Model'}, {'label': 'Answer'}],
       'branch': {'at': 2, 'label': 'Quota exceeded'}, 'on': ['app', 'gateway', 'model']}]),
    ('The library talks to the browser, the server and the database in one graph.',
     [{'type': 'graph', 'title': 'What it touches', 'nodes': [{'label': 'Library'}, {'label': 'Browser'}, {'label': 'Server'}, {'label': 'Database'}],
       'edges': [[0, 1], [0, 2], [2, 3]], 'on': ['library', 'browser', 'server', 'database']}]),
    ('Of 100 teams surveyed 37% pay for it and 12 of them left later.',
     [{'type': 'cells', 'title': 'Teams that pay', 'n': 100, 'of': 'of 100 teams', 'fill': ['37%', '12'], 'on': ['37%', '12']}]),
    ('A laptop draws 60 watts, a server 600 and a data centre 60,000,000 watts.',
     [{'type': 'scale', 'title': 'How much power', 'unit': 'W', 'items': [{'label': 'Laptop', 'value': '60'}, {'label': 'Server', 'value': '600'},
                                                                         {'label': 'Data centre', 'value': '60,000,000'}], 'on': ['laptop', 'server', 'centre']}]),
    ('Ranked by stars, the chart library beats the other two tools this year.',
     [{'type': 'table', 'title': 'Ranked by stars', 'columns': ['Tool', 'Stars'], 'rows': [['Plotter', '480'], ['Chart lib', '1,300'], ['Drawer', '120']],
       'on': ['Ranked', 'stars', 'beats']}]),
    ('It is open source and it is free for everyone who uses it today.',
     [{'type': 'stamp', 'title': 'Open source', 'text': 'Free for everyone', 'at': 'free', 'on': ['free', 'everyone']}]),
    ('In the end that is 1,300 stars in one single year for a small team.',
     [{'type': 'figure', 'title': 'In one year', 'value': '1,300', 'unit': 'stars in a year', 'source': 'GitHub', 'on': ['1,300']}]),
]


def make_unit(folder: Path, short=False, look='standard') -> Path:
    """An edition with a voice-less timing (a word every 0.42 s) and the dossier: the fixture of every kind."""
    folder.mkdir(parents=True, exist_ok=True)
    turns, aligned, t = [], [], 0.0
    for k, (text, scs) in enumerate(TURNS):
        ws = text.split(); words = []
        for w in ws:
            words.append({'text': w.strip('.,'), 'start': round(t, 3), 'end': round(t + .38, 3)}); t += .42
        dur = len(ws) * .42
        turns.append({'id': f't{k}', 'text': text, 'voice_text': text, 'story_ids': ['st1'], 'source_ids': ['s1'],
                      'start': round(t - dur, 3), 'duration': round(dur, 3), 'scenes': json.loads(json.dumps(scs))})
        aligned.append({'turn_id': f't{k}', 'words': words}); t += .3
    ep = {'title': 'Chart library', 'language': 'en', 'format': 'episode', 'sources': [{'id': 's1', 'publisher': 'Example', 'url': 'https://example.com'}],
          'stories': [{'id': 'st1', 'kind': 'news', 'title': 'Chart library'}], 'script_turns': [] if short else turns}
    util.write(folder / 'episode.json', ep)
    util.write(folder / 'script' / 'dossier.json', DOSSIER)
    unit = folder / 'episode.json'
    if short:
        unit = folder / 'shorts' / 'x' / 'short.json'
        util.write(unit, {'title': 'Chart library', 'language': 'en', 'format': 'short', 'parent': '../../episode.json', 'story_ids': ['st1'],
                          'script_turns': turns})
    (unit.parent / 'audio').mkdir(parents=True, exist_ok=True)
    util.write(unit.parent / 'audio' / 'captions-aligned.json', aligned)
    subprocess.run([util.tool('ffmpeg'), '-v', 'error', '-y', '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo', '-t', f'{t + .5:.2f}',
                    str(unit.parent / 'audio' / 'final.wav')], check=True)
    return unit


@pytest.fixture
def config(monkeypatch):
    def use(look='standard'):
        monkeypatch.setenv('NEWSREEL_CONFIG_OVERRIDE', json.dumps({
            'brand': {'fonts': {'display': 'Inter', 'body': 'DM Sans'}, 'look': look, 'music': '', 'sfx_gain': 0},
            'video': {'min_scene_types_episode': 3, 'min_scene_types_short': 3}}))
        util.reload_config()
    monkeypatch.setattr(scenes, 'FONTS', ROOT / 'newsreel' / 'fonts')
    yield use
    monkeypatch.delenv('NEWSREEL_CONFIG_OVERRIDE', raising=False)
    util.reload_config()


@pytest.fixture(autouse=True)
def _clean():
    from newsreel import sound
    yield
    scenes.USED.clear(); sound.CUES.clear(); i18n.use('en')


def _scene(kind, **more):
    text, scs = next((x, s) for x, s in TURNS if s[0]['type'] == kind)
    return {**scs[0], 't': .5, 'marks': [1.0, 1.6, 2.2, 2.8], 'beat_marks': [], **more}


def run(s, first=False, frame=(1920, 1080)):
    js = scenes.Js(); js.first = first; js.family = getattr(scenes.SCENES[s['type']], 'family', None)
    s = {**s, '_frame': frame}
    return scenes.SCENES[s['type']]('s1', s, s['t'], 8.0, js), js, s


# ---------- the kinds ----------
def test_eight_kinds_are_registered_with_a_family_and_a_sound():
    for k in dg.FULL:
        assert k in scenes.SCENES and k in scenes.SOUND
        assert getattr(scenes.SCENES[k], 'family', None) in motion.FAMILIES
    assert set(dg.SHOT_SIZE) == dg.FULL and dg.SHOT_SIZE['stamp'] == 'full-type' and dg.SHOT_MODE['plot'] == 'chart'


@pytest.mark.parametrize('kind', dg.DIAGRAMS)
@pytest.mark.parametrize('frame', [(1920, 1080), (1080, 900)])
def test_each_diagram_draws_its_lines_in_three_steps(kind, frame):
    i18n.use('en')
    s = _scene(kind)
    for k in (1, 2, 3):
        html, js, _ = run({**s, 'step': k, '_step': k}, frame=frame)
        code = ''.join(js)
        assert html.startswith('<div class="dg"') and 'card' not in html  # full frame, no card
        assert k > 1 or 'drawSVG:"0%"' in code, kind  # lines drawn, not faded in
        assert 'Math.random' not in code and 'Date.now' not in code
    assert len(dg.steps_of(kind, dg.decl(s))) >= 3 or kind == 'cells'


def test_plot_rescales_by_morphing_and_shows_no_axis_numbers():
    i18n.use('en')
    s = _scene('plot')
    html, js, _ = run({**s, '_step': 3, 'step': 3, '_continues': True})
    code = ''.join(js)
    assert 'morphSVG' in code  # the second series is taller: the first curve morphs to the new axis
    assert not any(r[0] == 'arrive' and r[2] == '#s1w' for r in js.used)  # a step that continues does not re-enter
    from html.parser import HTMLParser

    class Text(HTMLParser):
        out = ''

        def handle_data(self, data):
            self.out += ' ' + data
    p = Text(); p.feed(html)
    nums = dg.NUM.findall(p.out)
    shown = {'2022', '2023', '2024', '1,300'}
    assert set(nums) <= shown, nums  # only the data's own values, no generated ticks


def test_pipeline_token_travels_on_a_motion_path_and_a_branch_fails():
    s = _scene('pipeline')
    _, js, _ = run({**s, '_step': 2, 'step': 2})
    assert 'motionPath:{path:"#s1rail"' in ''.join(js)
    html, js, _ = run({**s, '_step': 3, 'step': 3})
    assert 'Quota exceeded' in html and 'id="s1fx"' in html and 'drawSVG' in ''.join(js)


def test_stamp_and_figure_are_full_frame_type():
    i18n.use('en')
    html, js, _ = run(_scene('stamp'))
    code = ''.join(js)
    assert 'SplitText.create("#s1sw"' in code and '.s1w1' in code and '.s1w3' in code and 'class="stamp"' in html
    html, js, _ = run(_scene('figure'))
    assert '1,300' in html and 'stars in a year' in html and 'GitHub' in html
    assert 'onUpdate:draw' in ''.join(js)  # counts up
    _, js, _ = run(_scene('figure', value='1,300 to 2,600', mode='lock'))
    assert 'SplitText.create("#s1n"' in ''.join(js) and 'nr-snap' in ''.join(js)


def test_plugins_are_registered_once():
    assert dg.preamble() == 'gsap.registerPlugin(DrawSVGPlugin,MorphSVGPlugin,MotionPathPlugin,SplitText);'
    assert all(f'assets/{p}.min.js' in dg.scripts() for p in dg.PLUGINS)


# ---------- steps ----------
def test_a_diagram_persists_across_turns():
    sc = [dict(_scene('plot'), t=0.0), {'type': 'plot', 'id': 'growth', 'step': 2, 't': 3.0, 'marks': [3.5]},
          {'type': 'plot', 'id': 'growth', 't': 6.0, 'marks': [6.5]}, {'type': 'flow', 't': 9.0, 'marks': [9.5]},
          {'type': 'plot', 'id': 'growth', 'step': 3, 't': 12.0, 'marks': [12.5]}]
    dg.link(sc)
    assert [s.get('_step') for s in sc] == [1, 2, 3, None, 3]
    assert [dg.continues(s) for s in sc] == [False, True, True, False, False]
    assert all(s['_decl']['series'] == SERIES for s in sc if s['type'] == 'plot')
    assert sc[1]['transition'] == 'step'
    assert dg.state('plot', sc[0]['_decl'], 2) == {'series': [0], 'mark': [[0, 2]]}


def test_a_diagram_in_one_turn_plays_its_steps_as_sections():
    sc = [dict(_scene('pipeline'), t=1.0, marks=[1.5, 2.5, 3.5, 4.5]), {'type': 'flow', 't': 6.0, 'marks': [6.5]}]
    dg.link(sc)
    assert [s['type'] for s in sc] == ['pipeline'] * 3 + ['flow']
    assert [s['_step'] for s in sc[:3]] == [1, 2, 3] and [dg.continues(s) for s in sc[:3]] == [False, True, True]
    assert [s['marks'] for s in sc[:3]] == [[1.5], [2.5, 3.5], [4.5]] and sc[1]['t'] == 2.15


def test_stage_keeps_the_plate_between_steps(monkeypatch):
    monkeypatch.setattr(scenes, '_iconset', lambda prefix: {'icons': {'star': {'body': ''}}, 'width': 24, 'height': 24})
    sc = [dict(_scene('plot'), t=0.0), {'type': 'plot', 'id': 'growth', 'step': 2, 't': 3.0, 'marks': [3.5], 'title': 'b', 'beat_marks': []},
          {'type': 'plot', 'id': 'growth', 'step': 3, 't': 6.0, 'marks': [6.5], 'title': 'c', 'beat_marks': []}]
    dg.link(sc)
    js = scenes.Js()
    scenes.stage(js, sc, 9.0, dict(width=1700, lines=2, base=60), 'episode', 1920)
    leaves = [r for r in js.used if r[0] == 'leave']
    assert leaves == []  # no exit between steps of one diagram
    assert all(s['layout'] == 'plate' for s in sc)
    assert 'tl.fromTo("#s1",{"z": 420' not in ''.join(js)  # no push-in entrance for a step


# ---------- real data only ----------
def test_no_diagram_shows_a_number_that_is_not_in_the_dossier():
    i18n.use('en')
    turns = [{'id': f't{k}', 'text': x, 'story_ids': ['st1']} for k, (x, _) in enumerate(TURNS)]
    sc = [dict(s, _story='st1', t=float(k)) for k, (_, ss) in enumerate(TURNS) for s in ss]
    dg.link(sc)
    assert dg.check_data(sc, DOSSIER, turns) == []
    # numbers the dossier does not hold: in the data, in a step's fill, in a figure, in a table cell
    bad = [dict(_scene('plot'), series=[{'label': 'x', 'points': [['2022', '777']]}], _story='st1'),
           dict(_scene('cells'), fill=['55%'], _story='st1'), dict(_scene('figure'), value='9,999', _story='st1'),
           dict(_scene('table'), rows=[['A', '31']], _story='st1')]
    probs = dg.check_data(bad, DOSSIER, [])
    assert len(probs) == 4 and '777' in probs[0] and '55' in probs[1] and '9,999' in probs[2] and '31' in probs[3]
    # without a dossier, the narration of the story is the only source
    assert dg.check_data([dict(_scene('figure'), _story='st1')], {}, turns) == []
    assert dg.check_data([dict(_scene('figure'), _story='st1')], {}, turns[3:5]) != []


def test_qualitative_diagrams_show_no_numbers():
    i18n.use('en')
    for kind in ('graph', 'pipeline'):
        assert dg.unbacked(_scene(kind), set()) == []


def test_numbers_are_read_in_the_delivery_language():
    i18n.use('pt-BR')
    assert {1306.0} <= dg.numbers_in('1.306 estrelas') and 8.9 in dg.numbers_in('R$ 8,90')
    i18n.use('en')
    assert 1300.0 in dg.numbers_in('1,300 stars') and 2024.0 in dg.numbers_in('in 2024')


# ---------- the planner ----------
def test_auto_scenes_prefers_a_diagram_and_uses_stamp_and_figure_per_story():
    from newsreel import make
    i18n.use('en')
    turns = [{'id': f't{k}', 'text': x, 'story_ids': ['st1']} for k, (x, _) in enumerate(TURNS[:8])]
    out = make.auto_scenes(turns, 'Chart library', dossier=DOSSIER)
    kinds = [s['type'] for t in out for s in t.get('scenes') or []]
    assert any(k in dg.DIAGRAMS for k in kinds), kinds
    assert 'stamp' in kinds and 'figure' in kinds, kinds
    plots = [s for t in out for s in t.get('scenes') or [] if s['type'] == 'plot']
    assert len(plots) >= 2 and plots[0].get('id') and all(p.get('id') == plots[0]['id'] for p in plots)
    fig = next(s for t in out for s in t['scenes'] if s['type'] == 'figure')
    said = ' '.join(t['text'] for t in turns)
    assert dg.numbers_in(fig['value']) & dg.numbers_in(said)


# ---------- the minimal look ----------
def test_minimal_style_dresses_the_stage(config):
    from newsreel import styles
    s = styles.get('minimal')
    assert s['look'] == 'minimal' and styles.patch.__doc__
    config('minimal')
    css = scenes.page_css('episode', 1920, 1080)
    assert '.glow,.star,#disc{display:none!important}' in css and 'text-transform:uppercase' in css
    config('standard')
    assert 'display:none!important' not in scenes.page_css('episode', 1920, 1080)
    assert styles._builtin('neon')['look'] == 'standard'


# ---------- the engine (skipped where engine/node_modules is not installed, as in CI) ----------
needs_engine = pytest.mark.skipif(not ENGINE_OK, reason='engine/node_modules not installed')


@needs_engine
@pytest.mark.parametrize('short', [False, True])
def test_build_puts_every_kind_on_a_full_frame(tmp_path, config, short):
    config()
    unit = make_unit(tmp_path / 'ed', short=short)
    project, rep = scenes.build(unit)
    html = (project / 'index.html').read_text(encoding='utf-8')
    for p in dg.PLUGINS:
        assert (project / 'assets' / f'{p}.min.js').exists() and f'assets/{p}.min.js' in html
    assert dg.preamble() in html and 'drawSVG' in html and 'morphSVG' in html and 'motionPath' in html and 'SplitText.create' in html
    tl = rep['timeline']
    assert [x['type'] for x in tl[:3]] == ['plot'] * 3 and [x['transition'] for x in tl[1:3]] == ['step', 'step']
    assert set(dg.FULL) <= set(rep['types'])


@needs_engine
def test_build_stops_on_an_invented_number(tmp_path, config):
    config()
    unit = make_unit(tmp_path / 'ed')
    d = util.read(unit); d['script_turns'][-1]['scenes'][0]['value'] = '4,200'; util.write(unit, d)
    with pytest.raises(SystemExit, match='Numbers outside the dossier'):
        scenes.build(unit)


def _frame_hash(project, at):
    out = project.parent / f'f{at}.png'
    scenes.snapshot(project, at, out)
    return hashlib.sha256(out.read_bytes()).hexdigest()


@needs_engine
@pytest.mark.skipif(not os.environ.get('NEWSREEL_RENDER_TESTS'), reason='renders frames: set NEWSREEL_RENDER_TESTS=1')
def test_plugins_render_the_same_frame_twice(tmp_path, config):
    """Each plugin under HyperFrames seeking: the same frame rendered by two separate renders has the same hash."""
    config()
    unit = make_unit(tmp_path / 'ed')
    project, rep = scenes.build(unit)
    starts = {x['type']: x['t'] for x in rep['timeline']}
    # DrawSVG (plot drawing), MorphSVG (plot rescaling, step 3), MotionPath (pipeline token), SplitText (stamp words)
    at = [round(starts['plot'] + 1.4, 2), round(rep['timeline'][2]['t'] + .6, 2), round(starts['pipeline'] + 2.2, 2), round(starts['stamp'] + .7, 2)]
    first = [_frame_hash(project, a) for a in at]
    shutil.copytree(project, tmp_path / 'again')
    second = [_frame_hash(tmp_path / 'again', a) for a in at]
    assert first == second
