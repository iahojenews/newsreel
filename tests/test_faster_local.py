"""The local model writes less: the accent pass names only the words to fix, and a short draft gets the missing turns
instead of a whole new script."""
import json

from newsreel import llm, make


def _unit(tmp_path, turns):
    unit = tmp_path / 'e' / 'episode.json'; unit.parent.mkdir()
    unit.write_text(json.dumps({'language': 'pt-BR', 'script_turns': turns, 'script_draft': {'script_turns': turns}}), encoding='utf-8')
    return unit


def test_accents_come_back_as_a_word_list(tmp_path, monkeypatch):
    unit = _unit(tmp_path, [{'id': 't1', 'text': 'Voce nao sabe.', 'voice_text': 'Voce nao sabe.'}])
    fixes = [{'id': 't1', 'word': 'Voce', 'fixed': 'você'}, {'id': 't1', 'word': 'nao', 'fixed': 'não'},
             {'id': 't1', 'word': 'sabe', 'fixed': 'sab'}]  # a lost letter is not an accent: refused
    monkeypatch.setattr(make, '_ask', lambda *a, **k: {'fixes': fixes})
    assert make.fix_accents(unit, None) == 2
    assert json.loads(unit.read_text(encoding='utf-8'))['script_turns'][0]['text'] == 'Você não sabe.'


def test_short_draft_gets_new_turns_in_place(tmp_path, monkeypatch):
    unit = _unit(tmp_path, [{'id': 't1', 'text': 'Um.'}, {'id': 't2', 'text': 'Dois.'}])
    monkeypatch.setattr(make.hybrid, '_fill', lambda p, d: ''); monkeypatch.setattr(make.hybrid, 'prompt', lambda n: '')
    new = [{'id': 'n1', 'after': 't1', 'text': 'Um e meio.'}, {'id': 'n2', 'after': 't1', 'text': 'Quase dois.'},
           {'id': 'n3', 'after': 'zz', 'text': 'Perdida.'}]
    monkeypatch.setattr(llm, 'chat', lambda *a, **k: {'data': {'turns': new}})
    assert make._add_turns(unit, None, 100)
    got = [t['text'] for t in json.loads(unit.read_text(encoding='utf-8'))['script_draft']['script_turns']]
    assert got == ['Um.', 'Um e meio.', 'Quase dois.', 'Dois.']


def test_spread_times_each_word_inside_the_turn():
    from newsreel import audio
    w = audio.spread('um dois três', 10.0, 13.0)
    assert [x['text'] for x in w] == ['um', 'dois', 'três'] and w[0]['start'] == 10.0 and abs(w[-1]['end'] - 13.0) < 1e-9


def test_scene_word_the_turn_no_longer_says_is_left_out():
    from newsreel import scenes
    turn = {'id': 't1', 'start': 0.0, 'scenes': [{'type': 'flow', 'on': ['agora', 'está']}]}
    aligned = [{'turn_id': 't1', 'words': [{'text': 'Ouça', 'start': 0.0}, {'text': 'agora.', 'start': 0.5}]}]
    got = scenes.resolve({'lines': [turn]}, [turn], aligned, zero_first=False)
    assert got[0]['marks'] == [0.5]


def test_app_made_edition_is_held_only_by_what_breaks_the_upload(tmp_path, monkeypatch):
    from newsreel import factcheck, manifest
    errs = [{'code': 'qa_pending', 'message': 'Review pending'}, {'code': 'voice_check', 'message': 'failed'}]
    monkeypatch.setattr(manifest, 'load_unit', lambda p: ({'production_pending': []}, {}, p))
    monkeypatch.setattr(factcheck, 'passed', lambda u: False)  # the key alone waives nothing
    assert manifest.publishable(tmp_path, lambda p, release: {'ok': False, 'errors': errs})['errors'] == errs
    monkeypatch.setattr(factcheck, 'passed', lambda u: True)  # the pipeline checked these words
    v = manifest.publishable(tmp_path, lambda p, release: {'ok': False, 'errors': errs})
    assert not v['ok'] and [e['code'] for e in v['errors']] == ['voice_check'] and v['waived'] == ['qa_pending']
    monkeypatch.setattr(manifest, 'load_unit', lambda p: ({}, {}, p))  # not made by the app: the full check
    assert manifest.publishable(tmp_path, lambda p, release: {'ok': False, 'errors': errs})['errors'] == errs


def test_facebook_long_video_goes_in_chunks(tmp_path):
    from newsreel.social import facebook
    v = tmp_path / 'e.mp4'; v.write_bytes(b'x' * 10)
    calls = []

    def send(method, url, headers, data=None):
        calls.append(data)
        if b'upload_phase=start' in data:
            return 200, {'upload_session_id': 's1', 'video_id': 'v1', 'start_offset': '0', 'end_offset': '6'}, {}
        if b'name="upload_phase"\r\n\r\ntransfer' in data:
            a = 6 if b'name="start_offset"\r\n\r\n0' in data else 10
            return 200, {'start_offset': str(a), 'end_offset': '10'}, {}
        return 200, {'success': True}, {}
    r = facebook.send_post({'long': True, 'video': str(v), 'size': 10, 'title': 'T', 'text': 'D', 'ai_generated': False},
                           {'page_token': 'tok', 'page_id': 'p'}, send, None)
    assert r['id'] == 'v1' and len(calls) == 4 and b'upload_phase=finish' in calls[-1]


def test_house_voice_is_made_once_and_kept(tmp_path, monkeypatch):
    import pytest
    pytest.importorskip('soundfile')  # the voice extra
    import numpy as np
    from newsreel import tts, util
    monkeypatch.setattr(util, 'data_dir', lambda: tmp_path)
    monkeypatch.setattr(tts, 'cfg', lambda k, d=None: 'xx' if k == 'channel.language' else d)  # no bundled voice
    calls = []

    class V:
        class model:
            class tts_model:
                sample_rate = 16000

        def say(self, kw, seed):
            calls.append(seed); return np.zeros(1600, dtype=np.float32) + .1
    a = tts.house_voice(V(), 'main'); b = tts.house_voice(V(), 'main')
    assert a == b and a.exists() and calls == [20261218]


def test_portuguese_channel_uses_the_bundled_voice(monkeypatch):
    from newsreel import tts
    monkeypatch.setattr(tts, 'cfg', lambda k, d=None: 'pt-BR' if k == 'channel.language' else d)
    assert tts.house_voice(None).name == 'house-pt-male.wav'
    monkeypatch.setattr(tts, 'cfg', lambda k, d=None: {'channel.language': 'pt-BR', 'voice.default_voice': 'female'}.get(k, d))
    assert tts.house_voice(None).name == 'house-pt-female.wav'


def test_draft_without_ids_gets_one_headline_per_turn():
    from newsreel import make
    turns = [{'id': '', 'text': 'Olá, este é o noticiário.'}, {'id': '', 'text': 'O Brasil aprovou a lei de inteligência artificial hoje.'},
             {'id': '', 'text': 'A empresa Pocket lança um agente para empresas no Brasil.'}, {'id': '', 'text': 'Obrigado e até amanhã.'}]
    make.unique_ids(turns)
    texts = {'t2': {'title': 'Lei aprovada no Brasil', 'labels': ['Brasil']}, 't3': {'title': 'Pocket lança agente', 'labels': ['Pocket']}}
    out = make.auto_scenes(turns, 'Edição', texts)
    titles = {s.get('title') for t in out for s in t['scenes'] if s['type'] != 'brand'}
    assert {'Lei aprovada no Brasil', 'Pocket lança agente'} <= titles


def test_scene_kind_follows_the_turn():
    from newsreel import make
    assert make.pick_kind('counter', 'Vendeu seiscentos mil aparelhos.', ['600 mil', 'aparelhos'], 'flow', 3) == 'counter'
    assert make.pick_kind('counter', 'Vendeu muito.', ['aparelhos'], 'flow', 3) != 'counter'  # no number on a card
    assert make.pick_kind(None, 'O plano custa noventa reais.', ['R$ 90'], 'flow', 3) in ('price', 'coin')
    assert make.pick_kind(None, 'A lei proíbe o uso.', ['lei'], 'flow', 3) == 'switches'
    assert make.pick_kind('switches', 'A lei proíbe o uso.', ['lei'], 'switches', 3) != 'switches'  # never twice in a row
    sc = make._rich_scene('strike', 'Preço caiu', ['R$ 90', 'R$ 60'], set())
    assert sc['before']['value'] == 'R$ 90' and sc['after']['value'] == 'R$ 60'


def test_more_scene_kinds_are_registered_and_built():
    from newsreel import make, scenes
    assert len(set(scenes.SCENES) - {'brand', 'photo'}) >= 30
    assert make.pick_kind(None, 'Cuidado com o golpe no WhatsApp.', ['golpe', 'WhatsApp'], 'flow', 2) == 'alert'
    sc = make._rich_scene('alert', 'Golpe no WhatsApp', ['golpe', 'WhatsApp'], set())
    assert sc['type'] == 'alert' and len(sc['items']) == 2
    assert make._rich_scene('gauge', 'Mais barato', ['58%', 'Opus'], set())['pct'] == '58%'
    assert make._rich_scene('calendar', 'Votação', ['17 de dezembro', 'Senado'], set())['to'] == '17'


def test_sixty_eight_scene_kinds():
    from newsreel import make, scenes
    assert len(set(scenes.SCENES) - {'brand', 'photo'}) >= 68
    assert make.pick_kind(None, 'O agente marca sua reunião sozinho.', ['agente', 'reunião'], 'flow', 2) == 'robot'
    assert make._rich_scene('coin', 'Preço', ['R$ 99', 'Plus'], set())['value'] == 'R$ 99'
    assert make._rich_scene('pie', 'Uso', ['55%', '45%', 'Celular', 'PC'], set())['type'] == 'pie'


def test_official_media_of_a_page():
    from newsreel import photos
    html = ('<meta property="og:image" content="https://acme.com/hero.jpg"><meta property="og:video" content="https://cdn.acme.com/launch.mp4">'
            '<img src="https://acme.com/a.jpg" width="1200"><img src="https://acme.com/icon.svg"><img src="/b.png" width="300">')
    imgs, video = photos.page_media(html, 'https://acme.com/news/launch')
    assert imgs == ['https://acme.com/hero.jpg', 'https://acme.com/a.jpg'] and video == 'https://cdn.acme.com/launch.mp4'
    assert photos.page_media('<meta property="og:video" content="https://www.youtube.com/embed/x.mp4">', 'https://acme.com/')[1] is None


def test_story_media_become_scenes():
    from newsreel import make
    ph = {'file': 'images/st1.jpg', 'credit': 'Acme', 'images': ['images/st1-1.jpg'], 'video': 'images/st1-clip.mp4'}
    words = 'A Acme lançou hoje o novo relógio com tela maior e bateria que dura uma semana inteira sem carregar'
    turns = [{'id': 't0', 'text': 'Olá, este é o resumo de hoje com as notícias de IA.'},
             {'id': 't1', 'text': words, 'story_ids': ['st1']},
             {'id': 't2', 'text': words + ' no Brasil', 'story_ids': ['st1']},
             {'id': 't3', 'text': words + ' e no mundo', 'story_ids': ['st1']},
             {'id': 't4', 'text': 'Até amanhã.'}]
    texts = {'t2': {'title': 'Relógio novo', 'labels': ['tela maior', 'bateria'], 'kind': 'device'},
             't3': {'title': 'Bateria longa', 'labels': ['uma semana', 'tela maior'], 'kind': 'flow'}}
    out = make.auto_scenes(turns, 'Resumo', texts, {'st1': ph})
    assert out[1]['scenes'][-1]['type'] == 'clip' and out[1]['scenes'][-1]['video'] == ph['video']
    assert out[2]['scenes'][-1].get('image') == ph['file']  # never two media scenes in a row: the laptop shows the photo
    assert out[3]['scenes'][-1]['type'] == 'spotlight' and out[3]['scenes'][-1]['image'] == 'images/st1-1.jpg'  # one not shown yet


def test_the_research_fetcher_reads_only_the_public_web(monkeypatch):
    import gzip
    import socket
    import urllib.error

    import pytest

    from newsreel import make
    for url in ('file:///etc/passwd', 'ftp://example.com/x', 'http://127.0.0.1:8765/', 'http://[::1]/', 'http://10.0.0.1/',
                'http://192.168.1.1/', 'http://169.254.169.254/latest/meta-data/', 'http://0.0.0.0/'):
        with pytest.raises(urllib.error.URLError):
            make._get(url)
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *a, **k: [(2, 1, 6, '', ('192.168.0.5', 80))])
    monkeypatch.setattr(make.urllib.request, 'getproxies', lambda: {})
    with pytest.raises(urllib.error.URLError, match='public'):
        make._get('https://router.example/')  # a name that points into the local network
    bomb = gzip.compress(b'\0' * 50_000_000)
    with pytest.raises(make.Incomplete):
        make.inflate(bomb)
    assert make.inflate(gzip.compress(b'page')) == b'page'


def test_a_page_video_is_read_only_as_mp4_or_webm(tmp_path):
    from newsreel import photos
    assert photos.video_format(b'\0\0\0\x18ftypmp42') == 'mov' and photos.video_format(b'\x1a\x45\xdf\xa3') == 'matroska'
    assert photos.video_format(b'#EXTM3U\nfile:///etc/passwd') is None
    assert photos.silent_clip(b'#EXTM3U\nfile:///etc/passwd', tmp_path / 'x.mp4') is False
