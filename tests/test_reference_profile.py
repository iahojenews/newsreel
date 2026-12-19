"""Reference profile (#196): shots from three detectors, visual modes, audio measures, targets applied only after a
confirmation and undone, and check-edit --against. The end-to-end tests build small clips with FFmpeg (skipped where
it is missing); nothing here downloads a video."""
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from newsreel import check_edit as ce
from newsreel import reference_profile as rp
from newsreel import util

FPS = 10
needs_ffmpeg = pytest.mark.skipif(not shutil.which('ffmpeg'), reason='FFmpeg not installed')


def card(layout, h=72, w=128, dot=None):
    f = np.full((h, w), 15, np.uint8)
    box = {'left': (10, 50, 6, 50), 'right': (10, 50, 78, 122), 'top': (4, 20, 10, 118), 'bottom': (54, 70, 10, 118)}[layout]
    f[box[0]:box[1], box[2]:box[3]] = 220
    f[box[0] + 3:box[1] - 3, box[2] + 3:box[3] - 3] = 120
    if dot is not None:
        f[64:68, dot % (w - 4):dot % (w - 4) + 4] = 255
    return f


# ------------------------------------------------------------------ shots
def test_composition_change_without_a_cut_is_a_boundary():
    a, b = card('left').astype(float), card('right').astype(float)
    morph = [a] * 30 + [a + (b - a) * k / 15 for k in range(15)] + [b] * 30  # 1.5 s cross-change, no hard cut
    frames = np.array(morph).astype(np.uint8)
    cuts = rp.composition_cuts(frames, FPS)
    assert len(cuts) == 1 and 2.9 <= cuts[0] <= 4.6
    steady = np.array([card('left', dot=i * 2) for i in range(80)])  # a small thing moving: same composition
    assert rp.composition_cuts(steady, FPS) == []


def test_merge_cuts_keeps_one_boundary_per_change_and_recall():
    m = rp.merge_cuts([2.0, 6.0], None, [2.3, 4.0, 6.5])
    assert m == [2.0, 4.0, 6.0]
    assert rp.recall(m, [2.1, 4.2, 6.0, 9.0]) == .75
    assert rp.recall([], []) == 1.0


def test_pyscenedetect_is_optional(monkeypatch):
    monkeypatch.setattr(rp, '_has', lambda m: False)
    assert rp.scenedetect_cuts(Path('x.mp4')) is None


def test_section_rhythm_splits_hook_setup_body():
    shots = ce.shot_timeline([2, 4, 6, 10, 20, 40, 70, 100], 130.0)
    rows = {r['name']: r for r in rp.section_rhythm(shots, 130.0)}
    assert rows['hook']['shots'] == 5 and rows['setup']['shots'] == 2 and rows['body']['shots'] == 2
    assert rows['hook']['median'] == 2.0 and 'p25' in rows['setup']
    assert [r['name'] for r in rp.section_rhythm(ce.shot_timeline([3], 8.0), 8.0)] == ['hook']


# ------------------------------------------------------------------ visual modes
def flat(h=360, w=640, v=(12, 16, 30)):
    return np.tile(np.array(v, np.uint8), (h, w, 1))


def glyphs(img, x, y, h, n=8):
    wd = int(h * .6)
    for k in range(n):
        x0 = x + k * (wd + h // 3)
        img[y:y + h, x0:x0 + wd] = 240
        img[y + h // 5:y + h - h // 5, x0 + h // 5:x0 + wd - h // 5] = img[0, 0]
    return img


def test_classifier_tells_the_five_modes_apart():
    t = glyphs(flat(), 60, 140, 60)
    assert rp.classify(rp.frame_features(t)) == 'type'
    d = flat()
    for x in range(40, 600, 60): d[40:320, x:x + 2] = 200
    for y in range(40, 320, 40): d[y:y + 2, 40:600] = 200
    assert rp.classify(rp.frame_features(d)) == 'diagram'
    o = flat(); yy, xx = np.mgrid[:360, :640]; disc = (yy - 180) ** 2 + (xx - 320) ** 2 < 120 ** 2
    o[disc] = np.stack([(xx[disc] % 256), np.full(disc.sum(), 120), (255 - yy[disc] % 256)], 1).astype(np.uint8) // 2 + 100
    assert rp.classify(rp.frame_features(o)) == 'object'
    rng = np.random.default_rng(1)
    foot = (rng.random((45, 80, 3)) * 255).astype(np.uint8).repeat(8, 0).repeat(8, 1)
    foot = (foot.astype(float) + rng.normal(0, 20, foot.shape)).clip(0, 255).astype(np.uint8)
    assert rp.classify(rp.frame_features(foot)) == 'footage'
    assert rp.classify(rp.frame_features(flat(), faces=[{'x': 200, 'y': 50, 'w': 120, 'h': 150, 'score': .9}])) == 'face'
    assert rp.frame_features(flat())['faces'] is None  # no face model: not measured


def test_sample_times_split_long_shots_and_cap():
    shots = ce.shot_timeline([2.0], 12.0)
    st = rp.sample_times(shots, 12.0)
    assert [n for n, _t, _s in st] == [0, 1, 1, 1] and abs(sum(s for *_x, s in st) - 12.0) < 1e-6
    capped = rp.sample_times(ce.shot_timeline(list(range(1, 100)), 100.0), 100.0, max_frames=10)
    assert len(capped) == 10 and abs(sum(s for *_x, s in capped) - 100.0) < 1e-6


# ------------------------------------------------------------------ audio
SR = 16000


def test_speech_over_a_music_bed_and_music_alone():
    t = np.arange(SR * 8) / SR
    bed = .01 * np.sin(2 * np.pi * 220 * t)
    syll = (np.sin(2 * np.pi * 4 * t) > 0).astype(float)  # 4 syllables a second, silent between them
    voice = .3 * syll * np.sin(2 * np.pi * 180 * t)
    r = rp.speech_music((bed + voice).astype(np.float32), SR)
    assert r['speech_share'] == 1.0 and 20 <= r['voice_music_db'] <= 35
    m = rp.speech_music((.2 * np.sin(2 * np.pi * 220 * t)).astype(np.float32), SR)
    assert m['speech_share'] == 0.0 and m['voice_music_db'] is None


def test_onsets_count_the_hits():
    a = np.zeros(SR * 5, np.float32)
    for k in (1, 2, 3.5): a[int(k * SR):int(k * SR) + 400] = np.random.default_rng(0).normal(0, .3, 400)
    hits = rp.onsets(a, SR)
    assert len(hits) == 3 and abs(hits[0] - 1.0) < .05


# ------------------------------------------------------------------ targets, confirmation, undo
def fake_profile(name, medians=(2.0, 3.0, 5.0), top=.32, fmt='episode'):
    shots, t = [], 0.0
    for (sec, a, b), med in zip(rp.SECTIONS, medians):
        b = b or a + 60
        while t < b:
            shots.append({'start': round(t, 2), 'end': round(t + med, 2), 'length': med}); t += med
    sections = [{'name': s, 'start': a, 'end': b, 'shots': 5, 'median': m} for (s, a, b), m in zip(rp.SECTIONS, medians)]
    return {'kind': 'reference-profile', 'name': name, 'format': fmt, 'duration': t, 'shots': {'list': shots, 'rhythm': ce.rhythm([x['length'] for x in shots])},
            'sections': sections, 'composition': {'top_share': top, 'longest_run': 2}, 'motion': {'mean_energy': 1.2, 'first_motion': .1},
            'modes': {'type': .2, 'diagram': .3, 'footage': .3, 'face': 0, 'object': .2}}


def test_targets_from_several_profiles():
    t = rp.targets([fake_profile('a'), fake_profile('b', medians=(1.5, 2.5, 4.0), top=.41)])
    assert t['format'] == 'episode'
    assert t['check']['shot_median_seconds'] == [1.2, 6.0]
    assert t['check']['same_composition_share'] == .45
    assert t['rhythm']['hook']['shot_seconds'][0] >= 1.5 and t['rhythm']['body']['end'] is None
    assert t['rhythm']['mode_share']['diagram'] == .3 and t['rhythm']['from'] == ['a', 'b']


@pytest.fixture
def channel(tmp_path, monkeypatch):
    conf = tmp_path / 'config' / 'channel.json'; conf.parent.mkdir()
    conf.write_text(json.dumps({'video': {'check': {'episode': {'shot_median_seconds': [1.0, 12.0]}}}}))
    monkeypatch.setattr(util, 'CONFIG', conf); util.reload_config()
    monkeypatch.setattr(rp, 'profiles_dir', lambda: tmp_path / 'profiles')
    util.write(tmp_path / 'profiles' / 'ref-a.json', fake_profile('ref-a'))
    yield conf
    util.reload_config()


def test_apply_needs_a_confirmation_and_undo_restores(channel):
    before = channel.read_text()
    r = rp.apply(['ref-a'])  # no --yes, no terminal: nothing changes
    assert r['applied'] is False and r['changes'] and channel.read_text() == before
    r = rp.apply(['ref-a'], ask=lambda q: 'n')
    assert r['applied'] is False and channel.read_text() == before
    r = rp.apply(['ref-a'], ask=lambda q: 'y')
    assert r['applied'] is True
    assert util.cfg('video.check.episode.shot_median_seconds') == [1.6, 6.0]
    assert util.cfg('video.check.episode.same_composition_share') == .35
    assert util.cfg('video.rhythm.episode.hook.shot_seconds')
    hist = json.loads((channel.parent.parent / 'profiles' / 'history.json').read_text())
    assert hist[-1]['changes'][0]['before'] == [1.0, 12.0]
    assert rp.apply(['ref-a'], yes=True)['applied'] is False  # already these
    u = rp.undo()
    assert u['ok'] and not u['changed_since']
    assert json.loads(channel.read_text()) == json.loads(before)
    assert util.cfg('video.rhythm.episode') is None
    assert rp.undo()['ok'] is False  # nothing left to undo


def test_undo_leaves_a_value_changed_by_hand(channel):
    rp.apply(['ref-a'], yes=True)
    d = json.loads(channel.read_text()); d['video']['check']['episode']['same_composition_share'] = .2
    channel.write_text(json.dumps(d)); util.reload_config()
    u = rp.undo()
    assert u['changed_since'] == ['video.check.episode.same_composition_share']
    assert util.cfg('video.check.episode.same_composition_share') == .2
    assert util.cfg('video.check.episode.shot_median_seconds') == [1.0, 12.0]


def test_cli_apply_without_yes_changes_nothing(channel):
    before = channel.read_text()
    r, ok = rp.main_cli(SimpleNamespace(undo=False, apply=True, items=['ref-a'], yes=False, format=None, name=None, max_frames=10))
    assert not ok and channel.read_text() == before
    r, ok = rp.main_cli(SimpleNamespace(undo=False, apply=False, items=[], yes=False, format=None, name=None, max_frames=10))
    assert not ok and 'video file' in r['error']


def test_compare_gives_a_distance_per_measurement():
    a, b = fake_profile('render', medians=(4.0, 4.0, 4.0), top=.6), fake_profile('ref')
    a['modes'] = {'type': 0, 'diagram': 0, 'footage': 0, 'face': 0, 'object': 1.0}
    rows = {r['measure']: r for r in rp.compare(a, b)}
    assert rows['median shot, hook']['distance'] == 1.0 and rows['median shot, hook']['difference'] == 2.0
    assert rows['top composition share']['render'] == .6
    assert rows['visual modes']['distance'] == .8
    assert 'visual modes' in rp.table(list(rows.values()))


# ------------------------------------------------------------------ end to end on a clip with known cuts
BOXES = {'left': (20, 30, 120, 120), 'right': (180, 30, 120, 120), 'top': (20, 10, 280, 50), 'full': (10, 10, 300, 160),
         'centre': (110, 60, 100, 60), 'bottom': (20, 120, 280, 50)}


def make_fixture(path: Path, spec, w=320, h=180, seg=2.5) -> list[float]:
    """Cards in different layouts (a small dot always moving), joined by hard cuts and by transitions the engine
    uses (fade, slide, wipe, dissolve): the known composition changes, like a newsreel render's scene timeline."""
    chains = []
    for i, (lay, _tr) in enumerate(spec):
        x, y, bw, bh = BOXES[lay]
        chains.append(f"color=c=0x101830:s={w}x{h}:d={seg}:r=25,drawbox=x={x}:y={y}:w={bw}:h={bh}:c=0xd0d8ff:t=fill,"
                      f"drawbox=x={x + 6}:y={y + 6}:w={bw - 12}:h={bh - 12}:c=0x405090:t=fill,"
                      f"drawbox=x='mod(t*90,{w})':y={h - 14}:w=8:h=8:c=white:t=fill,format=yuv420p[s{i}]")
    cur, t, known = 's0', seg, []
    for i, (_lay, tr) in enumerate(spec[1:], 1):
        td = .04 if tr == 'cut' else .5; off = t - td
        chains.append(f"[{cur}][s{i}]xfade=transition={'fade' if tr == 'cut' else tr}:duration={td}:offset={off:.3f}[x{i}]")
        known.append(round(off + td / 2, 3)); cur = f'x{i}'; t += seg - td
    chains.append(f'sine=f=200:d={t:.2f}[a]')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-filter_complex', ';'.join(chains), '-map', f'[{cur}]', '-map', '[a]',
                    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(path)], check=True)
    return known


SPEC = [('left', None), ('right', 'cut'), ('top', 'fade'), ('centre', 'slideleft'), ('bottom', 'wipeleft'), ('full', 'cut'),
        ('left', 'dissolve'), ('top', 'smoothup'), ('right', 'circleopen'), ('bottom', 'cut'), ('centre', 'fade')]


@needs_ffmpeg
def test_profile_of_a_local_file_finds_the_changes_and_stores_no_frames(tmp_path, monkeypatch):
    monkeypatch.setattr(rp, 'profiles_dir', lambda: tmp_path / 'profiles')
    monkeypatch.setattr(rp, 'frame_faces', lambda rgb: None)
    v = tmp_path / 'admired video.mp4'
    known = make_fixture(v, SPEC)
    r = rp.profile(v, max_frames=12)
    assert r['ok'] and r['name'] == 'admired-video'
    prof = json.loads(Path(r['profile']).read_text())
    assert rp.recall(prof['shots']['pixel_cuts'], known) >= .9
    assert prof['kind'] == 'reference-profile' and prof['source']['file'] == 'admired video.mp4'
    assert set(prof['modes']) == set(rp.MODES) and abs(sum(prof['modes'].values()) - 1) < .01
    assert [s['name'] for s in prof['sections']] == ['hook', 'setup']
    assert prof['audio']['speech_music']['speech_share'] == 0.0
    page = Path(r['html']).read_text()
    text = Path(r['profile']).read_text()
    assert 'Reference profile' in page and 'Visual modes' in page
    assert 'data:image' not in page and 'data:image' not in text  # measurements only, never frames
    assert not [p for p in (tmp_path / 'profiles').iterdir() if p.suffix not in ('.json', '.html')]


def test_profile_of_a_missing_file_says_so(tmp_path):
    r = rp.profile(tmp_path / 'none.mp4')
    assert not r['ok'] and 'does not download' in r['error']


@needs_ffmpeg
def test_check_edit_against_a_profile(tmp_path, monkeypatch):
    monkeypatch.setattr(rp, 'profiles_dir', lambda: tmp_path / 'profiles')
    monkeypatch.setattr(rp, 'frame_faces', lambda rgb: None)
    util.write(tmp_path / 'profiles' / 'ref.json', fake_profile('ref'))
    make_fixture(tmp_path / 'out.mp4', SPEC[:5])
    unit = tmp_path / 'unit.json'
    unit.write_text(json.dumps({'format': 'episode', 'title': 'x', 'outputs': {'video': 'out.mp4'}}))
    r = ce.run(unit, override={'max_frames': 3}, against='ref')
    names = {row['measure'] for row in r['against']['rows']}
    assert {'median shot', 'median shot, hook', 'top composition share', 'visual modes'} <= names
    assert r['against']['profile'] == 'ref' and r['against']['mean_distance'] is not None
    assert json.loads(Path(r['report']).read_text())['against']['rows']
    assert 'Against the reference' in Path(r['html']).read_text()
    with pytest.raises(SystemExit):
        ce.run(unit, override={'max_frames': 3}, against='missing')
