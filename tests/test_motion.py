"""The motion language (newsreel/motion.py): tokens, primitives, families, and the lint that keeps raw GSAP eases out
of the scene kinds."""
import ast
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

import pytest

from newsreel import motion, scenes

ROOT = Path(__file__).resolve().parents[1]
SCENE_FILES = ('scenes.py', 'scenes_more.py', 'scenes_extra.py', 'scenes_media.py', 'scenes_short.py', 'scenes_evidence.py',
               'scenes_diagram.py')
RAW_EASE = re.compile(r'["\'](power[0-4]|sine|back|elastic|bounce|expo|circ|quad|cubic|quart|quint|strong|steps)(\.(in|out|inOut)\b|\()'
                      r'|ease:\s*[EB]\b|ease:\s*"(?!nr-)|\'"none"\'')


def _items(n=3):
    return [{'icon': 'lucide:star', 'label': f'Item {k}', 'value': f'{20 + 10 * k}%', 'tone': 'good', 'note': 'n'} for k in range(n)]


def sample(kind):
    side = {'icon': 'lucide:star', 'label': 'Side', 'value': '10', 'tone': 'good', 'n': 1}
    return dict(type=kind, title='Title', icon='lucide:star', name='Name', sub='Sub', to='42', label='Label', pct='60%',
                pct_label='of all', value='4.5', text='a short quote said out loud', lines=[{'text': 'npm i x'}] * 3, into='All',
                items=_items(), left=side, right={**side, 'n': 2}, before={'value': '100', 'label': 'before'},
                after={'value': '20', 'label': 'after'}, badge='Badge', then={'value': '7', 'label': 'then'},
                src='assets/photos/a.jpg', srcs=['assets/photos/a.jpg'] * 3, credit='Acme', shots=[{'label': 'One', 'icon': 'lucide:star'}, {'label': 'Two', 'icon': 'lucide:star'}], marks=[1.0, 1.6, 2.2, 2.8, 3.4], beat_marks=[],
                page_size=[1280, 900], boxes=[[[100, 400, 60, 22]], [[166, 400, 80, 22]]], quote='two words', page='https://acme.example/news')


@pytest.fixture(autouse=True)
def _clean():
    """The scenes write the marks they use and the sound cues to module state: leave none to the next test."""
    from newsreel import sound
    yield
    scenes.USED.clear(); sound.CUES.clear()


@pytest.fixture
def icons(monkeypatch):
    monkeypatch.setattr(scenes, '_iconset', lambda prefix: {'icons': {'star': {'body': '<path d="M0 0"/>'}, 'sparkles': {'body': ''}},
                                                            'width': 24, 'height': 24})


def run(kind, t=.5, first=False, family=None):
    js = scenes.Js(); js.first = first; js.family = family or getattr(scenes.SCENES[kind], 'family', None) or 'grow'
    html = scenes.SCENES[kind]('s1', sample(kind), t, 6.0, js)
    return html, js


def _kinds():
    return sorted(scenes.SCENES)


# ---------- the lint: no raw ease outside motion.py ----------
def test_no_raw_ease_strings_outside_motion():
    hits = []
    for f in sorted((ROOT / 'newsreel').rglob('*.py')):
        if f.name == 'motion.py':
            continue
        for n, line in enumerate(f.read_text(encoding='utf-8').splitlines(), 1):
            if RAW_EASE.search(line):
                hits.append(f'{f.relative_to(ROOT)}:{n}: {line.strip()[:120]}')
    assert not hits, 'Raw GSAP eases outside newsreel/motion.py (use an ease token):\n' + '\n'.join(hits)


def test_scene_calls_name_eases_by_token():
    bad = []
    for name in SCENE_FILES:
        tree = ast.parse((ROOT / 'newsreel' / name).read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == 'js'):
                continue
            pos = {'f': 5, 'to': 4, 'move': 4}.get(node.func.attr)
            args = [kw.value for kw in node.keywords if kw.arg in ('ease', 'ease_name')]
            if pos is not None and len(node.args) > pos:
                args.append(node.args[pos])
            for a in args:
                opts = [a.body, a.orelse] if isinstance(a, ast.IfExp) else [a]  # 'drift' if f else 'linear'
                if not all(isinstance(o, ast.Constant) and o.value in motion.EASES for o in opts):
                    bad.append(f'{name}:{node.lineno}: {ast.unparse(a)}')
    assert not bad, bad


def test_unknown_tokens_stop_the_build():
    with pytest.raises(SystemExit):
        motion.ease('power3.out')
    with pytest.raises(SystemExit):
        motion.dur('slowish')
    with pytest.raises(SystemExit):
        motion.family_from('teleport')
    assert motion.ease('settle') == '"nr-settle"' and motion.ease('linear') == '"none"' and motion.dur('quick') == .24


def test_tokens_and_curves():
    assert motion.DUR == {'instant': .12, 'quick': .24, 'base': .4, 'slow': .7, 'travel': 1.0}
    assert {'enter', 'exit', 'emphasis', 'settle', 'travel', 'snap'} <= set(motion.CURVES)
    for name, path in motion.CURVES.items():
        segs = list(motion._segments(path))
        assert segs[0][0] == (0, 0) and segs[-1][3] == (1, 1), name
        xs = [p[0] for s in segs for p in s]
        assert all(0 <= x <= 1 for x in xs), name
    pre = motion.preamble()
    assert pre.startswith('gsap.registerPlugin(CustomEase);') and all(f'"nr-{k}"' in pre for k in motion.CURVES)
    assert motion.peak('settle')[0] > 1 and motion.peak('exit')[1] > .6  # an exit is fastest at its end: cut there


# ---------- families ----------
def test_each_kind_declares_a_family_and_the_families_are_balanced():
    fams = {k: getattr(f, 'family', 'missing') for k, f in scenes.SCENES.items()}
    assert 'missing' not in fams.values(), [k for k, v in fams.items() if v == 'missing']
    count = Counter(v for v in fams.values() if v)
    assert set(count) == set(motion.FAMILIES)
    for fam, n in count.items():
        assert n >= 3, (fam, n)
        assert n <= .3 * len(fams), (fam, n)


def test_each_kind_arrives_in_its_family(icons):
    for kind in _kinds():
        _, js = run(kind)
        fams = [r[1] for r in js.used if r[0] == 'arrive']
        assert fams, f'{kind} has no js.arrive'
        assert js.family in fams, (kind, js.family, fams)


def test_emitted_eases_are_registered_tokens(icons):
    allowed = {f'nr-{k}' for k in motion.CURVES} | set(motion.BUILTIN.values())
    for kind in _kinds():
        _, js = run(kind)
        code = ''.join(js)
        used = set(re.findall(r'ease:"([^"]+)"', code))
        assert used <= allowed, (kind, used - allowed)
        assert 'Math.random' not in code and 'Date.now' not in code


class _Tree(HTMLParser):
    def __init__(self):
        super().__init__(); self.stack = []; self.cards = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs); cls = (a.get('class') or '').split()
        if tag in ('br', 'img', 'path', 'circle', 'rect', 'line', 'ellipse'):
            return
        self.stack.append((a.get('id'), cls))
        if 't' in cls and not a.get('id'):
            for id_, c in self.stack[:-1]:
                if id_ and 'card' in c:
                    self.cards[id_] = True

    def handle_endtag(self, tag):
        if tag not in ('br', 'img', 'path', 'circle', 'rect', 'line', 'ellipse') and self.stack:
            self.stack.pop()


def test_cards_with_text_cascade(icons):
    """Overlap: a card's own texts trail the card (js.cascade, which js.arrive does by default)."""
    missing = []
    for kind in _kinds():
        html, js = run(kind)
        tree = _Tree(); tree.feed(html)
        cascaded = {r[2] for r in js.used if r[0] == 'cascade'}
        missing += [f'{kind}:#{c}' for c in tree.cards if f'#{c}' not in cascaded and not any(f'#{c}' == s.split()[0] for s in cascaded)]
    assert not missing, missing


def test_first_frame_is_already_there(icons):
    js = scenes.Js(); js.first = True; js.family = 'slide-from-edge'
    js.arrive('#a', 0, to=dict(rotationY=8))
    assert '"opacity": 1' in js[0] and not any('cascade' == r[0] for r in js.used)


# ---------- primitives ----------
def test_arrive_overshoots_settles_and_trails():
    js = scenes.Js(); js.family = 'grow'
    js.arrive('#c', 1.0, to=dict(rotationY=8), anticipate='#src')
    code = ''.join(js)
    assert 'tl.to("#src",{scale:0.94' in code  # anticipation: the source winds up first
    assert '"scale": 0.04' in code and '"rotationY": 8' in code and 'ease:"nr-settle"' in code
    assert 'tl.fromTo("#c .t:not([id])"' in code and 'stagger:0.033' in code  # the text trails by frames


def test_fast_moves_smear_slow_ones_do_not():
    js = scenes.Js(); js.arrive('#a', 1, family='slide-from-edge')
    assert any(r[0] == 'smear' and r[1] == 'x' for r in js.used)
    code = ''.join(js)
    assert 'blur(' in code and 'clearProps:"filter"' in code and 'scaleX:1.14' in code
    js = scenes.Js(); js.arrive('#a', 1, family='grow')
    assert not any(r[0] == 'smear' for r in js.used)
    js = scenes.Js(); js.smear = False; js.arrive('#a', 1, family='slide-from-edge')
    assert not any(r[0] == 'smear' for r in js.used)


def test_exits_mirror_the_family():
    js = scenes.Js(); js.leave('#s1', 2.0, 'drop'); js.leave('#s2', 3.0, 'slide-from-edge', side=1)
    assert '"y": 360' in js[0] and '"x": -700' in js[1] and 'nr-exit' in js[0]
    assert all(motion.family_to(f)[0] for f in motion.FAMILIES)


def test_reveal_is_a_wipe_and_type_on_clears_its_mask():
    js = scenes.Js(); js.reveal('#l', 1, 'up')
    assert 'inset(100% 0% 0% 0%)' in js[0] and 'clearProps' in js[0] and 'opacity' not in js[0]
    js = scenes.Js(); js.arrive('#c', 1, family='type-on')
    assert 'steps(12)' in js[0] and '"clearProps": "clipPath"' in js[0]


def test_living_idle_is_on_the_timeline():
    js = scenes.Js()
    js.idle('#c', 1, 11, 'sweep', drift=dict(rotationY=-8))
    js.idle('#n', 1, 11, 'tremble'); js.idle('#k', 1, 11, 'blink'); js.idle('#b', 1, 11, 'breathe')
    code = ''.join(js)
    assert '"--mx-sweep":"160%"' in code and 'repeat:3' in code and 'nr-drift' in code
    assert code.count('tl.to("#n",{rotation:"+=1.6"') == 4 and 'repeatDelay:.49' in code and 'scale:1.025' in code
    assert 'Math.random' not in code


def test_a_hold_is_a_deliberate_still():
    sc = [{'type': 'flow', 't': 0.0, 'marks': [1.0], 'beat_marks': []}, {'type': 'terminal', 't': 5.4, 'marks': [6.0], 'beat_marks': []}]
    assert scenes.gaps(sc, 7.0) == [(1.0, 4.4)]
    js = scenes.Js(); js.hold(1.4, 1.2)
    assert scenes.gaps(sc, 7.0, js.holds) == []
    assert scenes.fill_gaps(sc, 7.0, js.holds) == [] and sc[0]['beat_marks'] == []
    assert scenes.fill_gaps(sc, 7.0) == [(0, 3.2)] and sc[0]['beat_marks'] == [3.2]
    js.hold(0, 9)
    assert js.holds[-1] == (0, motion.HOLD_MAX)


def test_stage_picks_a_family_for_a_kind_that_does_not_care(icons):
    sc = [dict(sample('brand'), t=0.0, marks=[]), dict(sample('brand'), t=3.0, marks=[]), dict(sample('counter'), t=6.0)]
    scenes.families(sc)
    assert sc[0]['_family'] != sc[1]['_family'] and sc[2]['_family'] == 'slide-from-edge'
    js = scenes.Js()
    scenes.stage(js, sc, 9.0, dict(width=900, lines=2, base=72))
    leaves = [r for r in js.used if r[0] == 'leave']
    assert [r[1] for r in leaves] == [sc[0]['_family'], sc[1]['_family']]


def test_primitives_give_their_sound_on_an_action_mark(icons):
    from newsreel import sound
    sound.CUES.clear(); scenes.USED.clear(); scenes.USED.add(2.0)
    js = scenes.Js(); js.family = 'drop'
    js.arrive('#a', 1.9)  # lands on the word at 2.0
    js.arrive('#b', 4.0)  # no word there: silent
    js.emphasize('#c', 2.0)
    assert [(c['at'], c['family']) for c in sound.CUES] == [(2.0, 'impact'), (2.0, 'tick')]


def test_the_edit_check_reads_the_family_as_the_entrance():
    from newsreel import check_edit
    sc = [{'type': 'counter', 't': 0.0, 'title': 'One', 'marks': [1.0], '_family': 'slide-from-edge'},
          {'type': 'chat', 't': 3.0, 'title': 'Two', 'marks': [4.0], '_family': 'from-source', 'items': [{'label': 'Hi'}]}]
    tl = check_edit.scene_timeline(sc, 6.0, 6.0)
    assert [x['entrance'] for x in tl] == ['first', 'from-source']
    assert [x['words'] for x in tl] == [1, 2]  # build-time fields are not words on screen
