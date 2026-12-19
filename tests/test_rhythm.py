"""The pacing arc (issue #184): words by meaning, the edit plan, the per-section gap rule and nr check-rhythm."""
import json
import shutil
from pathlib import Path

import pytest

from newsreel import i18n, make, rhythm, scenes
from newsreel.util import read, write

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / 'examples' / 'openui'


@pytest.fixture
def en():
    i18n.use({'language': 'en-US'})
    yield rhythm.lexicon()
    i18n.use({})


def _turns(texts, story=None, dur=None):
    """Turns with measured times: `texts` -> [(text, story id)], 2.5 words a second."""
    out, at = [], 0.0
    for k, x in enumerate(texts):
        text, sid = (x, story) if isinstance(x, str) else x
        d = dur or len(text.split()) / 2.5
        out.append({'id': f't{k}', 'text': text, 'story_ids': [sid] if sid else [], 'start': round(at, 3), 'duration': round(d, 3)})
        at += d + .1
    return out


def _words(turns):
    return {t['id']: [(w, round(t['start'] + i * t['duration'] / len(t['text'].split()), 3)) for i, w in enumerate(t['text'].split())]
            for t in turns}


# ------------------------------------------------------------------ words by meaning
def test_kind_of_finds_numbers_names_change_verbs_and_negations(en):
    k = lambda w, p='said': rhythm.kind_of(w, p, en)  # noqa: E731
    assert k('80,000') == 'number' and k('twelve') == 'number'
    assert k('OpenAI') == 'entity' and k('GitHub') == 'entity' and k('EU') == 'entity' and k('Microsoft') == 'entity'
    assert rhythm.kind_of('The', None, en) == 'filler' and rhythm.kind_of('Prices', 'end.', en) == 'content'  # a sentence's start
    assert k('dropped') == 'change' and k('launched') == 'change' and k('banned') == 'change'
    assert k('not') == 'negation' and k("don't") == 'negation' and k('never') == 'negation'
    assert k('so') == 'filler' and k('important') == 'content'


def test_portuguese_change_verbs_and_negations():
    i18n.use({'language': 'pt-BR'})
    try:
        lex = rhythm.lexicon()
        assert rhythm.kind_of('caiu', 'preço', lex) == 'change' and rhythm.kind_of('lançou', 'empresa', lex) == 'change'
        assert rhythm.kind_of('não', 'mas', lex) == 'negation' and rhythm.kind_of('1.300', None, lex) == 'number'
        assert rhythm.kind_of('abril', 'em', lex) != 'change'  # "abr..." the month is not "abriu"
    finally:
        i18n.use({})


def test_action_words_rank_meaning_over_every_sixth_word(en):
    text = 'Today the company said that its free plan dropped from one hundred to 20 messages and Google did not follow.'
    got = rhythm.action_words(text, lex=en)
    assert {'dropped', 'Google'} <= set(got) and ({'20', 'hundred'} & set(got))
    assert 'the' not in got and 'plan' not in got  # the old rule took words 0, 6, 12 (Today, plan, to)


def test_pick_actions_leaves_filler_stretches_to_the_camera():
    cand = [(1.0, 'the', 0), (1.6, 'really', 0), (2.2, 'big', 1), (3.0, 'openai', 3), (4.0, 'so', 0), (5.0, 'and', 0),
            (6.0, 'well', 0), (9.0, 'twenty', 4)]
    got = rhythm.pick_actions(cand, 0.0, lambda t: 3.0)
    assert [cand[i][1] for i in got] == ['openai', 'twenty']  # 4-6 s has only fillers: no action there
    need = rhythm.pick_actions(cand, 0.0, lambda t: 3.0, need=3)
    assert len(need) == 3 and 2 in need  # a third item takes the best remaining word, not a filler
    held = rhythm.pick_actions(cand, 0.0, lambda t: 3.0, avoid=[(2.5, 1.0)])
    assert 3 not in held  # no action inside a declared hold


# ------------------------------------------------------------------ the plan
def test_sections_and_beats_of_a_multi_story_episode(en):
    texts = ([('OpenAI launched a model that writes 80,000 lines a day.', 'a')] * 6 + [('Google cut prices by half for every developer today.', 'b')] * 8
             + [('Meta did not ship the update; the EU banned it in March.', 'c')] * 8 + [('Thanks for watching, see you tomorrow.', None)])
    turns = _turns(texts)
    turns[10]['emotion'] = 'surprised'
    plan = rhythm.make(turns, _words(turns), 'episode', rhythm.settings('episode'))
    names = [s['name'] for s in plan['sections']]
    assert names[:2] == ['hook', 'setup'] and names[-1] == 'close' and 'payoff' in names and any(n.startswith('story') for n in names)
    assert plan['sections'][0]['change_seconds'] == [1.5, 2.5] and plan['sections'][1]['max_gap'] == 3.6
    kinds = [b['type'] for b in plan['beats']]
    assert kinds.count('progress') == 2 and kinds.count('burst') >= 2  # stories b and c start: burst + index each
    assert any(b['type'] == 'interrupt' and 25 <= b['t'] <= 40 for b in plan['beats'])
    hold = next(b for b in plan['beats'] if b['type'] == 'hold')
    reveal = next(b for b in plan['beats'] if b['type'] == 'reveal')
    assert reveal['t'] == pytest.approx(hold['t'] + hold['d'], abs=.01)
    marks = sorted([0.0] + [b['t'] for b in plan['beats'] if b['type'] in ('interrupt', 'rehook')] + [plan['speech']])
    assert max(b - a for a, b in zip(marks, marks[1:])) <= 120  # a reset at least every 120 s
    assert rhythm.make(turns, _words(turns), 'episode') == rhythm.make(turns, _words(turns), 'episode')  # deterministic


def test_rehook_sentence_teases_the_next_story_and_long_form_beats_interrupt(en):
    turns = _turns([('First story about OpenAI and its new model.', 'a'), ('But there is more: Google answered today.', 'a'),
                    ('Google cut its prices by half.', 'b')] + [('More words about Google and its 20 plans.', 'b')] * 20)
    turns[2]['scenes'] = [{'type': 'counter', 'title': 'Google *halves* prices', 'on': ['half']}]
    plan = rhythm.make(turns, _words(turns), 'episode', retention_beats=[{'at_seconds': 55, 'what': 'the twist'}])
    rh = next(b for b in plan['beats'] if b['type'] == 'rehook')
    assert rh['text'] == 'Google halves prices' and rh['turn'] == 't1'
    assert any(b['type'] == 'interrupt' and abs(b['t'] - 55) < 6 and 'retention beat' in b['why'] for b in plan['beats'])


def test_settings_read_the_reference_profile_targets(monkeypatch):
    conf = {'short': {'hook': {'shot_seconds': [0.8, 1.6]}}, 'reset_seconds': 90}
    monkeypatch.setattr(rhythm, 'cfg', lambda k: conf if k == 'video.rhythm' else None)
    s = rhythm.settings('short')
    assert s['hook']['change_seconds'] == [0.8, 1.6] and s['hook']['source'] == 'reference profile' and s['reset_seconds'] == 90
    assert rhythm.settings('episode')['hook']['change_seconds'] == [1.5, 2.5]


def test_variable_gap_rule_per_section_with_holds_and_moving_media():
    secs = [{'name': 'hook', 'start': 0, 'end': 15, 'density': 'hook', 'change_seconds': [1.5, 2.5], 'max_gap': 3.0},
            {'name': 'story 1', 'start': 15, 'end': 60, 'density': 'body', 'change_seconds': [3, 6], 'max_gap': 6.0, 'moving_hold': 8.0}]
    lim = lambda a, k: rhythm.max_gap(secs, a, k)  # noqa: E731
    sc = [{'type': 'counter', 't': 0.0, 'marks': [3.4], 'beat_marks': []}, {'type': 'towers', 't': 20.0, 'marks': [25.5], 'beat_marks': []},
          {'type': 'photo', 't': 30.0, 'marks': [], 'beat_marks': []}, {'type': 'counter', 't': 37.5, 'marks': [44.0], 'beat_marks': []}]
    bad = scenes.gaps(sc, 48.0, (), lim)
    assert (0.0, 3.4) in bad  # 3.4 s is too long in the hook, fine under the old flat rule
    assert not any(a == 20.0 for a, _ in bad) and not any(a == 30.0 for a, _ in bad)  # body: 5.5 s; a moving photo: 7.5 s
    assert (37.5, 6.5) in bad
    assert (0.0, 3.4) not in scenes.gaps(sc, 48.0, [(0.5, 1.0)], lim)  # a declared hold is exempt
    assert scenes.gaps(sc, 48.0) and (20.0, 5.5) in scenes.gaps(sc, 48.0)  # no limit: the flat MAX_GAP as before


# ------------------------------------------------------------------ the check
def _plan(speech=90.0):
    S = rhythm.settings('episode')
    return {'speech': speech, 'sections': [
        {'name': 'hook', 'start': 0, 'end': 15, 'density': 'hook', **rhythm._target(S, 'hook')},
        {'name': 'setup', 'start': 15, 'end': 60, 'density': 'setup', **rhythm._target(S, 'setup')},
        {'name': 'story 1', 'start': 60, 'end': speech, 'density': 'body', **rhythm._target(S, 'body')}],
        'beats': [{'type': 'interrupt', 't': 30.0, 'd': 1.0}]}


def _even(a, b, step):
    out, t = [], a
    while t < b:
        out.append((round(t, 2), 'action')); t += step
    return out


def test_check_passes_an_arc_and_fails_each_of_its_four_rules():
    S = rhythm.settings('episode')
    good = _even(0, 15, 2.0) + _even(15, 60, 3.1) + [(31.0, 'interrupt'), (30.0, 'interrupt')] + _even(60, 90, 4.4) + _even(40, 42.4, .6)
    got = rhythm.evaluate(_plan(), good, 90.0, S)
    assert got['ok'], got['problems']
    assert got['arc']['ratio'] >= 1.5
    flat = _even(0, 90, 2.0)
    codes = {p['code'] for p in rhythm.evaluate(_plan(), flat, 90.0, S)['problems']}
    assert {'density', 'monotony', 'interrupt'} <= codes  # the body is twice as dense as its range, and every gap is 2 s
    no_int = rhythm.evaluate({**_plan(), 'beats': []}, good, 90.0, S)
    assert 'interrupt' in {p['code'] for p in no_int['problems']}
    long = _plan(300.0)
    long_ev = _even(0, 15, 2.0) + _even(15, 60, 3.1) + _even(60, 300, 4.4) + [(30.0, 'interrupt')]
    resets = [p for p in rhythm.evaluate(long, long_ev, 300.0, S)['problems'] if p['code'] == 'reset']
    assert resets and '270 s without an interrupt' in resets[0]['message']
    unbuilt = rhythm.evaluate(_plan(), _even(0, 90, 3.0), 90.0, S)  # the plan asks for it, but the build did not make it
    assert 'interrupt' in {p['code'] for p in unbuilt['problems']}


def test_timeline_reads_the_rhythm_at_a_glance():
    plan = _plan()
    ev = _even(0, 15, 2.0) + _even(15, 60, 3.1) + [(30.0, 'interrupt')] + _even(60, 90, 4.4)
    got = rhythm.evaluate(plan, ev, 90.0, rhythm.settings('episode'))
    text = rhythm.timeline(plan, ev, got['sections'])
    lines = text.splitlines()
    assert lines[1].split()[0] == 'hook' and 'I' in text and ('MISS' in text or 'ok' in text)
    assert len(lines[1].split()[3]) == 15  # one character a second


# ------------------------------------------------------------------ the demo edition (examples/openui)
@pytest.fixture
def demo(tmp_path):
    shutil.copytree(DEMO, tmp_path / 'ed')
    unit = tmp_path / 'ed' / 'shorts' / 'github' / 'short.json'
    yield unit
    i18n.use({})


def _automatic(unit):
    d = read(unit); i18n.use(d)
    for t in d['script_turns']:
        t.pop('scenes', None)
    d['script_turns'] = make.auto_scenes(d['script_turns'], d['title'], need=make.min_kinds('short'))
    write(unit, d)
    make.pace(unit)
    return read(unit)


def test_demo_automatic_scenes_land_on_meaning_and_open_denser(demo, monkeypatch):
    d = _automatic(demo)
    aligned = read(demo.parent / 'audio' / 'captions-aligned.json')
    built = []
    for t in d['script_turns']:
        if t.get('scenes'):
            built += scenes.resolve(dict(lines=[t]), [t], aligned, zero_first=False)
    built[0]['t'] = 0.0
    m = rhythm.meaning(built, aligned)
    assert m['actions'] >= 10 and m['share'] >= .7, m  # a number, a name, a verb of change or a negation
    plan = rhythm.write_plan(demo)
    assert rhythm.path_of(demo).exists() and plan['format'] == 'short' and plan['timed']
    assert any(b['type'] == 'interrupt' and 25 <= b['t'] <= 40 for b in plan['beats'])
    speech = plan['speech']
    secs = plan['sections']
    scenes.fill_gaps(built, speech, [], lambda a, k: rhythm.max_gap(secs, a, k))
    ev = sorted([(s['t'], 'scene') for s in built] + [(x, 'action') for s in built for x in s['marks'] + s.get('beat_marks', [])])
    arc = rhythm.evaluate(plan, ev, speech, rhythm.settings('short'))['arc']
    assert arc['ratio'] >= 1.5, arc  # the first 15 s at least 1.5 times as dense as the body


def test_plan_file_kept_when_edited_and_replanned_when_the_script_changes(demo):
    plan = rhythm.write_plan(demo)
    f = rhythm.path_of(demo)
    edited = {**plan, 'beats': plan['beats'] + [{'type': 'reveal', 't': 12.4}]}
    write(f, edited)
    assert rhythm.write_plan(demo)['beats'] == edited['beats']  # a person's edit stays
    assert 12.4 in scenes.reveals_of([], demo.parent / 'video' / 'project')  # the sound reads the plan's reveals
    d = read(demo); d['script_turns'][0]['text'] += ' Changed.'; write(demo, d)
    assert rhythm.load(demo)['beats'] != edited['beats']  # other words: planned again


def test_build_stages_the_beats(demo):
    i18n.use(read(demo))
    plan = {'beats': [{'type': 'burst', 't': 5.0, 'cuts': 4, 'every': .5}, {'type': 'hold', 't': 9.0, 'd': 1.0},
                      {'type': 'interrupt', 't': 30.0, 'd': 1.0, 'word': 'WhatsApp'},
                      {'type': 'rehook', 't': 40.0, 'd': 1.2, 'text': 'The next <story>'},
                      {'type': 'progress', 't': 50.0, 'n': 2, 'of': 3, 'd': 1.6}]}
    js = scenes.Js()
    html, ev = rhythm.stage(js, plan, [{'t': 0.0}], 70.0, 'short', 1080)
    code = ''.join(js)
    assert code.count('"#pulse"') == 5
    assert '#rk2' in code and 'id="rk2"' in html and 'WhatsApp' in html and '&lt;story&gt;' in html and '2 / 3' in html
    assert js.holds == [(9.0, 1.0)]
    assert [k for _, k in ev].count('cut') == 5 and (30.0, 'interrupt') in ev and (31.0, 'interrupt') in ev
    assert 'Math.random' not in code and 'power' not in code


def test_check_rhythm_reads_the_scene_report(demo):
    rhythm.write_plan(demo)
    plan = read(rhythm.path_of(demo))
    rep = {'rhythm': {'speech': plan['speech'], 'sections': plan['sections'],
                      'events': [[t, 'action'] for t, _ in _even(0, plan['speech'], 2.2)] + [[b['t'], 'interrupt'] for b in plan['beats'] if b['type'] == 'interrupt'],
                      'meaning': {'share': .8}}}
    write(demo.parent / 'video' / 'scene-report.json', rep)
    got = rhythm.check(demo)
    assert (demo.parent / 'video' / 'rhythm-report.json').exists() and got['timeline'].startswith('  section')
    assert {p['code'] for p in got['problems']} <= {'density', 'monotony'}
    assert json.loads((demo.parent / 'video' / 'rhythm-report.json').read_text(encoding='utf-8'))['meaning'] == {'share': .8}
