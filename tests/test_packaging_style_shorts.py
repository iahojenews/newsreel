"""Titles and thumbnails A/B/C with SEO, the style library, music beds and the local Shorts plan."""
from pathlib import Path

import numpy as np

from newsreel import packaging, shorts_local, sound, styles
from newsreel.util import read, write


class Spec:
    label = 'test'


REPLY = {'data': {'options': [
    {'title': 'Gemini chega às caixinhas no Brasil', 'thumb_words': 'gemini em casa agora', 'support': 'sem volta', 'icon': 'mdi:speaker', 'hypothesis': 'fato'},
    {'title': '3 coisas que mudam no seu Google Home', 'thumb_words': '3 mudanças', 'support': '', 'icon': 'mdi:home', 'hypothesis': 'número'},
    {'title': 'Vale trocar o assistente do Google?', 'thumb_words': 'vale trocar?', 'support': '', 'icon': 'mdi:help', 'hypothesis': 'decisão'}],
    'description_intro': 'O que muda.', 'tags': ['gemini', 'Gemini', 'google home', 'a<b'], 'hashtags': ['#Gemini', 'IA', 'google home']}}


def _ep(tmp: Path) -> Path:
    unit = tmp / 'ep' / 'episode.json'; unit.parent.mkdir(parents=True)
    write(unit, {'title': 'x', 'language': 'pt-BR', 'outputs': {'video': 'v.mp4'}, 'duration_seconds': 120,
                 'stories': [{'id': 'st1', 'title': 'Gemini em casa: as mudanças', 'included': True, 'important': True},
                             {'id': 'st2', 'title': 'Preço', 'included': True}],
                 'script_turns': [{'id': 't1', 'start': 0, 'text': 'a'}, {'id': 't2', 'start': 15, 'story_id': 'st1', 'text': 'b'},
                                  {'id': 't3', 'start': 70, 'story_id': 'st2', 'text': 'c'}]})
    return unit


def test_plan_writes_pairs_chapters_and_clean_seo(tmp_path, monkeypatch):
    unit = _ep(tmp_path)
    out = packaging.plan(unit, Spec(), chat=lambda *a, **k: REPLY)
    d = read(unit)
    assert [o['id'] for o in d['title_options']] == ['A', 'B', 'C'] and d['title'].startswith('Gemini')
    assert d['thumbnail']['lines'] == ['GEMINI', 'EM CASA']  # at most the configured words, in 2 balanced lines
    assert d['thumbnail_variants'][1]['lines'] == ['3 MUDANÇAS'] and 'lines' not in d['thumbnail_variants'][0]
    assert d['tags'] == ['gemini', 'google home', 'ab'] and d['hashtags'] == ['#Gemini', '#IA', '#googlehome']
    assert [c['start'] for c in d['chapters']] == [0, 15, 70] and out['chapters'] == 3


def test_choose_swaps_the_main_pair(tmp_path):
    unit = _ep(tmp_path); packaging.plan(unit, Spec(), chat=lambda *a, **k: REPLY)
    packaging.choose(unit, 'C')
    d = read(unit)
    assert d['title'] == 'Vale trocar o assistente do Google?' and d['thumbnail']['lines'] == ['VALE', 'TROCAR?']
    assert [o['hypothesis'] for o in d['title_options']] == ['decisão', 'fato', 'número']
    assert d['thumbnail_variants'][1]['lines'] == ['GEMINI', 'EM CASA']


def test_styles_and_beds(tmp_path, monkeypatch):
    monkeypatch.setattr(styles, 'ROOT', tmp_path)
    monkeypatch.setattr(styles, 'cfg', lambda k, d=None: {'brand': {'colors': {'primary': '#123456'}, 'fonts': {'display': 'Sora'}}}.get(k, d))
    sid = styles.save_current('Meu estilo')['id']
    ids = [s['id'] for s in styles.all_styles()]
    assert 'newsroom' in ids and sid in ids
    p = styles.patch(styles.get('neon'))['brand']
    assert p['music'] == 'brand/music/tech.wav' and (tmp_path / 'brand' / 'music' / 'tech.wav').exists()
    x = sound.bed('calm', 4)
    assert x.shape[1] == 2 and np.abs(x).max() <= 1 and np.abs(x[:100]).max() < .05  # no click at the loop point


def test_shorts_plan_and_writer_input(tmp_path, monkeypatch):
    unit = _ep(tmp_path)
    monkeypatch.setattr(shorts_local, 'cfg', lambda k, d=None: {'shorts': {'per_episode': 1, 'min_seconds': 65, 'max_seconds': 90}}.get(k, d))
    assert [s['id'] for s in shorts_local.plan(unit)] == ['st1']
    d = shorts_local._draft_input({'sources': [{'id': 's1'}, {'id': 's2'}]}, {'format': 'short'}, {'id': 'st1', 'source_ids': ['s2']})
    assert [s['id'] for s in d['sources']] == ['s2'] and '65 to 90 seconds' in d['brief']


def test_active_style_is_the_one_whose_look_is_in_use(tmp_path, monkeypatch):
    monkeypatch.setattr(styles, 'ROOT', tmp_path)
    brand = {'colors': {'primary': '#123456', 'accent': '#ABCDEF'}, 'fonts': {'display': 'Sora', 'body': 'Inter'},
             'music': 'brand/music/calm.wav'}
    monkeypatch.setattr(styles, 'cfg', lambda k, d=None: {'brand': brand}.get(k, d))
    sid = styles.save_current('IA Hoje')['id']
    assert styles.active() == sid
    brand['colors'] = {**brand['colors'], 'accent': '#000000'}  # changed by hand: no style is in use
    assert styles.active() is None
    neon = styles.patch(styles.get('neon'))['brand']
    brand.clear(); brand.update(neon)
    assert styles.active() == 'neon'
