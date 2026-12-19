"""Kinetic typography (newsreel/kinetic.py): title variants and emphasis, captions v2, safe areas, the mute test."""
import re

import numpy as np
import pytest

from newsreel import audio, i18n, kinetic, master, scenes, sound


@pytest.fixture(autouse=True)
def _clean():
    yield
    scenes.USED.clear(); sound.CUES.clear(); i18n._active.clear()


def _w(text, start, end):
    return dict(text=text, start=start, end=end)


def _timed(text, start=0.0, step=.35):
    """A turn's words, one every `step` s."""
    return [_w(x, start + k * step, start + (k + 1) * step - .02) for k, x in enumerate(text.split())]


def _texts(groups):
    return [' '.join(w['text'] for w in g) for g in groups]


# ---------- title markup ----------
def test_title_markup_stamp_highlight_numbers_and_names():
    i18n.use('en')
    got = dict(kinetic.words('**Never** again: *80 thousand* stars for OpenAI today'))
    assert got['Never'] == 'st' and got['80'] == 'em' and got['thousand'] == 'em'
    assert got['OpenAI'] == 'kx' and got['stars'] == '' and got['again:'] == ''
    assert dict(kinetic.words('It hit 42 users'))['42'] == 'kx'
    assert kinetic.stamp_text('**Never** again') == 'Never'
    assert kinetic.stamp_text('It got *80 thousand* stars') == '80 thousand'
    assert kinetic.plain('**A** *b* c') == 'A b c'


def test_title_word_limits():
    assert kinetic.check_title('one two three four five six') == []
    assert kinetic.check_title('one two three four five six seven')  # a warning
    with pytest.raises(SystemExit):
        kinetic.check_title('one two three four five six seven eight nine ten')


def test_a_title_too_long_for_its_box_fails_instead_of_shrinking_to_70_percent(monkeypatch):
    monkeypatch.setattr(kinetic, 'check_title', lambda *a, **k: [])
    html = kinetic.headline('h1', 'Short title', width=900, lines=2, base=72)
    assert 'font-size' not in html and '<span class="w">Short</span>' in html
    with pytest.raises(SystemExit):
        kinetic.headline('h1', 'Extraordinarily disproportionate internationalization', width=500, lines=1, base=72)


# ---------- variants ----------
def _ep(*specs):
    return [{**dict(type=t, title='A title', t=float(k), marks=[k + .3], _story=story, layout=lay), **extra}
            for k, (t, story, lay, extra) in enumerate(specs)]


def test_episode_has_at_most_one_half_frame_title_per_story():
    sc = _ep(('counter', ('a',), 'right', {}), ('merge', ('a',), 'left', {}), ('flow', ('a',), 'center', {'title_style': 'half'}),
             ('towers', ('a',), 'right', {}), ('photo', ('b',), 'full', {}), ('price', ('b',), 'left', {}), ('split', ('b',), 'right', {}))
    kinetic.variants(sc, 'episode')
    got = [s['_title'] for s in sc]
    for story in ('a', 'b'):
        assert [g for s, g in zip(sc, got) if s['_story'] == (story,)].count('half') == 1, got
    assert got[2] == 'lower-third'  # the asked-for second half became a lower third
    assert got[4] == 'lower-third'  # full-frame media
    assert set(got) >= {'half', 'build', 'label', 'lower-third'}
    assert all(a != b or a == 'half' for a, b in zip(got, got[1:]))


def test_double_star_makes_a_stamp_and_a_short_opens_with_its_title():
    sc = _ep(('counter', (), None, {}), ('merge', (), None, {'title': 'It is **free**'}), ('flow', (), None, {}))
    kinetic.variants(sc, 'short')
    assert [s['_title'] for s in sc][:2] == ['half', 'stamp']
    with pytest.raises(SystemExit):
        kinetic.variants([dict(type='flow', title='x', t=0, marks=[], title_style='wobble')], 'short')


def _run_title(variant, fmt='episode', layout='right', title='Stars for *OpenAI*', spoken=(), first=False):
    js = scenes.Js(); js.first = first
    s = dict(type='counter', title=title, t=2.0, marks=[2.4], layout=layout, _title=variant)
    beside, inside, seen = kinetic.title(js, 1, s, 8.0, fmt, scenes.LAYOUT[fmt]['hd'], list(spoken))
    return beside, inside, seen, ''.join(js)


def test_build_words_land_on_the_spoken_words():
    spoken = _timed('Today the stars for OpenAI', 2.0, .3)  # stars 2.6, for 2.9, OpenAI 3.2
    beside, _, seen, code = _run_title('build', spoken=spoken)
    assert [x['at'] for x in seen] == [2.6, 2.9, 3.2]
    late = _run_title('build', spoken=_timed('one two three four five six seven stars for OpenAI', 2.0, .4))[2]
    assert [x['at'] for x in late] == [2.1, 2.16, 2.22]  # said after BUILD_WINDOW: in sequence, at once
    assert '.w:nth-child(3)' in code and 'nr-settle' in code
    assert 'top:300px' in beside


def test_stamp_hits_on_its_word_with_a_sound_then_leaves_for_a_lower_third():
    spoken = _timed('and it is free for everyone', 2.0, .4)  # free at 3.2
    beside, _, seen, code = _run_title('stamp', title='It is **free**', spoken=spoken)
    assert 'class="stp"' in beside and seen[0] == dict(at=3.2, text='free', kind='stamp')
    assert any(c['at'] == 3.2 and c['cause'] == 'stamp' for c in sound.CUES)
    assert seen[1]['kind'] == 'title' and seen[1]['at'] > 3.2 and 'clipPath' in code


def test_label_rides_inside_the_scene_and_lower_third_keeps_clear_of_the_object():
    beside, inside, _, _ = _run_title('label')
    assert beside == '' and 'hd lab' in inside
    beside, _, _, _ = _run_title('lower-third', layout='left')
    assert 'left:1000px' in beside and 'hd lt' in beside  # the object is on the left
    beside, _, _, _ = _run_title('lower-third', layout='right')
    assert 'left:96px' in beside


def test_the_first_scene_title_is_whole_at_frame_zero():
    _, _, seen, code = _run_title('build', fmt='short', first=True, spoken=_timed('stars for OpenAI', 4.0))
    assert all(x['at'] == 2.0 for x in seen) and 'nth-child' not in code


# ---------- captions v2 ----------
def test_a_number_is_never_split_from_its_unit_pt_br():
    i18n.use('pt-BR')
    for text in ('São 20 mil estrelas em um só dia de lançamento', 'Custa R$ 8,90 por mês agora',
                 'Subiu 35 por cento ontem à noite', 'Foram vinte e cinco mil pessoas lá'):
        got = _texts(kinetic.groups([dict(turn_id='t1', words=_timed(text, step=.22))], 24))
        joined = ' | '.join(got)
        for pair in ('20 mil', 'R$ 8,90', '35 por cento', 'vinte e cinco mil'):
            if pair.split()[0] in text.split():
                assert any(pair in g for g in got), joined


def test_a_number_is_never_split_from_its_unit_en_us():
    i18n.use('en-US')
    got = _texts(kinetic.groups([dict(turn_id='t1', words=_timed('It made 1.3 million dollars and 20 percent more', step=.2))], 24))
    assert any('1.3 million dollars' in g for g in got), got
    assert any('20 percent' in g for g in got), got


def test_group_size_follows_the_speech_rate_and_no_group_ends_on_a_little_word():
    i18n.use('en')
    fast = kinetic.groups([dict(turn_id='t', words=_timed('cats run very fast today again', step=.2))])
    slow = kinetic.groups([dict(turn_id='t', words=_timed('cats run very fast today again', step=.7))])
    assert max(map(len, fast)) == 2 and max(map(len, slow)) == 4
    got = kinetic.groups([dict(turn_id='t', words=_timed('the model is in the cloud now', step=.25))])
    assert not any(kinetic.dangling(g[-1]['text']) for g in got[:-1]), _texts(got)


def test_emphasis_numbers_negations_names_and_key_terms():
    i18n.use('pt-BR')
    names, keys = kinetic.names_in('A empresa disse que a OpenAI não vai cobrar'), {'gratis'}
    assert kinetic.emphasis('não', names, keys) == 'neg'
    assert kinetic.emphasis('1.300', names, keys) == 'num'
    assert kinetic.emphasis('OpenAI', names, keys) == 'name'
    assert kinetic.emphasis('grátis', names, keys) == 'key'
    assert kinetic.emphasis('empresa', names, keys) == ''
    assert kinetic.key_terms({'scenes': [{'title': 'Aberto *e grátis*'}], 'key': 'código'}) == {'gratis', 'codigo'}


def _captions(emotion, text='Não custa 20 mil reais'):
    i18n.use('pt-BR')
    js = scenes.Js()
    aligned = [dict(turn_id='t1', text=text, words=_timed(text, step=.5))]
    html, seen = kinetic.captions(js, aligned, [dict(id='t1', emotion=emotion)], 'short', 5.0)
    return html, seen, ''.join(js)


def test_active_word_pops_and_the_emotion_sets_the_style():
    html, seen, code = _captions('neutral')
    assert 'scale:1.12' in code and 'nr-emphasis' in code and 'class=ke' in html and 'cap cx' in html
    assert seen and seen[0]['kind'] == 'caption'
    assert 'scale:1.22' in _captions('surprised')[2]
    calm = _captions('calm')[2]
    assert 'scale:' not in calm and 'color:' in calm
    sus = _captions('suspense')[2]
    assert re.search(r'fromTo\("#c0w0",\{opacity:0\}', sus)


# ---------- safe areas ----------
def _mask(boxes, W=1080, H=1920):
    m = np.zeros((H, W), bool)
    for x0, y0, x1, y1 in boxes:
        m[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)] = True
    return m


def test_captions_and_titles_stay_inside_every_platforms_safe_area():
    """The platform masks drawn on the 1080x1920 frame, and the text boxes of the Short drawn over them: no pixel in
    common (the edit check measures the rendered frames the same way, code safe_area)."""
    W, H = 1080, 1920
    masks = _mask([b for areas in master.SAFE_AREAS.values() for b in areas.values()])
    c = kinetic.CAPTION_SHORT
    cap_h = int(c['base'] * 1.2 * kinetic.POP['surprised'])  # one line, at its largest pop
    st = kinetic.STAMP_BOX['short']
    boxes = {
        'caption': (c['left'], c['top'], c['left'] + c['width'], c['top'] + cap_h),
        'title': (60, 238, 1020, 238 + 2 * 81),  # .hd of the Short layout, two lines
        'stamp': (st['left'], st['top'], st['left'] + st['width'], st['top'] + int(st['base'] * 1.05)),
        'label': (70 + 20, 400 - 92, 70 + 20 + 840, 400 - 92 + 52),  # inside #cam
    }
    for name, (x0, y0, x1, y1) in boxes.items():
        text = np.zeros((H, W), bool); text[y0:y1, x0:x1] = True
        assert not (text & masks).any(), f'{name} box under a platform mask'
    assert master.safe_union()['bottom'][1] <= min(a['bottom'][1] for a in master.SAFE_AREAS.values())


def test_the_edit_check_uses_the_documented_safe_areas():
    from newsreel import check_edit
    assert check_edit.DEFAULTS['short']['safe_areas'] == master.safe_union()


# ---------- the mute test ----------
def test_mute_test_needs_the_hook_on_screen_in_the_first_three_seconds():
    d = dict(format='short', title='1.300 estrelas num dia')
    ok = dict(screen_text=[dict(at=0.0, text='1.306 estrelas num dia', kind='title')])
    assert kinetic.mute_problems(d, ok) == []
    late = dict(screen_text=[dict(at=3.4, text='estrelas', kind='caption'), dict(at=.5, text='Olha isso', kind='caption')])
    assert kinetic.mute_problems(d, late)
    assert kinetic.mute_problems(d, dict(screen_text=[]))
    assert kinetic.mute_problems(d, {})  # an old report: build again
    assert kinetic.mute_problems(dict(format='episode', title='x'), {}) == []


# ---------- the optional aligner ----------
def test_whisperx_is_optional_and_tighter_timings_replace_whispers(monkeypatch, tmp_path):
    import sys
    import types
    whisper_words = [dict(word=' estrelas', start=1.0, end=1.9)]
    monkeypatch.setitem(sys.modules, 'whisperx', None)  # not installed
    assert audio.whisperx_words([dict(start=0, end=2, text='estrelas')], tmp_path / 'a.wav', 'pt', whisper_words) is whisper_words
    fake = types.SimpleNamespace(
        load_audio=lambda p: 'pcm', load_align_model=lambda language_code, device: ('m', {'language': language_code}),
        align=lambda segs, m, meta, a, dev, return_char_alignments=False: {'word_segments': [
            {'word': 'estrelas', 'start': 1.12, 'end': 1.7, 'score': .9}, {'word': '?'}]})
    monkeypatch.setitem(sys.modules, 'whisperx', fake)
    got = audio.whisperx_words([dict(start=0, end=2, text='estrelas')], tmp_path / 'a.wav', 'pt-BR', whisper_words)
    assert got == [dict(word='estrelas', start=1.12, end=1.7)]
    truth = [dict(word='estrelas', start=1.1, end=1.72)]
    assert audio.compare_timings(whisper_words, got, truth)['tighter'] == 'b'


def test_episode_stage_titles_act_with_the_voice(monkeypatch):
    """The whole stage of a two-story episode: one half-frame title per story, the others kinetic, a label inside
    its scene, and the text events the mute test reads."""
    monkeypatch.setattr(scenes.ml, 'icon', lambda name, size=64, color='currentColor': '<svg></svg>')
    i18n.use('en')
    kinds = ['counter', 'flow', 'terminal', 'towers', 'strike', 'switches']
    sc = [dict(type=k, title=f'Story {k} *now*', t=k_ * 4.0, marks=[k_ * 4.0 + 1, k_ * 4.0 + 2], beat_marks=[],
               _story=('a',) if k_ < 3 else ('b',), icon='lucide:star', name='n', to='42', label='l',
               items=[{'icon': 'lucide:star', 'label': 'x', 'value': '1'}] * 2, lines=[{'text': 'npm i x'}] * 2,
               before={'value': '100', 'label': 'b'}, after={'value': '20', 'label': 'a'})
          for k_, k in enumerate(kinds)]
    js = scenes.Js()
    body, heads = scenes.stage(js, sc, 24.0, scenes.LAYOUT['episode']['hd'], 'episode', 1920, _timed('story now ' * 30, 0, .4))
    titles = [s['_title'] for s in sc]
    assert titles.count('half') == 2 and titles[0] == titles[3] == 'half', titles
    assert ('hd lab' in body) == ('label' in titles)
    assert js.screen_text and js.screen_text[0]['at'] == 0.0
