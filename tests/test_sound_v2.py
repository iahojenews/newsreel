"""Sound design v2 (#190): layered effects, stereo bus, reveal grammar, music sections and the sound log."""
import json
import shutil

import numpy as np
import pytest

from newsreel import scenes, sound

FFMPEG = shutil.which('ffmpeg')


def test_every_family_is_layered_and_varies_per_use():
    for fam, variants in sound.FAMILIES.items():
        for var in variants:
            ids = set()
            for seed in range(5):
                x, info = sound.effect(fam, var, seed)
                assert np.isfinite(x).all() and abs(np.abs(x).max() - 1) < 1e-6 and len(x) > 100, (fam, var)
                assert len(info['layers']) == 3 and -2 <= info['semitones'] <= 2
                ids.add(info['waveform'])
            assert len(ids) == 5, (fam, var)  # five uses, five different waveforms
    a, _ = sound.effect('impact', 'hard', 3); b, _ = sound.effect('impact', 'hard', 3)
    assert np.array_equal(a, b)  # deterministic: the same seed is the same sound


def test_riser_lengths():
    for v, secs in (('0.5', .5), ('1', 1), ('2', 2)):
        x, _ = sound.effect('riser', v, 1)
        assert .85 * secs < len(x) / sound.SR < 1.15 * secs


def _scenes():
    return [dict(type='flow', t=0.0, marks=[.5 + k * .4 for k in range(12)], layout='right'),
            dict(type='price', t=6.0, marks=[6.3, 7.0], layout='left'),
            dict(type='counter', t=8.0, marks=[9.5], layout='center', reveal=True),
            dict(type='terminal', t=11.0, marks=[11.2], layout='right', cut=True),
            dict(type='bars', t=13.0, marks=[13.2], layout='left', transition='cut')]


def test_plan_follows_motion_caps_repeats_and_lands_reveals():
    sc = _scenes(); used = {round(m, 3) for s in sc for m in s['marks']}
    log = sound.plan(sc, {**scenes.SOUND}, used, reveals=[9.5], gain=.2, max_repeat=3)
    assert max(sound.repeats(log).values()) <= 3
    fams = {(e['family'], e['cause']) for e in log}
    assert ('riser', 'reveal') in fams and ('impact', 'reveal') in fams and ('shimmer', 'reveal tail') in fams
    riser = next(e for e in log if e['family'] == 'riser')
    assert riser['at'] < 9.5 and not any(e['at'] == 9.5 and e['cause'].startswith('counter') for e in log)  # the impact replaces the mark's pop
    assert not any(e['scene'] == 's4' and e['cause'].startswith('transition') for e in log)  # a hard cut plays nothing
    story = next(e for e in log if e['cause'] == 'story change')
    assert story['family'] == 'whoosh' and story['variant'] == 'fast-right' and story['pan'] < 0 < story['pan_to']  # the wipe's way
    assert any(e['family'] == 'type' for e in log)  # the terminal types
    right = [e['pan'] for e in log if e['scene'] == 's0']; left = [e['pan'] for e in log if e['scene'] == 's1' and 'mark' in e['cause']]
    assert min(right) > 0 > max(left)  # panned where the object is


def test_plan_with_the_cap_at_one_never_repeats():
    sc = [dict(type='flow', t=0.0, marks=[k * .3 for k in range(1, 40)], layout='right')]
    log = sound.plan(sc, scenes.SOUND, {round(m, 3) for m in sc[0]['marks']}, max_repeat=1)
    assert len(log) == 39 and max(sound.repeats(log).values()) == 1


def test_motion_cues_take_the_place_of_the_scene_kind_sound():
    sound.CUES.clear()
    sound.motion('arrive', 1.0, x=200, size=900)
    sound.motion('whip', 2.0, direction='left')
    sound.motion('cut', 3.0)  # silent on purpose
    sound.motion('hold', 3.5)
    sc = [dict(type='flow', t=0.0, marks=[1.0], layout='center')]
    log = sound.plan(sc, scenes.SOUND, {1.0}, cues=sound.CUES)
    sound.CUES.clear()
    assert [(e['at'], e['sound']) for e in log] == [(1.0, 'pop:large'), (2.0, 'whoosh:fast-left')]
    assert log[0]['pan'] < 0  # x=200 of 1920 is on the left


def test_bus_is_stereo_and_panned():
    cues = [dict(at=.1, family='pop', variant='medium', seed=1, gain=.5, pan=-1.0)]
    x = sound.bus(cues, 1.0, reverb=0)
    assert x.shape[1] == 2 and np.abs(x[:, 0]).sum() > 20 * np.abs(x[:, 1]).sum()
    wet = sound.bus(cues, 1.0, reverb=.3)
    assert np.abs(wet[:, 1]).sum() > np.abs(x[:, 1]).sum()  # the room send reaches both sides
    assert np.abs(sound.bus(cues * 40, 1.0)).max() <= .8 + 1e-9  # limited


def test_arrange_sections_on_bar_lines_and_a_real_ending():
    bar = sound.grid('tech')['bar']
    plan, marks = sound.arrange(60, bar, changes=[25.1], bursts=[40.2])
    assert plan[0] == 'intro' and plan[1] == 'drive' and plan[-1] == 'outro'
    assert all(abs(m['at'] / bar - round(m['at'] / bar)) < 1e-3 for m in marks)  # every change on a bar line
    lift = next(m for m in marks if m['section'] == 'lift')
    assert abs(lift['at'] - 25.1) <= bar / 2 + 1e-6 and plan[int(40.2 / bar)] == 'drive'
    assert any(m['section'] == 'calm' for m in marks)


def test_score_has_stings_ducks_and_a_log(tmp_path):
    music = sound.write_bed('calm', tmp_path / 'music')
    assert json.loads((tmp_path / 'music' / 'calm.json').read_text())['bpm'] == 72
    x, log = sound.score(music, 30, changes=[12.0], reveals=[20.0], gain=.2)
    assert x.shape == (30 * sound.SR, 2) and x.dtype == np.float32
    assert any(e['sound'] == 'sting' and e['at'] == 12.0 for e in log)
    duck = next(e for e in log if e['kind'] == 'duck')
    assert duck['until'] == 20.0 and .4 <= 20.0 - duck['at'] <= 1.0
    rms = lambda a, b: float(np.sqrt((x[int(a * sound.SR):int(b * sound.SR)] ** 2).mean()))  # noqa: E731
    assert rms(19.7, 19.95) < .2 * rms(17.5, 18.5)  # near silence just before the reveal
    assert np.abs(x[-200:]).max() < 1e-3  # it ends, not cut
    assert sound.check_log(log + [dict(at=19.0, family='riser', kind='sfx'), dict(at=20.0, family='impact', kind='sfx')],
                           reveals=[20.0], changes=[12.0], music=True) == []


def test_check_log_names_what_is_missing():
    log = [dict(at=1.0, kind='sfx', family='pop', waveform='a')] * 4
    bad = sound.check_log(log, reveals=[5.0], changes=[8.0], max_repeat=3, music=True)
    assert any('plays 4 times' in b for b in bad) and any('no riser' in b for b in bad) and any('no impact' in b for b in bad)
    assert any('no sting' in b for b in bad) and any('no duck' in b for b in bad)


def test_snap_moves_cuts_only_a_little():
    g = sound.grid('bright')  # 0.5 s beats
    assert sound.snap(10.04, g) == 10.0 and sound.snap(10.2, g) == 10.2
    sc = [dict(t=0.0, marks=[.1]), dict(t=5.53, marks=[5.6], cut=True, beat_marks=[6.97]), dict(t=8.1, marks=[8.3], cut=True)]
    assert sound.snap_cuts(sc, g) == 2 and sc[1]['t'] == 5.5 and sc[1]['beat_marks'] == [7.0] and sc[2]['t'] == 8.1


def test_owner_effects_folder(tmp_path, monkeypatch):
    d = tmp_path / 'sfx' / 'tick'; d.mkdir(parents=True)
    sound.write_wav(d / 'mine.wav', np.sin(np.arange(4800) / 10) * .5)
    monkeypatch.setattr('newsreel.util.brand_dir', lambda: tmp_path)
    x, info = sound.effect('tick', '', 4)
    assert info['file'] == 'mine.wav' and abs(len(x) - 4800) < 600


def test_the_mix_graph_keeps_the_voice_clearest():
    f = sound.mix_filter(30, True)
    assert 'loudnorm=I=-14:TP=-1.5' in f and 'acompressor' in f and 'highpass' in f and 'sidechaincompress' in f and 'alimiter' in f


@pytest.mark.skipif(not FFMPEG, reason='needs ffmpeg')
def test_mixed_edition_loudness_and_log(tmp_path, monkeypatch):
    from newsreel import audio
    monkeypatch.setattr(scenes, 'cfg', lambda k, d=None: None)
    monkeypatch.setattr(scenes, 'tool', lambda name: FFMPEG)
    monkeypatch.setattr('newsreel.util.tool', lambda name: FFMPEG)
    (tmp_path / 'assets').mkdir()
    rng = np.random.default_rng(0); n = 16 * sound.SR; t = np.arange(n) / sound.SR
    voice = np.sin(2 * np.pi * 180 * t) * (np.sin(2 * np.pi * 3 * t) > 0) * .2 + rng.standard_normal(n) * .02
    sound.write_wav(tmp_path / 'voice.wav', voice)
    music = sound.write_bed('tech', tmp_path / 'music')
    sc = [dict(type='flow', t=0.0, marks=[1.0, 2.0], layout='right'), dict(type='counter', t=5.0, marks=[7.0], layout='left', reveal=True),
          dict(type='price', t=9.0, marks=[9.5], layout='center', cut=True)]
    scenes.USED.clear(); scenes.USED.update({1.0, 2.0, 7.0, 9.5})
    log = scenes.mix(tmp_path, tmp_path / 'voice.wav', sc, 16.0, music, .18)
    i, tp = audio.loud(tmp_path / 'assets' / 'mix.wav')
    assert abs(i + 14) <= 1.0 and tp <= -1.0
    assert sound.check_log(log, [7.0], [9.0], 3, True) == []
    assert all('at' in e and 'sound' in e for e in json.loads((tmp_path / 'sound-log.json').read_text()))  # the old format still reads


@pytest.mark.skipif(not FFMPEG, reason='needs ffmpeg')
def test_intelligibility_compares_voice_and_mix(tmp_path, monkeypatch):
    monkeypatch.setattr('newsreel.util.tool', lambda name: FFMPEG)
    sound.write_wav(tmp_path / 'v.wav', np.zeros(sound.SR * 4)); sound.write_wav(tmp_path / 'm.wav', np.zeros(sound.SR * 4))
    said = iter(['the price fell by half', 'the price fell by half', 'new rules in march', 'new music in march'])
    r = sound.intelligibility(tmp_path / 'v.wav', tmp_path / 'm.wav', [dict(start=0, duration=1.5), dict(start=2, duration=1.5)],
                              lambda p: next(said), sample=2)
    assert [x['ok'] for x in r['turns']] == [True, False] and not r['pass_']
