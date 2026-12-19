"""Thumbnail and title variants from the cold open (#205): paradox words, a big number, the evidence frame; titles
proven in the first seconds; the shipped packaging recorded and grouped by the retention report; the 10 % legibility
measurement; official media only. Synthetic data only (no render, no icon sets)."""
import numpy as np
import pytest

from newsreel import archetypes as ar
from newsreel import art, checks, packaging, retention, thumbnails
from newsreel.util import read, write


def _opt(**kw):
    return {'title': 'Provada e ilegível: vale?', 'pattern': 'question', 'concept': 'paradox', 'thumb_words': '', 'highlight': '',
            'support': '', 'icon': 'lucide:file-text', 'number': '', 'versus': '', 'paradox': 'provada|ilegível',
            'hypothesis': 'h', **kw}


HOOK = packaging.known_words('Uma assinatura provada, mas ilegível. Sete ferramentas aceitam.')
EVIDENCE = ('images/pdf.png', 'Adobe', '0.5500,0.2000,0.3000,0.3500')


@pytest.fixture(autouse=True)
def _no_icons(monkeypatch):
    monkeypatch.setattr(art, 'icon_ok', lambda n: False)  # CI has no icon sets installed


def test_the_hook_set_makes_paradox_number_and_evidence():
    a = packaging.thumb_spec(_opt(), 0, 3, mode='hook', hook_words=HOOK, numbers={'7'}, evidence=EVIDENCE)
    b = packaging.thumb_spec(_opt(concept='number', number='7', thumb_words='ferramentas'), 1, 3, mode='hook', numbers={'7'})
    c = packaging.thumb_spec(_opt(concept='evidence', thumb_words='olha isso', highlight='isso'), 2, 3, mode='hook', evidence=EVIDENCE)
    assert [x['archetype']['archetype'] for x in (a, b, c)] == ['paradox_hero', 'big_number_hero', 'evidence_frame']
    assert a['lines'] == ['PROVADA', '*ILEGÍVEL*'] and a['archetype']['paradox'] == 'PROVADA|ILEGÍVEL'
    assert c['archetype']['photo_file'] == 'images/pdf.png' and c['archetype']['credit'] == 'Adobe'
    assert c['archetype']['region'].startswith('0.55')
    assert [x['archetype']['concept'] for x in (a, b, c)] == ['paradox', 'big-number', 'evidence']  # the bandit arms
    for x in (a, b, c):  # every variant passes the spec's phone check, at most 3 words
        assert art.legibility(x['lines'], ar.normalize(x['archetype'], {}))['ok']
        assert sum(len(line.split()) for line in x['lines']) <= 3


def test_the_paradox_hero_object_is_the_official_photo():
    a = packaging.thumb_spec(_opt(), 0, 3, photo=('images/pdf.png', 'Adobe'), mode='hook', hook_words=HOOK)
    assert a['archetype']['composition'] == 'official_photo' and a['archetype']['photo_file'] == 'images/pdf.png'


def test_a_concept_without_its_proof_falls_back_to_the_subject():
    # paradox words the cold open never says
    assert packaging.thumb_spec(_opt(paradox='barata|perigosa'), 0, 3, mode='hook', hook_words=HOOK)['archetype']['archetype'] == 'subject_hero'
    # a number the edition does not state: never a made-up number
    b = packaging.thumb_spec(_opt(concept='number', number='40%'), 1, 3, mode='hook', numbers={'7'})
    assert b['archetype']['archetype'] == 'subject_hero'
    # no official photo with credit: no evidence frame
    assert packaging.thumb_spec(_opt(concept='evidence'), 2, 3, mode='hook', evidence=None)['archetype']['archetype'] == 'subject_hero'
    # classic set: A stays the subject
    assert packaging.thumb_spec(_opt(), 0, 3, mode='classic', hook_words=HOOK)['archetype']['archetype'] == 'subject_hero'


def test_a_word_too_long_for_a_phone_gives_way_to_one_that_reads():
    b = packaging.thumb_spec(_opt(concept='number', number='7', thumb_words='ferramentas', title='7 ferramentas aceitam assinatura'),
                             1, 3, mode='hook', numbers={'7'})
    assert art.legibility(b['lines'], ar.normalize(b['archetype'], {}))['ok']


def test_paradox_and_evidence_archetypes_validate_their_data():
    assert ar.problems({'archetype': 'paradox_hero', 'paradox': 'only one'})
    assert ar.problems({'archetype': 'evidence_frame', 'photo_file': 'p.png'})  # no credit
    assert ar.problems({'archetype': 'evidence_frame', 'photo_file': 'p.png', 'credit': 'X', 'region': '0.9,0.9,0.5,0.5'})
    assert ar.region('0.1,0.2,0.3,0.4') == [0.1, 0.2, 0.3, 0.4] and ar.region('x') is None
    assert not ar.problems({'archetype': 'evidence_frame', 'photo_file': 'p.png', 'credit': 'X', 'region': '0.1,0.1,0.5,0.5'})
    assert {'paradox', 'evidence'} <= set(__import__('newsreel.bandit', fromlist=['x']).DEFAULT_ARCHETYPES)


def test_the_evidence_frame_rings_its_region_with_the_credit():
    arch = ar.normalize({'archetype': 'evidence_frame', 'photo_file': 'p.png', 'credit': 'Adobe <Inc>', 'region': '0.5,0.2,0.3,0.3'}, {})
    html = art.thumb_inner({'lines': ['OLHA', '*ISSO*']}, arch, {'photo_file': 'photo_file.png', 'photo_wh': [1600, 1000]})
    assert 'assets/photo_file.png' in html and 'class="ring"' in html and 'Adobe &lt;Inc&gt;' in html
    left, top = (int(x) for x in __import__('re').search(r'class="ring" style="left:(\d+)px;top:(\d+)px', html).groups())
    x, y, w, h = art.EVIDENCE_BOX
    assert 0 <= left < w and 0 <= top < h  # inside the photo box
    whole = art.thumb_inner({'lines': ['OLHA']}, arch, {'photo_file': 'photo_file.png'})  # size unknown: no guessed ring
    assert 'class="ring"' not in whole and 'object-fit:contain' in whole


def test_big_number_carries_its_object():
    arch = ar.normalize({'archetype': 'big_number_hero', 'number': '7'}, {})
    assert 'disc mini' in art.thumb_inner({'lines': ['X']}, arch, {}, '<svg id="o"></svg>')


def test_type_system_is_the_brand_until_the_kinetic_type_plugs_in(monkeypatch):
    import sys
    import types
    base = art.type_system()
    assert base['weight'] == 900 and 'tl{' in art.type_css(base).replace('.', '')
    fake = types.ModuleType('newsreel.kinetic'); fake.THUMBNAIL_TYPE = {'weight': 800, 'tracking': '-.02em', 'nope': 1}
    monkeypatch.setitem(sys.modules, 'newsreel.kinetic', fake)
    import newsreel
    monkeypatch.setattr(newsreel, 'kinetic', fake, raising=False)
    got = art.type_system()
    assert got['weight'] == 800 and got['tracking'] == '-.02em' and 'nope' not in got


# ------------------------------------------------------------------ titles: patterns and the 5-second proof
def test_title_patterns():
    assert packaging.title_pattern('Por que a assinatura ilegível vale?') == 'question'
    assert packaging.title_pattern('Adobe x designers: quem ganha') == 'duel'
    assert packaging.title_pattern('7 ferramentas que aceitam tudo') == 'number'
    assert packaging.title_pattern('Adobe libera o leitor') == 'statement'


def _ep(**kw):
    return {'format': 'episode', 'language': 'pt-BR', 'title': 'Provada e ilegível: vale?',
            'script_turns': [{'id': 't1', 'text': 'Uma assinatura provada, mas ilegível.', 'start': 0.0, 'duration': 3.0,
                              'scenes': [{'type': 'counter', 'title': '*Provada* mas ilegível', 'on': ['x']}]},
                             {'id': 't2', 'text': 'Hoje: o que muda no seu contrato.', 'start': 6.0, 'duration': 3.0}], **kw}


def test_every_title_is_proven_in_the_first_five_seconds():
    op = checks.opening(_ep())
    assert op['turns'] == ['t1'] and 'contrato' not in op['spoken']
    good = _ep(title_options=[{'id': 'A', 'title': 'Provada e ilegível: vale?'}])
    assert checks.promise_problems(good) == []
    bad = _ep(title_options=[{'id': 'A', 'title': 'Provada e ilegível: vale?'}, {'id': 'B', 'title': 'O contrato que muda tudo'}])
    out = checks.promise_problems(bad)
    assert len(out) == 1 and out[0].startswith('Title option B')
    assert any('Title option B' in x for x in checks.hook(bad))  # nr validate runs it


def test_a_short_cover_states_the_hook_muted():
    short = {'format': 'short', 'title': 'Assinatura ilegível vale', 'cover': {'lines': ['OUTRA COISA']},
             'script_turns': [{'id': 't1', 'text': 'x', 'scenes': [{'type': 'counter', 'title': 'Assinatura ilegível', 'name': 'x'}]}]}
    assert checks.cover_problems(short)
    short['cover']['lines'] = ['*ASSINATURA*', 'ILEGÍVEL']
    assert checks.cover_problems(short) == []


def test_plan_writes_the_hook_set_with_patterns_and_proof(tmp_path, monkeypatch):
    monkeypatch.setattr(packaging, 'thumbnail_set', lambda: 'hook')
    monkeypatch.setattr('newsreel.learn.brief', lambda: '')
    unit = tmp_path / 'episode.json'
    (tmp_path / 'images').mkdir(); (tmp_path / 'images' / 'pdf.png').write_bytes(b'x')
    d = _ep(stories=[{'id': 's1', 'title': 'Assinatura provada e ilegível', 'summary': 'Sete, ou 7 ferramentas aceitam.',
                      'photo': {'file': 'images/pdf.png', 'credit': 'Adobe', 'page': 'https://news.adobe.com/x'}}],
            outputs={'video': 'video/ep.mp4'})
    d['script_turns'][0]['scenes'] = [{'type': 'photo', 'title': '*Provada* mas ilegível', 'image': 'images/pdf.png', 'credit': 'Adobe',
                                       'region': '0.1,0.1,0.2,0.2'}]
    write(unit, d)
    reply = {'data': {'options': [
        _opt(),
        _opt(title='7 ferramentas aceitam a assinatura ilegível', pattern='number', concept='number', number='7', thumb_words='ferramentas'),
        _opt(title='Contrato novo muda tudo', pattern='question', concept='evidence', thumb_words='olha isso')],
        'description_intro': 'x', 'tags': ['a'], 'hashtags': ['b']}}
    seen = {}

    def chat(spec, msgs, **k):
        seen['prompt'] = msgs[0]['content']; return reply

    class Spec:
        label = 't'
    monkeypatch.setattr(checks, 'cfg', lambda k, d=None: False if k == 'schedule.approve_before_publishing' else d)
    r = packaging.plan(unit, Spec(), chat=chat)
    assert 'concept "paradox"' in seen['prompt'] and 'Cold open' in seen['prompt'] and 'provada' in seen['prompt'].lower()
    got = read(unit)
    assert [o['concept'] for o in got['title_options']] == ['paradox', 'big-number', 'evidence']
    assert [o['pattern'] for o in got['title_options']] == ['question', 'number', 'statement']
    assert [o['proven'] for o in got['title_options']] == [True, True, False]
    assert any('Title option C' in p for p in r['warnings']) and r['problems'] == [] and r['set'] == 'hook'  # auto without a person: warn
    assert got['thumbnail_variants'][2]['archetype']['region'] == '0.1000,0.1000,0.2000,0.2000'
    monkeypatch.setattr(checks, 'cfg', lambda k, d=None: 'block' if k == 'editorial.title_proof' else d)
    write(unit, d)
    r = packaging.plan(unit, Spec(), chat=chat)
    assert any('Title option C' in p for p in r['problems']) and 'warnings' not in r  # editorial.title_proof: block


def test_title_proof_is_warn_or_block(monkeypatch):
    monkeypatch.setattr(checks, 'cfg', lambda k, d=None: None)
    assert checks.title_proof() == 'block'  # auto: a person approves each episode (the default), so a problem waits for them
    monkeypatch.setattr(checks, 'cfg', lambda k, d=None: False if k == 'schedule.approve_before_publishing' else None)
    assert checks.title_proof() == 'warn'  # auto: publishing goes on without a person, so it only warns
    monkeypatch.setattr(checks, 'cfg', lambda k, d=None: 'warn' if k == 'editorial.title_proof' else None)
    assert checks.title_proof() == 'warn'
    monkeypatch.setattr(checks, 'cfg', lambda k, d=None: 'strict')
    with pytest.raises(SystemExit):
        checks.title_proof()


# ------------------------------------------------------------------ official media only
def test_only_official_media_with_credit_goes_on_a_thumbnail():
    d = {'stories': [{'photo': {'file': 'images/a.png', 'credit': 'Adobe'}}],
         'script_turns': [{'scenes': [{'type': 'photo', 'image': 'images/b.png', 'credit': 'Samsung'},
                                      {'type': 'photo', 'image': 'images/c.png'}]}]}
    assert art.official_media(d) == {'images/a.png': 'Adobe', 'images/b.png': 'Samsung'}
    ok = ar.normalize({'archetype': 'official_photo_hero', 'photo_file': 'images/a.png', 'credit': 'Adobe'}, {})
    assert art.media_problems(d, ok) == []
    outlet = ar.normalize({'archetype': 'official_photo_hero', 'photo_file': 'images/c.png', 'credit': 'Some outlet'}, {})
    assert 'not one of the edition' in art.media_problems(d, outlet)[0]
    face = ar.normalize({'archetype': 'face_emotion', 'face_file': 'faces/someone.png', 'emotion': 'surprise'}, {})
    assert art.media_problems(d, face)
    own = ar.normalize({'archetype': 'face_emotion', 'face_file': 'brand/host.png', 'emotion': 'surprise'}, {})
    assert art.media_problems(d, own) == []  # the channel's own image (a face that agreed to appear, #77)


# ------------------------------------------------------------------ legibility measured at 10 %
def _frame(text_value, glyph_h, bg=30):
    g = np.full((108, 192), bg, np.uint8)
    w = max(3, glyph_h * 2 // 3); s = max(1, glyph_h // 5)
    for k in range(5):  # five "H"-shaped glyphs side by side: a word
        x = 10 + k * (w + max(2, glyph_h // 3))
        g[30:30 + glyph_h, x:x + s] = text_value; g[30:30 + glyph_h, x + w - s:x + w] = text_value
        g[30 + glyph_h // 2 - s // 2:30 + glyph_h // 2 - s // 2 + s, x:x + w] = text_value
    return g


def test_legibility_at_ten_percent_is_measured_on_the_pixels():
    assert art.measured_legibility(_frame(240, 12))['ok']
    small = art.measured_legibility(_frame(240, 5))
    assert not small['ok'] and 'px tall' in small['problems'][0]
    faint = art.measured_legibility(_frame(48, 12))  # too close to the background: nothing reads
    assert not faint['ok']
    low = art.measured_legibility(_frame(85, 12))  # found, but too little contrast
    assert not low['ok'] and 'contrast' in low['problems'][0]
    big = art.measured_legibility(_frame(240, 24))  # huge words (taller than a caption) are still found
    assert big['ok'] and big['tallest_px'] >= 20


# ------------------------------------------------------------------ the record and the retention table
def _published(tmp_path, winner='B'):
    ep = tmp_path / 'episode.json'
    (tmp_path / 'deliverables').mkdir(exist_ok=True)
    rows = []
    for v, concept in zip('ABC', ('paradox', 'big-number', 'evidence')):
        f = tmp_path / 'deliverables' / f'ep-thumb-{v}.png'; f.write_bytes(v.encode())
        import hashlib
        rows.append({'id': v, 'file': f'deliverables/{f.name}', 'sha256': hashlib.sha256(f.read_bytes()).hexdigest(),
                     'hypothesis': 'h', 'concept': concept, 'archetype': {'archetype': 'x', 'concept': concept}})
    write(tmp_path / 'video' / 'thumbnail-variants.json', {'variants': rows})
    write(ep, {'format': 'episode', 'title': 'Provada e ilegível: vale?', 'youtube': {'video_id': 'v1'},
               'title_options': [{'id': 'A', 'title': 'Provada e ilegível: vale?', 'pattern': 'question'},
                                 {'id': 'B', 'title': '7 ferramentas aceitam', 'pattern': 'number'},
                                 {'id': 'C', 'title': 'Olha a prova', 'pattern': 'statement'}]})
    thumbnails.record(ep, ['A', 'B', 'C'])
    if winner:
        thumbnails.record(ep, winner=winner)
    return ep


def test_the_manifest_records_variant_title_and_concept(tmp_path):
    ep = _published(tmp_path)
    rec = read(ep)['thumbnail_published']
    assert rec['titles']['B'] == '7 ferramentas aceitam' and rec['patterns']['B'] == 'number'
    assert rec['concepts'] == {'A': 'paradox', 'B': 'big-number', 'C': 'evidence'} and rec['title'] == 'Provada e ilegível: vale?'
    assert thumbnails.shipped(read(ep)) == {'variant': 'B', 'mode': 'ab_test', 'title': '7 ferramentas aceitam',
                                             'pattern': 'number', 'concept': 'big-number'}


def test_an_ab_test_without_a_winner_ships_no_single_variant(tmp_path):
    ep = _published(tmp_path, winner=None)
    assert thumbnails.shipped(read(ep))['variant'] is None
    assert retention.packaging_row(read(ep), [[0, 1], [1, .5]], 60)['variant'] == 'ab_test'


def test_retention_groups_click_and_30s_retention_by_packaging(tmp_path):
    ep = _published(tmp_path)
    row = retention.packaging_row(read(ep), [[0, 1.0], [0.5, 0.6], [1, 0.2]], 60.0, ctr=6.5)
    assert row['variant'] == 'B' and row['concept'] == 'big-number' and row['pattern'] == 'number'
    assert row['retention_30s'] == pytest.approx(0.6) and row['ctr'] == 6.5
    rows = [{**row, 'ctr': 5.0 + k} for k in range(5)] + [{'variant': 'A', 'concept': 'paradox', 'pattern': 'question',
                                                             'ctr': 4.0, 'retention_30s': .5}]
    t = retention.packaging_table(rows, {'min_videos': 5, 'min_value_videos': 3})
    by = {r['value']: r for r in t['features']['concept']}
    assert t['status'] == 'ok' and by['big-number']['videos'] == 5 and by['big-number']['reading'] == 'measured'
    assert by['big-number']['ctr']['mean'] == pytest.approx(7.0) and by['big-number']['ctr']['ci95'] is not None
    assert by['paradox']['reading'] == 'not enough data'
    assert set(t['features']) == {'variant', 'concept', 'pattern'}


def test_latest_ctr_reads_the_manual_metrics():
    rows = [{'platform': 'youtube', 'video': 'v1', 'read_at': '2026-01-01', 'metrics': {'impressions_ctr': 3.0}},
            {'platform': 'youtube', 'video': 'v1', 'read_at': '2026-01-08', 'metrics': {'impressions_ctr': 4.5}},
            {'platform': 'youtube', 'video': 'v2', 'read_at': '2026-01-09', 'metrics': {'impressions_ctr': 9.0}}]
    assert retention.latest_ctr('v1', rows) == 4.5 and retention.latest_ctr('v3', rows) is None


def test_validate_holds_an_unproven_title_for_a_person_then_warns(tmp_path, monkeypatch):
    import shutil
    from pathlib import Path

    from newsreel import manifest
    ep = tmp_path / 'demo'; shutil.copytree(Path(__file__).resolve().parents[1] / 'examples' / 'demo', ep)
    d = read(ep / 'episode.json'); d['title_options'] = [{'id': 'A', 'title': 'Zebras quânticas dominam Marte'}]
    d['script_turns'] = [{'id': 't1', 'text': 'A assinatura digital ficou ilegível em sete ferramentas.'}]
    write(ep / 'episode.json', d)
    v = manifest.validate(ep / 'episode.json')
    assert not v['ok'] and any(e['code'] == 'hook' for e in v['errors'])  # auto, a person approves: it waits for them
    from newsreel import make
    make.accept_checks(ep / 'episode.json')  # the person accepts it for this edition
    v = manifest.validate(ep / 'episode.json')
    assert v['ok'] and [w['code'] for w in v['warnings']] == ['title_proof']
    monkeypatch.setattr(checks, 'cfg', lambda k, d=None: 'block' if k == 'editorial.title_proof' else d)
    v = manifest.validate(ep / 'episode.json')
    assert not v['ok'] and any('Title option A' in e['message'] for e in v['errors'] if e['code'] == 'hook')
