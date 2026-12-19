import json
"""Review before the voice, fact check, own material and going on from where an edition stopped."""
from pathlib import Path

from newsreel import factcheck, make, materials
from newsreel.util import read, write


def _edition(tmp: Path, **extra) -> Path:
    unit = tmp / 'ep' / 'episode.json'; (unit.parent / 'script').mkdir(parents=True)
    write(unit, {'title': 'T', 'language': 'pt-BR', 'outputs': {'video': 'video/final.mp4'},
                 'sources': [{'id': 's1', 'publisher': 'P', 'title': 'x', 'excerpt': 'O plano custa R$ 99,90.'}],
                 'stories': [{'id': 'st1'}], 'script_turns': [{'id': 't1', 'text': 'Custa R$ 99,90.'}, {'id': 't2', 'text': 'Chega amanhã.'}], **extra})
    return unit


class Spec:
    label = 'test'


def test_fact_check_marks_claims_and_made_up_sources(tmp_path):
    unit = _edition(tmp_path)
    reply = {'data': {'claims': [{'turn': 1, 'claim': 'R$ 99,90', 'verdict': 'supported', 'source_id': 's1', 'note': ''},
                                 {'turn': 2, 'claim': 'amanhã', 'verdict': 'supported', 'source_id': 's9', 'note': ''}]}}
    out = factcheck.check(unit, Spec(), chat=lambda *a, **k: reply)
    assert out['unsupported'] == 1 and not out['ok']  # s9 is not a source of the edition
    assert out['claims'][0]['turn_id'] == 't1' and factcheck.load(unit)['unsupported'] == 1


def test_fact_check_reads_a_bracketed_source_id(tmp_path):
    unit = _edition(tmp_path)  # local models copy the id as the prompt lists it: "[s1]"
    reply = {'data': {'claims': [{'turn': 1, 'claim': 'R$ 99,90', 'verdict': 'supported', 'source_id': '[s1]', 'note': ''}]}}
    out = factcheck.check(unit, Spec(), chat=lambda *a, **k: reply)
    assert out['unsupported'] == 0 and out['claims'][0]['source_id'] == 's1'


def test_state_and_approve(tmp_path):
    unit = _edition(tmp_path)
    st = make.state(unit)
    assert st['research'] and st['script'] and not st['approved'] and not st['voice'] and not st['factcheck']
    make.approve(unit)
    assert make.state(unit)['approved'] and read(unit)['review']['approved']


def test_review_stops_before_the_voice(tmp_path, monkeypatch):
    unit = _edition(tmp_path)
    factcheck.save(unit, {'ok': True, 'claims': []})
    monkeypatch.setattr(make, 'progress_file', lambda: tmp_path / 'production.json')
    monkeypatch.setattr(make, 'needs_review', lambda: True)
    monkeypatch.setattr(make, 'finish', lambda *a, **k: (_ for _ in ()).throw(AssertionError('voice before review')))
    r = make.resume(unit)
    assert r['stop'] == 'review' and read(unit)['status'] == 'awaiting-review'
    assert read(tmp_path / 'production.json')['waiting'] is True


def test_quick_preview_goes_on_before_the_review(tmp_path, monkeypatch):
    unit = _edition(tmp_path)  # "Quick preview" asks for a draft video of a script not approved yet
    factcheck.save(unit, {'ok': True, 'claims': []})
    monkeypatch.setattr(make, 'progress_file', lambda: tmp_path / 'production.json')
    monkeypatch.setattr(make, 'needs_review', lambda: True)
    monkeypatch.setattr(make, 'finish', lambda u, p=False: {'ok': True, 'preview': p})
    assert make.resume(unit, preview=True) == {'ok': True, 'preview': True}
    assert not make.state(unit)['approved']


def test_a_local_model_emotion_outside_the_list_never_stops_the_edition(tmp_path):
    unit = _edition(tmp_path)
    d = read(unit); d['script_turns'][0].update(emotion='Serious', pause_after_ms=1500); d['script_turns'][1]['emotion'] = 'zany'
    write(unit, d)
    make.tidy_turns(unit)
    t1, t2 = read(unit)['script_turns']
    assert (t1['emotion'], t1['pause_after_ms'], t2['emotion'], t2['pause_after_ms']) == ('calm', 700, 'neutral', 0)
    assert all(t['emotion'] == 'calm' for t in make.auto_scenes([{'id': 'a', 'text': 'Oi.', 'emotion': 'serious'}], 'T'))


def test_unsupported_claim_stops_even_without_review(tmp_path, monkeypatch):
    unit = _edition(tmp_path)
    factcheck.save(unit, {'ok': False, 'unsupported': 1, 'claims': []})
    monkeypatch.setattr(make, 'progress_file', lambda: tmp_path / 'production.json')
    monkeypatch.setattr(make, 'needs_review', lambda: False)
    real = make.cfg
    monkeypatch.setattr(make, 'cfg', lambda k, d=None: False if k == 'review.fact_fix' else real(k, d))  # the AI fix is off
    assert make.resume(unit)['stop'] == 'review'
    make.approve(unit)
    monkeypatch.setattr(make, 'finish', lambda u, p=False: {'ok': True, 'went_on': True})
    assert make.resume(unit)['went_on']


def test_material_reads_text_subtitles_and_word(tmp_path):
    import zipfile
    (tmp_path / 'a.txt').write_text('Notas da aula', encoding='utf-8')
    (tmp_path / 'b.srt').write_text('1\n00:00:01,000 --> 00:00:02,000\nOlá turma\n', encoding='utf-8')
    with zipfile.ZipFile(tmp_path / 'c.docx', 'w') as z:
        z.writestr('word/document.xml', '<w:document><w:p><w:t>Relatório</w:t></w:p></w:document>')
    src, texts = materials.sources_for({'files': [str(tmp_path / x) for x in ('a.txt', 'b.srt', 'c.docx')]}, tmp_path / 'research')
    assert [s['kind'] for s in src] == ['own'] * 3
    assert texts['m2'] == 'Olá turma' and 'Relatório' in texts['m3'] and (tmp_path / 'research' / 'm1.txt').exists()


def test_unsupported_claim_is_fixed_by_the_ai_and_goes_on(tmp_path, monkeypatch):
    from newsreel import factcheck
    unit = _edition(tmp_path)
    factcheck.save(unit, {'ok': False, 'unsupported': 1, 'claims': []})
    monkeypatch.setattr(make, 'progress_file', lambda: tmp_path / 'production.json')
    monkeypatch.setattr(make, 'needs_review', lambda: False)
    monkeypatch.setattr(make, '_spec', lambda stage: None)

    def fix(u, spec=None):
        out = {'ok': True, 'unsupported': 0, 'claims': [], 'fixes': [{'action': 'removed'}]}
        factcheck.save(unit, out); return out
    monkeypatch.setattr(factcheck, 'fix', fix)
    monkeypatch.setattr(make, 'finish', lambda u, p=False: {'ok': True, 'went_on': True})
    assert make.resume(unit)['went_on']


def test_no_script_review_when_the_owner_does_not_approve_episodes(monkeypatch):
    conf = {'review.before_voice': True, 'schedule.approve_before_publishing': False}
    monkeypatch.setattr(make, 'cfg', lambda k, d=None: conf.get(k, d))
    assert not make.needs_review()
    conf['schedule.approve_before_publishing'] = True
    assert make.needs_review()


def test_speakable_and_split_without_joiners(monkeypatch):
    assert make.speakable('O Muse, agente de inteligência artificial (IA) da Meta; chega hoje.', 'pt-BR') == \
        'O Muse, agente de inteligência artificial, IA, da Meta. Chega hoje.'
    assert make.speakable('Vai a 60 km/h, sim/não, em 1/2 hora.', 'pt-BR') == 'Vai a 60 km por h, sim ou não, em 1/2 hora.'
    assert make.speakable('yes/no', 'es') == 'yes o no'
    long = ' '.join(f'palavra{i}' for i in range(28)) + '.'
    assert all(len(p.split()) <= 20 for p in make.split_long(long, 20).split('. '))


def test_mangled_voice_text_falls_back_to_the_text():
    known = {make._fold(w) for w in 'o github copilot agora escolhe sozinho qual modelo usar para escrever código'.split()}
    t = {'text': 'O GitHub Copilot agora escolhe sozinho qual modelo de IA usar para escrever o código.',
         'voice_text': 'O Ghub Copilot agor escolho sozinh qual mdelo de IA usa par escrevrr o códo'}
    assert make.spoken_text(t, known) == t['text']
    assert make.garbled('Aindapodenosfalssobreuferramentnovacucria aplicativos', known)
    assert not make.garbled(t['text'], known)


def test_respell_takes_accents_but_not_lost_letters():
    old = 'O GitHub Copilot agora escolhe o modelo e a noticia.'
    assert make.respell(old, 'O Ghub Copilot agor escolhe o mdelo e a notícia.') == 'O GitHub Copilot agora escolhe o modelo e a notícia.'


def test_owner_edited_turn_is_not_called_garbled(tmp_path, monkeypatch):
    unit = _edition(tmp_path)
    d = json.loads(unit.read_text(encoding='utf-8'))
    d['script_turns'] = [{'id': 't1', 'text': 'Meu texto revisado traz termos novíssimos inéditos', 'voice_text': 'x', 'edited': True}]
    unit.write_text(json.dumps(d), encoding='utf-8')
    monkeypatch.setattr(make, 'known_words', lambda u, draft=True: {str(i) for i in range(300)})
    per, _ = make._problems(unit)
    assert not any('garbled' in p for p in per.get('t1', []))


def test_speech_fix_after_approval_asks_again(tmp_path, monkeypatch):
    unit = _edition(tmp_path)
    make.approve(unit)
    monkeypatch.setattr(make, 'progress_file', lambda: tmp_path / 'production.json')
    monkeypatch.setattr(make, 'needs_review', lambda: True)
    monkeypatch.setattr(make, 'tidy_turns', lambda u: None)
    calls = iter([({'t1': ['x']}, []), ({}, [])])
    monkeypatch.setattr(make, '_problems', lambda u: next(calls, ({}, [])))
    monkeypatch.setattr(make, '_spec', lambda stage: None)

    def mend(u, s=None):
        d = json.loads(u.read_text(encoding='utf-8')); d['script_turns'][0]['text'] = 'Outro texto.'
        u.write_text(json.dumps(d), encoding='utf-8'); return {}, []
    monkeypatch.setattr(make, 'mend_speech', mend)
    factcheck.save(unit, {'ok': True, 'claims': []})
    from newsreel import notify
    sent = []
    monkeypatch.setattr(notify, 'send', lambda *a, **k: sent.append(a))
    assert make.finish(unit)['stop'] == 'review'
    assert not json.loads(unit.read_text(encoding='utf-8'))['review']['approved']
    assert not (unit.parent / 'script' / 'factcheck.json').exists() and sent  # checked again on resume; the owner is told


def test_a_fact_check_that_crashes_stops_for_review(tmp_path, monkeypatch):
    unit = _edition(tmp_path)
    monkeypatch.setattr(make, 'progress_file', lambda: tmp_path / 'production.json')
    monkeypatch.setattr(make, 'needs_review', lambda: False)  # the owner does not read each script
    monkeypatch.setattr(make, '_spec', lambda stage: None)
    monkeypatch.setattr(make, '_problems', lambda u: ({}, []))
    monkeypatch.setattr(factcheck, 'check', lambda *a, **k: (_ for _ in ()).throw(TimeoutError('model timed out')))
    monkeypatch.setattr(factcheck, 'fix', lambda *a, **k: (_ for _ in ()).throw(AssertionError('fix of a failed check')))
    monkeypatch.setattr(make, 'finish', lambda *a, **k: (_ for _ in ()).throw(AssertionError('went on without a check')))
    from newsreel import notify
    monkeypatch.setattr(notify, 'send', lambda *a, **k: None)
    r = make.resume(unit)
    assert r['stop'] == 'review' and read(unit)['status'] == 'awaiting-review'
    assert factcheck.load(unit)['status'] == 'failed' and not factcheck.passed(unit)
    assert 'could not run' in read(tmp_path / 'production.json')['step']


def test_a_check_written_by_hand_or_of_other_words_does_not_count(tmp_path):
    unit = _edition(tmp_path)
    write(unit.parent / 'script' / 'factcheck.json', {'ok': True, 'claims': [], 'digest': factcheck.digest(unit)})
    assert factcheck.load(unit) is None and not factcheck.passed(unit)  # not recorded by the pipeline
    factcheck.save(unit, {'ok': True, 'claims': []})
    assert factcheck.passed(unit)
    d = read(unit); d['script_turns'][0]['text'] = 'Custa R$ 9,90.'; write(unit, d)
    assert factcheck.load(unit) is None and not factcheck.passed(unit)  # the words changed since


def test_nothing_is_queued_on_its_own_without_a_passed_fact_check(tmp_path, monkeypatch):
    import pytest
    unit = _edition(tmp_path)
    conf = {'schedule.approve_before_publishing': False}
    monkeypatch.setattr(make, 'cfg', lambda k, d=None: conf.get(k, d))
    with pytest.raises(RuntimeError, match='fact check'):
        make.auto_schedule(unit)
    factcheck.failed(unit, 'x')
    with pytest.raises(RuntimeError):
        make.auto_schedule(unit)
