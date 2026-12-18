"""CTR v2 thumbnails: one visual concept per variant, a palette per variant, the official photo as the
subject, the highlighted word, and the phone-legibility check. Synthetic data only."""
from newsreel import archetypes as ar
from newsreel import art, packaging


def _opt(**kw):
    return {'title': 't', 'concept': 'subject', 'thumb_words': 'photoshop sem ia', 'highlight': 'ia', 'support': '',
            'icon': 'lucide:brush', 'number': '', 'versus': '', 'hypothesis': 'h', **kw}


def test_option_a_is_the_subject_with_the_official_photo():
    t = packaging.thumb_spec(_opt(concept='question'), 0, 3, photo=('photo.png', 'Adobe'))
    assert t['archetype']['archetype'] == 'official_photo_hero'
    assert t['archetype']['photo_file'] == 'photo.png' and t['archetype']['credit'] == 'Adobe'
    assert t['lines'] == ['PHOTOSHOP', 'SEM *IA*']


def test_each_variant_gets_its_own_concept_and_palette():
    a = packaging.thumb_spec(_opt(), 0, 3)
    b = packaging.thumb_spec(_opt(concept='number', thumb_words='limite diário', number='2h'), 1, 3)
    c = packaging.thumb_spec(_opt(concept='versus', thumb_words='quem venceu', versus='adobe|designers'), 2, 3)
    assert [x['archetype']['archetype'] for x in (a, b, c)] == ['subject_hero', 'big_number_hero', 'versus_split']
    assert len({x['archetype']['colour'] for x in (a, b, c)}) == 3
    assert b['archetype']['number'] == '2H' and c['archetype']['versus'] == 'ADOBE|DESIGNERS'
    assert b['archetype']['concept'] == 'big-number'  # the bandit arm it feeds


def test_a_concept_without_its_data_falls_back_to_the_subject():
    assert packaging.thumb_spec(_opt(concept='number', number='muitos'), 1, 3)['archetype']['archetype'] == 'subject_hero'
    assert packaging.thumb_spec(_opt(concept='versus', versus='só um'), 1, 3)['archetype']['archetype'] == 'subject_hero'
    q = packaging.thumb_spec(_opt(concept='question', thumb_words='perdeu o controle', highlight='controle'), 1, 3)
    assert q['lines'][-1] == '*CONTROLE*?'


def test_highlighted_word_is_boxed_and_escaped():
    arch = ar.normalize({'archetype': 'subject_hero'})
    html = art.thumb_inner({'lines': ['SEM *<IA>*']}, arch)
    assert 'class="hl"' in html and '&lt;IA&gt;' in html and '<IA>' not in html


def test_official_photo_renders_with_its_credit():
    arch = ar.normalize({'archetype': 'official_photo_hero', 'photo_file': 'p.png', 'credit': 'Adobe'})
    html = art.thumb_inner({'lines': ['X']}, arch, {'photo_file': 'photo_file.png'})
    assert 'assets/photo_file.png' in html and 'Adobe' in html


def test_official_photo_is_found_in_the_script():
    d = {'stories': [{'id': 's1'}, {'id': 's2'}],
         'script_turns': [{'story_id': 's2', 'scenes': [{'type': 'photo', 'image': 'b.png', 'credit': 'B'}]},
                          {'story_id': 's1', 'scenes': [{'type': 'photo', 'image': 'a.png', 'credit': 'A'}]}]}
    assert art.official_photo(d) == ('a.png', 'A')
    assert art.official_photo({'stories': [{'id': 's1'}], 'script_turns': []}) is None


def test_legibility_refuses_words_too_long_for_a_phone():
    arch = ar.normalize({'archetype': 'subject_hero'})
    assert art.legibility(['PHOTOSHOP', 'SEM *IA*'], arch)['ok']
    bad = art.legibility(['INCONSTITUCIONALISSIMAMENTE'], arch)
    assert not bad['ok'] and 'phone' in bad['problems'][0]
    assert not art.legibility(['A', 'B', 'C'], arch)['ok']


def test_variant_palettes_have_readable_text():
    for name in ar.VARIANT_PALETTES:
        p = ar.palette({'colour': name})
        assert ar.contrast(p['text'], p['background']) >= art.MIN_CONTRAST
        assert ar.contrast(p['box_text'], p['box']) >= art.MIN_CONTRAST


def test_another_archetype_does_not_inherit_a_photo():
    base = {'archetype': {'archetype': 'official_photo_hero', 'photo_file': 'p.png', 'credit': 'X'}}
    spec = art._archetype_spec(base, {'archetype': {'archetype': 'question_hook', 'colour': 'electric_blue'}})
    assert 'photo_file' not in spec


def test_brand_palettes_follow_the_channel_colours():
    brand = {'background': '#0E1116', 'surface': '#1F3B4D', 'primary': '#2EC4B6', 'accent': '#FF9F1C',
             'highlight': '#FFD166', 'ink': '#F8F9FA'}
    dark, primary, accent = (ar.palette({'colour': n}, brand) for n in ar.BRAND_PALETTES)
    assert dark['background'] == '#0E1116' and dark['text'] == '#F8F9FA' and dark['box'] == '#FFD166'
    assert primary['background'] == '#2EC4B6' and accent['background'] == '#FF9F1C'
    for p in (dark, primary, accent):
        assert ar.contrast(p['text'], p['background']) >= art.MIN_CONTRAST
        assert ar.contrast(p['box_text'], p['box']) >= art.MIN_CONTRAST
    assert ar.VARIANT_PALETTES == ar.BRAND_PALETTES


def test_versus_sides_are_cleaned_and_not_repeated():
    t = packaging.thumb_spec(_opt(concept='versus', thumb_words='samsung vs amazon', versus='Samsung vs Amazon'), 2, 3)
    assert t['archetype']['versus'] == 'SAMSUNG|AMAZON'
    assert 'SAMSUNG' not in ' '.join(t['lines']) and 'VS' not in ' '.join(t['lines']).split()
    t = packaging.thumb_spec(_opt(concept='versus', versus='Samsung Galaxy Watch|Amazon'), 2, 3)
    assert t['archetype']['versus'] == 'SAMSUNG|AMAZON'  # one word when two would be too small
    t = packaging.thumb_spec(_opt(concept='versus', versus='Open AI|Meta'), 2, 3)
    assert t['archetype']['versus'] == 'OPEN AI|META'


def test_the_number_is_not_repeated_in_the_words():
    t = packaging.thumb_spec(_opt(concept='number', thumb_words='só 2 horas', number='2 horas', highlight='só'), 1, 3)
    assert t['archetype']['number'] == '2 HORAS' and '2' not in ' '.join(t['lines'])


def test_all_pairs_sell_the_main_story():
    d = {'stories': [{'id': 'a', 'title': 'Photoshop', 'summary': 'x'}, {'id': 'b', 'title': 'Instagram', 'summary': 'y'}]}
    assert packaging._summary(d).startswith('- MAIN STORY: Photoshop')
    assert 'SAME main story' in packaging.PROMPT


def test_short_cover_words_come_from_the_writer(tmp_path, monkeypatch):
    from newsreel.util import read, write
    monkeypatch.setattr(art, 'icon_ok', lambda n: n == 'lucide:smartphone')  # CI has no icon sets installed
    short = tmp_path / 'short.json'
    write(short, {'format': 'short', 'language': 'pt-BR', 'title': 'Instagram vai limitar uso diário de adolescentes'})
    reply = {'data': {'thumb_words': 'instagram só 2h', 'highlight': '2h', 'icon': 'lucide:smartphone'}}

    class Spec:
        label = 't'
    cover = packaging.cover_plan(short, Spec(), chat=lambda *a, **k: reply)
    assert cover == {'lines': ['INSTAGRAM', 'SÓ *2H*'], 'icon': 'lucide:smartphone'} and read(short)['cover'] == cover


def test_cover_lines_never_cut_a_word():
    out = art.cover_lines(['ADOBE PERMITE DESATIVAR A IA NO PHOTOSHOP'])
    assert ' '.join(out) in 'ADOBE PERMITE DESATIVAR A IA NO PHOTOSHOP' and len(out) <= 4
    assert all(w in 'ADOBE PERMITE DESATIVAR A IA NO PHOTOSHOP'.split() for line in out for w in line.split())
    assert art.cover_lines(['INSTAGRAM', 'SÓ *2H*']) == ['INSTAGRAM', 'SÓ *2H*']


def test_words_shrink_to_fit_in_the_browser():
    assert 'scrollWidth' in art.FIT_JS and 'document.fonts.ready' in art.FIT_JS
    assert art.FIT_JS in art._page(100, 100, '')


def test_words_not_in_the_story_are_refused():
    known = packaging.known_words('Pocket prepara agente para automação de tarefas no trabalho')
    assert packaging.grounded(['AGENTE', 'NO', 'TRABALHO'], known)
    assert not packaging.grounded(['AGENTE', 'NO', 'CARTOL'], known)
    t = packaging.thumb_spec(_opt(thumb_words='ia vs diretas', title='Pocket prepara agente'), 0, 3, known=known)
    assert t['lines'][0] == 'POCKET' and set(' '.join(t['lines']).split()) <= {'POCKET', 'PREPARA', 'AGENTE'}  # the title's words
    v = packaging.thumb_spec(_opt(concept='versus', versus='IA|DIRETAS'), 2, 3, known=known)
    assert v['archetype']['archetype'] == 'subject_hero'


def test_a_made_up_icon_is_replaced(monkeypatch):
    monkeypatch.setattr(art, 'icon_ok', lambda n: n == 'lucide:clock')
    assert packaging.thumb_spec(_opt(icon='lucide:cpu-off'), 0, 3, icon='lucide:clock')['icon'] == 'lucide:clock'
    assert art.scene_icon({'script_turns': [{'scenes': [{'icon': 'lucide:nope'}, {'icon': 'lucide:clock'}]}]}) == 'lucide:clock'


def test_cover_words_not_in_the_short_fall_back_to_the_title(tmp_path):
    import pytest

    from newsreel.util import write
    short = tmp_path / 'short.json'
    write(short, {'format': 'short', 'title': 'Pocket prepara agente para automação de tarefas'})

    class Spec:
        label = 't'
    with pytest.raises(SystemExit):
        packaging.cover_plan(short, Spec(), chat=lambda *a, **k: {'data': {'thumb_words': 'agente no cartol', 'highlight': '', 'icon': ''}})


def test_the_subject_name_is_on_a_and_on_the_cover():
    assert packaging.subject_name('Adobe permite desativar a IA no Photoshop') == 'PHOTOSHOP'
    assert packaging.subject_name('Instagram vai limitar uso diário de adolescentes') == 'INSTAGRAM'
    known = packaging.known_words('Adobe permite desativar a IA no Photoshop e Lightroom sem')
    assert packaging.subject_name('Adobe permite desativar a IA no Photoshop e Lightroom') == 'PHOTOSHOP'
    assert packaging.with_name(['PS', 'SEM', 'IA'], 'PHOTOSHOP', known) == ['PHOTOSHOP', 'SEM', 'IA']
    assert packaging.with_name(['SÓ', '2H'], 'INSTAGRAM') == ['INSTAGRAM', 'SÓ', '2H']  # nothing pushed out
    a = packaging.thumb_spec(_opt(thumb_words='sem ia', highlight='ia'), 0, 3, name='PHOTOSHOP')
    assert a['lines'] == ['PHOTOSHOP', 'SEM *IA*'] and a['named']
    long = packaging.thumb_spec(_opt(thumb_words='sem algoritmos agora', highlight='sem'), 0, 3, name='PHOTOSHOP')
    assert long['lines'][0] == 'PHOTOSHOP' and 'ALGORITMOS' not in ' '.join(long['lines'])  # too long for a phone: it goes
