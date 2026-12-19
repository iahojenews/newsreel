"""Reference profile: measure a video the owner admires and set the edit targets from it (issue #196).

The rhythm, sameness and text-load targets of the edit check start from generic guidance. The owner has concrete
references; the right targets are the ones measured on those videos (and later corrected by the channel's own
retention data). This module measures a local video file the owner provides, with the edit check's own functions
(newsreel/check_edit.py), and adds what a reference needs:

- shot boundaries from three detectors merged: the edit check's pixel cuts, PySceneDetect when it is installed
  (optional, BSD-3-Clause, in the `vision` extra) and a composition-change detector on the edit check's layout
  signature, because motion graphics often change the whole frame without a hard cut;
- shot length per section (hook: first 15 s, setup: to 60 s, body: the rest);
- share of time per visual mode (type only, diagram or chart, real footage or screen, face, object on background)
  from a simple classifier on one or a few frames per shot: face detection (the local YuNet model when installed),
  text area, edge density, flat area and colour count;
- on-screen text per shot: words with Tesseract when it is installed (optional), else the share of the frame text
  covers;
- the motion energy curve; audio: speech against the music bed, and effect density from onsets.

newsreel never downloads videos from platforms: the command takes a file on disk. Only measurements are stored
(`data/reference-profiles/<name>.json` and a one-page HTML timeline in the edit report's format, with no frames):
never frames, thumbnails or audio of the reference.

`nr reference-profile --apply <name> [...]` turns one or more profiles into the channel's targets (`video.check.<format>`
and `video.rhythm.<format>`), after the owner confirms; the previous values go to
`data/reference-profiles/history.json` and `--undo` puts them back. `nr check-edit <unit> --against <name>` prints
the distance between a render and a profile, per measurement.
"""
from __future__ import annotations

import importlib.util
import json
import math
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from html import escape
from pathlib import Path

import numpy as np

from . import check_edit as ce
from . import util
from .util import data_dir, read, write

SECTIONS = (('hook', 0.0, 15.0), ('setup', 15.0, 60.0), ('body', 60.0, None))
MODES = ('type', 'diagram', 'footage', 'face', 'object')
MODE_LABELS = {'type': 'type only', 'diagram': 'diagram or chart', 'footage': 'real footage or screen', 'face': 'face',
               'object': 'object on background'}
FRAME_WIDTH = 640        # frames read for the classifier and the text measure
FRAME_EVERY = 4.0        # a shot longer than this gets a frame every this many seconds (its time is split by mode)
MAX_FRAMES = 240
PIXEL_MEDIAN_FACTOR = 3.0  # the pixel detector's bar over the median difference (the edit check uses 4): a reference
#                            on a moving background (stars, grain) hides cuts between similar layouts under 4x
MERGE_GAP = .6           # boundaries of different detectors closer than this are the same boundary
VERSION = 1


def profiles_dir() -> Path:
    return data_dir() / 'reference-profiles'


def history_file() -> Path:
    return profiles_dir() / 'history.json'


def _has(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


# ------------------------------------------------------------------ shots: three detectors, merged
def composition_cuts(frames: np.ndarray, fps: float, threshold: float = .25, step: float = .25, settle: float = 1.0) -> list[float]:
    """Boundaries where the composition changes without a hard cut (a motion graphic that rebuilds the frame).

    A layout signature (check_edit.layout_signature) every `step` s is compared with the shot's settled signature,
    taken `settle` s after the shot began. When it moves further than `threshold` and stays there (the frame `settle`
    s later is still far from the old one and close to the new one), the boundary is where the change started: the
    last sample still within half the threshold of the old composition. The next anchor is where the frame holds
    still again."""
    k = max(1, int(round(step * fps)))
    times = list(range(0, len(frames), k))
    if len(times) < 3:
        return []
    sigs = [ce.layout_signature(frames[i]) for i in times]
    t = [i / fps for i in times]
    n_settle = max(1, int(round(settle / step)))
    cuts: list[float] = []
    anchor = min(n_settle, len(sigs) - 1); i = anchor + 1
    while i < len(sigs):
        if ce.signature_distance(sigs[i], sigs[anchor]) > threshold:
            j = min(len(sigs) - 1, i + n_settle)
            stays = ce.signature_distance(sigs[j], sigs[anchor]) > threshold and ce.signature_distance(sigs[j], sigs[i]) <= threshold
            if stays:
                b = i
                while b - 1 > anchor and ce.signature_distance(sigs[b - 1], sigs[anchor]) > threshold / 2:
                    b -= 1
                cuts.append(round(t[b], 2))
                anchor = i  # the new composition: where the frame holds still again
                while anchor + n_settle < len(sigs) and ce.signature_distance(sigs[anchor], sigs[anchor + n_settle]) > threshold / 2:
                    anchor += 1
                anchor = min(len(sigs) - 1, max(anchor, b + n_settle)); i = anchor + 1
                continue
        i += 1
    return cuts


def scenedetect_cuts(video: Path) -> list[float] | None:
    """Hard cuts by PySceneDetect (ContentDetector), or None when it is not installed."""
    if not _has('scenedetect'):
        return None
    try:
        from scenedetect import ContentDetector, detect
        return [round(a.get_seconds(), 2) for a, _b in detect(str(video), ContentDetector())][1:]
    except Exception as e:  # noqa: BLE001 - an optional detector that fails leaves the other two
        print(f'[reference-profile] PySceneDetect failed: {e}', file=sys.stderr, flush=True)
        return None


def merge_cuts(*lists: list[float] | None, min_gap: float = MERGE_GAP) -> list[float]:
    """One sorted list of boundaries from several detectors. Earlier lists win: a boundary of a later list within
    `min_gap` s of one already kept is the same boundary."""
    kept: list[float] = []
    for lst in lists:
        for c in lst or []:
            if all(abs(c - k) >= min_gap for k in kept):
                kept.append(round(float(c), 2))
    return sorted(kept)


def recall(found: list[float], known: list[float], tolerance: float = .5) -> float:
    """Share of the known boundaries with a found one within `tolerance` s (each found one matched once)."""
    if not known:
        return 1.0
    free = sorted(found); hit = 0
    for k in sorted(known):
        best = min(free, key=lambda f: abs(f - k), default=None)
        if best is not None and abs(best - k) <= tolerance:
            hit += 1; free.remove(best)
    return round(hit / len(known), 3)


def section_rhythm(shots: list[dict], duration: float) -> list[dict]:
    """Shot lengths per section (hook, setup, body): a shot belongs to the section it starts in."""
    out = []
    for name, a, b in SECTIONS:
        b = duration if b is None else min(b, duration)
        if a >= duration:
            break
        ln = [x['length'] for x in shots if a - .01 <= x['start'] < b]
        r = ce.rhythm(ln)
        if ln:
            r['p25'], r['p75'] = (round(float(np.percentile(ln, q)), 2) for q in (25, 75))
        out.append({'name': name, 'start': a, 'end': round(b, 2), **r})
    return out


# ------------------------------------------------------------------ visual mode of a frame
def foreground(gray: np.ndarray, delta: float = 10, passes: int = 2) -> np.ndarray:
    """Pixels that stand out from the frame's broad background (a gradient or a glow is background). The background
    is a wide blur of the pixels not already found to stand out, so a bright headline leaves no halo around it."""
    r = max(4, max(gray.shape) // 8)
    fg = np.abs(gray - ce.box_blur(gray, r)) > delta
    for _ in range(passes):
        keep = (~fg).astype(np.float64)
        bg = ce.box_blur(gray * keep, r) / np.maximum(ce.box_blur(keep, r), 1e-3)
        fg = np.abs(gray - bg) > delta
    return fg


def frame_features(rgb: np.ndarray, faces: list[dict] | None = None) -> dict:
    """What the classifier looks at, on an RGB frame (uint8 H x W x 3): edge density, flat area, colour count, the
    share text covers (check_edit.text_lines, no OCR), the share of the frame that stands out from its broad
    background outside the text (`rest`), how thin that is (`thin`: share of it on an edge, high for lines and
    outlines, low for a solid object) and the largest face's share of the frame. `colours`: how many of 512 colour
    bins (8 levels per channel) it takes to cover 90% of the frame."""
    h, w = rgb.shape[:2]
    gray = rgb.astype(np.float64).mean(axis=2)
    grad = np.zeros_like(gray)
    grad[:-1, :-1] = np.abs(np.diff(gray, axis=1))[:-1] + np.abs(np.diff(gray, axis=0))[:, :-1]
    q = (rgb[::2, ::2] >> 5).astype(np.int32).reshape(-1, 3)  # 8 levels per channel
    bins = np.bincount(q[:, 0] * 64 + q[:, 1] * 8 + q[:, 2], minlength=512) / len(q)
    lines = ce.text_lines(gray.astype(np.uint8), min_px=max(5, h // 90))
    text = sum(ln['w'] * ln['h'] * 1.4 for ln in lines) / (w * h)
    fg = foreground(gray)
    for ln in lines:  # what is left once the text is taken out
        pad = max(2, ln['h'] // 2)
        fg[max(0, ln['y'] - pad):ln['y'] + ln['h'] + pad, max(0, ln['x'] - pad):ln['x'] + ln['w'] + pad] = False
    rest = float(fg.mean())
    thin = float((grad[fg] > 40).mean()) if fg.any() else 0.0
    face = max((f['w'] * f['h'] for f in faces or []), default=0) / (w * h)
    return {'edges': round(float((grad > 40).mean()), 4), 'flat': round(float((grad < 6).mean()), 4),
            'colours': int(np.searchsorted(np.cumsum(np.sort(bins)[::-1]), .9) + 1), 'background': round(float(bins.max()), 4),
            'text_share': round(min(float(text), 1.0), 4), 'text_lines': len(lines), 'rest': round(rest, 4), 'thin': round(thin, 3),
            'face_share': round(float(face), 4), 'faces': None if faces is None else len(faces)}


def classify(f: dict) -> str:
    """The visual mode of a frame from its features: face, footage (real footage or screen), type, diagram, object.

    Deliberately simple and documented in references/metrics.md: a face over 1% of the frame is a face shot; a frame
    with little flat area and many colours is real footage or a screen recording; text with almost nothing else
    standing out is type only; what stands out besides the text being mostly thin strokes (lines, outlines, grids)
    is a diagram or chart; the rest is an object on a background."""
    if f.get('face_share', 0) >= .01:
        return 'face'
    if f['flat'] < .55 and f['colours'] >= 20:
        return 'footage'
    if f['rest'] < .03 and f['text_share'] >= .01:
        return 'type'
    if f['rest'] >= .005 and f['thin'] >= .45:
        return 'diagram'
    return 'object'


def ocr_words(rgb: np.ndarray) -> int | None:
    """Words Tesseract reads on a frame, or None when Tesseract is not installed (optional)."""
    exe = shutil.which('tesseract')
    if not exe:
        return None
    from .vision import save_png
    with tempfile.TemporaryDirectory() as d:
        p = save_png(Path(d) / 'f.png', rgb)
        r = subprocess.run([exe, str(p), 'stdout', '--psm', '11'], capture_output=True, text=True, encoding='utf-8', errors='replace')
    return len([w for w in r.stdout.split() if sum(ch.isalnum() for ch in w) >= 2])


def frame_faces(rgb: np.ndarray) -> list[dict] | None:
    """Faces by the local vision model (newsreel/vision.py), or None when it is not installed."""
    try:
        from . import vision
        return vision.faces(rgb)
    except Exception:  # noqa: BLE001 - optional
        return None


def sample_times(shots: list[dict], duration: float, max_frames: int = MAX_FRAMES) -> list[tuple[int, float, float]]:
    """(shot index, time, seconds it stands for): the middle of each shot, or one frame every FRAME_EVERY s of a
    long shot; thinned to `max_frames` evenly."""
    out = []
    for n, x in enumerate(shots):
        parts = max(1, int(math.ceil(x['length'] / FRAME_EVERY)))
        for p in range(parts):
            a = x['start'] + x['length'] * p / parts; b = x['start'] + x['length'] * (p + 1) / parts
            out.append((n, round(min((a + b) / 2, max(0.0, duration - .1)), 2), b - a))
    if len(out) > max_frames:
        keep = [out[int(i * len(out) / max_frames)] for i in range(max_frames)]
        scale = sum(o[2] for o in out) / max(sum(o[2] for o in keep), 1e-9)
        out = [(n, t, s * scale) for n, t, s in keep]
    return out


# ------------------------------------------------------------------ audio
def envelope_db(audio: np.ndarray, sr: int, hop: float = .02) -> np.ndarray:
    k = max(1, int(sr * hop)); n = len(audio) // k
    if not n:
        return np.zeros(0)
    e = np.sqrt(np.mean(np.square(audio[:n * k].reshape(n, k), dtype=np.float64), axis=1))
    return 20 * np.log10(np.maximum(e, 1e-6))


def speech_music(audio: np.ndarray, sr: int, window: float = 2.0, hop: float = .02) -> dict:
    """Speech against the music bed, without a voice stem. Speech goes up and down with the syllables (the level
    varies more than 6 dB inside 2 s); music and effects alone hold steadier. Inside speech windows, the 90th
    percentile of the level is the voice and the 10th (the pauses between words) is the bed under it."""
    env = envelope_db(audio, sr, hop); k = max(1, int(round(window / hop)))
    rows = [env[i:i + k] for i in range(0, len(env) - k + 1, k)]
    rows = [r for r in rows if np.percentile(r, 90) > -50]
    if not rows:
        return {'speech_share': 0.0, 'voice_db': None, 'bed_db': None, 'voice_music_db': None}
    speech = [r for r in rows if float(np.std(r)) >= 6]
    out = {'speech_share': round(len(speech) / len(rows), 3), 'voice_db': None, 'bed_db': None, 'voice_music_db': None}
    if speech:
        v = float(np.median([np.percentile(r, 90) for r in speech])); b = float(np.median([np.percentile(r, 10) for r in speech]))
        out.update(voice_db=round(v, 1), bed_db=round(b, 1), voice_music_db=round(v - b, 1))
    return out


def onsets(audio: np.ndarray, sr: int, jump_db: float = 9.0, min_gap: float = .1) -> list[float]:
    """Sharp attacks (a hit, a click, a whoosh's front): the high-passed level jumps `jump_db` over the 200 ms
    before it. A coarse measure of effect density; a dense voice adds some."""
    if len(audio) < sr // 2:
        return []
    hp = np.diff(audio.astype(np.float64), prepend=0.0)
    env = envelope_db(hp, sr, .01); out: list[float] = []
    for i in range(20, len(env)):
        if env[i] > -45 and env[i] - float(np.mean(env[i - 20:i])) >= jump_db:
            t = i * .01
            if not out or t - out[-1] >= min_gap:
                out.append(round(t, 2))
    return out


# ------------------------------------------------------------------ the profile
def measure(video: Path, fmt: str | None = None, *, rep: dict | None = None, s: dict | None = None, max_frames: int = MAX_FRAMES,
            pyscenedetect: bool = True, ocr: bool = True) -> dict:
    """The profile of a video: a report with the edit check's keys (so check_edit.html_report draws it and a render
    can be read beside it) plus sections, visual modes, text and audio measures.

    `rep`: an edit report already measured for this video (check-edit --against): its shots and motion are kept and
    only the reference measures are added."""
    video = Path(video); info = ce.video_info(video); W, H, dur = info['width'], info['height'], info['duration']
    fmt = fmt or ('short' if H > W else 'episode'); s = s or ce.settings(fmt)
    fps = float(s['sample_fps'])
    detectors: dict = {}
    if rep is None:
        frames = ce.read_frames(video, fps, ce.small_size(W, H))
        curve = ce.motion_curve(frames, fps, s['window_seconds'])
        pixel = ce.detect_shots(frames, fps, s['cut_energy'], median_factor=PIXEL_MEDIAN_FACTOR)
        sd = scenedetect_cuts(video) if pyscenedetect else None
        comp = composition_cuts(frames, fps, s['composition_distance'])
        cuts = merge_cuts(pixel, sd, comp)
        detectors = {'pixel': len(pixel), 'pyscenedetect': None if sd is None else len(sd), 'composition': len(comp)}
        shots = ce.shot_timeline(cuts, dur)
        sigs, idx = ce.shot_signatures(frames, fps, shots)
        groups = ce.composition_groups(sigs, s['composition_distance'])
        for x, g in zip(idx, groups):
            x['composition'] = g
        fm = ce.first_motion(frames, fps, s['still_energy'] * 2)
        rep = {'format': fmt, 'video': video.name, 'width': W, 'height': H, 'duration': round(dur, 2),
               'motion': {'window': s['window_seconds'], 'curve': curve,
                          'still': ce.still_runs(curve, s['still_energy'], s['max_still_seconds'], s['window_seconds'], (), dur),
                          'first_motion': fm, 'opening_energy': ce.opening_energy(frames, fps, s['opening_seconds']),
                          'mean_energy': round(float(np.mean([p['energy'] for p in curve])) if curve else 0.0, 4)},
               'composition': {**ce.sameness(groups), 'groups': len(set(groups))},
               'shots': {'source': 'pixels', 'pixel_cuts': cuts, 'detectors': detectors, 'rhythm': ce.rhythm([x['length'] for x in shots]),
                         'list': shots},
               'problems': [], 'ok': True}
        del frames
    shots = rep['shots']['list']
    rep['sections'] = section_rhythm(shots, dur)
    rep['cuts_per_minute'] = round(len(shots) / max(dur / 60, 1e-9), 2)

    # visual modes and text, on sampled frames
    mm = ce.mm_per_px(W, H, s['phone_inches']); width = min(W, FRAME_WIDTH); scale = W / width
    tess = ocr and shutil.which('tesseract') is not None
    time_by_mode = dict.fromkeys(MODES, 0.0); per_shot: dict[int, dict] = {}
    smallest = None; face_model = None
    for n, at, sec in sample_times(shots, dur, max_frames):
        rgb = ce.read_frame(video, at, width, gray=False)
        faces = frame_faces(rgb)
        face_model = face_model or faces is not None
        f = frame_features(rgb, faces); mode = classify(f)
        time_by_mode[mode] += sec
        row = per_shot.setdefault(n, {'modes': {}, 'text_share': [], 'words': []})
        row['modes'][mode] = row['modes'].get(mode, 0) + sec; row['text_share'].append(f['text_share'])
        if tess:
            w = ocr_words(rgb)
            if w is not None: row['words'].append(w)
        gray = rgb.astype(np.float64).mean(axis=2).astype(np.uint8)
        for ln in ce.text_lines(gray, min_px=max(5, int(6 / scale))):
            v = round(ln['h'] * scale * mm, 2); smallest = v if smallest is None else min(smallest, v)
    for n, row in per_shot.items():
        x = shots[n]
        x['mode'] = max(row['modes'], key=row['modes'].get)
        x['text_share'] = round(float(np.mean(row['text_share'])), 4)
        x['words'] = int(round(float(np.median(row['words'])))) if row['words'] else None
    total = sum(time_by_mode.values()) or 1.0
    rep['modes'] = {m: round(v / total, 3) for m, v in time_by_mode.items()}
    rep['modes_measured_with'] = {'faces': bool(face_model), 'frames': sum(1 for _ in per_shot)}
    ts = [x['text_share'] for x in shots if 'text_share' in x]
    words = [x['words'] for x in shots if x.get('words') is not None]
    rep['text'] = {'ocr': bool(tess), 'mean_text_share': round(float(np.mean(ts)), 4) if ts else None,
                   'median_words_per_shot': float(np.median(words)) if words else None,
                   'max_words_per_shot': max(words) if words else None}
    rep.setdefault('legibility', {'mm_per_px': round(mm, 4), 'first_frame_lines': None, 'smallest_mm': smallest, 'lowest_contrast': None})

    # audio
    aud = rep.setdefault('audio', {})
    try:
        if 'lufs' not in aud:
            lufs, tp = ce.loudness(video); aud.update(lufs=round(lufs, 2), true_peak=round(tp, 2))
    except (IndexError, ValueError, KeyError):
        aud.setdefault('lufs', None)
    sr = 16000; mix = ce.read_audio(video, sr)
    if len(mix):
        aud['speech_music'] = speech_music(mix, sr)
        ons = onsets(mix, sr)
        aud['onsets_per_minute'] = round(len(ons) / max(dur / 60, 1e-9), 1)
    return rep


def profile(video: Path, name: str | None = None, fmt: str | None = None, **kw) -> dict:
    """`nr reference-profile <video>`: measure, then write data/reference-profiles/<name>.json and .html (no frames)."""
    video = Path(video).expanduser().resolve()
    if not video.is_file():
        return {'ok': False, 'error': f'No file at {video}. Give a video file on this computer (newsreel does not download videos).'}
    name = util.slug(name or video.stem) or 'reference'
    rep = measure(video, fmt, **kw)
    rep.update(kind='reference-profile', version=VERSION, name=name,
               measured_at=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
               source={'file': video.name, 'bytes': video.stat().st_size})
    rep['targets'] = targets([rep])
    d = profiles_dir(); jp, hp = d / f'{name}.json', d / f'{name}.html'
    write(jp, rep)
    hp.write_text(ce.html_report(rep, None, heading='Reference profile'), encoding='utf-8')
    return {'ok': True, 'profile': str(jp), 'html': str(hp), 'name': name, 'summary': summary(rep), 'targets': rep['targets']}


def summary(rep: dict) -> dict:
    return {**ce.summary(rep), 'cuts_per_minute': rep.get('cuts_per_minute'), 'modes': rep.get('modes'),
            'sections': {r['name']: r.get('median') for r in rep.get('sections') or []}}


def load(ref: str | Path) -> dict:
    """A profile by path or by name (data/reference-profiles/<name>.json)."""
    p = Path(ref)
    if not p.is_file():
        p = profiles_dir() / f'{util.slug(str(ref))}.json'
    if not p.is_file():
        raise SystemExit(f'No reference profile {ref!r} (looked for {p}). Run "newsreel reference-profile <video file>" first.')
    d = read(p)
    if d.get('kind') != 'reference-profile':
        raise SystemExit(f'{p} is not a reference profile.')
    return d


# ------------------------------------------------------------------ distance between a render and a profile
def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def compare(rep: dict, ref: dict) -> list[dict]:
    """Per measurement: the render's value, the reference's, the difference and a distance (|difference| over the
    reference's value; for the visual modes, the share of time spent in other modes, 0 to 1)."""
    rows: list[dict] = []

    def add(name, a, b, unit=''):
        a, b = _num(a), _num(b)
        if a is None or b is None:
            return
        rows.append({'measure': name, 'render': a, 'reference': b, 'difference': round(a - b, 3),
                     'distance': round(abs(a - b) / max(abs(b), 1e-6), 3) if b else round(abs(a - b), 3), 'unit': unit})
    g = lambda d, *ks: _dig(d, ks)  # noqa: E731
    add('median shot', g(rep, 'shots', 'rhythm', 'median'), g(ref, 'shots', 'rhythm', 'median'), 's')
    add('shot spread (p90-p10)/median', g(rep, 'shots', 'rhythm', 'spread'), g(ref, 'shots', 'rhythm', 'spread'))
    add('cuts per minute', rep.get('cuts_per_minute'), ref.get('cuts_per_minute'))
    sec_a = {r['name']: r for r in rep.get('sections') or []}; sec_b = {r['name']: r for r in ref.get('sections') or []}
    for name, _a, _b in SECTIONS:
        if name in sec_a and name in sec_b:
            add(f'median shot, {name}', sec_a[name].get('median'), sec_b[name].get('median'), 's')
    add('mean motion energy', g(rep, 'motion', 'mean_energy'), g(ref, 'motion', 'mean_energy'), '%')
    add('first motion', g(rep, 'motion', 'first_motion'), g(ref, 'motion', 'first_motion'), 's')
    add('opening motion energy', g(rep, 'motion', 'opening_energy'), g(ref, 'motion', 'opening_energy'), '%')
    add('top composition share', g(rep, 'composition', 'top_share'), g(ref, 'composition', 'top_share'))
    add('longest run of one composition', g(rep, 'composition', 'longest_run'), g(ref, 'composition', 'longest_run'), 'shots')
    add('text share of the frame', g(rep, 'text', 'mean_text_share'), g(ref, 'text', 'mean_text_share'))
    add('words per shot', g(rep, 'text', 'median_words_per_shot'), g(ref, 'text', 'median_words_per_shot'))
    add('voice over the bed', g(rep, 'audio', 'speech_music', 'voice_music_db'), g(ref, 'audio', 'speech_music', 'voice_music_db'), 'dB')
    add('effect onsets per minute', g(rep, 'audio', 'onsets_per_minute'), g(ref, 'audio', 'onsets_per_minute'))
    ma, mb = rep.get('modes'), ref.get('modes')
    if ma and mb:
        tv = .5 * sum(abs(ma.get(m, 0) - mb.get(m, 0)) for m in MODES)
        rows.append({'measure': 'visual modes', 'render': ma, 'reference': mb, 'difference': None, 'distance': round(tv, 3), 'unit': 'share of time'})
    return rows


def _dig(d, ks):
    for k in ks:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def against(rep: dict, video: Path, ref: str | Path, s: dict | None = None) -> dict:
    """check-edit --against: add the reference measures to the render's edit report and compare it with the profile."""
    prof = load(ref)
    measure(video, rep.get('format'), rep=rep, s=s)
    rows = compare(rep, prof)
    dists = [r['distance'] for r in rows if r['distance'] is not None]
    return {'profile': prof.get('name'), 'rows': rows, 'mean_distance': round(float(np.mean(dists)), 3) if dists else None}


def table(rows: list[dict]) -> str:
    """The per-measurement distance as plain text, one line per measurement."""
    def v(x):
        if isinstance(x, dict):
            return ' '.join(f'{k}:{x[k]:.0%}' for k in MODES if x.get(k))
        return f'{x:g}'
    w = max((len(r['measure']) for r in rows), default=10)
    out = [f'{"measure":<{w}}  {"render":>12}  {"reference":>12}  distance']
    for r in rows:
        out.append(f'{r["measure"]:<{w}}  {v(r["render"]):>12}  {v(r["reference"]):>12}  {r["distance"]:.2f}  {r["unit"]}')
    return '\n'.join(out)


# ------------------------------------------------------------------ targets: profiles -> config
def targets(profiles: list[dict]) -> dict:
    """The targets one or more profiles of the same format set: {'format', 'check': {...}, 'rhythm': {...}}.

    check.shot_median_seconds: the range of the references' section medians, 20 % wider on each side;
    check.same_composition_share: the largest share of one composition in the references, rounded up to 5 %;
    rhythm.<section>.shot_seconds: the 25th-75th percentile of the references' shot lengths in that section;
    rhythm.mode_share: the mean share of time per visual mode."""
    fmt = profiles[0].get('format') or 'episode'
    meds = [r['median'] for p in profiles for r in p.get('sections') or [] if r.get('shots', 0) >= 2]
    check: dict = {}
    if meds:
        check['shot_median_seconds'] = [round(min(meds) * .8, 1), round(max(meds) * 1.2, 1)]
    tops = [_num(_dig(p, ('composition', 'top_share'))) for p in profiles]
    tops = [t for t in tops if t is not None]
    if tops:
        check['same_composition_share'] = min(1.0, max(.1, math.ceil(max(tops) * 20 - 1e-9) / 20))
    rhythm: dict = {}
    for name, a, b in SECTIONS:
        ln = [x['length'] for p in profiles for x in p['shots']['list'] if a - .01 <= x['start'] < (b if b is not None else math.inf)]
        if len(ln) >= 2:
            rhythm[name] = {'start': a, 'end': b, 'shot_seconds': [round(float(np.percentile(ln, 25)), 2), round(float(np.percentile(ln, 75)), 2)]}
    modes = [p['modes'] for p in profiles if p.get('modes')]
    if modes:
        rhythm['mode_share'] = {m: round(float(np.mean([x.get(m, 0) for x in modes])), 3) for m in MODES}
    rhythm['from'] = sorted(str(p.get('name')) for p in profiles)
    return {'format': fmt, 'check': check, 'rhythm': rhythm}


def _get(d: dict, path: list[str]):
    for k in path:
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    return d


def _set(d: dict, path: list[str], value):
    """Set (value is not None) or remove (None, pruning empty parents) a nested key."""
    if value is None:
        stack = [d]
        for k in path[:-1]:
            if not isinstance(stack[-1].get(k), dict):
                return
            stack.append(stack[-1][k])
        stack[-1].pop(path[-1], None)
        for k, parent in zip(reversed(path[:-1]), reversed(stack[:-1])):
            if parent.get(k) == {}:
                parent.pop(k)
        return
    for k in path[:-1]:
        if not isinstance(d.get(k), dict):
            d[k] = {}
        d = d[k]
    d[path[-1]] = value


def _user() -> dict:
    return read(util.CONFIG) if util.CONFIG.exists() else {}


def _save(data: dict) -> dict:
    """Write the channel file the safe way: validated and after a timestamped backup (config_model), or, without
    pydantic, after a plain backup copy."""
    try:
        from . import config_model as cm
    except ImportError:
        cm = None
    if cm is not None:
        problems = cm.validate(cm.merged(data))
        if problems:
            return {'ok': False, 'errors': problems}
        b = cm.backup(); cm._atomic_write(util.CONFIG, data)
    else:
        b = None
        if util.CONFIG.exists():
            b = util.CONFIG.parent / 'backups' / f'channel-{datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")}.json'
            b.parent.mkdir(parents=True, exist_ok=True); b.write_bytes(util.CONFIG.read_bytes())
        write(util.CONFIG, data)
    util.reload_config()
    return {'ok': True, 'backup': b.name if b else None}


def changes_for(t: dict) -> list[dict]:
    """The config paths a set of targets changes: the value in the channel's file now (`before`, None when the file
    leaves it to the default), the new one, and for video.check the threshold in effect now (`in_effect`)."""
    user = _user(); fmt = t['format']; out = []; now = ce.settings(fmt)
    for k, v in t['check'].items():
        path = ['video', 'check', fmt, k]
        out.append({'path': '.'.join(path), 'before': _get(user, path), 'after': v, 'in_effect': now.get(k)})
    path = ['video', 'rhythm', fmt]
    out.append({'path': '.'.join(path), 'before': _get(user, path), 'after': t['rhythm']})
    return [c for c in out if c['before'] != c['after']]


def apply(refs: list[str], yes: bool = False, ask=None, fmt: str | None = None) -> dict:
    """`nr reference-profile --apply <name> [...]`: write the profiles' targets into the channel's config after the
    owner confirms (`yes`, or `ask(question) -> answer` in a terminal). The previous values go to history.json."""
    profs = [load(r) for r in refs]
    fmts = {fmt or p.get('format') for p in profs}
    if len(fmts) != 1:
        return {'ok': False, 'error': 'The profiles are of different formats (episode and short); apply them separately or pass --format.'}
    t = targets(profs); t['format'] = fmts.pop()
    ch = changes_for(t)
    if not ch:
        return {'ok': True, 'applied': False, 'note': 'The targets are already these.', 'targets': t}
    if not yes:
        if ask is None:
            return {'ok': False, 'applied': False, 'changes': ch,
                    'note': 'Nothing changed. Read the changes and run again with --yes to apply them (or answer the prompt in a terminal).'}
        print('\n'.join(f'{c["path"]}: {json.dumps(c.get("in_effect", c["before"]))} -> {json.dumps(c["after"])}' for c in ch), file=sys.stderr)
        if str(ask('Write these targets into the channel configuration? [y/N] ')).strip().lower() not in ('y', 'yes', 's', 'sim'):
            return {'ok': True, 'applied': False, 'changes': ch, 'note': 'Not applied.'}
    user = _user()
    for c in ch:
        _set(user, c['path'].split('.'), c['after'])
    saved = _save(user)
    if not saved['ok']:
        return {'ok': False, 'applied': False, 'errors': saved['errors'], 'changes': ch}
    hist = read(history_file()) if history_file().is_file() else []
    hist.append({'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'profiles': [p.get('name') for p in profs],
                 'config': str(util.CONFIG), 'backup': saved['backup'], 'changes': ch})
    write(history_file(), hist)
    return {'ok': True, 'applied': True, 'changes': ch, 'backup': saved['backup'], 'undo': 'newsreel reference-profile --undo'}


def undo() -> dict:
    """`nr reference-profile --undo`: put back the values the last --apply replaced. A value changed by hand since
    is left alone and listed."""
    hist = read(history_file()) if history_file().is_file() else []
    entry = next((e for e in reversed(hist) if not e.get('undone_at')), None)
    if entry is None:
        return {'ok': False, 'error': 'No applied reference targets to undo.'}
    user = _user(); restored, kept = [], []
    for c in entry['changes']:
        path = c['path'].split('.')
        if _get(user, path) != c['after']:
            kept.append(c['path']); continue
        _set(user, path, c['before']); restored.append(c['path'])
    if restored:
        saved = _save(user)
        if not saved['ok']:
            return {'ok': False, 'errors': saved['errors']}
    entry['undone_at'] = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    write(history_file(), hist)
    return {'ok': True, 'restored': restored, 'changed_since': kept, 'profiles': entry['profiles']}


def against_html(info: dict) -> str:
    """The comparison as an HTML table for the edit report."""
    def v(x):
        return escape(' '.join(f'{k} {x[k]:.0%}' for k in MODES if x.get(k)) if isinstance(x, dict) else f'{x:g}')
    rows = ''.join(f'<tr><td>{escape(r["measure"])}</td><td>{v(r["render"])}</td><td>{v(r["reference"])}</td>'
                   f'<td>{r["distance"]:.2f}</td><td>{escape(r["unit"])}</td></tr>' for r in info['rows'])
    return (f'<h2>Against the reference "{escape(str(info["profile"]))}" (mean distance {info["mean_distance"]})</h2>'
            f'<table><tr><th>measure</th><th>render</th><th>reference</th><th>distance</th><th></th></tr>{rows}</table>')


def main_cli(x) -> tuple[dict, bool]:
    """CLI entry (newsreel/cli.py): measure, --apply or --undo."""
    if x.undo:
        r = undo(); return r, r['ok']
    if x.apply:
        if not x.items:
            return {'ok': False, 'error': 'Name the profile(s) to apply: newsreel reference-profile --apply <name> [...]'}, False
        ask = input if (not x.yes and sys.stdin.isatty()) else None
        r = apply(x.items, yes=x.yes, ask=ask, fmt=x.format); return r, r['ok']
    if len(x.items) != 1:
        return {'ok': False, 'error': 'Give one local video file: newsreel reference-profile <video file> [--name NAME]'}, False
    r = profile(Path(x.items[0]), x.name, x.format, max_frames=x.max_frames)
    return r, r['ok']
