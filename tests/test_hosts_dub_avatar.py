"""Several hosts, dubbing into another language and the built-in avatar."""
import shutil
import subprocess

import numpy as np
import pytest

from newsreel import avatar, dub, hosts, hybrid, util
from newsreel.util import read, write


def _has_ffmpeg():
    try:
        return bool(shutil.which(util.tool('ffmpeg')))
    except FileNotFoundError:  # util.tool raises when ffmpeg is nowhere (the Windows CI runner)
        return False


def _cfg(values):
    return lambda k, d=None: values.get(k, d)


def test_conversation_adds_speaker_to_the_schema(monkeypatch):
    vals = {'host.name': 'Bruno', 'voice.reference_wav': 'brand/voice/reference.wav', 'presentation.mode': 'conversation',
            'hosts': [{'id': 'leticia', 'name': 'Letícia', 'reference_wav': 'brand/voice/leticia.wav', 'speed': 1.15}]}
    monkeypatch.setattr(hosts, 'cfg', _cfg(vals))
    assert hosts.conversation() and [h['id'] for h in hosts.all_hosts()] == ['host', 'leticia']
    s = hosts.schema(hybrid.DRAFT_SCHEMA)
    turn = s['properties']['script_turns']['items']
    assert 'speaker' in turn['required'] and turn['properties']['speaker']['enum'] == ['host', 'leticia']
    assert 'speaker' not in hybrid.DRAFT_SCHEMA['properties']['script_turns']['items']['required']
    assert hosts.voice_for('leticia')['speed'] == 1.15 and hosts.voice_for('nobody')['id'] == 'host'
    monkeypatch.setattr(hosts, 'cfg', _cfg({**vals, 'presentation.mode': 'solo'}))
    assert not hosts.conversation()


def test_dub_translates_every_turn_and_keeps_the_notice_last(tmp_path, monkeypatch):
    unit = tmp_path / '2026-12-16' / 'episode.json'
    write(unit, {'language': 'pt-BR', 'title': 'Título', 'legal_notice': 'Aviso legal.', 'sources': [{'id': 's1'}],
                 'outputs': {'video': 'deliverables/iahoje-2026-12-16.mp4'}, 'youtube': {'video_id': 'abc'},
                 'script_turns': [{'id': 't1', 'text': 'Olá.', 'voice_text': 'Olá.', 'scenes': [{'kind': 'brand'}], 'seed': 5},
                                  {'id': 't2', 'text': 'Aviso legal.', 'voice_text': 'Aviso legal.'}]})
    calls = []

    def chat(spec, messages, schema=None, max_tokens=0):
        calls.append(messages[0]['content'])
        if len(calls) == 1:  # leaves one out the first time
            return {'data': {'turns': [{'id': 't1', 'text': 'Hello.'}, {'id': '_title', 'text': 'Title'}]}}
        return {'data': {'turns': [{'id': 't2', 'text': 'Legal notice.'}]}}
    out = dub.prepare(unit, 'en', spec=object(), chat=chat)
    d = read(out)
    assert out == unit.parent / 'dub' / 'en' / 'episode.json' and len(calls) == 2
    assert [t['text'] for t in d['script_turns']] == ['Hello.', 'Legal notice.'] and d['legal_notice'] == 'Legal notice.'
    assert d['language'] == 'en' and d['dub_of'] == '2026-12-16' and d['review']['approved'] and 'youtube' not in d
    assert d['outputs']['video'] == 'deliverables/iahoje-2026-12-16-en.mp4' and 'seed' not in d['script_turns'][0]
    with pytest.raises(SystemExit):
        dub.prepare(unit, 'pt-BR', spec=object(), chat=chat)


def _wav(path, x, sr=48000):
    import wave
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((x * 32767).astype('<i2').tobytes())


@pytest.mark.skipif(not _has_ffmpeg(), reason='ffmpeg')
def test_envelope_follows_the_voice(tmp_path):
    sr = 48000
    x = np.concatenate([np.zeros(sr), 0.5 * np.sin(np.linspace(0, 2 * np.pi * 220, sr)), np.zeros(sr)]).astype('float32')
    _wav(tmp_path / 'v.wav', x)
    e = avatar.envelope(tmp_path / 'v.wav')
    assert len(e) == 90 and e[:25].max() < .05 and e[40:55].min() > .8 and e[-5:].max() < .3


@pytest.mark.skipif(not _has_ffmpeg(), reason='ffmpeg')
def test_photo_avatar_over_a_video(tmp_path, monkeypatch):
    ep = tmp_path / 'ep'; (ep / 'audio').mkdir(parents=True); (ep / 'deliverables').mkdir()
    _wav(ep / 'audio' / 'final.wav', (0.3 * np.sin(np.linspace(0, 600, 48000))).astype('float32'))
    subprocess.run([util.tool('ffmpeg'), '-v', 'error', '-f', 'lavfi', '-i', 'color=c=navy:s=320x180:d=1:r=30', '-i',
                    str(ep / 'audio' / 'final.wav'), '-shortest', '-pix_fmt', 'yuv420p', str(ep / 'deliverables' / 'v.mp4')], check=True)
    subprocess.run([util.tool('ffmpeg'), '-v', 'error', '-f', 'lavfi', '-i', 'color=c=0xDC7828:s=200x260', '-frames:v', '1',
                    str(tmp_path / 'me.png')], check=True)
    unit = ep / 'episode.json'; write(unit, {'outputs': {'video': 'deliverables/v.mp4'}})
    monkeypatch.setattr(avatar, 'cfg', _cfg({'avatar': {'enabled': True, 'image': str(tmp_path / 'me.png'), 'size': .3}}))
    r = avatar.apply(unit)
    assert r['ok'], r
    assert (ep / 'deliverables' / 'v-no-avatar.mp4').exists()
    raw = subprocess.run([util.tool('ffmpeg'), '-v', 'error', '-ss', '0.5', '-i', r['video'], '-frames:v', '1', '-f', 'rawvideo',
                          '-pix_fmt', 'rgb24', '-'], capture_output=True, check=True).stdout
    px = np.frombuffer(raw, dtype=np.uint8).reshape(180, 320, 3)
    assert px[180 - 7 - 27, 320 - 7 - 27, 0] > 150 and px[20, 20, 2] > 80  # orange photo bottom right, navy elsewhere
    assert avatar.undo(unit) and not (ep / 'deliverables' / 'v-no-avatar.mp4').exists()
