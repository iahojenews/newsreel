"""Music beds made on this computer (#21 of the 16/12 plan): royalty-free because they are generated here, from
nothing but numbers. Each mood is a 64-second loop (the mixer repeats it under the voice and ducks it while the
host speaks). The owner can also pick their own file; the levels of music and effects are settings:

    brand.music       path of the bed (brand/music/<mood>.wav or the owner's own file); empty = no music
    brand.music_gain  0 to 1 (default 0.18 for an episode, 0.5 for a Short)
    brand.sfx_gain    0 to 1 (default 0.17; 0 turns the effects off)
"""
from __future__ import annotations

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


def _hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def _lowpass(x, k):
    c = np.cumsum(np.insert(x, 0, 0.0))
    y = (c[k:] - c[:-k]) / k
    return np.concatenate([y, np.zeros(len(x) - len(y))])


def bed(mood: str, seconds: float = 64.0) -> np.ndarray:
    """A stereo loop (n, 2) in -1..1 for a mood."""
    _label, bpm, root, prog, minor, pulse = MOODS[mood]
    n = int(seconds * SR); t = np.arange(n) / SR
    out = np.zeros(n)
    bar = 4 * 60 / bpm
    third = 3 if minor else 4
    for b in range(int(seconds / bar) + 1):
        a, z = int(b * bar * SR), min(int((b + 1) * bar * SR), n)
        if a >= n:
            break
        tt = t[a:z] - t[a]; base = root + prog[b % len(prog)]
        env = np.minimum(1, tt / 0.6) * np.minimum(1, (bar - tt) / 0.6)
        for semi, g in ((0, .5), (third, .32), (7, .32), (12, .18)):
            f = _hz(base + semi)
            for det in (-0.12, 0.12):  # two slightly detuned voices: a soft chorus
                out[a:z] += g * env * np.sin(2 * np.pi * f * (1 + det / 100) * tt + det)
        f = _hz(base - 12)
        out[a:z] += .35 * env * np.sin(2 * np.pi * f * tt)
    out = _lowpass(out, 24) * .25
    if pulse:
        beat = 60 / bpm
        for k in range(int(seconds / beat)):
            a = int(k * beat * SR); m = min(int(.18 * SR), n - a)
            if m <= 0:
                break
            tt = np.arange(m) / SR
            kick = np.sin(2 * np.pi * (110 * np.exp(-tt * 18) + 45) * tt) * np.exp(-tt * 14)
            out[a:a + m] += .22 * kick
            h = a + int(beat / 2 * SR); hm = min(int(.05 * SR), n - h)
            if hm > 0:
                rng = np.random.default_rng(k)
                out[h:h + hm] += .03 * rng.standard_normal(hm) * np.exp(-np.arange(hm) / SR * 90)
    fade = int(0.05 * SR)  # no click where the loop meets itself
    out[:fade] *= np.linspace(0, 1, fade); out[-fade:] *= np.linspace(1, 0, fade)
    out /= max(np.abs(out).max(), 1e-9)
    width = _lowpass(np.roll(out, int(0.011 * SR)), 4)
    return np.stack([out * .9 + width * .1, out * .9 - width * .1], axis=1) * .8


def write_bed(mood: str, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'{mood}.wav'
    if path.exists():
        return path
    x = (np.clip(bed(mood), -1, 1) * 32767).astype('<i2')
    with wave.open(str(path), 'wb') as f:
        f.setnchannels(2); f.setsampwidth(2); f.setframerate(SR); f.writeframes(x.tobytes())
    return path
