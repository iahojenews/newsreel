"""Sound made on this computer: music beds and effects, royalty-free because they are generated here from nothing but
numbers (an owner's own files in `brand/sfx/<family>/` or `brand.music` are theirs to license).

Music (#21, #190). Each mood has a key, a tempo and a chord progression. `bed()` is a 64-second loop of it (the
preview and the file `brand/music/<mood>.wav`); for an edition `score()` plays the same progression in sections
(`intro`, `drive`, `calm`, `lift`, `outro`) chosen from the edit: the hook drives, a story change lifts on the
nearest bar line with a sting on the word, explanation sits calm and lower, a reveal drops the music to near silence
for the last 0.4-1.0 s before it, and the last bar is a real ending instead of a fade on a loop. The beat grid of
each mood is written next to its bed (`brand/music/<mood>.json`) so hard cuts and bursts can be snapped to a beat
when that moves them by less than 80 ms.

Effects (#190). Families `whoosh` (fast/slow, left/right), `impact` (soft, hard), `riser` (0.5, 1, 2 s), `tick`,
`pop` (small, medium, large), `type`, `paper`, `glitch`, `shimmer` and `sub-drop`, each built from 2-3 layers
(body, texture, transient) with small variations seeded per use (pitch within two semitones, length, layer balance),
so no two hits are the same waveform. The effects bus is stereo: an effect is panned by where the thing that moved
sits on screen, a whoosh travels in its direction, and every effect gets a short room reverb send. Sound follows
motion: `motion()` is what a motion primitive or camera move calls; a hard cut plays nothing.

`sound-log.json` (in the HyperFrames project) is a list, one entry per sound, always with `at` (seconds) and `sound`
(the name). Effects (`kind: "sfx"`) also carry `family`, `variant`, `waveform` (an id of the exact samples: two
entries with the same id sound identical), `cause`, `scene`, `pan` and `gain` (and `transition`, the kind, on a scene
change's effect); one entry per scene change (`kind: "transition"`, `sound` null) names its kind; music events (`kind: "music"`: a
section change or a sting) and ducks (`kind: "duck"`) carry `cause` too. Count repetition by `waveform`.

Settings (`brand`):

    music          path of the bed (brand/music/<mood>.wav or the owner's own file); empty = no music
    music_gain     0 to 1 (default 0.18 for an episode, 0.5 for a Short)
    sfx_gain       0 to 1 (default 0.17; 0 turns the effects off)
    sfx_reverb     0 to 1, the room send of the effects (default 0.16)
    sfx_width      0 to 1, how far effects pan with the picture (default 0.7)
    music_sections true/false: sections, stings and the ending follow the edit (default true; false loops the bed)
    sfx_max_repeat how many times one effect waveform may play in an edition (default 3)
"""
from __future__ import annotations

import hashlib
import json
import math
import subprocess
import wave
from pathlib import Path

import numpy as np

SR = 48000
MOODS = {  # key -> (label, bpm, root midi note, progression of chord roots in semitones, minor?, pulse?)
    'calm': ('Calm', 72, 57, (0, -4, 5, 3), False, False),
    'tech': ('Tech pulse', 112, 50, (0, 3, -2, 5), True, True),
    'warm': ('Warm', 88, 53, (0, 5, -3, 7), False, True),
    'focus': ('Focus', 96, 55, (0, -5, -2, 3), True, False),
    'bright': ('Bright', 120, 60, (0, 7, 9, 5), False, True),
}
SECTIONS = ('intro', 'drive', 'calm', 'lift', 'outro')
SECTION_DB = dict(intro=-2.0, drive=0.0, calm=-6.0, lift=2.0, outro=0.0)  # gain automation by section, over music_gain
HOOK = 8.0  # seconds of the opening the music drives under
SNAP = .08  # a cut moves to the beat only when that shifts it by less than this (never further from its word)
DUCK_DB = -24.0  # the music before a reveal: near silence


def _hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def _lowpass(x, k):
    c = np.cumsum(np.insert(x, 0, 0.0))
    y = (c[k:] - c[:-k]) / k
    return np.concatenate([y, np.zeros(len(x) - len(y))])


def seed_of(*parts) -> int:
    """A stable seed from any values (Python's hash() changes between runs)."""
    return int.from_bytes(hashlib.sha256('|'.join(map(str, parts)).encode()).digest()[:8], 'big')


# ---------------- music ----------------
def grid(mood: str) -> dict:
    """The beat grid of a mood's bed: tempo, beat and bar length (the bed starts on a downbeat at 0)."""
    _label, bpm, _root, prog, _minor, _pulse = MOODS[mood]
    beat = 60 / bpm
    return dict(mood=mood, bpm=bpm, beat=round(beat, 6), bar=round(4 * beat, 6), beats_per_bar=4, offset=0.0,
                progression=list(prog), sections=list(SECTIONS))


def beats(g: dict, duration: float) -> np.ndarray:
    return np.arange(g.get('offset', 0.0), duration + g['beat'], g['beat'])


def snap(t: float, g: dict | None, tol: float = SNAP) -> float:
    """t moved to the nearest beat of the grid when that is closer than tol, else t as it is."""
    if not g or t <= 0:
        return t
    k = round((t - g.get('offset', 0.0)) / g['beat'])
    b = g.get('offset', 0.0) + k * g['beat']
    return round(b, 3) if abs(b - t) < tol else t


def snap_cuts(scenes: list, g: dict | None, tol: float = SNAP) -> int:
    """Story-change cuts, hard cuts and burst accents land on the music's beat when that moves them by less than tol; a cut never
    goes past its scene's first word nor before the previous scene. Returns how many moved."""
    if not g:
        return 0
    moved = 0
    for i, s in enumerate(scenes):
        if i and (s.get('cut') or s.get('transition') == 'cut'):  # a story change or a hard cut
            lo = scenes[i - 1]['t'] + .3
            hi = min(s['marks']) if s.get('marks') else s['t'] + tol
            t = snap(s['t'], g, tol)
            if t != s['t'] and lo <= t <= hi + 1e-9:
                s['t'] = t; moved += 1
        if s.get('beat_marks'):
            new = [snap(b, g, tol) for b in s['beat_marks']]
            moved += sum(a != b for a, b in zip(new, s['beat_marks'])); s['beat_marks'] = sorted(new)
    return moved


def _pads(n, bar, base, third, section, rng):
    tt = np.arange(n) / SR; out = np.zeros(n)
    env = np.minimum(1, tt / (1.2 if section in ('intro', 'calm') else .6)) * np.minimum(1, (bar - tt) / .6).clip(0)
    voices = ((0, .5), (third, .32), (7, .32)) + (((12, .18),) if section != 'calm' else ()) + (((19, .1),) if section == 'lift' else ())
    for semi, g in voices:
        f = _hz(base + semi)
        for det in (-0.12, 0.12):  # two slightly detuned voices: a soft chorus
            out += g * env * np.sin(2 * np.pi * f * (1 + det / 100) * tt + det + rng.uniform(0, .2))
    if section != 'intro':
        out += .35 * env * np.sin(2 * np.pi * _hz(base - 12) * tt)
    return out


def _drums(n, bpm, pulse, section, bar_no):
    out = np.zeros(n); beat = 60 / bpm
    kicks = pulse and section in ('drive', 'lift')
    hats = section in ('drive', 'lift')
    for k in range(4):
        a = int(k * beat * SR)
        if a >= n:
            break
        if kicks:
            m = min(int(.18 * SR), n - a); tt = np.arange(m) / SR
            out[a:a + m] += .22 * np.sin(2 * np.pi * (110 * np.exp(-tt * 18) + 45) * tt) * np.exp(-tt * 14)
        for h in ((a + int(beat / 2 * SR),) if section == 'drive' else (a + int(beat / 4 * SR), a + int(3 * beat / 4 * SR))) if hats else ():
            hm = min(int(.05 * SR), n - h)
            if hm > 0:
                rng = np.random.default_rng(bar_no * 4 + k)
                out[h:h + hm] += .03 * rng.standard_normal(hm) * np.exp(-np.arange(hm) / SR * 90)
    return out


def _ending(n, base, third):
    """The final chord: rung once on the bar line and left to ring out (a real ending, not a loop cut short)."""
    tt = np.arange(n) / SR; out = np.zeros(n)
    env = np.minimum(1, tt / .03) * np.exp(-tt * 1.4)
    for semi, g in ((0, .55), (third, .3), (7, .32), (12, .2), (-12, .4)):
        out += g * env * np.sin(2 * np.pi * _hz(base + semi) * tt)
    return out


def _render(mood: str, plan: list, seconds: float) -> np.ndarray:
    """Mono music of `seconds` from a plan of bar sections (one per bar, from the downbeat at 0)."""
    _label, bpm, root, prog, minor, pulse = MOODS[mood]
    n = int(seconds * SR); out = np.zeros(n); bar = 4 * 60 / bpm; third = 3 if minor else 4
    for b, section in enumerate(plan):
        a = int(b * bar * SR)
        if a >= n:
            break
        base = root + (prog[0] if section == 'outro' else prog[b % len(prog)])
        if section == 'outro':
            out[a:] += _ending(n - a, base, third); break
        z = min(int((b + 1) * bar * SR), n)
        rng = np.random.default_rng(seed_of(mood, b))
        out[a:z] += _lowpass(_pads(z - a, bar, base, third, section, rng), 40 if section == 'intro' else 24) * .25
        out[a:z] += _drums(z - a, bpm, pulse, section, b)
    return out


def _stereo(out):
    width = _lowpass(np.roll(out, int(0.011 * SR)), 4)
    return np.stack([out * .9 + width * .1, out * .9 - width * .1], axis=1)


def bed(mood: str, seconds: float = 64.0) -> np.ndarray:
    """A stereo loop (n, 2) in -1..1 for a mood."""
    bpm = MOODS[mood][1]
    out = _render(mood, ['drive'] * (int(seconds / (240 / bpm)) + 1), seconds)
    fade = int(0.05 * SR)  # no click where the loop meets itself
    out[:fade] *= np.linspace(0, 1, fade); out[-fade:] *= np.linspace(1, 0, fade)
    out /= max(np.abs(out).max(), 1e-9)
    return _stereo(out) * .8


def write_bed(mood: str, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'{mood}.wav'
    if not (folder / f'{mood}.json').exists():
        (folder / f'{mood}.json').write_text(json.dumps(grid(mood), indent=2), encoding='utf-8')
    if path.exists():
        return path
    x = (np.clip(bed(mood), -1, 1) * 32767).astype('<i2')
    with wave.open(str(path), 'wb') as f:
        f.setnchannels(2); f.setsampwidth(2); f.setframerate(SR); f.writeframes(x.tobytes())
    return path


def mood_of(music: Path | None) -> str | None:
    """The newsreel mood a bed file is (brand/music/<mood>.wav), or None for the owner's own music."""
    return music.stem if music is not None and music.stem in MOODS and music.parent.name == 'music' else None


def grid_of(music: Path | None) -> dict | None:
    """The beat grid of the music: newsreel's own beds, or `<file>.json` next to the owner's file (bpm, offset)."""
    if music is None:
        return None
    if mood_of(music):
        return grid(mood_of(music))
    side = music.with_suffix('.json')
    if side.exists():
        g = json.loads(side.read_text(encoding='utf-8'))
        if g.get('bpm'):
            beat = 60 / float(g['bpm']); bpb = int(g.get('beats_per_bar', 4))
            return dict(bpm=float(g['bpm']), beat=beat, bar=bpb * beat, beats_per_bar=bpb, offset=float(g.get('offset', 0)))
    return None


def loop_end(speech: float, g: dict | None, least: float = .5, most: float = 2.6, plain: float = .8) -> float:
    """Where a Short that loops ends: on the first strong beat (a bar line or a half bar of the music's grid) at least
    `least` after the last word, so the replay starts the intro on the grid; `speech + plain` without a grid. Never
    more than `most` after the last word (the length of the end card it replaces)."""
    if not g:
        return round(speech + plain, 3)
    step = g['bar'] / 2 if g['bar'] > most - least else g['bar']
    off = g.get('offset', 0.0)
    k = math.ceil((speech + least - off) / step - 1e-9)
    return round(off + k * step, 3)


def arrange(duration: float, bar: float, changes=(), bursts=(), reveals=(), hook: float = HOOK, loop: bool = False) -> tuple[list, list]:
    """The section of every bar and the list of section changes (at a bar line, with their cause).

    The opening bar is the intro, the hook drives, a story change lifts from the nearest bar line and drives the next
    bar, a bar with a burst or a reveal drives, explanation is calm, and the music ends on the last bar line that
    leaves it at least 1.5 s to ring out. A Short that loops (`loop`) ends on the intro's chord with at least 0.8 s to
    ring, and the replay starts the intro on the next bar line."""
    nb = max(1, math.ceil(duration / bar))
    plan = ['calm'] * nb; cause = ['explanation'] * nb
    for b in range(nb):
        if b * bar < hook:
            plan[b], cause[b] = 'drive', 'hook'
    for t in list(bursts) + list(reveals):
        b = min(int(t / bar), nb - 1)
        if plan[b] == 'calm':
            plan[b], cause[b] = 'drive', 'burst'
    for t in changes:
        b = min(max(1, round(t / bar)), nb - 1)
        plan[b], cause[b] = 'lift', 'story change'
        if b + 1 < nb and plan[b + 1] == 'calm':
            plan[b + 1], cause[b + 1] = 'drive', 'story change'
    plan[0], cause[0] = 'intro', 'opening'
    last = int((duration - (.8 if loop else 1.5)) / bar)
    if 0 < last < nb:
        plan[last:], cause[last:] = ['outro'] * (nb - last), ['ending'] * (nb - last)
    out = [dict(at=round(b * bar, 3), section=s, cause=c) for b, (s, c) in enumerate(zip(plan, cause)) if not b or s != plan[b - 1]]
    return plan, out


def sting(mood: str, seed: int = 0) -> np.ndarray:
    """1.6 s in the bed's key for a story change: a chord stab, a low body and a bright tail."""
    _label, _bpm, root, prog, minor, _pulse = MOODS[mood]
    rng = np.random.default_rng(seed); n = int(1.6 * SR); tt = np.arange(n) / SR
    base = root + prog[rng.integers(len(prog))]; third = 3 if minor else 4
    env = np.minimum(1, tt / .008) * np.exp(-tt * 2.6)
    x = sum(g * env * np.sin(2 * np.pi * _hz(base + s) * tt) for s, g in ((0, .5), (third, .3), (7, .35), (12, .3), (24, .08)))
    x = x + .5 * np.sin(2 * np.pi * (_hz(base - 12) * (1 + .5 * np.exp(-tt * 30))) * tt) * np.exp(-tt * 5)
    return x / max(np.abs(x).max(), 1e-9)


def _envelope(duration: float, points: list, rate: int = 200) -> np.ndarray:
    """Gain in dB at control rate from (start, end, dB) windows with 40 ms ramps; 0 dB elsewhere."""
    m = int(duration * rate) + 2; db = np.zeros(m)
    for a, b, v in points:
        i, j = int(a * rate), int(b * rate)
        db[max(i, 0):max(j, 0)] = np.minimum(db[max(i, 0):max(j, 0)], v) if v < 0 else v
    k = max(1, int(.04 * rate))
    return np.convolve(db, np.ones(k) / k, 'same')


def _load(path: Path, seconds: float) -> np.ndarray:
    """The owner's music as stereo float at 48 kHz, looped to `seconds` (any format FFmpeg reads)."""
    from .util import tool
    raw = subprocess.run([tool('ffmpeg'), '-v', 'error', '-i', str(path), '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-'],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, dtype='<f4').reshape(-1, 2)
    n = int(seconds * SR)
    return np.tile(x, (n // max(len(x), 1) + 1, 1))[:n] if len(x) else np.zeros((n, 2), 'f4')


def score(music: Path, duration: float, changes=(), bursts=(), reveals=(), gain: float = .18, sections: bool = True,
          loop: bool = False):
    """The music of an edition (stereo float32) and its log: sections, stings and reveal ducks.

    newsreel's beds are played in sections that follow the edit; the owner's file is looped with the same gain
    automation (sections only when a beat grid sits next to it, never a sting: its key is unknown). `loop`: a Short
    that loops, whose last chord is the intro's (see arrange)."""
    mood = mood_of(music); g = grid_of(music); log = []
    if not sections:
        x = bed(mood, duration) if mood else _load(music, duration); changes = bursts = reveals = (); plan = None
    elif mood:
        plan, marks = arrange(duration, g['bar'], changes, bursts, reveals, loop=loop)
        x = _stereo(_render(mood, plan, duration)); x /= max(np.abs(x).max(), 1e-9); x *= .8
        log += [dict(at=m['at'], sound=f'music:{m["section"]}', kind='music', section=m['section'], cause=m['cause']) for m in marks]
    else:
        x = _load(music, duration); plan = None
        if g:
            plan, marks = arrange(duration, g['bar'], changes, bursts, reveals, loop=loop)
            log += [dict(at=m['at'], sound=f'music:{m["section"]}', kind='music', section=m['section'], cause=m['cause']) for m in marks]
    x = np.asarray(x, dtype='f4')
    windows = []
    if plan:
        bar = g['bar']
        windows += [(b * bar, (b + 1) * bar, SECTION_DB[s]) for b, s in enumerate(plan) if SECTION_DB[s]]
    for r in reveals:
        d = float(np.clip(r - max([c for c in changes if c < r] + [0]) - .5, .4, 1.0))
        windows.append((r - d, r, DUCK_DB))
        log.append(dict(at=round(r - d, 3), sound='duck', kind='duck', until=round(r, 3), db=DUCK_DB, cause='reveal'))
    env = 10 ** (_envelope(duration, windows) / 20)
    env = np.interp(np.arange(len(x)) / SR, np.arange(len(env)) / 200, env).astype('f4')
    x *= env[:, None]
    if mood and sections:
        for k, c in enumerate(changes):
            s = sting(mood, seed_of(mood, 'sting', k, round(c, 2))) * .55
            a = int(c * SR); m = min(len(s), len(x) - a)
            if m > 0:
                x[a:a + m] += _stereo(s[:m]).astype('f4')
                log.append(dict(at=round(c, 3), sound='sting', kind='music', cause='story change'))
    fade = int(min(1.5, duration / 4) * SR) if not (mood and sections) else int(.3 * SR)
    x[-fade:] *= np.linspace(1, 0, fade, dtype='f4')[:, None]
    return x * gain, log


# ---------------- effects ----------------
FAMILIES = {
    'whoosh': ('fast-left', 'fast-right', 'slow-left', 'slow-right'),
    'impact': ('soft', 'hard'),
    'riser': ('0.5', '1', '2'),
    'tick': ('',), 'pop': ('small', 'medium', 'large'), 'type': ('',), 'paper': ('',), 'glitch': ('',), 'shimmer': ('',),
    'sub-drop': ('',),
}
# what each motion primitive or transition sounds like (None: silent on purpose)
MOTION = {'arrive': ('pop', None), 'grow': ('pop', None), 'drop': ('impact', 'soft'), 'emphasize': ('tick', ''),
          'reveal': ('shimmer', ''), 'type-on': ('type', ''), 'unfold': ('paper', ''), 'assemble': ('tick', ''),
          'interrupt': ('glitch', ''), 'whip': ('whoosh', 'fast'), 'leave': None, 'cascade': None, 'hold': None,
          'push': None, 'pull': None, 'pan': None, 'orbit': None, 'rack': None}
TRANSITION = {'cut': None, 'dissolve': None, 'push': ('whoosh', 'slow'), 'wipe': ('whoosh', 'fast-right'),
              'wipe-back': ('whoosh', 'fast-left'), 'iris': ('whoosh', 'slow'), 'whip': ('whoosh', 'fast'),
              # the camera's moves between two scenes of a story (newsreel/camera.py); a focus pull is quiet
              'pan': ('whoosh', 'slow'), 'pull': ('whoosh', 'slow'), 'orbit': ('whoosh', 'slow'), 'rack': None,
              # the kinds of newsreel/transitions.py: each its own sound, a hard cut none
              'move': ('whoosh', 'slow'), 'match': ('shimmer', ''), 'morph': ('paper', ''), 'wipe-by-object': ('whoosh', 'fast'),
              'chapter': ('sub-drop', ''), 'inset': ('pop', 'small'), 'step': None}  # a diagram's next step: what changes moves, quietly
# the scene modules still name a sound per scene kind for the marks they animate (until their scenes call motion());
# these are the v2 families those names play
LEGACY = {'pass': ('whoosh', 'slow'), 'rise': ('shimmer', ''), 'thud': ('impact', 'soft'), 'drop': ('sub-drop', ''),
          'click': ('tick', ''), 'flip': ('paper', ''), 'chime': ('shimmer', ''), 'crack': ('glitch', ''), 'pop': ('pop', 'medium')}
KIND = {'terminal': ('type', ''), 'search': ('type', ''), 'chat': ('pop', 'small'), 'alert': ('glitch', '')}

CUES: list = []  # cues motion primitives register while the stage is built (cleared with scenes.USED)


def motion(primitive: str, at: float, x: float | None = None, size: float | None = None, direction: str | None = None,
           frame_w: float = 1920, cause: str = '') -> None:
    """What a motion primitive or camera move calls: the sound follows what moved, where it is, how big it is."""
    m = MOTION.get(primitive)
    if not m:
        return
    fam, var = m
    if fam == 'pop' and var is None:
        var = 'small' if (size or 300) < 200 else 'medium' if (size or 300) < 520 else 'large'
    if fam == 'whoosh' and var in ('fast', 'slow'):
        var = f'{var}-{"left" if direction == "left" else "right"}'
    CUES.append(dict(at=round(at, 3), family=fam, variant=var, pan=None if x is None else float(np.clip(x / frame_w * 2 - 1, -1, 1)),
                     cause=cause or primitive))


def _env(n, d): return np.exp(-np.arange(n) / SR * d)
def _n(L): return max(int(round(L * SR)), 16)
def _sweep(a, b, L, d=0.0):
    n = _n(L); f = np.geomspace(max(a, 1), max(b, 1), n); return np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, d)
def _noise(rng, L, k=8):
    n = _n(L); x = rng.standard_normal(n); return np.convolve(x, np.ones(k) / k, 'same') if k > 1 else x
def _high(x, k=6): return x - np.convolve(x, np.ones(k) / k, 'same')
def _click(rng, L=.012, f=3200):
    n = _n(L); t = np.arange(n) / SR; return (np.sin(2 * np.pi * f * t) * .6 + rng.standard_normal(n) * .4) * _env(n, 1 / L * 4)
def _add(*xs):
    o = np.zeros(max(len(x) for x in xs))
    for x in xs:
        o[:len(x)] += x
    return o
def _shape(n, peak=.7):
    """An asymmetric swell: up to the peak, then away (a whoosh passing by)."""
    p = max(1, int(n * peak)); return np.concatenate([np.linspace(0, 1, p) ** 2, np.linspace(1, 0, n - p) ** 1.5])


def _synth(fam: str, var: str, rng, p: float, L: float, mix: tuple) -> np.ndarray:
    b, t, h = mix  # body, texture, transient balance
    if fam == 'whoosh':
        fast = var.startswith('fast'); n = _n((.3 if fast else .62) * L)
        body = _noise(rng, n / SR, 24) * _shape(n, .68 if fast else .6) * 2.4
        tex = _high(_noise(rng, n / SR, 2)) * _shape(n, .75) * .5
        return _add(body * b, tex * t, np.concatenate([np.zeros(int(n * .66)), _click(rng, .01, 1800 * p) * .2]) * h)
    if fam == 'impact':
        hard = var == 'hard'
        body = _sweep(140 * p, 42 * p, (.55 if hard else .35) * L, 7 if hard else 11)
        tex = _noise(rng, .18 * L, 10) * _env(_n(.18 * L), 26) * (.7 if hard else .4)
        return _add(body * b, tex * t, _click(rng, .014, 2400 * p) * (.8 if hard else .35) * h)
    if fam == 'riser':
        L2 = float(var) * L; n = _n(L2); up = np.linspace(0, 1, n) ** 2.2
        body = _sweep(180 * p, 760 * p, L2) * up * .55
        tex = _high(_noise(rng, L2, 3)) * np.linspace(0, 1, n) ** 3 * .6
        return _add(body * b, tex * t)
    if fam == 'tick':
        return _add(_click(rng, .01, 2600 * p) * h, _sweep(900 * p, 880 * p, .05 * L, 70) * .4 * b)
    if fam == 'pop':
        k = {'small': 1.35, 'medium': 1.0, 'large': .72}[var]
        body = _sweep(300 * p * k, 760 * p * k, .14 * L / k ** .5, 20)
        return _add(body * .8 * b, _noise(rng, .05, 4) * _env(_n(.05), 70) * .3 * t, _click(rng, .008, 2000 * p * k) * .4 * h)
    if fam == 'type':
        out = np.zeros(_n(.42 * L)); pos = 0
        for _ in range(int(rng.integers(3, 7))):
            c = _add(_click(rng, .009, rng.uniform(2200, 3400) * p) * h, _sweep(500 * p, 420 * p, .03, 80) * .3 * b)
            out[pos:pos + len(c)] += c[:len(out) - pos]; pos += int(rng.uniform(.045, .09) * SR)
            if pos >= len(out):
                break
        return out
    if fam == 'paper':
        n = _n(.26 * L); am = np.abs(_noise(rng, n / SR, 400)); am /= max(am.max(), 1e-9)
        return _add(_noise(rng, n / SR, 5) * am * _shape(n, .3) * t * 1.2, _noise(rng, n / SR, 30) * _env(n, 12) * .5 * b)
    if fam == 'glitch':
        n = _n(.22 * L); step = int(SR * .012); x = np.repeat(rng.uniform(-1, 1, n // step + 1), step)[:n]
        sq = np.sign(np.sin(2 * np.pi * 220 * p * np.arange(n) / SR)) * (rng.random(n // step + 1) > .5).repeat(step)[:n]
        return _add(x * .5 * t, sq * .35 * b, _click(rng, .01, 3000 * p) * .5 * h) * _env(n, 6)
    if fam == 'shimmer':
        n = _n(.8 * L); tt = np.arange(n) / SR; trem = 1 + .25 * np.sin(2 * np.pi * 7 * tt)
        body = sum(g * np.sin(2 * np.pi * f * p * tt) for f, g in ((1318.5, .4), (1760, .3), (2637, .2))) * _env(n, 4) * trem
        return _add(body * b, _high(_noise(rng, n / SR, 2)) * _env(n, 9) * .12 * t, _click(rng, .006, 4200 * p) * .25 * h)
    if fam == 'sub-drop':
        body = _sweep(95 * p, 34 * p, .9 * L, 3.2)
        return _add(body * b, _noise(rng, .3 * L, 40) * _env(_n(.3 * L), 9) * .3 * t)
    raise ValueError(f'unknown effect family {fam}')


def _files(fam: str) -> list:
    from .util import brand_dir
    try:
        d = brand_dir() / 'sfx' / fam
    except Exception:  # noqa: BLE001 - no channel configured (a test, the demo): only synthesized effects
        return []
    return sorted(d.glob('*.wav')) if d.is_dir() else []


def _read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), 'rb') as f:
        ch, w, sr, raw = f.getnchannels(), f.getsampwidth(), f.getframerate(), f.readframes(f.getnframes())
    if w != 2:
        raise ValueError(f'{path.name}: only 16-bit WAV files are read')
    x = np.frombuffer(raw, '<i2').astype('f8').reshape(-1, ch).mean(axis=1) / 32768
    return np.interp(np.arange(int(len(x) * SR / sr)) * sr / SR, np.arange(len(x)), x) if sr != SR else x


def effect(fam: str, var: str = '', seed: int = 0) -> tuple[np.ndarray, dict]:
    """One hit of a family (mono, peak 1) and what made it: the pitch, length and layer balance this seed chose.
    A WAV of the owner's in brand/sfx/<family>/ is used when there is one (picked and pitched by the seed)."""
    if fam not in FAMILIES:
        raise ValueError(f'unknown effect family {fam}')
    var = var if var in FAMILIES[fam] else FAMILIES[fam][0]
    rng = np.random.default_rng(seed)
    semi = round(float(rng.uniform(-2, 2)), 2); L = round(float(rng.uniform(.9, 1.1)), 3)
    mix = tuple(round(float(v), 2) for v in rng.uniform(.75, 1.15, 3))
    own = _files(fam); info = dict(family=fam, variant=var, semitones=semi, length=L, layers=mix)
    if own:
        f = own[int(rng.integers(len(own)))]; x = _read_wav(f); p = 2 ** (semi / 12)
        x = np.interp(np.arange(0, len(x) - 1, p), np.arange(len(x)), x); info['file'] = f.name
    else:
        x = _synth(fam, var, rng, 2 ** (semi / 12), L, mix)
    fade = min(int(.004 * SR), len(x) // 4)
    if fade:
        x[-fade:] *= np.linspace(1, 0, fade)
    x = x / max(np.abs(x).max(), 1e-9)
    info['waveform'] = hashlib.sha1(json.dumps(info, sort_keys=True).encode()).hexdigest()[:12]
    return x, info


def room(seconds: float = .45, seed: int = 11) -> np.ndarray:
    """A short stereo room: decorrelated decaying noise, darker as it fades (n, 2)."""
    rng = np.random.default_rng(seed); n = int(seconds * SR); t = np.arange(n) / SR
    ir = np.stack([_lowpass(rng.standard_normal(n), 3) for _ in range(2)], axis=1) * np.exp(-t * 6.9 / seconds)[:, None]
    ir[:int(.012 * SR)] = 0  # a little pre-delay: the room answers after the hit
    return ir / np.sqrt((ir ** 2).sum(axis=0)).max()


def _fftconv(x, h):
    n = 1 << int(math.ceil(math.log2(len(x) + len(h))))
    return np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(h, n), n)[:len(x)]


def bus(cues: list, duration: float, reverb: float = .16) -> np.ndarray:
    """The stereo effects bus (n, 2): each cue panned (equal power; a whoosh travels from `pan` to `pan_to`) plus
    a room send, then soft-limited so a pile-up never clips."""
    n = int(duration * SR) + SR; out = np.zeros((n, 2)); send = np.zeros(n)
    for c in cues:
        x, _ = effect(c['family'], c['variant'], c['seed'])
        x = x * c['gain']; a = int(max(c['at'], 0) * SR); m = min(len(x), n - a)
        if m <= 0:
            continue
        pan = np.linspace(c['pan'], c.get('pan_to', c['pan']), m)
        th = (pan + 1) * np.pi / 4
        out[a:a + m, 0] += x[:m] * np.cos(th); out[a:a + m, 1] += x[:m] * np.sin(th)
        send[a:a + m] += x[:m] * c.get('send', 1.0)
    if reverb > 0 and send.any():
        ir = room()
        out += np.stack([_fftconv(send, ir[:, 0]), _fftconv(send, ir[:, 1])], axis=1) * reverb
    return np.tanh(out[:int(duration * SR)] / .8) * .8


def _x(scene: dict, frame_w: float = 1920) -> float:
    """Where a scene's object sits across the frame, -1 (left) .. 1 (right)."""
    from .scenes import FRAMES
    fr = FRAMES.get(scene.get('layout') or '')
    if not fr:
        return 0.0
    cam = fr['cam']
    return float(np.clip((cam['left'] + cam['width'] / 2) / frame_w * 2 - 1, -1, 1))


def plan(scenes: list, sound_of: dict, used: set, reveals=(), cues=(), gain: float = .17, width: float = .7,
         max_repeat: int = 3, cut_kinds=('wipe', 'iris', 'wipe-back')) -> list:
    """Every effect of an edition, with its cause.

    - a scene change plays the transition's sound (a hard cut plays nothing; a story change sweeps the way the
      wipe goes);
    - a mark something moves on plays the scene's sound, panned where the object is (a motion primitive's own cue
      at the same moment takes its place);
    - a reveal gets a riser into it, an impact on the word and a shimmer tail.
    No waveform plays more than `max_repeat` times: a repeat is reseeded."""
    out, seen, cuts = [], {}, 0
    def put(at, fam, var, pan, g, cause, scene, pan_to=None, send=1.0, base=None):
        seed = seed_of(base or scene, cause, round(at, 3), fam, var)
        for k in range(12):
            _x0, info = effect(fam, var, seed + k)
            if seen.get(info['waveform'], 0) < max_repeat:
                break
        seen[info['waveform']] = seen.get(info['waveform'], 0) + 1
        c = dict(at=round(at, 3), sound=fam if not info['variant'] else f'{fam}:{info["variant"]}', kind='sfx', family=fam,
                 variant=info['variant'], waveform=info['waveform'], seed=seed + k, cause=cause, scene=scene,
                 pan=round(float(pan) * width, 3), gain=round(g, 4), send=send)
        if pan_to is not None:
            c['pan_to'] = round(float(pan_to) * width, 3)
        out.append(c)
    rv = sorted(reveals); taken = set()
    for r in rv:
        sc = max((i for i, s in enumerate(scenes) if s['t'] <= r + 1e-6), default=0)
        prev = max([s['t'] for s in scenes if s['t'] < r - .05] + [m for s in scenes for m in s['marks'] if m < r - .05] + [0])
        free = r - prev
        rl = 2.0 if free >= 2.4 else 1.0 if free >= 1.2 else .5
        pan = _x(scenes[sc])
        put(r - rl, 'riser', f'{rl:g}', pan, gain * .8, 'reveal', f's{sc}', send=.6)
        put(r, 'impact', 'hard', pan, gain * 1.15, 'reveal', f's{sc}', send=1.6)
        put(r + .04, 'shimmer', '', pan, gain * .45, 'reveal tail', f's{sc}', send=2.0)
        taken.add(round(r, 2))
    own = sorted(cues, key=lambda c: c['at'])
    for c in own:
        if round(c['at'], 2) in taken:
            continue
        sc = max((i for i, s in enumerate(scenes) if s['t'] <= c['at'] + 1e-6), default=0)
        pan = _x(scenes[sc]) if c.get('pan') is None else c['pan']
        put(c['at'], c['family'], c['variant'], pan, gain, c['cause'], f's{sc}')
        taken.add(round(c['at'], 2))
    for k, s in enumerate(scenes):
        if gain <= 0:
            break
        if k:
            if s.get('cut'):
                kind = s.get('transition') or cut_kinds[cuts % len(cut_kinds)]; cuts += 1
            else:
                kind = s.get('transition') or 'push'
            m = TRANSITION.get(kind, TRANSITION['push'])
            if m:
                fam, var = m; a, b = _x(scenes[k - 1]), _x(s)
                if var in ('fast', 'slow'):
                    left = s['_dir'] < 0 if s.get('_dir') else b < a  # the way the edit moves (transitions.directions)
                    var = f'{var}-{"left" if left else "right"}'
                if var.endswith('left'):
                    a, b = (max(a, .8), min(b, -.8)) if var.startswith('fast') else (a if a != b else .5, b if a != b else -.5)
                else:
                    a, b = (min(a, -.8), max(b, .8)) if var.startswith('fast') else (a if a != b else -.5, b if a != b else .5)
                put(s['t'] - (.2 if var.startswith('fast') else .38), fam, var, a, gain * (.85 if s.get('cut') else .55),
                    'story change' if s.get('cut') else f'transition {kind}', f's{k}', pan_to=b, send=.8)
                out[-1]['transition'] = kind
        name = KIND.get(s['type']) or LEGACY.get(sound_of.get(s['type'], 'pop'), ('pop', 'medium'))
        for j, m in enumerate(s['marks']):
            if round(m, 3) not in used or round(m, 2) in taken:
                continue  # a mark with nothing moving on screen stays silent
            jit = (seed_of(k, j) % 1000) / 1000 * .3 - .15
            put(m, name[0], name[1], float(np.clip(_x(s) + jit, -1, 1)), gain, f'{s["type"]} mark {j + 1}', f's{k}')
    return sorted(out, key=lambda c: c['at'])


def repeats(log: list) -> dict:
    """How many times each effect waveform plays (from sound-log.json)."""
    out = {}
    for e in log:
        if e.get('waveform'):
            out[e['waveform']] = out.get(e['waveform'], 0) + 1
    return out


def write_wav(path: Path, x: np.ndarray) -> Path:
    x = np.asarray(x)
    ch = 1 if x.ndim == 1 else x.shape[1]
    with wave.open(str(path), 'wb') as f:
        f.setnchannels(ch); f.setsampwidth(2); f.setframerate(SR)
        f.writeframes((np.clip(x, -1, 1) * 32767).astype('<i2').tobytes())
    return path


def mix_filter(duration: float, music: bool) -> str:
    """The FFmpeg graph: voice lightly compressed and kept clearest; effects limited; music high-passed and ducked under
    the voice (its section gains are already in the stem); one loudness target for the whole."""
    v = f'[0:a]aformat=channel_layouts=stereo,apad=whole_dur={duration},acompressor=threshold=0.125:ratio=2:attack=10:release=150'
    s = '[1:a]aformat=channel_layouts=stereo,alimiter=limit=0.5:attack=2:release=60:level=false[s];'
    if music:
        return (v + ',asplit=2[v][vk];' + s + '[2:a]aformat=channel_layouts=stereo,highpass=f=90[m];'
                '[m][vk]sidechaincompress=threshold=0.05:ratio=6:attack=20:release=300[md];'
                '[v][s][md]amix=inputs=3:normalize=0:duration=first,loudnorm=I=-14:TP=-1.5:LRA=9,aresample=48000[o]')
    return v + '[v];' + s + '[v][s]amix=inputs=2:normalize=0:duration=first,loudnorm=I=-14:TP=-1.5:LRA=9,aresample=48000[o]'


# ---------------- checks ----------------
def check_log(log: list, reveals=(), changes=(), max_repeat: int = 3, music: bool = False) -> list:
    """What the sound of an edition misses: an effect waveform over its cap, a reveal without riser, duck and impact,
    a story change without its sting and section change on a bar line."""
    bad = [f'effect {w} plays {n} times (at most {max_repeat})' for w, n in repeats(log).items() if n > max_repeat]
    fx = any(e.get('kind') == 'sfx' for e in log)  # effects off (sfx_gain 0): no riser or impact to ask for
    for r in reveals if fx else ():
        near = [e for e in log if abs(e['at'] - r) < 2.1]
        need = {'riser': any(e.get('family') == 'riser' and e['at'] < r for e in near),
                'impact': any(e.get('family') == 'impact' and abs(e['at'] - r) < .05 for e in near)}
        if music:
            need['duck'] = any(e.get('kind') == 'duck' and abs(e.get('until', 0) - r) < .05 for e in near)
        bad += [f'reveal at {r:.2f}s has no {k}' for k, ok in need.items() if not ok]
    if music:
        for c in changes:
            if not any(e.get('sound') == 'sting' and abs(e['at'] - c) < .05 for e in log):
                bad.append(f'story change at {c:.2f}s has no sting')
            if not any(e.get('kind') == 'music' and e.get('section') == 'lift' and abs(e['at'] - c) < 2.6 for e in log):
                bad.append(f'story change at {c:.2f}s has no music section change')
    return bad


def intelligibility(voice: Path, mixed: Path, turns: list, transcribe, sample: int = 4, min_ratio: float = .9) -> dict:
    """Whisper on the voice alone and on the mixed track for a sample of turns: the mix must not cost words.
    `turns` are dicts with `start` and `duration`; `transcribe(path) -> text` is the voice check's model."""
    from .audio import _cov, norm_words
    from .util import tool
    import tempfile
    pick = sorted(turns, key=lambda t: -t['duration'])[:max(sample, 1)]
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for k, t in enumerate(sorted(pick, key=lambda t: t['start'])):
            heard = {}
            for name, src in (('voice', voice), ('mix', mixed)):
                seg = Path(tmp) / f'{k}-{name}.wav'
                subprocess.run([tool('ffmpeg'), '-y', '-v', 'error', '-ss', f'{t["start"]:.3f}', '-t', f'{t["duration"]:.3f}', '-i', str(src),
                                '-ac', '1', '-ar', '16000', str(seg)], check=True)
                heard[name] = transcribe(seg)
            a, b = norm_words(heard['voice']), norm_words(heard['mix'])
            r = round(_cov(a, b), 3) if a else 1.0
            rows.append(dict(start=t['start'], duration=t['duration'], voice=heard['voice'], mix=heard['mix'], ratio=r, ok=r >= min_ratio))
    return dict(method='Whisper on the voice alone and on the mix, same turns', min_ratio=min_ratio, turns=rows,
                pass_=all(r['ok'] for r in rows))


def mix_check(unit: Path, model=None, sample: int = 4) -> dict:
    """`nr mix-check <unit>`: after the build, the mixed track against the voice alone (Whisper on a sample of the
    longest turns), its loudness and the sound log's rules. Writes video/mix-check.json."""
    from . import audio, i18n
    from .util import read, write
    unit = Path(unit).resolve(); d = read(unit); i18n.use(d)
    project = unit.parent / 'video' / 'project'; mixed = project / 'assets' / 'mix.wav'
    if not mixed.exists():
        raise SystemExit(f'No mix yet: run "nr build {unit}" first.')
    model = model or audio.whisper_model('small')
    def heard(p):
        return model.transcribe(str(p), language=audio.lang(), fp16=False, condition_on_previous_text=False)['text'].strip()
    turns = [dict(start=t['start'], duration=t['duration']) for t in d['script_turns'] if t.get('duration')]
    out = intelligibility(unit.parent / 'audio' / 'final.wav', mixed, turns, heard, sample)
    i, tp = audio.loud(mixed)
    out['loudness'] = dict(lufs=i, true_peak=tp, ok=abs(i + 14) <= 1.0 and tp <= -1.0)  # the master then brings it to -14 / -1.5 dBTP
    log = read(project / 'sound-log.json') if (project / 'sound-log.json').exists() else []
    out['repeats_max'] = max(repeats(log).values(), default=0)
    out['ok'] = out['pass_'] and out['loudness']['ok']
    write(unit.parent / 'video' / 'mix-check.json', out)
    return out
