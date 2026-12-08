"""Turn-by-turn voice synthesis with VoxCPM2, with a cache, a seed per turn and a measured timeline.

Runs in the .venv-tts environment:  .venv-tts/<python> -m newsreel.tts --unit <episode.json|short.json>
(the `newsreel tts` command calls this module in the right environment).

Each turn uses `voice_text` (how it is said) when present, the emotion as a style instruction in
parentheses (not spoken) and the `pause_after_ms` pause after it. `voice.pronunciations` replaces a
spelling only in the synthesis input; the caption keeps the right spelling.
Each turn's seed can be overridden in `audio/seed-overrides.json` (the voice check does that).
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from .checks import style_prefix
from .util import MODELS, cfg, project_path, read, tool, write

os.environ.setdefault('HF_HOME', str(MODELS / 'hf'))


def trim(audio, rate):
    import numpy as np
    hop = max(1, int(rate * .005)); pad = np.pad(audio, (0, (-len(audio)) % hop))
    energy = np.sqrt(np.mean(pad.reshape(-1, hop) ** 2, axis=1))
    active = np.flatnonzero(energy > max(.001, float(energy.max()) * .008))
    if not len(active): raise RuntimeError('Turn has no voice signal')
    a = max(0, int(active[0] * hop - rate * .03)); b = min(len(audio), int((active[-1] + 1) * hop + rate * .04))
    return audio[a:b]


def model_dir():
    local = MODELS / 'voxcpm'
    return str(local) if (local / 'config.json').exists() else cfg('voice.model')


def synthesize(unit: Path):
    import numpy as np
    import soundfile as sf
    import torch
    from voxcpm import VoxCPM

    unit = unit.resolve(); d = read(unit); turns = d['script_turns']
    assert turns, 'Empty script'
    out = unit.parent / 'audio'; out.mkdir(exist_ok=True)
    ref = cfg('voice.reference_wav'); ref = project_path(ref) if ref else None
    if ref and not ref.exists():
        raise SystemExit(f'Voice reference {ref} does not exist. Record yours (see references/voice.md) or clear voice.reference_wav.')
    ref_hash = hashlib.sha256(ref.read_bytes()).hexdigest() if ref else None
    speed, cfg_v, steps = float(cfg('voice.speed')), float(cfg('voice.cfg')), int(cfg('voice.steps'))
    pron = cfg('voice.pronunciations') or {}
    ovp = out / 'seed-overrides.json'; overrides = read(ovp) if ovp.exists() else {}
    model, sr, clips = None, 48000, []
    for i, t in enumerate(turns):
        seed = int(overrides.get(t['id'], t.get('seed', 1000 + i))); t['seed'] = seed
        spoken = t.get('voice_text') or t['text']
        for written, phonetic in pron.items():
            spoken = re.sub(r'\b' + re.escape(written) + r'\b', phonetic, spoken, flags=re.I)
        spoken = style_prefix(t) + spoken
        params = dict(text=spoken, ref=ref_hash, model=cfg('voice.model'), seed=seed, cfg=cfg_v, steps=steps)
        key = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:24]
        raw = out / f'{key}.wav'
        if not raw.exists():
            if model is None:
                model = VoxCPM.from_pretrained(model_dir(), load_denoiser=False, optimize=False,
                                               device='cuda' if torch.cuda.is_available() else 'cpu')
                sr = model.tts_model.sample_rate
            torch.manual_seed(seed); np.random.seed(seed)
            kw = dict(text=spoken, cfg_value=cfg_v, inference_timesteps=steps, max_len=260, normalize=False, denoise=False,
                      retry_badcase=True, retry_badcase_max_times=1)
            if ref: kw['reference_wav_path'] = str(ref)
            with torch.inference_mode():
                audio = np.asarray(model.generate(**kw), dtype=np.float32)
            assert len(audio) and np.isfinite(audio).all(), f'Invalid audio in {t["id"]}'
            sf.write(raw, audio, sr); write(out / f'{key}.json', params)
        audio, rate = sf.read(raw, dtype='float32'); sr = rate
        trimmed = out / f'{key}-trim.wav'; sf.write(trimmed, trim(audio, rate), rate)
        mix = out / f'{key}-mix.wav'
        subprocess.run([tool('ffmpeg'), '-v', 'error', '-y', '-i', str(trimmed), '-af',
                        f'highpass=f=70,atempo={speed},loudnorm=I=-19:TP=-2:LRA=11', '-ar', '48000', '-ac', '1', str(mix)], check=True)
        clips.append((t, key, mix)); print(json.dumps({'turn': t['id'], 'cache': key}), flush=True)
    if model is not None:
        del model; gc.collect()
        torch.cuda.is_available() and torch.cuda.empty_cache()
    combined, report, cursor = [], [], 0.0
    for k, (t, key, mix) in enumerate(clips):
        audio, _ = sf.read(mix, dtype='float32')
        t.update(start=round(cursor, 3), duration=round(len(audio) / 48000, 3))
        report.append(dict(turn_id=t['id'], cache=key, mix=mix.name, start=t['start'], duration=t['duration']))
        combined.append(audio); cursor += len(audio) / 48000
        if k + 1 < len(clips):
            gap = int(t.get('pause_after_ms', cfg('voice.pause_ms')))
            combined.append(np.zeros(int(48000 * gap / 1000), dtype=np.float32)); cursor += gap / 1000
    full = np.concatenate(combined); peak = float(np.abs(full).max())
    if peak > .79: full *= .79 / peak
    sf.write(out / 'final.wav', full, 48000)
    d['duration_seconds'] = round(len(full) / 48000, 3); write(unit, d)
    write(out / 'report.json', dict(sample_rate=48000, duration=d['duration_seconds'], turns=report))
    print(json.dumps({'final': str(out / 'final.wav'), 'seconds': d['duration_seconds']}))


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--unit', type=Path, required=True)
    synthesize(p.parse_args().unit)
