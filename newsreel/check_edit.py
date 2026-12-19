"""Edit check: measure the rendered video the way a viewer sees and hears it (issue #179).

The build checks the manifest (gaps between marks, how many scene kinds, text that fits). This module looks at
the pixels of the MP4 and listens to its mix, with FFmpeg and numpy only, and fails what a person would notice:
a stretch where nothing moves, an opening without motion or on the logo, shots that all look alike, a monotonous
rhythm, a text too long to read in the time it is on screen, text too small or too faint on a phone, text under a
platform's buttons, a mix that is too loud or buries the voice, an effect repeated over and over, a dead silence,
banding in dark gradients, and frames that are mostly dead, untextured colour (`flat_share`).

Every measurement is a plain function of arrays or of the scene timeline, so other checks reuse them:
`motion_curve`, `detect_shots`, `layout_signature` and `composition_groups` (the reference profile, #196),
`shot_timeline` (retention by scene, #192), `text_lines`, `banding_score`, `flat_share`, `voice_music_ratio`, `silences`.

`nr check-edit <unit>` writes video/edit-report.json and video/edit-report.html (a one-page timeline with the
thumbnails, the motion curve, the cuts, the sounds and each problem). `nr validate --release` runs it.
`--against <profile>` compares the render with a reference profile (newsreel/reference_profile.py) per measurement.
Thresholds are in config `video.check` (common values, then `episode` / `short` overrides). They are never
loosened to make a video pass (the repository rule); they tighten as the engine improves.
"""
from __future__ import annotations

import base64
import json
import math
import re
import subprocess
from html import escape
from pathlib import Path

import numpy as np

from . import master
from .util import cfg, read, tool, write

# Defaults of config `video.check`. config/channel.example.json carries the same values (a test keeps them equal).
DEFAULTS = {
    'release': 'auto',              # auto: warn when publishing needs no person, else block until a person accepts (checks.gate); block | warn | off
    'sample_fps': 10,               # frames per second decoded for motion and shots (small gray frames)
    'window_seconds': 0.5,          # motion energy is averaged over windows this long
    'still_energy': 0.05,           # mean absolute frame difference (% of full scale) under which a window is still
    'max_still_seconds': 3.0,       # longest run of still windows allowed outside a declared hold
    'first_motion_seconds': 0.3,    # something must move by then
    'opening_seconds': 3.0,         # ... and the opening this long must move on average at least
    'opening_energy': 0.4,
    'cut_energy': 1.0,              # a 0.6 s frame difference this large (and 4x its median) is a cut
    'composition_distance': 0.25,   # two layout signatures closer than this are the same composition
    'same_composition_share': 0.4,  # fail when more shots than this share one composition
    'same_composition_run': 3,      # ... or this many consecutive shots do
    'shot_median_seconds': [1.0, 12.0],  # rhythm target: median shot length per section
    'monotony_band': 0.25,          # fail when (p90 - p10) / median of the shot lengths is under this
    'monotony_min_shots': 6,
    'kind_cap': 0.35,               # no scene kind on more than this share of the shots
    'transition_cap': 0.40,         # no transition kind on more than this share of the transitions (transitions.CAP)
    'transition_run': 3,            # nor this many times in a row (transitions.RUN + 1)
    'entrance_cap': 0.75,           # no entrance kind on more than this share of the entrances
    'seconds_per_word': 0.25,       # a text of N words needs N x this on screen
    'max_words': 12,                # words on screen at once, outside an evidence shot
    'evidence_kinds': ['evidence', 'quote', 'photo', 'video', 'browser', 'chat', 'code', 'terminal', 'receipt', 'gallery', 'envelope', 'idcard'],
    'phone_inches': 6.0,            # the frame is scaled to fit a screen this big (diagonal, 16:9)
    'min_text_mm': 0.8,             # smallest letter (x-)height on that screen
    'min_contrast': 3.0,            # WCAG contrast of text over the pixels around it
    'max_frames': 80,               # full frames sampled for text, safe areas and banding (one per shot)
    'safe_areas': {},               # Shorts only (see `short`): name -> [x0, y0, x1, y1] as fractions of the frame
    'target_lufs': -14.0,
    'lufs_tolerance': 1.0,
    'max_true_peak': -1.0,
    'min_voice_music_db': 9.0,      # voice over everything else (music + effects), per section
    'sfx_max_run': 4,               # the same effect this many times in a row fails
    'sfx_max_share': 0.5,           # one effect on more than this share of all effects fails (8 effects or more)
    'max_silence_seconds': 1.5,
    'silence_db': -50.0,
    'hook_seconds': 5.0,            # no brand card before this second
    'banding_share': 0.25,          # share of the dark smooth area drawn as a coarse staircase
    'flat_share': 0.4,              # share of a frame in dead-flat 16 px blocks (no texture at all) allowed
    'episode': {},
    'short': {
        'max_still_seconds': 2.0,
        'shot_median_seconds': [0.8, 6.0],
        'safe_areas': master.safe_union(),  # YouTube Shorts, TikTok and Reels together (master.SAFE_AREAS)
        'min_content_height': 0.8,  # median share of the safe area's height that the content spans in sampled frames
        'loop_tolerance': 0.03,     # a loop ending: mean difference of the last frame from frame 0 (share of full scale)
    },
}

# The platforms' masks are master.SAFE_AREAS (one table for the layout and the check): their union is
# DEFAULTS['short']['safe_areas'], the Short's layout (scenes_short.BOX) stays out of it, and `draw_masks` paints them
# on a frame for a snapshot.
def union_masks() -> dict:
    """One area per kind (top_bar, bottom, right_buttons) that covers it on every platform (master.safe_union)."""
    return master.safe_union()


def safe_box(width: int, height: int, areas: dict | None = None) -> tuple[int, int, int, int]:
    """The rows between the top and bottom masks, full width: (x0, y0, x1, y1) in pixels. The right column of buttons
    is a further keep-out inside it (only in its own rows)."""
    a = areas or union_masks()
    top = max((v[3] for k, v in a.items() if v[1] <= 0.0), default=0.0)
    bottom = min((v[1] for k, v in a.items() if v[3] >= 1.0 and v[0] <= 0.0), default=1.0)
    return 0, int(round(top * height)), width, int(round(bottom * height))


def boxes_under_masks(boxes: dict, width: int, height: int, areas: dict | None = None) -> list[tuple[str, str]]:
    """(box, area) pairs where a layout box ({name: (x, y, w, h)} in pixels) overlaps a mask at all."""
    out = []
    for name, (x, y, w, h) in boxes.items():
        for area, (fx0, fy0, fx1, fy1) in (areas or union_masks()).items():
            if min(x + w, fx1 * width) - max(x, fx0 * width) > 0 and min(y + h, fy1 * height) - max(y, fy0 * height) > 0:
                out.append((name, area))
    return out


def draw_masks(rgb: np.ndarray, masks: dict | None = None) -> np.ndarray:
    """A frame (h, w, 3 uint8) with each platform's areas shaded and outlined in its own colour: the snapshot that
    shows what the apps cover."""
    out = rgb.astype(np.float32).copy(); h, w = out.shape[:2]
    colours = [(255, 80, 80), (80, 200, 255), (255, 200, 60), (160, 255, 120)]
    for k, areas in enumerate((masks or master.SAFE_AREAS).values()):
        c = np.array(colours[k % len(colours)], np.float32)
        for x0, y0, x1, y1 in areas.values():
            a, b, cc, d = int(x0 * w), int(y0 * h), max(int(x1 * w), int(x0 * w) + 1), max(int(y1 * h), int(y0 * h) + 1)
            out[b:d, a:cc] = out[b:d, a:cc] * .82 + c * .18
            for yy in (b, d - 1):
                out[yy, a:cc] = c
            for xx in (a, cc - 1):
                out[b:d, xx] = c
    return out.clip(0, 255).astype(np.uint8)


def content_height(gray: np.ndarray, top: int, bottom: int, edge: int = 40, share: float = .015) -> float:
    """The share of the rows top..bottom that the content spans: from the first to the last row with at least `share`
    of its pixels on an edge (text, a card's border, a photo). Stars and soft glows do not count."""
    g = gray.astype(np.int16)
    e = np.zeros_like(g, dtype=bool)
    e[:, 1:] |= np.abs(np.diff(g, axis=1)) > edge
    e[1:, :] |= np.abs(np.diff(g, axis=0)) > edge
    rows = np.flatnonzero(e[top:bottom].sum(axis=1) >= max(4, share * g.shape[1]))
    return round(float(rows[-1] - rows[0] + 1) / max(bottom - top, 1), 3) if len(rows) else 0.0


def loop_difference(first: np.ndarray, last: np.ndarray) -> float:
    """Mean absolute difference of two gray frames as a share of full scale: 0 when the loop is seamless."""
    return round(float(np.mean(np.abs(first.astype(np.float32) - last.astype(np.float32)))) / 255, 4)

CODES = ('motion_still', 'first_motion', 'opening_motion', 'composition', 'shot_rhythm', 'variety', 'text_load',
         'legibility', 'safe_area', 'audio', 'hook', 'banding', 'loop', 'flat')


def settings(fmt: str, override: dict | None = None) -> dict:
    """Thresholds for 'episode' or 'short': DEFAULTS, then config video.check, then the format's own section."""
    base = {k: v for k, v in DEFAULTS.items() if k not in ('episode', 'short')}
    conf = cfg('video.check') or {}
    conf = conf if isinstance(conf, dict) else {}
    out = {**base, **{k: v for k, v in conf.items() if k not in ('episode', 'short')}}
    out.update(DEFAULTS.get(fmt) or {}); out.update(conf.get(fmt) or {}); out.update(override or {})
    return out


def problem(code: str, message: str, at=None) -> dict:
    return {'code': code, 'at': at, 'message': message}


def tc(a: float, b: float | None = None) -> str:
    """A timecode as the owner reads it: '14.0 s' or '14.0–19.5 s'."""
    return f'{a:.1f} s' if b is None else f'{a:.1f}–{b:.1f} s'


# ------------------------------------------------------------------ decoding (FFmpeg)
def video_info(video: Path) -> dict:
    r = subprocess.run([tool('ffprobe'), '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                        'stream=width,height:format=duration', '-of', 'json', str(video)], capture_output=True, text=True)
    j = json.loads(r.stdout or '{}'); s = (j.get('streams') or [{}])[0]
    return {'width': int(s.get('width') or 0), 'height': int(s.get('height') or 0), 'duration': float((j.get('format') or {}).get('duration') or 0)}


def small_size(w: int, h: int, longest: int = 128) -> tuple[int, int]:
    k = longest / max(w, h)
    return max(2, int(round(w * k / 2)) * 2), max(2, int(round(h * k / 2)) * 2)


def read_frames(video: Path, fps: float = 10, size: tuple[int, int] = (128, 72)) -> np.ndarray:
    """Every 1/fps second of the video as small gray frames: uint8 array (n, h, w). Frame i is at i / fps."""
    w, h = size
    r = subprocess.run([tool('ffmpeg'), '-v', 'error', '-i', str(video), '-vf', f'fps={fps},scale={w}:{h}:flags=area,format=gray',
                        '-f', 'rawvideo', '-'], capture_output=True, check=True)
    n = len(r.stdout) // (w * h)
    return np.frombuffer(r.stdout[:n * w * h], np.uint8).reshape(n, h, w)


def read_frame(video: Path, at: float, width: int | None = None, gray: bool = True) -> np.ndarray:
    """One frame at `at` seconds (gray uint8 (h, w), or RGB (h, w, 3)); `width` scales it, keeping the aspect."""
    info = video_info(video); w, h = info['width'], info['height']
    if width and width != w:
        h = int(round(h * width / w / 2)) * 2; w = width
    fmt, ch = ('gray', 1) if gray else ('rgb24', 3)
    r = subprocess.run([tool('ffmpeg'), '-v', 'error', '-ss', f'{max(at, 0):.3f}', '-i', str(video), '-frames:v', '1',
                        '-vf', f'scale={w}:{h}:flags=area,format={fmt}', '-f', 'rawvideo', '-'], capture_output=True, check=True)
    if len(r.stdout) < w * h * ch:  # past the end: the last frame
        r = subprocess.run([tool('ffmpeg'), '-v', 'error', '-sseof', '-0.2', '-i', str(video), '-frames:v', '1',
                            '-vf', f'scale={w}:{h}:flags=area,format={fmt}', '-f', 'rawvideo', '-'], capture_output=True, check=True)
    a = np.frombuffer(r.stdout[:w * h * ch], np.uint8)
    return a.reshape(h, w) if gray else a.reshape(h, w, 3)


def read_audio(path: Path, sr: int = 16000) -> np.ndarray:
    """The audio of a file as mono float32 in [-1, 1] at `sr` Hz (empty when it has none)."""
    r = subprocess.run([tool('ffmpeg'), '-v', 'error', '-i', str(path), '-vn', '-ac', '1', '-ar', str(sr), '-f', 's16le', '-'],
                       capture_output=True)
    return np.frombuffer(r.stdout[:len(r.stdout) // 2 * 2], '<i2').astype(np.float32) / 32768


def thumbnail(video: Path, at: float, width: int = 192) -> str:
    """A JPEG data URI of the frame at `at` (for the HTML timeline)."""
    r = subprocess.run([tool('ffmpeg'), '-v', 'error', '-ss', f'{max(at, 0):.3f}', '-i', str(video), '-frames:v', '1',
                        '-vf', f'scale={width}:-2', '-q:v', '6', '-f', 'image2pipe', '-c:v', 'mjpeg', '-'], capture_output=True)
    return 'data:image/jpeg;base64,' + base64.b64encode(r.stdout).decode() if r.stdout else ''


# ------------------------------------------------------------------ 1-2. motion
NOISE_LEVELS = 2  # a pixel that changes this little between frames is grain, dither or encoder noise, not motion


def frame_diffs(frames: np.ndarray, noise: int = NOISE_LEVELS) -> np.ndarray:
    """Mean absolute difference between each frame and the one before, in % of full scale (first value 0).
    Changes of at most `noise` levels count as none: film grain (#188) must not pass for motion."""
    if len(frames) < 2:
        return np.zeros(len(frames))
    d = np.abs(np.diff(frames.astype(np.int16), axis=0))
    d = np.where(d <= noise, 0, d).mean(axis=(1, 2)) / 2.55
    return np.concatenate([[0.0], d])


def motion_curve(frames: np.ndarray, fps: float, window: float = .5) -> list[dict]:
    """Motion energy per window: [{'t': start, 'energy': mean frame difference in %}]. Cuts count as motion."""
    d = frame_diffs(frames); k = max(1, int(round(window * fps))); out = []
    for i in range(0, len(d), k):
        out.append({'t': round(i / fps, 3), 'energy': round(float(d[i:i + k].mean()), 4)})
    return out


def still_runs(curve: list[dict], threshold: float, longest: float, window: float = .5, holds=(), end: float | None = None) -> list[tuple[float, float]]:
    """Runs of windows under `threshold` longer than `longest` seconds, minus the declared holds [(a, b)].
    `end`: the video's length (the last window stops there)."""
    out, start = [], None
    last = (curve[-1]['t'] + window) if curve else 0
    pts = curve + [{'t': min(last, end) if end else last, 'energy': math.inf}]
    for p in pts:
        if p['energy'] < threshold:
            start = p['t'] if start is None else start
        elif start is not None:
            a, b = start, p['t']; start = None
            if b - a > longest + 1e-6 and not any(x - .05 <= a and b <= y + .05 for x, y in holds):
                out.append((round(a, 2), round(b, 2)))
    return out


def first_motion(frames: np.ndarray, fps: float, threshold: float) -> float | None:
    """When something first moves: the time of the first frame that differs from the one before by `threshold` %."""
    d = frame_diffs(frames)
    hit = np.nonzero(d[1:] >= threshold)[0]
    return round(float(hit[0] + 1) / fps, 3) if len(hit) else None


def opening_energy(frames: np.ndarray, fps: float, seconds: float = 3.0) -> float:
    d = frame_diffs(frames[:max(2, int(round(seconds * fps)) + 1)])
    return round(float(d[1:].mean()) if len(d) > 1 else 0.0, 4)


# ------------------------------------------------------------------ 3-4. shots, composition, rhythm
def detect_shots(frames: np.ndarray, fps: float, threshold: float = 1.0, lag: float = .6, min_gap: float = .5,
                 median_factor: float = 4.0) -> list[float]:
    """Cut times found in the pixels. Each frame is compared with the frame `lag` s before it, so a cut made
    as a short transition (a push, a wipe) counts like a hard cut; a peak of that difference over `threshold` %
    and over `median_factor` x its median across the video (4: a background that keeps moving raises the bar),
    highest within `min_gap` s around it, is one cut."""
    k = max(1, int(round(lag * fps)))
    if len(frames) <= k:
        return []
    f = frames.astype(np.int16)
    d = np.abs(f[k:] - f[:-k]).mean(axis=(1, 2)) / 2.55
    thr = max(threshold, median_factor * float(np.median(d))); w = max(1, int(round(min_gap * fps)))
    peaks = [i for i in range(len(d)) if d[i] >= thr and d[i] >= d[max(0, i - w):i + w + 1].max() - 1e-9]
    groups: list[list[int]] = []
    for i in peaks:  # a hard cut is a plateau `lag` long: its middle is the cut
        if groups and i - groups[-1][-1] <= 1:
            groups[-1].append(i)
        else:
            groups.append([i])
    cuts: list[float] = []
    for g in groups:
        t = round(((g[0] + g[-1]) / 2 + k / 2) / fps, 2)
        if not cuts or t - cuts[-1] >= min_gap:
            cuts.append(t)
    return cuts


def layout_signature(frame: np.ndarray, grid: tuple[int, int] | None = None) -> np.ndarray:
    """Where the visual mass of a frame sits, independent of colour and detail: how far each pixel stands out
    from the frame's broad background, summed over a coarse grid (6 x 4, or 4 x 6 for a vertical frame) and
    scaled to a total of 1. Two shots with the headline and the object in the same places get close signatures."""
    f = frame.astype(np.float64)
    if f.ndim == 3:
        f = f.mean(axis=2)
    h, w = f.shape
    cols, rows = grid or ((6, 4) if w >= h else (4, 6))
    sal = np.abs(f - box_blur(f, max(2, max(h, w) // 6)))
    ys = np.linspace(0, h, rows + 1).astype(int); xs = np.linspace(0, w, cols + 1).astype(int)
    cell = np.array([[sal[ys[r]:ys[r + 1], xs[c]:xs[c + 1]].mean() for c in range(cols)] for r in range(rows)])
    total = cell.sum()
    return cell / total if total > 1e-9 else np.full_like(cell, 1 / cell.size)


def signature_list(sig: np.ndarray) -> list[list[float]]:
    """A signature as plain numbers (for the report and the stored golden frames)."""
    return [[round(float(v), 4) for v in row] for row in sig]


def signature_distance(a, b) -> float:
    """Total variation between two signatures: 0 = the mass sits in the same places, 1 = in disjoint places."""
    a, b = np.asarray(a, np.float64), np.asarray(b, np.float64)
    return round(float(.5 * np.abs(a - b).sum()), 4)


def composition_groups(sigs: list[np.ndarray], max_distance: float = .25) -> list[int]:
    """A group number per signature: each joins the first group whose first member is within `max_distance`."""
    heads: list[np.ndarray] = []; out = []
    for s in sigs:
        for g, h in enumerate(heads):
            if signature_distance(s, h) <= max_distance:
                out.append(g); break
        else:
            heads.append(s); out.append(len(heads) - 1)
    return out


def shot_signatures(frames: np.ndarray, fps: float, shots: list[dict]) -> tuple[list[np.ndarray], list[dict]]:
    """One layout signature per shot, on its frame at 70 % of the shot (after the entrance settles)."""
    sigs, idx = [], []
    for x in shots:
        k = min(len(frames) - 1, int((x['start'] + .7 * x['length']) * fps))
        if k >= 0 and len(frames):
            sigs.append(layout_signature(frames[k])); idx.append(x)
    return sigs, idx


def sameness(groups: list[int]) -> dict:
    """The largest share of shots in one composition, and the longest run of consecutive shots in one."""
    if not groups:
        return {'top_share': 0.0, 'top_group': None, 'longest_run': 0, 'run_at': None}
    counts = {g: groups.count(g) for g in set(groups)}; top = max(counts, key=lambda g: (counts[g], -g))
    best, run, at, start = 1, 1, 0, 0
    for i in range(1, len(groups)):
        if groups[i] == groups[i - 1]:
            run += 1
            if run > best: best, at = run, start
        else:
            run, start = 1, i
    return {'top_share': round(counts[top] / len(groups), 3), 'top_group': top, 'longest_run': best, 'run_at': at}


def shot_timeline(cuts: list[float], duration: float, scenes: list[dict] | None = None) -> list[dict]:
    """Shots as [{'start', 'end', 'length', + the scene's type/title/... when the scene timeline gives them}]."""
    if scenes:
        out = []
        for i, s in enumerate(scenes):
            end = scenes[i + 1]['t'] if i + 1 < len(scenes) else duration
            out.append({**{k: v for k, v in s.items() if k not in ('t', 'end')}, 'start': round(s['t'], 3), 'end': round(end, 3),
                        'length': round(end - s['t'], 3)})
        return out
    edges = [0.0] + [c for c in cuts if 0 < c < duration] + [duration]
    return [{'start': round(a, 3), 'end': round(b, 3), 'length': round(b - a, 3)} for a, b in zip(edges, edges[1:]) if b - a > 1e-3]


def rhythm(lengths: list[float]) -> dict:
    if not lengths:
        return {'shots': 0}
    p10, med, p90 = (float(np.percentile(lengths, q)) for q in (10, 50, 90))
    return {'shots': len(lengths), 'median': round(med, 2), 'p10': round(p10, 2), 'p90': round(p90, 2),
            'spread': round((p90 - p10) / med, 3) if med else 0.0}


# ------------------------------------------------------------------ 5-6. scene report: variety, text load
SKIP_TEXT = {'type', 'icon', 'material', 'boxes', 'page', 'page_size', 'image', 'images', 'video', 'src', 'srcs', 'layout', 'tone', 'ui', 'cut', 'marks', 'beat_marks', 'color',
             'transition', 'entrance', 'hold', 'start', 'end', 'length', 't', 'words',
             'size', 'beat', 'shot', 'subject', 'subject_shown', 'reframes', 'mode', 'story', 'at', 'on', 'beats'}  # the shot list's fields (#183)


def screen_words(scene: dict) -> int:
    """Words a scene puts on screen: its title and the text of its parameters (icons, paths and tones left out)."""
    n = 0

    def walk(v, key=''):
        nonlocal n
        if key in SKIP_TEXT or key.startswith('_'):  # build-time fields (_family, _frame, _look...) are not on screen
            return
        if isinstance(v, str):
            if re.match(r'^[a-z-]+:[\w-]+$', v) or v.startswith(('http', 'assets/')) or re.search(r'\.\w{2,4}$', v):
                return
            n += len(re.findall(r'[^\W_]+(?:[.,][^\W_]+)*', v.replace('*', '')))
        elif isinstance(v, dict):
            for k, x in v.items(): walk(x, k)
        elif isinstance(v, list):
            for x in v: walk(x, key)
    walk(scene)
    return n


def scene_timeline(scenes: list[dict], speech: float, duration: float, tail: str = 'end') -> list[dict]:
    """The scene report's per-shot list (written by `scenes.build`): start, type, title, words on screen, how it
    enters and how the cut into it is made. The check reads it; the retention report (#192) maps time to it.
    `tail`: what follows the last word of a Short, `end` (the end card) or `loop` (the return to the opening)."""
    out = []
    for i, s in enumerate(scenes):
        end = scenes[i + 1]['t'] if i + 1 < len(scenes) else duration
        out.append({'t': round(s['t'], 3), 'end': round(end, 3), 'type': s['type'], 'title': str(s.get('title') or '').replace('*', ''),
                    'words': screen_words(s), 'marks': len(s.get('marks') or []),
                    'entrance': s.get('entrance') or ('first' if i == 0 else s.get('_family') or 'push-in'),  # the motion family
                    'transition': None if i == 0 else s.get('transition') or ('cut' if s.get('cut') else 'push'),
                    **({'beat': s['beat']} if s.get('beat') else {})})  # an evidence shot is an interrupt beat (#189)
    if out and (duration - speech > 1.0 or (tail == 'loop' and duration - speech > .2)):
        # a Short's end card (a declared hold after the last word), or its loop: the opening shot coming back
        out[-1]['end'] = round(speech, 3)
        out.append({'t': round(speech, 3), 'end': round(duration, 3), 'type': 'end', 'title': '', 'words': 0, 'marks': 0,
                    'entrance': tail, 'transition': None, 'hold': tail == 'end'})
    return out


def shares(values: list) -> dict:
    vs = [v for v in values if v is not None]
    return {k: round(vs.count(k) / len(vs), 3) for k in sorted(set(vs), key=str)} if vs else {}


def variety_problems(shots: list[dict], s: dict) -> list[dict]:
    out = []
    for key, cap, label in (('type', s['kind_cap'], 'scene kind'), ('transition', s['transition_cap'], 'transition'),
                            ('entrance', s['entrance_cap'], 'entrance')):
        vals = [x.get(key) for x in shots if x.get(key) not in (None, 'first', 'brand', 'end', 'step')]  # a diagram's next step is no cut
        if len(vals) < 4:
            continue
        sh = shares(vals); top = max(sh, key=sh.get)
        if sh[top] > cap:
            out.append(problem('variety', f'The {label} "{top}" is on {sh[top]:.0%} of the shots (cap {cap:.0%}); vary it.'))
    run, n = s.get('transition_run', 3), 1
    for i, x in enumerate(shots[1:], 1):
        k, p = x.get('transition'), shots[i - 1].get('transition')
        n = n + 1 if k and k == p and k not in ('chapter', 'step') else 1
        if n == run:
            out.append(problem('variety', f'{tc(shots[i - run + 1]["start"], x["end"])}: the transition "{k}" {run} times in a row; '
                               'vary the cut (match, move, morph, wipe-by-object).', [shots[i - run + 1]['start'], x['end']]))
    return out


def text_load_problems(shots: list[dict], s: dict) -> list[dict]:
    out = []
    for x in shots:
        n, length = x.get('words') or 0, x['length']
        if n and length < n * s['seconds_per_word'] and x.get('type') not in ('brand', 'end'):
            out.append(problem('text_load', f'{tc(x["start"], x["end"])}: {n} words on screen for {length:.1f} s; they need '
                               f'{n * s["seconds_per_word"]:.1f} s to read; cut words or hold the shot longer.', [x['start'], x['end']]))
        if n > s['max_words'] and x.get('type') not in s['evidence_kinds']:
            out.append(problem('text_load', f'{tc(x["start"], x["end"])}: {n} words on screen at once (at most {s["max_words"]} outside an '
                               'evidence shot); move text to the voice.', [x['start'], x['end']]))
    return out


# ------------------------------------------------------------------ 7-8. text on screen: legibility, safe areas
def box_blur(a: np.ndarray, r: int) -> np.ndarray:
    """Mean over a (2r+1)^2 box, edges clamped (integral image)."""
    p = np.pad(a.astype(np.float64), r + 1, mode='edge'); c = p.cumsum(0).cumsum(1); k = 2 * r + 1
    s = c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]
    return (s / (k * k))[:a.shape[0], :a.shape[1]]


def components(mask: np.ndarray) -> list[tuple[int, int, int, int, int]]:
    """Connected regions of a bool mask (8-neighbours): [(x0, y0, x1, y1, pixels)], found run by run."""
    parent: list[int] = []

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    runs = []; prev: list[tuple[int, int, int]] = []
    for y in range(mask.shape[0]):
        row = mask[y]
        if not row.any():
            prev = []; continue
        d = np.diff(np.concatenate([[0], row.view(np.int8), [0]]))
        starts, ends = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]
        cur = []
        for a, b in zip(starts.tolist(), ends.tolist()):
            i = len(parent); parent.append(i); runs.append((y, a, b)); cur.append((a, b, i))
            for pa, pb, pi in prev:
                if pa <= b and a <= pb:  # touching or diagonal (8-connected)
                    ra, rb = find(i), find(pi)
                    if ra != rb: parent[ra] = rb
        prev = cur
    boxes: dict[int, list[int]] = {}
    for i, (y, a, b) in enumerate(runs):
        r = find(i); bx = boxes.get(r)
        if bx is None: boxes[r] = [a, y, b, y + 1, b - a]
        else: bx[0] = min(bx[0], a); bx[1] = min(bx[1], y); bx[2] = max(bx[2], b); bx[3] = y + 1; bx[4] += b - a
    return [tuple(v) for v in boxes.values()]


def luminance(v: np.ndarray | float) -> np.ndarray | float:
    """Relative luminance of 8-bit gray values (sRGB transfer), for WCAG contrast."""
    c = np.asarray(v, np.float64) / 255
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


def contrast_ratio(a: float, b: float) -> float:
    la, lb = float(luminance(a)), float(luminance(b))
    return round((max(la, lb) + .05) / (min(la, lb) + .05), 2)


def text_lines(gray: np.ndarray, min_px: int = 6, ink_delta: float = 28) -> list[dict]:
    """Lines of text found in a gray frame without OCR: glyph-sized regions that stand out from their local
    background, three or more of similar height side by side. [{'x', 'y', 'w', 'h' (glyph height), 'contrast'}]."""
    g = gray.astype(np.float64); bg = box_blur(g, max(4, gray.shape[0] // 60))
    lines = []
    for ink in (g - bg > ink_delta, bg - g > ink_delta):  # light text on dark, then dark text on light
        lines += _lines(g, bg, ink, min_px, ink_delta)
    return lines


def _lines(g, bg, ink, min_px, ink_delta):
    glyphs = []
    for x0, y0, x1, y1, px in components(ink):
        w, h = x1 - x0, y1 - y0
        if min_px <= h <= g.shape[0] // 8 and .08 <= w / h <= 2.2 and .12 <= px / (w * h) <= .95:
            glyphs.append((x0, y0, x1, y1))
    glyphs.sort(key=lambda b: (b[1] + b[3], b[0]))
    used = [False] * len(glyphs); lines = []
    for i, a in enumerate(glyphs):
        if used[i]: continue
        row = [a]; used[i] = True; ha = a[3] - a[1]; cy = (a[1] + a[3]) / 2
        for j in range(i + 1, len(glyphs)):
            b = glyphs[j]
            if used[j]: continue
            hb = b[3] - b[1]
            if abs((b[1] + b[3]) / 2 - cy) <= .45 * ha and max(ha, hb) / min(ha, hb) <= 1.8:
                row.append(b); used[j] = True
        row.sort()
        # split where the gap between neighbours is wider than twice the glyph height
        parts, cur = [], [row[0]]
        for b in row[1:]:
            if b[0] - cur[-1][2] > 2 * ha: parts.append(cur); cur = [b]
            else: cur.append(b)
        parts.append(cur)
        for p in parts:
            if len(p) < 3:
                continue
            x0, y0 = min(b[0] for b in p), min(b[1] for b in p); x1, y1 = max(b[2] for b in p), max(b[3] for b in p)
            h = int(np.median([b[3] - b[1] for b in p]))
            box = g[y0:y1, x0:x1]; m = ink[y0:y1, x0:x1]
            pad = max(2, h // 2); ring = g[max(0, y0 - pad):y1 + pad, max(0, x0 - pad):x1 + pad]
            fg = float(box[m].mean()) if m.any() else float(box.mean())
            back = float(np.median(ring[np.abs(ring - fg) > ink_delta])) if (np.abs(ring - fg) > ink_delta).any() else float(bg[y0:y1, x0:x1].mean())
            lines.append({'x': x0, 'y': y0, 'w': x1 - x0, 'h': h, 'contrast': contrast_ratio(fg, back)})
    return lines


def mm_per_px(width: int, height: int, inches: float = 6.0) -> float:
    """Millimetres per pixel when the frame fills a 16:9 phone screen of `inches` diagonal in its own orientation."""
    long_mm = inches * 25.4 * 16 / math.hypot(16, 9)
    return long_mm / max(width, height)


def safe_area_hits(lines: list[dict], width: int, height: int, areas: dict) -> list[tuple[str, dict]]:
    """Text lines that sit (more than a third of their box) inside a platform's covered area."""
    out = []
    for name, (fx0, fy0, fx1, fy1) in (areas or {}).items():
        ax0, ay0, ax1, ay1 = fx0 * width, fy0 * height, fx1 * width, fy1 * height
        for ln in lines:
            ix = max(0, min(ln['x'] + ln['w'], ax1) - max(ln['x'], ax0)); iy = max(0, min(ln['y'] + ln['h'], ay1) - max(ln['y'], ay0))
            if ix * iy > ln['w'] * ln['h'] / 3:
                out.append((name, ln))
    return out


# ------------------------------------------------------------------ 9. audio
def loudness(path: Path) -> tuple[float, float]:
    """Integrated loudness (LUFS) and true peak (dBTP) of a file's audio (FFmpeg loudnorm, measure only)."""
    r = subprocess.run([tool('ffmpeg'), '-hide_banner', '-nostats', '-i', str(path), '-vn', '-af', 'loudnorm=print_format=json', '-f', 'null', '-'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    j = json.loads(re.findall(r'\{\s*"input_i".*?\}', r.stderr, re.S)[-1])
    return float(j['input_i']), float(j['input_tp'])


def rms_db(x: np.ndarray) -> float:
    return 20 * math.log10(max(float(np.sqrt(np.mean(np.square(x, dtype=np.float64)))) if len(x) else 0.0, 1e-9))


def voice_music_ratio(mix: np.ndarray, voice: np.ndarray, sr: int, sections: list[tuple[float, float]]) -> list[dict]:
    """Voice over everything else, per section, in dB: the voice track is fitted into the mix (least squares, which
    undoes the master's gain) and what is left of the mix is the music and the effects."""
    out = []
    for a, b in sections:
        i, j = int(a * sr), int(b * sr)
        m, v = mix[i:j].astype(np.float64), voice[i:j].astype(np.float64)
        n = min(len(m), len(v))
        if n < sr // 4:
            continue
        m, v = m[:n], v[:n]
        vv = float(v @ v)
        if vv < 1e-9:
            continue
        g = float(m @ v) / vv; rest = m - g * v
        out.append({'start': round(a, 2), 'end': round(b, 2), 'voice_db': round(rms_db(g * v), 1), 'rest_db': round(rms_db(rest), 1),
                    'ratio_db': round(rms_db(g * v) - rms_db(rest), 1)})
    return out


def silences(audio: np.ndarray, sr: int, threshold_db: float = -50.0, longest: float = 1.5, holds=()) -> list[tuple[float, float]]:
    """Stretches quieter than `threshold_db` (50 ms RMS) for longer than `longest` s, minus the declared holds."""
    hop = max(1, sr // 20); n = len(audio) // hop
    if not n:
        return []
    e = np.sqrt(np.mean(np.square(audio[:n * hop].reshape(n, hop), dtype=np.float64), axis=1))
    quiet = 20 * np.log10(np.maximum(e, 1e-9)) < threshold_db
    out, start = [], None
    for k, q in enumerate(list(quiet) + [False]):
        if q and start is None: start = k
        elif not q and start is not None:
            a, b = start * hop / sr, k * hop / sr; start = None
            if b - a > longest and not any(x - .05 <= a and b <= y + .05 for x, y in holds):
                out.append((round(a, 2), round(b, 2)))
    return out


def effect_repetition(log: list[dict]) -> dict:
    """From sound-log.json: how often each effect plays, and the longest run of one effect in a row."""
    kinds = [x.get('sound') for x in log if x.get('sound')]
    best, run, at, who = 0, 0, None, None
    for i, k in enumerate(kinds):
        run = run + 1 if i and k == kinds[i - 1] else 1
        if run > best: best, at, who = run, log[i - run + 1].get('at'), k
    return {'effects': len(kinds), 'shares': shares(kinds), 'longest_run': best, 'run_sound': who, 'run_at': at}


# ------------------------------------------------------------------ 11. banding and flat areas
def flat_share(gray: np.ndarray, block: int = 16, std_min: float = .8) -> float:
    """Share of the frame in `block` px squares whose pixels barely vary (standard deviation under `std_min`
    levels): dead, untextured colour. A backdrop with grain and dither (newsreel/look.py) keeps it near 0."""
    g = np.asarray(gray, np.float64)
    if g.ndim == 3:
        g = g.mean(axis=2)
    h, w = (g.shape[0] // block) * block, (g.shape[1] // block) * block
    if not h or not w:
        return 0.0
    b = g[:h, :w].reshape(h // block, block, w // block, block)
    return round(float((b.std(axis=(1, 3)) < std_min).mean()), 3)


def banding_score(gray: np.ndarray, dark: int = 72, min_step: int = 2, max_step: int = 6, run_frac: float = .012) -> dict:
    """Coarse staircases in dark smooth gradients: rows (and columns) where flat runs at least `run_frac` of the
    frame long step up or down by 2-6 levels in the same direction. Returns the share of the dark area they cover."""
    g = gray.astype(np.int16); total = 0; hit = 0
    for a in (g, g.T):
        L = max(8, int(a.shape[1] * run_frac))
        for row in a[::4]:
            d = np.nonzero(np.diff(row))[0]
            edges = np.concatenate([[0], d + 1, [len(row)]])
            vals = row[edges[:-1]]; lens = np.diff(edges)
            darkmask = vals < dark; total += int(lens[darkmask].sum())
            steps = np.diff(vals)
            for k in range(1, len(vals) - 1):
                if not darkmask[k] or lens[k] < L: continue
                s1, s2 = steps[k - 1], steps[k]
                if min_step <= abs(s1) <= max_step and min_step <= abs(s2) <= max_step and np.sign(s1) == np.sign(s2):
                    hit += int(lens[k])
    return {'dark_share': round(total / (2 * g.size / 4), 3), 'banded_share': round(hit / total, 3) if total else 0.0}


# ------------------------------------------------------------------ 10. hook
def keywords(text: str) -> set[str]:
    from .util import norm_words
    return {w for w in norm_words(str(text)) if len(w) >= 4 or w.isdigit()}


def hook_problems(shots: list[dict], title: str, first_move: float | None, s: dict, fmt: str, first_frame_lines: list | None) -> list[dict]:
    out = []
    brand = [x for x in shots if x.get('type') == 'brand' and x['start'] < s['hook_seconds']]
    if brand:
        out.append(problem('hook', f'{tc(brand[0]["start"], brand[0]["end"])}: the video opens on the logo card; open on the strongest fact '
                           'and move the brand after the first payoff.', [brand[0]['start'], brand[0]['end']]))
    first_text = next((x.get('title') for x in shots if x.get('title') and x.get('type') != 'brand'), None)
    if first_text and title and not keywords(first_text) & keywords(title):
        out.append(problem('hook', f'The first on-screen text ("{first_text}") shares no word with the title; show the title\'s promise first.'))
    if fmt == 'short' and first_frame_lines is not None and not first_frame_lines:
        out.append(problem('hook', '0.0 s: the first frame has no readable text; the feed preview needs the hook on screen.', [0, 0]))
    return out


# ------------------------------------------------------------------ the check
def sections_of(d: dict, duration: float) -> list[tuple[float, float]]:
    starts = sorted({float(c['start']) for c in d.get('chapters') or [] if isinstance(c.get('start'), (int, float)) and c['start'] < duration})
    if not starts or starts[0] > 0:
        starts = [0.0] + starts
    return [(a, b) for a, b in zip(starts, starts[1:] + [duration]) if b - a > .5]


def holds_of(d: dict, shots: list[dict]) -> list[tuple[float, float]]:
    """Declared holds: the unit's `holds` ([{start, end}]) and shots the scene timeline marks with hold=true."""
    out = [(float(h['start']), float(h['end'])) for h in d.get('holds') or [] if 'start' in h and 'end' in h]
    return out + [(x['start'], x['end']) for x in shots if x.get('hold')]


def measure(video: Path, fmt: str, s: dict, *, scenes: list[dict] | None = None, unit: dict | None = None,
            voice: Path | None = None, sound_log: list | None = None) -> dict:
    """All measurements of one rendered video. Pure apart from reading the files; returns the report dict
    (with `problems`). `scenes`: the scene report's timeline; `unit`: the manifest (title, chapters, holds)."""
    unit = unit or {}; info = video_info(video); W, H, dur = info['width'], info['height'], info['duration']
    fps = float(s['sample_fps']); small = small_size(W, H)
    frames = read_frames(video, fps, small)
    problems: list[dict] = []
    rep: dict = {'format': fmt, 'video': video.name, 'width': W, 'height': H, 'duration': round(dur, 2)}

    # 1-2 motion
    curve = motion_curve(frames, fps, s['window_seconds'])
    cuts = detect_shots(frames, fps, s['cut_energy'])
    shots = shot_timeline(cuts, dur, scenes)
    holds = holds_of(unit, shots)
    still = still_runs(curve, s['still_energy'], s['max_still_seconds'], s['window_seconds'], holds, dur)
    fm = first_motion(frames, fps, s['still_energy'] * 2)
    oe = opening_energy(frames, fps, s['opening_seconds'])
    rep['motion'] = {'window': s['window_seconds'], 'curve': curve, 'still': still, 'first_motion': fm, 'opening_energy': oe,
                     'mean_energy': round(float(np.mean([p['energy'] for p in curve])) if curve else 0.0, 4)}
    for a, b in still:
        problems.append(problem('motion_still', f'{tc(a, b)}: nothing moves for {b - a:.1f} s; add a shot or a camera move.', [a, b]))
    if fm is None or fm > s['first_motion_seconds']:
        problems.append(problem('first_motion', f'0.0 s: the first motion comes at {fm if fm is not None else dur:.1f} s (at most '
                                f'{s["first_motion_seconds"]} s); start the opening already moving.', [0, fm]))
    if oe < s['opening_energy']:
        problems.append(problem('opening_motion', f'{tc(0, s["opening_seconds"])}: the opening barely moves (energy {oe:.2f}, at least '
                                f'{s["opening_energy"]}); open on a move, not a still card.', [0, s['opening_seconds']]))

    # 3 composition (one frame per shot, at 70 % of it, after the entrance settles)
    sigs, idx = shot_signatures(frames, fps, shots)
    groups = composition_groups(sigs, s['composition_distance'])
    for x, g, sg in zip(idx, groups, sigs):
        x['composition'] = g; x['signature'] = signature_list(sg)
    same = sameness(groups)
    rep['composition'] = {**same, 'groups': len(set(groups))}
    if len(groups) >= 3 and same['top_share'] > s['same_composition_share']:
        problems.append(problem('composition', f'{same["top_share"]:.0%} of the shots share one composition (at most '
                                f'{s["same_composition_share"]:.0%}); change the layout, the framing or the scale between shots.'))
    if same['longest_run'] >= s['same_composition_run']:
        a = idx[same['run_at']]['start']; b = idx[same['run_at'] + same['longest_run'] - 1]['end']
        problems.append(problem('composition', f'{tc(a, b)}: {same["longest_run"]} shots in a row look the same; break the run with a different layout.', [a, b]))

    # 4 rhythm, per section
    secs = sections_of(unit, dur) if fmt != 'short' else [(0.0, dur)]
    rows = []
    for a, b in secs:
        ln = [x['length'] for x in shots if a - .01 <= x['start'] < b]
        r = {'start': a, 'end': round(b, 2), **rhythm(ln)}; rows.append(r)
        lo, hi = s['shot_median_seconds']
        if r['shots'] >= 2 and not lo <= r['median'] <= hi:
            problems.append(problem('shot_rhythm', f'{tc(a, b)}: the median shot lasts {r["median"]:.1f} s (target {lo}–{hi} s); '
                                    + ('cut more often.' if r['median'] > hi else 'hold the shots longer.'), [a, b]))
    allr = rhythm([x['length'] for x in shots])
    if allr['shots'] >= s['monotony_min_shots'] and allr['spread'] < s['monotony_band']:
        problems.append(problem('shot_rhythm', f'Every shot lasts about {allr["median"]:.1f} s ({allr["p10"]:.1f}–{allr["p90"]:.1f} s); '
                                'mix short and long shots so the rhythm is not monotonous.'))
    rep['shots'] = {'source': 'timeline' if scenes else 'pixels', 'pixel_cuts': cuts, 'rhythm': allr, 'sections': rows, 'list': shots}

    # 5-6 variety and text load (need the scene timeline)
    if scenes:
        rep['variety'] = {k: shares([x.get(k) for x in shots if x.get(k) not in ('first', 'brand', 'end')]) for k in ('type', 'transition', 'entrance')}
        problems += variety_problems(shots, s) + text_load_problems(shots, s)

    # 7-8-11 full frames: legibility, safe areas, banding
    width = min(W, 1080 if W >= H else 540)
    scale = W / width; mmpp = mm_per_px(W, H, s['phone_inches'])
    picks = shots if len(shots) <= s['max_frames'] else [shots[int(i * len(shots) / s['max_frames'])] for i in range(s['max_frames'])]
    frames_rep = []; first_lines = None
    for n, x in enumerate([{'start': 0.0, 'length': 0.0, 'first': True}] + picks):
        at = round(x['start'] + .7 * x['length'], 2) if not x.get('first') else 0.0
        if at >= dur: at = max(0.0, dur - .1)
        gray = read_frame(video, at, width)
        lines = text_lines(gray, min_px=max(5, int(6 / scale)))
        for ln in lines:
            for k in ('x', 'y', 'w', 'h'): ln[k] = int(round(ln[k] * scale))
            ln['mm'] = round(ln['h'] * mmpp, 2)
        if x.get('first'):
            first_lines = lines; continue
        band = banding_score(gray); flat = flat_share(gray)
        row = {'flat': flat, 'at': at, 'lines': len(lines), 'smallest_mm': min((ln['mm'] for ln in lines), default=None),
               'lowest_contrast': min((ln['contrast'] for ln in lines), default=None), 'banding': band}
        small_ = [ln for ln in lines if ln['mm'] < s['min_text_mm']]
        faint = [ln for ln in lines if ln['contrast'] < s['min_contrast']]
        if small_:
            problems.append(problem('legibility', f'{tc(at)}: text {min(ln["mm"] for ln in small_):.1f} mm tall on a {s["phone_inches"]:g}-inch '
                                    f'phone (at least {s["min_text_mm"]} mm); make it bigger or drop it.', [at, at]))
        if faint:
            problems.append(problem('legibility', f'{tc(at)}: text with contrast {min(ln["contrast"] for ln in faint):.1f}:1 over its '
                                    f'background (at least {s["min_contrast"]}:1); darken the background or brighten the text.', [at, at]))
        if fmt == 'short':
            hits = safe_area_hits(lines, W, H, s['safe_areas'])
            row['safe_area'] = sorted({h[0] for h in hits})
            _, top, _, bottom = safe_box(gray.shape[1], gray.shape[0], s['safe_areas'])
            row['content_height'] = content_height(gray, top, bottom)
            if hits:
                problems.append(problem('safe_area', f'{tc(at)}: text under the platform\'s {", ".join(row["safe_area"])} area; '
                                        'move it inside the safe area.', [at, at]))
        if band['dark_share'] > .1 and band['banded_share'] > s['banding_share']:
            problems.append(problem('banding', f'{tc(at)}: banding in a dark gradient ({band["banded_share"]:.0%} of the dark area); '
                                    'add grain or a lighter gradient.', [at, at]))
        if flat > s['flat_share']:
            problems.append(problem('flat', f'{tc(at)}: {flat:.0%} of the frame is flat, untextured colour (at most '
                                    f'{s["flat_share"]:.0%}); a backdrop set with grain (video.look) keeps it alive.', [at, at]))
        frames_rep.append(row)
    rep['frames'] = frames_rep
    if fmt == 'short':  # the content spans the safe area; a loop ending comes back to frame 0
        hs = sorted(r['content_height'] for r in frames_rep if r.get('content_height') is not None)
        med = hs[len(hs) // 2] if hs else None
        rep['safe_area'] = {'content_height_median': med, 'content_height_min': hs[0] if hs else None}
        if med is not None and med < s['min_content_height']:
            problems.append(problem('safe_area', f'The content spans {med:.0%} of the safe area\'s height in a typical frame (at least '
                                    f'{s["min_content_height"]:.0%}); fill the vertical frame.'))
        if scenes and scenes[-1].get('entrance') == 'loop' and dur > .2:
            diff = loop_difference(read_frame(video, 0.0, width), read_frame(video, max(dur - 1 / 30, 0), width))
            rep['loop'] = {'difference': diff, 'tolerance': s['loop_tolerance']}
            if diff > s['loop_tolerance']:
                problems.append(problem('loop', f'{tc(dur)}: the last frame differs from the first by {diff:.1%} (at most '
                                        f'{s["loop_tolerance"]:.0%}); end on the opening shot so the Short loops.', [dur, dur]))
    rep['legibility'] = {'mm_per_px': round(mmpp, 4), 'first_frame_lines': len(first_lines or []),
                         'smallest_mm': min((r['smallest_mm'] for r in frames_rep if r['smallest_mm'] is not None), default=None),
                         'lowest_contrast': min((r['lowest_contrast'] for r in frames_rep if r['lowest_contrast'] is not None), default=None)}

    # 9 audio
    aud: dict = {}
    try:
        lufs, tp = loudness(video)
        aud.update(lufs=round(lufs, 2), true_peak=round(tp, 2))
        if abs(lufs - s['target_lufs']) > s['lufs_tolerance']:
            problems.append(problem('audio', f'The mix is at {lufs:.1f} LUFS (target {s["target_lufs"]} ± {s["lufs_tolerance"]}); render again to master it.'))
        if tp > s['max_true_peak']:
            problems.append(problem('audio', f'The true peak is {tp:.1f} dBTP (at most {s["max_true_peak"]}); render again to master it.'))
    except (IndexError, ValueError, KeyError):
        aud['lufs'] = None
    sr = 16000; mix = read_audio(video, sr)
    if len(mix):
        quiet = silences(mix, sr, s['silence_db'], s['max_silence_seconds'], holds)
        aud['silences'] = quiet
        for a, b in quiet:
            problems.append(problem('audio', f'{tc(a, b)}: {b - a:.1f} s of silence; declare it as a hold or fill it.', [a, b]))
        if voice and Path(voice).is_file():
            ratios = voice_music_ratio(mix, read_audio(voice, sr), sr, sections_of(unit, dur) if fmt != 'short' else [(0.0, dur)])
            aud['voice_music'] = ratios
            for r in ratios:
                if r['ratio_db'] < s['min_voice_music_db']:
                    problems.append(problem('audio', f'{tc(r["start"], r["end"])}: the voice is only {r["ratio_db"]:.1f} dB over the music and '
                                            f'effects (at least {s["min_voice_music_db"]} dB); lower the music.', [r['start'], r['end']]))
    if sound_log is not None:
        rpt = effect_repetition(sound_log); aud['effects'] = rpt
        if rpt['longest_run'] >= s['sfx_max_run']:
            problems.append(problem('audio', f'{tc(rpt["run_at"] or 0)}: the effect "{rpt["run_sound"]}" plays {rpt["longest_run"]} times in a row; vary it.',
                                    [rpt['run_at'], rpt['run_at']]))
        if rpt['effects'] >= 8 and rpt['shares']:
            top = max(rpt['shares'], key=rpt['shares'].get)
            if rpt['shares'][top] > s['sfx_max_share']:
                problems.append(problem('audio', f'The effect "{top}" is {rpt["shares"][top]:.0%} of all effects (at most {s["sfx_max_share"]:.0%}); vary it.'))
    rep['audio'] = aud

    # 10 hook
    problems += hook_problems(shots, unit.get('title') or '', fm, s, fmt, first_lines)

    rep['problems'] = problems
    rep['ok'] = not problems
    return rep


def unit_paths(unit: Path) -> dict:
    unit = Path(unit).resolve(); d = read(unit); folder = unit.parent
    video = folder / (d.get('outputs') or {}).get('video', '_')
    return {'unit': unit, 'data': d, 'folder': folder, 'video': video, 'scene_report': folder / 'video' / 'scene-report.json',
            'sound_log': folder / 'video' / 'project' / 'sound-log.json', 'voice': folder / 'audio' / 'final.wav',
            'report': folder / 'video' / 'edit-report.json', 'html': folder / 'video' / 'edit-report.html'}


def run(unit: Path, report_only: bool = False, override: dict | None = None, against: str | None = None) -> dict:
    """`nr check-edit <unit>`: measure the unit's rendered MP4, write edit-report.json and edit-report.html.
    `report_only` (--report): measure and write, never fail. `against` (--against): a reference profile (#196) to
    compare the render with, per measurement (reported, never fails)."""
    p = unit_paths(unit); d = p['data']; fmt = 'short' if d.get('format') == 'short' else 'episode'
    if not p['video'].is_file():
        return {'ok': False, 'problems': [problem('missing', f'No rendered video at {p["video"]}; run "newsreel render" first.')]}
    s = settings(fmt, override)
    sr = read(p['scene_report']) if p['scene_report'].is_file() else {}
    scenes = sr.get('timeline') or None
    look_contrast = (sr.get('look') or {}).get('contrast') or []
    log = read(p['sound_log']) if p['sound_log'].is_file() else None
    rep = measure(p['video'], fmt, s, scenes=scenes, unit=d, voice=p['voice'] if p['voice'].is_file() else None, sound_log=log)
    for x in look_contrast:  # the look's sets and materials with the channel's colours (newsreel/look.py)
        rep['problems'].append(problem('legibility', f'{x["what"]}: its {x["text"]} has {x["ratio"]}:1 contrast (WCAG AA '
                                       f'wants {x["need"]}:1); change the style or the colours.'))
        rep['ok'] = False
    rep['settings'] = {k: v for k, v in s.items() if k not in ('episode', 'short')}
    if against:
        from . import reference_profile
        rep['against'] = reference_profile.against(rep, p['video'], against, s)
    write(p['report'], rep)
    p['html'].write_text(html_report(rep, p['video'], sound_log=log), encoding='utf-8')
    out = {'ok': report_only or rep['ok'], 'measured_ok': rep['ok'], 'report': str(p['report']), 'html': str(p['html']),
           'problems': rep['problems'], 'summary': summary(rep)}
    if against:
        out['against'] = rep['against']
    return out


def summary(rep: dict) -> dict:
    return {'shots': rep['shots']['rhythm'].get('shots'), 'median_shot': rep['shots']['rhythm'].get('median'),
            'mean_motion': rep['motion']['mean_energy'], 'first_motion': rep['motion']['first_motion'],
            'top_composition_share': rep['composition']['top_share'], 'longest_same_run': rep['composition']['longest_run'],
            'smallest_text_mm': rep['legibility']['smallest_mm'], 'lufs': rep['audio'].get('lufs'),
            **({'content_height': rep['safe_area']['content_height_median']} if rep.get('safe_area') else {}),
            **({'loop_difference': rep['loop']['difference']} if rep.get('loop') else {})}


# ------------------------------------------------------------------ HTML timeline
def html_report(rep: dict, video: Path | None = None, sound_log: list | None = None, heading: str = 'Edit report') -> str:
    """One self-contained page: shot thumbnails on a time axis, the motion curve, cuts, sounds and the problems.
    Without `video` the shots are drawn as blank boxes (a reference profile stores no frames)."""
    dur = max(rep['duration'], .1); W = 1200; px = W / dur
    curve = rep['motion']['curve']; top = max([p['energy'] for p in curve] + [1.0])
    pts = ' '.join(f'{p["t"] * px:.1f},{100 - 96 * p["energy"] / top:.1f}' for p in curve)
    thr = 100 - 96 * rep['settings']['still_energy'] / top if 'settings' in rep else None
    shots = rep['shots']['list']
    thumbs = ''
    for x in shots:
        uri = thumbnail(video, x['start'] + .7 * x['length'], 160) if video else ''
        label = escape(f'{x["start"]:.1f}s {x.get("type") or x.get("mode") or ""} · c{x.get("composition", "")}')
        img = f'<img src="{escape(uri)}" alt="">' if uri.startswith('data:image/jpeg;base64,') else '<div class="ph"></div>'
        thumbs += f'<figure style="left:{x["start"] * px:.1f}px;width:{max(x["length"] * px - 2, 6):.1f}px">{img}<figcaption>{label}</figcaption></figure>'
    marks = ''.join(f'<line x1="{c * px:.1f}" x2="{c * px:.1f}" y1="0" y2="100" class="cut"/>' for c in rep['shots']['pixel_cuts'])
    marks += ''.join(f'<rect x="{a * px:.1f}" y="0" width="{(b - a) * px:.1f}" height="100" class="still"/>' for a, b in rep['motion']['still'])
    sounds = ''.join(f'<circle cx="{float(e.get("at") or 0) * px:.1f}" cy="8" r="3"><title>{escape(str(e.get("sound")))} {e.get("at")}</title></circle>'
                     for e in (sound_log or []))
    probs = ''.join(f'<li><b>{escape(p["code"])}</b> {escape(p["message"])}</li>' for p in rep['problems']) or '<li>No problems.</li>'
    summ = ''.join(f'<dt>{escape(k)}</dt><dd>{escape(str(v))}</dd>' for k, v in summary(rep).items())
    th = f'<line x1="0" x2="{W}" y1="{thr:.1f}" y2="{thr:.1f}" class="thr"/>' if thr is not None else ''
    extra = ''
    if rep.get('modes'):
        extra += '<h2>Visual modes (share of time)</h2><dl>' + ''.join(
            f'<dt>{escape(k)}</dt><dd>{v:.0%}</dd>' for k, v in rep['modes'].items()) + '</dl>'
    if rep.get('sections'):
        extra += '<h2>Shot length per section</h2><dl>' + ''.join(
            f'<dt>{escape(r["name"])} ({r["start"]:g}–{r["end"]:g} s)</dt><dd>{r.get("shots", 0)} shots, median {r.get("median", "–")} s</dd>'
            for r in rep['sections']) + '</dl>'
    if rep.get('against'):
        from .reference_profile import against_html
        extra += against_html(rep['against'])
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{escape(heading)}: {escape(rep['video'])}</title><style>
body{{font:14px/1.4 system-ui,sans-serif;margin:24px;background:#0d1024;color:#e8ecff}}h1{{font-size:20px}}
.tl{{position:relative;width:{W}px;height:130px;margin:8px 0}}figure{{position:absolute;top:0;margin:0;overflow:hidden;border-left:1px solid #556}}
figure img,.ph{{height:90px;display:block;background:#223}}figcaption{{font-size:11px;white-space:nowrap;color:#aab}}
svg{{background:#151a3a;display:block}}.cut{{stroke:#ffb347;stroke-width:1}}.still{{fill:rgba(255,80,80,.3)}}.thr{{stroke:#f55;stroke-dasharray:4}}
polyline{{fill:none;stroke:#55ceed;stroke-width:1.5}}circle{{fill:#ff7ad9}}dl{{display:grid;grid-template-columns:max-content auto;gap:2px 16px}}
.ok{{color:#7f7}}.bad{{color:#f77}}td,th{{padding:2px 10px;text-align:left}}</style></head><body>
<h1>{escape(heading)}: {escape(rep['video'])} <span class="{'ok' if rep['ok'] else 'bad'}">{'pass' if rep['ok'] else f"{len(rep['problems'])} problem(s)"}</span></h1>
<dl>{summ}</dl><h2>Shots</h2><div class="tl">{thumbs}</div>
<h2>Motion (orange: cuts, red: still runs, pink: sounds)</h2>
<svg width="{W}" height="100" viewBox="0 0 {W} 100">{marks}{th}<polyline points="{pts}"/>{sounds}</svg>
{extra}<h2>Problems</h2><ul>{probs}</ul></body></html>"""
