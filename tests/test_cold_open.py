"""The cold open (#180): the first seconds show the strongest fact, the logo comes back as a short sting, the loop turn
shows a teaser of the stories to come, the first scene moves from frame 0, and `nr validate` checks it."""
from unittest import mock

import pytest

from newsreel import checks, i18n, make, scenes, scenes_hook

LONG = 'A Apple lançou hoje um recurso novo que muda o uso do celular para milhões de pessoas no Brasil e no mundo inteiro. '
TITLE = 'OpenAI corta preço em 80%'


@pytest.fixture(autouse=True)
def _no_icon_sets(monkeypatch):
    # CI has no icon sets installed (engine/node_modules): the drawing of an icon is not what these tests check.
    monkeypatch.setattr(scenes.ml, 'icon', lambda name, size=64, color='currentColor': f'<svg data-icon="{name}"></svg>')


def _turns():
    return [{'id': 't0', 'text': 'A OpenAI cortou o preço do modelo em 80% nesta terça.', 'story_ids': ['a']},
            {'id': 't1', 'text': LONG, 'story_ids': ['a']},
            {'id': 't2', 'text': 'Neste vídeo você vai ver quanto custa, quem ganha e qual ferramenta grátis chegou ao GitHub hoje.', 'story_ids': ['a']},
            {'id': 't3', 'text': LONG * 2, 'story_ids': ['a']},
            {'id': 't4', 'text': 'Este é o Canal Teste, com Ana, e hoje é quarta, e a gente segue com a notícia principal do dia.', 'story_ids': ['a']},
            {'id': 't5', 'text': 'O Google lançou o Gemini com dois milhões de tokens de contexto para todos os usuários.', 'story_ids': ['b']},
            {'id': 't6', 'text': 'O repositório OpenUI ganhou 1.300 estrelas num dia no GitHub.', 'story_ids': ['c']},
            {'id': 't7', 'text': 'Este vídeo foi feito com IA.'}]


def _auto(turns=None, photos=None):
    i18n.use('pt-BR')
    with mock.patch.object(checks, 'cfg', lambda k, d=None: {'channel.name': 'Canal Teste'}.get(k, d)):
        return make.auto_scenes(turns or _turns(), TITLE, {}, photos or {'b': {'file': 'images/b.png', 'credit': 'Google'}})


def test_the_episode_opens_on_a_content_scene_not_the_logo():
    out = _auto()
    assert out[0]['scenes'][0]['type'] != 'brand'
    early = [s['type'] for t, at in zip(out, checks.est_starts(out)) if at < checks.HOOK_SECONDS for s in t['scenes']]
    assert 'brand' not in early  # the logo card stays out of the first 30 s


def test_the_brand_sting_sits_at_the_identification_turn():
    out = _auto()
    assert checks.ident_turn(out, ['Canal Teste']) == 4
    sting, after = out[4]['scenes']
    assert sting == {'type': 'brand', 'title': TITLE, 'sting': True}
    assert after['type'] != 'brand' and after['at'] in out[4]['text'] and all(w in out[4]['text'] for w in after['on'])


def test_no_sting_inside_the_first_seconds():
    turns = _turns()
    turns[1]['text'] = 'Este é o Canal Teste, com Ana, e hoje é quarta.'  # identification at ~4 s
    out = _auto(turns)
    assert not any(s.get('sting') for t in out for s in t['scenes'])


def test_the_loop_turn_shows_a_teaser_of_the_stories_to_come():
    out = _auto()
    assert checks.loop_turn(out) == 2
    teaser = out[2]['scenes'][0]
    assert teaser['type'] == 'teaser' and 2 <= len(teaser['shots']) <= 3
    assert teaser['images'] == ['images/b.png'] and any(s.get('img') == 0 for s in teaser['shots'])
    assert out[2]['scenes'][1]['type'] != 'teaser'


def test_teaser_shots_last_between_the_bounds_and_cut_hard():
    lo, hi = checks.TEASER_SHOT
    for span, n in ((2.25, 3), (5.0, 3), (1.3, 3), (2.0, 2)):
        plan = scenes_hook.plan(10.0, 10.0 + span, n)
        assert all(lo - 1e-6 <= d for _, d in plan[:-1]) and all(d <= hi + 1e-6 for _, d in plan[:-1])
    js = scenes.Js()
    html = scenes_hook.teaser('s3', {'shots': [{'label': 'Apple', 'icon': 'lucide:star'}, {'label': 'Google', 'img': 0}],
                                     'srcs': ['assets/photos/b.png']}, 10.0, 11.5, js)
    code = ''.join(js)
    assert 'assets/photos/b.png' in html and 'tl.set("#s3k1",{autoAlpha:1},10.750)' in code
    assert 'tl.set("#s3k0",{autoAlpha:0},10.750)' in code  # a cut, no cross-fade


def test_holds_bound_the_sting_and_the_teaser():
    sc = [{'type': 'counter', 't': 0.0, 'marks': [1.0]}, {'type': 'brand', 'sting': True, 't': 40.0, 'marks': []},
          {'type': 'flow', 't': 44.0, 'marks': [45.0]}, {'type': 'teaser', 'shots': [{}, {}, {}], 't': 50.0, 'marks': []},
          {'type': 'flow', 't': 50.2, 'marks': [53.0]}]
    scenes.holds(sc)
    assert 1.2 <= sc[2]['t'] - sc[1]['t'] <= 1.8
    assert 1.2 <= sc[4]['t'] - sc[3]['t'] <= 2.7


def test_the_first_scene_settles_from_frame_zero():
    js = scenes.Js()
    sc = [{'type': 'counter', 't': 0.0, 'marks': [0.8], 'beat_marks': [], 'title': '*3* programs', 'icon': 'lucide:star',
           'name': 'x', 'to': '3', 'label': 'programs'},
          {'type': 'brand', 't': 3.0, 'marks': [], 'beat_marks': [], 'title': 'T'}]
    scenes.stage(js, sc, 5.0, dict(width=900, lines=2, base=72), 'short')
    code = ''.join(js)
    assert f'tl.fromTo("#s0",{{scale:{scenes.SETTLE}}}' in code and sc[0]['_settle']
    assert scenes.first_motion(code) == 0.0
    assert scenes.SETTLE * 760 / scenes.W >= .6  # the counter's card fills at least 60% of the Short's width at frame 0
    assert scenes.first_motion('tl.to("#st1",{y:-20,duration:9,ease:"none"},0);tl.set("#s0",{autoAlpha:1},0);') is None
    assert scenes.first_motion('tl.fromTo("#s0b",{"opacity":0},{...{"opacity":1,"duration":0.5},ease:E},0.800);') == 0.8


def _unit(first, short=False, **more):
    turns = [{'id': 't0', 'text': 'A OpenAI cortou o preço em 80%.', 'scenes': [first]},
             {'id': 't1', 'text': 'Fim.', 'scenes': [{'type': 'brand', 'title': 'Fim'}]}]
    return {'script_turns': turns, 'title': TITLE, 'language': 'pt-BR', **({'format': 'short'} if short else {}), **more}


def test_validate_fails_an_opening_on_the_logo_card():
    probs = checks.hook(_unit({'type': 'brand', 'title': TITLE}))
    assert any('opens on the logo card' in p for p in probs)
    ok = {'type': 'counter', 'title': '*80%* mais barato', 'to': '80%', 'label': 'OpenAI'}
    assert checks.hook(_unit(ok)) == []


def test_validate_fails_a_logo_before_the_first_payoff_or_inside_30s():
    d = _unit({'type': 'counter', 'title': 'OpenAI', 'to': '80%', 'label': 'preço'})
    d['script_turns'][0]['scenes'].insert(0, {'type': 'flow', 'title': 'OpenAI', 'items': [{'label': 'preço'}]})
    d['script_turns'].insert(1, {'id': 'tx', 'text': 'Canal.', 'start': 10.0, 'scenes': [{'type': 'brand', 'title': 'x', 'sting': True}]})
    assert any('first 30s' in p for p in checks.hook(d))
    d['script_turns'][0]['scenes'] = [{'type': 'brand', 'title': 'x'}, {'type': 'brand', 'title': 'y'}]
    assert any('before the first payoff' in p for p in checks.hook(d))


def test_validate_fails_a_first_text_without_the_title_promise_and_a_still_opening():
    off = {'type': 'counter', 'title': 'Bom dia', 'to': '3', 'label': 'notícias'}
    assert any('shares no word with the title' in p for p in checks.hook(_unit(off)))
    ok = {'type': 'counter', 'title': 'OpenAI', 'to': '80 %', 'label': 'preço'}
    assert any('until 1.20s' in p for p in checks.hook(_unit(ok), {'first_motion': 1.2}))
    assert any('does not measure' in p for p in checks.hook(_unit(ok), {}))
    assert checks.hook(_unit(ok), {'first_motion': 0.0}) == []


def test_validate_asks_a_short_for_text_and_an_object_on_its_first_frame():
    bare = {'type': 'flow', 'title': '', 'items': []}
    probs = checks.hook(_unit(bare, short=True))
    assert any('no headline' in p for p in probs) and any('no object' in p for p in probs)
    assert checks.hook(_unit({'type': 'counter', 'title': 'OpenAI', 'to': '80%', 'label': 'preço'}, short=True)) == []


def test_numbers_match_across_separators():
    assert checks.keywords('1.300 estrelas') & checks.keywords('1300 stars')
    assert checks.keywords('*80%* mais barato') & checks.keywords(TITLE)


def test_pace_drops_a_sting_the_voice_brought_into_the_first_seconds(tmp_path):
    from newsreel import util
    unit = tmp_path / 'episode.json'; (tmp_path / 'audio').mkdir()
    util.write(unit, {'script_turns': [
        {'id': 't0', 'text': 'Um dois três.', 'scenes': [{'type': 'counter', 'title': 'x', 'to': '3', 'label': 'x', 'on': ['dois']}]},
        {'id': 't1', 'text': 'Canal Teste.', 'scenes': [{'type': 'brand', 'title': 'x', 'sting': True}]}]})
    util.write(tmp_path / 'audio' / 'captions-aligned.json', [
        {'turn_id': 't0', 'words': [{'text': 'Um', 'start': 0.0}, {'text': 'dois', 'start': .4}, {'text': 'três', 'start': .8}]},
        {'turn_id': 't1', 'words': [{'text': 'Canal', 'start': 5.0}, {'text': 'Teste', 'start': 5.4}]}])
    with mock.patch.object(checks, 'run', lambda *a: None):
        make.pace(unit)
    assert 'scenes' not in util.read(unit)['script_turns'][1]
