"""The edit check (#179): each of the 11 measurements fails a synthetic clip that should fail and passes one that
should pass. Most work on numpy frames and signals (no FFmpeg); the end-to-end tests make small clips with FFmpeg
and are skipped where it is missing."""
import json
import shutil
import subprocess
import sys
from pathlib import Path
from unittest import mock

import numpy as np
import pytest

from newsreel import check_edit as ce
from newsreel import checks
from newsreel import manifest

ROOT = Path(__file__).resolve().parents[1]
FPS = 10
S = ce.settings('episode')
SHORT = ce.settings('short')
needs_ffmpeg = pytest.mark.skipif(not shutil.which('ffmpeg'), reason='FFmpeg not installed')


def still(n, h=72, w=128, v=20):
    return np.full((n, h, w), v, np.uint8)


def moving(n, h=72, w=128, speed=3):
    f = still(n, h, w)
    for i in range(n):
        x = (i * speed) % (w - 12); f[i, 30:42, x:x + 12] = 230
    return f


def card(layout, h=72, w=128):
    """A frame with a bright block placed by `layout` (left, right, top, full, centre)."""
    f = np.full((h, w), 15, np.uint8)
    box = {'left': (10, 50, 6, 50), 'right': (10, 50, 78, 122), 'top': (4, 20, 10, 118), 'full': (2, 70, 2, 126),
           'centre': (26, 46, 44, 84), 'bottom': (54, 70, 10, 118)}[layout]
    f[box[0]:box[1], box[2]:box[3]] = 220
    f[box[0] + 3:box[1] - 3, box[2] + 3:box[3] - 3] = 120
    return f


def glyph_row(img, x, y, h, n=6, ink=235, gap=None):
    """Draws `n` letter-like glyphs (a box with a hole) of height h at (x, y)."""
    w = max(3, int(h * .6)); gap = gap or max(2, h // 3)
    for k in range(n):
        x0 = x + k * (w + gap)
        img[y:y + h, x0:x0 + w] = ink
        t = max(1, h // 5)
        img[y + t:y + h - t, x0 + t:x0 + w - t] = img[y, max(0, x0 - 2)] if x0 >= 2 else img[0, 0]
    return img


# 1. motion energy: a dead stretch fails, a moving one passes
def test_motion_still_run_fails_and_moving_passes():
    dead = np.concatenate([moving(20), still(60), moving(20)])
    runs = ce.still_runs(ce.motion_curve(dead, FPS), S['still_energy'], S['max_still_seconds'])
    assert runs and runs[0][1] - runs[0][0] >= 5.5
    assert ce.still_runs(ce.motion_curve(moving(100), FPS), S['still_energy'], S['max_still_seconds']) == []


def test_motion_still_inside_a_declared_hold_passes():
    dead = np.concatenate([moving(20), still(60), moving(20)])
    assert ce.still_runs(ce.motion_curve(dead, FPS), S['still_energy'], S['max_still_seconds'], holds=[(1.5, 8.5)]) == []


# 2. time to first motion and opening energy
def test_first_motion_late_fails_and_immediate_passes():
    late = np.concatenate([still(15), moving(30)])
    assert ce.first_motion(late, FPS, .1) >= 1.4
    assert ce.first_motion(moving(30, speed=4), FPS, .1) <= S['first_motion_seconds']
    assert ce.opening_energy(still(40), FPS) < S['opening_energy'] <= ce.opening_energy(moving(40, speed=6), FPS)


# 3. composition sameness
def test_same_composition_fails_and_varied_passes():
    same = [ce.layout_signature(card('right')) for _ in range(5)]
    g = ce.composition_groups(same, S['composition_distance']); r = ce.sameness(g)
    assert r['top_share'] > S['same_composition_share'] and r['longest_run'] >= S['same_composition_run']
    varied = [ce.layout_signature(card(k)) for k in ('left', 'right', 'top', 'centre', 'bottom')]
    g = ce.composition_groups(varied, S['composition_distance']); r = ce.sameness(g)
    assert r['top_share'] <= S['same_composition_share'] and r['longest_run'] < S['same_composition_run']


def test_signature_round_trips_as_numbers():
    sig = ce.layout_signature(card('left'))
    assert ce.signature_distance(ce.signature_list(sig), sig) < 1e-3
    assert ce.signature_distance(sig, ce.layout_signature(card('right'))) > .5


def test_detect_shots_finds_hard_cuts_and_not_steady_motion():
    clip = np.concatenate([np.repeat(card('left')[None], 30, 0), np.repeat(card('right')[None], 30, 0), np.repeat(card('top')[None], 30, 0)])
    cuts = ce.detect_shots(clip, FPS)
    assert len(cuts) == 2 and abs(cuts[0] - 3.0) < .5 and abs(cuts[1] - 6.0) < .5
    assert ce.detect_shots(moving(90, speed=1), FPS) == []


# 4. shot length distribution
def test_monotonous_rhythm_fails_and_varied_passes():
    flat = ce.rhythm([5.0, 5.1, 4.9, 5.0, 5.05, 4.95, 5.0])
    assert flat['spread'] < S['monotony_band']
    varied = ce.rhythm([1.2, 6.0, 2.5, 9.0, 3.0, 1.5, 4.0])
    assert varied['spread'] >= S['monotony_band']


def test_shot_timeline_from_cuts_and_from_scenes():
    assert [x['length'] for x in ce.shot_timeline([2.0, 5.0], 9.0)] == [2.0, 3.0, 4.0]
    tl = ce.shot_timeline([], 9.0, [{'t': 0, 'type': 'counter'}, {'t': 4, 'type': 'quote'}])
    assert tl[1] == {'type': 'quote', 'start': 4, 'end': 9.0, 'length': 5.0}


# 5. transition and entrance variety
def shots_of(types, transitions=None, entrances=None, words=None, lengths=None):
    out, t = [], 0.0
    for i, k in enumerate(types):
        ln = (lengths or [4.0] * len(types))[i]
        out.append({'type': k, 'start': t, 'end': t + ln, 'length': ln, 'title': f'Shot {i}',
                    'transition': (transitions or ['push'] * len(types))[i] if i else None,
                    'entrance': (entrances or ['push-in'] * len(types))[i] if i else 'first',
                    'words': (words or [4] * len(types))[i]})
        t += ln
    return out


def test_variety_one_kind_everywhere_fails_and_varied_passes():
    bad = ce.variety_problems(shots_of(['counter'] * 3 + ['quote', 'bars', 'price']), S)
    assert {p['message'].split('"')[1] for p in bad} >= {'counter', 'push', 'push-in'}
    ok = shots_of(['counter', 'quote', 'bars', 'price', 'gauge', 'pie'],
                  ['push', 'wipe', 'cut', 'push', 'iris', 'whip'], ['push-in', 'rise', 'scale', 'slide', 'push-in', 'mask'])
    assert ce.variety_problems(ok, S) == []


# 6. on-screen text load
def test_text_load_fails_short_reading_time_and_too_many_words():
    bad = ce.text_load_problems(shots_of(['counter', 'bars'], words=[20, 14], lengths=[2.0, 8.0]), S)
    msgs = ' '.join(p['message'] for p in bad)
    assert '20 words on screen for 2.0 s' in msgs and '14 words on screen at once' in msgs
    assert ce.text_load_problems(shots_of(['counter', 'quote'], words=[4, 30], lengths=[3.0, 9.0]), S) == []


def test_screen_words_counts_text_not_icons_or_files():
    sc = {'type': 'counter', 'title': '*1.306* stars a day', 'icon': 'lucide:star', 'image': 'media/x.jpg',
          'items': [{'icon': 'lucide:x', 'label': 'Price'}, {'label': 'free', 'tone': 'good'}]}
    assert ce.screen_words(sc) == 6


def test_scene_timeline_marks_cuts_and_end_card_hold():
    tl = ce.scene_timeline([{'type': 'counter', 't': 0, 'title': 'A *b*', 'marks': [1]}, {'type': 'bars', 't': 3, 'cut': True}], 6.0, 8.0)
    assert tl[0]['entrance'] == 'first' and tl[1]['transition'] == 'cut' and tl[0]['title'] == 'A b'
    assert tl[-1]['type'] == 'end' and tl[-1]['hold'] and tl[1]['end'] == 6.0


# 7. legibility on a phone: size and contrast, from pixels
def test_legible_text_passes_and_tiny_or_faint_fails():
    img = np.full((540, 960), 20, np.uint8)
    glyph_row(img, 100, 100, 40)
    lines = ce.text_lines(img)
    assert lines and lines[0]['h'] >= 36 and lines[0]['contrast'] >= SHORT['min_contrast']
    mm = ce.mm_per_px(1920, 1080) * 2  # half-size frame
    assert lines[0]['h'] * mm >= S['min_text_mm']
    tiny = np.full((540, 960), 20, np.uint8); glyph_row(tiny, 100, 100, 5)
    got = ce.text_lines(tiny, min_px=4)
    assert got and got[0]['h'] * mm < S['min_text_mm']
    faint = np.full((540, 960), 90, np.uint8); glyph_row(faint, 100, 100, 40, ink=140)
    got = ce.text_lines(faint)
    assert got and got[0]['contrast'] < S['min_contrast']


def test_dark_text_on_light_is_found_too():
    img = np.full((540, 960), 235, np.uint8); glyph_row(img, 300, 200, 30, ink=15)
    assert ce.text_lines(img)


def test_noise_and_stars_are_not_text():
    rng = np.random.default_rng(1); img = np.full((540, 960), 20, np.uint8)
    for _ in range(40):
        y, x = rng.integers(0, 530), rng.integers(0, 950); img[y:y + 3, x:x + 3] = 200
    assert ce.text_lines(img) == []


# 8. safe areas (Shorts)
def test_text_under_platform_buttons_fails_and_centred_passes():
    areas = SHORT['safe_areas']
    low = [{'x': 100, 'y': 1700, 'w': 800, 'h': 60}]
    assert ce.safe_area_hits(low, 1080, 1920, areas)
    mid = [{'x': 100, 'y': 900, 'w': 800, 'h': 60}]
    assert ce.safe_area_hits(mid, 1080, 1920, areas) == []


# 9. audio
def test_silence_fails_unless_declared():
    sr = 8000; t = np.arange(sr * 6) / sr
    x = .3 * np.sin(2 * np.pi * 220 * t); x[sr * 2:sr * 4] = 0
    assert ce.silences(x, sr, -50, 1.5) == [(2.0, 4.0)]
    assert ce.silences(x, sr, -50, 1.5, holds=[(1.9, 4.1)]) == []
    assert ce.silences(.3 * np.sin(2 * np.pi * 220 * t), sr, -50, 1.5) == []


def test_voice_buried_under_music_fails_and_clear_voice_passes():
    sr = 8000; rng = np.random.default_rng(3); t = np.arange(sr * 4) / sr
    voice = .3 * np.sin(2 * np.pi * 180 * t) * (1 + np.sin(2 * np.pi * 3 * t)) / 2
    music = .2 * np.sin(2 * np.pi * 523 * t + rng.uniform())
    loud = ce.voice_music_ratio(.7 * voice + music, voice, sr, [(0, 4)])[0]['ratio_db']
    soft = ce.voice_music_ratio(.7 * voice + .02 * music, voice, sr, [(0, 4)])[0]['ratio_db']
    assert loud < S['min_voice_music_db'] <= soft


def test_effect_repetition():
    rep = ce.effect_repetition([{'at': i, 'sound': 'pop'} for i in range(5)] + [{'at': 6, 'sound': 'thud'}])
    assert rep['longest_run'] == 5 and rep['run_sound'] == 'pop' and rep['shares']['pop'] > S['sfx_max_share']
    ok = ce.effect_repetition([{'at': i, 'sound': k} for i, k in enumerate(['pop', 'thud', 'rise', 'pop', 'chime', 'pass', 'thud', 'rise'])])
    assert ok['longest_run'] < S['sfx_max_run'] and max(ok['shares'].values()) <= S['sfx_max_share']


# 10. hook
def test_logo_first_opening_fails_and_fact_first_passes():
    bad = ce.hook_problems(shots_of(['brand', 'counter']), 'OpenUI hits 1,300 stars', .1, S, 'episode', None)
    assert any('opens on the logo card' in p['message'] for p in bad)
    good = shots_of(['counter', 'brand'], lengths=[6.0, 1.5]); good[0]['title'] = '1,300 stars in a day'
    assert ce.hook_problems(good, 'OpenUI hits 1,300 stars', .1, S, 'episode', None) == []


def test_short_first_frame_needs_text_and_title_keyword():
    sh = shots_of(['counter']); sh[0]['title'] = 'Weather today'
    msgs = ' '.join(p['message'] for p in ce.hook_problems(sh, 'OpenUI hits 1,300 stars', .1, SHORT, 'short', []))
    assert 'shares no word with the title' in msgs and 'first frame has no readable text' in msgs


# 11. banding
def test_coarse_dark_staircase_fails_and_smooth_gradient_passes():
    w = 1920
    steps = (np.floor(np.linspace(0, 8, w)) * 4 + 10).astype(np.uint8)
    banded = np.tile(steps, (200, 1))
    assert ce.banding_score(banded)['banded_share'] > S['banding_share']
    rng = np.random.default_rng(0)
    smooth = np.clip(np.linspace(10, 42, w)[None, :] + rng.normal(0, .8, (200, w)), 0, 255).astype(np.uint8)
    assert ce.banding_score(smooth)['banded_share'] <= S['banding_share']


# thresholds and the release gate
def test_example_config_carries_the_defaults():
    ex = json.loads((ROOT / 'config' / 'channel.example.json').read_text(encoding='utf-8'))
    assert ex['video']['check'] == ce.DEFAULTS


def test_settings_format_overrides():
    assert ce.settings('short')['max_still_seconds'] == 2.0 and ce.settings('episode')['max_still_seconds'] == 3.0
    assert ce.settings('short', {'max_still_seconds': 9})['max_still_seconds'] == 9


def test_validate_release_includes_the_edit_check(tmp_path):
    video = tmp_path / 'v.mp4'; video.write_bytes(b'x'); errs = []
    with mock.patch.object(ce, 'run', return_value={'problems': [ce.problem('motion_still', '14.0–19.5 s: nothing moves')]}):
        with mock.patch.object(checks, 'cfg', lambda k, d=None: False if k == 'schedule.approve_before_publishing' else d):
            w = manifest.edit_check(tmp_path / 'u.json', video, lambda c, m: errs.append((c, m)))  # auto, no person: warn
        assert not errs and w['warnings'][0]['code'] == 'edit_check'
        assert manifest.edit_check(tmp_path / 'u.json', video, lambda c, m: errs.append((c, m))) == {}  # auto, a person approves: block
        assert errs == [('edit_check', '14.0–19.5 s: nothing moves')]; errs.clear()
        with mock.patch.object(manifest, 'cfg', lambda k, d=None: {'release': 'block'} if k == 'video.check' else d):
            assert manifest.edit_check(tmp_path / 'u.json', video, lambda c, m: errs.append((c, m))) == {}
            assert errs == [('edit_check', '14.0–19.5 s: nothing moves')]
    assert manifest.edit_check(tmp_path / 'u.json', tmp_path / 'none.mp4', lambda c, m: errs.append(c)) == {}


# end to end on small FFmpeg clips
def make_clip(path: Path, w: int, h: int, spec: list[tuple[str, float]], tone=True):
    """Segments of (kind, seconds): 'move' (a box sliding), 'still' (a frozen card), or a colour card 'a'/'b'."""
    parts = []
    for i, (kind, sec) in enumerate(spec):
        p = path.with_name(f'{path.stem}-{i}.mp4')
        if kind == 'move':
            vf = f'color=c=0x101830:s={w}x{h}:d={sec}:r=30[bg];color=c=white:s={w // 8}x{h // 8}:d={sec}[fg];[bg][fg]overlay=x=\'mod(t*{w // 3},{w})\':y={h // 3}'
        else:
            colour = {'still': '0x101830', 'a': '0x2040a0', 'b': '0xa04020'}[kind]
            vf = f'color=c={colour}:s={w}x{h}:d={sec}:r=30'
        audio = ['-f', 'lavfi', '-i', f'sine=f=220:d={sec}' if tone else f'anullsrc=r=48000:cl=stereo:d={sec}']
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-filter_complex', vf, *audio, '-shortest', '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
                        '-c:a', 'aac', '-ar', '48000', str(p)], check=True)
        parts.append(p)
    lst = path.with_suffix('.txt'); lst.write_text(''.join(f"file '{p.name}'\n" for p in parts))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(lst), '-c', 'copy', str(path)], check=True, cwd=path.parent)
    return path


@needs_ffmpeg
def test_measure_a_clip_with_a_dead_stretch(tmp_path):
    v = make_clip(tmp_path / 'dead.mp4', 320, 180, [('move', 2), ('still', 5), ('move', 2)])
    rep = ce.measure(v, 'episode', ce.settings('episode', {'max_frames': 4}), unit={'title': 'x'})
    codes = {p['code'] for p in rep['problems']}
    assert 'motion_still' in codes
    a, b = rep['motion']['still'][0]
    assert 1.5 <= a <= 2.5 and 6.5 <= b <= 7.5


@needs_ffmpeg
def test_measure_a_moving_clip_has_no_motion_problem(tmp_path):
    v = make_clip(tmp_path / 'ok.mp4', 320, 180, [('move', 6)])
    rep = ce.measure(v, 'episode', ce.settings('episode', {'max_frames': 4}), unit={'title': 'x'})
    assert not {p['code'] for p in rep['problems']} & {'motion_still', 'first_motion', 'opening_motion'}
    assert rep['motion']['first_motion'] <= .3


@needs_ffmpeg
def test_loudness_of_a_quiet_clip_fails_the_target(tmp_path):
    v = make_clip(tmp_path / 'quiet.mp4', 160, 90, [('move', 3)], tone=False)
    rep = ce.measure(v, 'episode', ce.settings('episode', {'max_frames': 2}), unit={'title': 'x'})
    assert any(p['code'] == 'audio' for p in rep['problems'])


@needs_ffmpeg
@pytest.mark.parametrize('fmt,size', [('episode', (320, 180)), ('short', (180, 320))])
def test_check_edit_writes_report_and_html(tmp_path, fmt, size):
    make_clip(tmp_path / 'out.mp4', *size, [('a', 2), ('move', 2), ('b', 2), ('move', 2)])
    unit = tmp_path / 'unit.json'
    unit.write_text(json.dumps({'format': fmt, 'title': 'Stars today', 'outputs': {'video': 'out.mp4'}}))
    (tmp_path / 'video').mkdir()
    (tmp_path / 'video' / 'scene-report.json').write_text(json.dumps({'timeline': ce.scene_timeline(
        [{'type': 'brand', 't': 0, 'title': 'Channel'}, {'type': 'counter', 't': 2, 'title': 'Stars'},
         {'type': 'counter', 't': 4, 'title': 'More <b>stars</b>'}, {'type': 'bars', 't': 6, 'title': 'Bars'}], 8.0, 8.0)}))
    r = ce.run(unit, override={'max_frames': 4})
    assert Path(r['report']).is_file() and Path(r['html']).is_file()
    rep = json.loads(Path(r['report']).read_text())
    assert rep['shots']['source'] == 'timeline' and len(rep['shots']['list']) == 4
    assert any('logo card' in p['message'] for p in rep['problems'])  # the regression this check exists for
    page = Path(r['html']).read_text()
    assert '<b>stars</b>' not in page and 'data:image/jpeg;base64,' in page
    assert ce.run(unit, report_only=True, override={'max_frames': 4})['ok'] is True


# the reference reel: the comparison catches a regression (the render itself runs in CI's reference-reel job)
def test_reference_reel_baseline_and_comparison():
    sys.path.insert(0, str(ROOT / 'scripts'))
    import reference_reel as rr
    base = json.loads((ROOT / 'examples' / 'reference-reel' / 'baseline.json').read_text(encoding='utf-8'))
    spec = json.loads((ROOT / 'examples' / 'reference-reel' / 'reel.json').read_text(encoding='utf-8'))
    assert set(base['golden']) == {f'{t:.1f}' for t in spec['golden_at']}
    assert rr.compare(base, base) == []
    base['summary']['top_composition_share'] = min(base['summary']['top_composition_share'], .8)  # room to rise (a looping reel reads 100%)
    worse = json.loads(json.dumps(base))
    worse['summary']['top_composition_share'] = base['summary']['top_composition_share'] + .2
    worse['summary']['longest_same_run'] += 2
    worse['summary']['mean_motion'] = base['summary']['mean_motion'] * .5
    at = next(iter(base['golden'])); g = np.array(base['golden'][at]); worse['golden'][at] = (g[::-1, ::-1]).tolist()
    bad = ' '.join(rr.compare(worse, base))
    assert 'sameness rose' in bad and 'motion fell' in bad and 'look-alike' in bad and f'golden frame at {at}' in bad
