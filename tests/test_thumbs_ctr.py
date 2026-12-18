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
