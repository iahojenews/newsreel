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
import time
from pathlib import Path

from .checks import style_prefix

os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")  # Apple GPU: run the few ops MPS lacks on the CPU
# Apple GPU: stop at the memory macOS gives it (an error, which synthesize answers on the processor) instead of the
# default 1.7x, which swaps for minutes on one sentence
os.environ.setdefault("PYTORCH_MPS_HIGH_WATERMARK_RATIO", "1.0")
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


def runtime_device(torch) -> str:
    """The best device this machine has for the voice (hardware.torch_device): CUDA (NVIDIA, AMD through ROCm), Apple's
    GPU on a Mac with room for it, else the processor. NEWSREEL_TTS_DEVICE overrides it."""
    from .hardware import torch_device
    return torch_device(torch)


def out_of_memory(e: BaseException) -> bool:
    """PyTorch's "MPS backend out of memory" (or CUDA's): the device is full, not the code wrong."""
    return isinstance(e, RuntimeError) and 'out of memory' in str(e).lower()


def _count(done: int, total: int, eta: float | None):
    """How far the voice is, in data/production.json (the app shows the percent and the time left). Only while a
    production waits on this voice: a preview or a lone `newsreel tts` writes nothing."""
    from .util import data_dir
    f = data_dir() / 'production.json'
    try:
        p = read(f) if f.exists() else {}
        if p.get('stage') != 'voice' or p.get('done') or p.get('ok') is False:
            return
        write(f, {**p, 'count': done, 'total': total, 'eta': round(eta) if eta is not None else None, 'updated': time.time()})
    except (OSError, ValueError):
        pass  # the count is a nicety: the voice goes on


def synthesize(unit: Path):
    import numpy as np
    import soundfile as sf
    import torch
    from voxcpm import VoxCPM

    unit = unit.resolve(); d = read(unit); turns = d['script_turns']
    assert turns, 'Empty script'
    out = unit.parent / 'audio'; out.mkdir(exist_ok=True)
    from . import hosts
    voices = {}

    def voice(speaker):
        """Reference recording, continuation prompt and speed of a host, loaded once."""
        h = hosts.voice_for(speaker)
        if h['id'] in voices:
            return voices[h['id']]
        ref = project_path(h['reference_wav']) if h.get('reference_wav') else None
        if ref and not ref.exists():
            raise SystemExit(f'Voice reference {ref} does not exist. Record yours (see references/voice.md) or clear the reference of {h["name"]}.')
        ref_hash = hashlib.sha256(ref.read_bytes()).hexdigest() if ref else None
        # Continuation prompt: one recorded sentence with its exact text (brand/voice/prompt.wav, made from the guided
        # recordings). Given audio plus transcript, the model follows the timbre and rhythm more closely.
        pw, pt = h.get('prompt_wav'), (h.get('prompt_text') or '').strip()
        prompt = project_path(pw) if pw and pt and ref else None
        prompt = prompt if prompt and prompt.exists() else None
        prompt_hash = hashlib.sha256(prompt.read_bytes() + pt.encode()).hexdigest() if prompt else None
        voices[h['id']] = v = dict(ref=ref, ref_hash=ref_hash, prompt=prompt, pt=pt, prompt_hash=prompt_hash, speed=float(h.get('speed') or 1.0))
        return v

    cfg_v, steps = float(cfg('voice.cfg')), int(cfg('voice.steps'))
    # The pronunciation fixes are spellings of the channel's language: a dub into another language keeps the words.
    pron = {} if d.get('dub_of') else (cfg('voice.pronunciations') or {})
    ovp = out / 'seed-overrides.json'; overrides = read(ovp) if ovp.exists() else {}
    model, sr, clips, device = None, 48000, [], None

    def load(dev):
        return VoxCPM.from_pretrained(model_dir(), load_denoiser=False, optimize=False, device=dev)

    def say(kw, seed):
        """One turn; on Apple's GPU out of memory, the model moves to the processor and the turn is said again."""
        nonlocal model, device
        for attempt in (1, 2):
            try:
                if model is None:
                    device = device or runtime_device(torch); model = load(device)
                torch.manual_seed(seed); np.random.seed(seed)
                with torch.inference_mode():
                    return np.asarray(model.generate(**kw), dtype=np.float32)
            except RuntimeError as e:
                if attempt == 2 or device != 'mps' or not out_of_memory(e):
                    raise
                print("[voice] Apple's GPU ran out of memory: going on with the processor (slower)", flush=True)
                model = None; gc.collect(); torch.mps.empty_cache(); device = 'cpu'
    made, began = 0, time.time()  # turns synthesized here (not from the cache), for the time left
    for i, t in enumerate(turns):
        seed = int(overrides.get(t['id'], t.get('seed', 1000 + i))); t['seed'] = seed
        v = voice(t.get('speaker')); ref, prompt, pt, speed = v['ref'], v['prompt'], v['pt'], v['speed']
        spoken = t.get('voice_text') or t['text']
        for written, phonetic in pron.items():
            spoken = re.sub(r'\b' + re.escape(written) + r'\b', phonetic, spoken, flags=re.I)
        spoken = ('' if prompt else style_prefix(t)) + spoken  # in continuation mode the instruction would be read aloud
        params = dict(text=spoken, ref=v['ref_hash'], model=cfg('voice.model'), seed=seed, cfg=cfg_v, steps=steps,
                      **({'prompt': v['prompt_hash']} if v['prompt_hash'] else {}))
        key = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:24]
        raw = out / f'{key}.wav'
        if not raw.exists():
            kw = dict(text=spoken, cfg_value=cfg_v, inference_timesteps=steps, max_len=260, normalize=False, denoise=False,
                      retry_badcase=True, retry_badcase_max_times=1)
            if ref: kw['reference_wav_path'] = str(ref)
            if prompt: kw.update(prompt_wav_path=str(prompt), prompt_text=pt)
            audio = say(kw, seed); sr = model.tts_model.sample_rate
            assert len(audio) and np.isfinite(audio).all(), f'Invalid audio in {t["id"]}'
            sf.write(raw, audio, sr); write(out / f'{key}.json', params)
            made += 1
        audio, rate = sf.read(raw, dtype='float32'); sr = rate
        trimmed = out / f'{key}-trim.wav'; sf.write(trimmed, trim(audio, rate), rate)
        mix = out / f'{key}-mix{"" if speed == 1.0 else f"-{speed:g}"}.wav'
        subprocess.run([tool('ffmpeg'), '-v', 'error', '-y', '-i', str(trimmed), '-af',
                        f'highpass=f=70,atempo={speed},loudnorm=I=-19:TP=-2:LRA=11', '-ar', '48000', '-ac', '1', str(mix)], check=True)
        clips.append((t, key, mix)); print(json.dumps({'turn': t['id'], 'cache': key}), flush=True)
        left = len(turns) - i - 1  # the turns still to say, at the pace of the ones made here
        _count(i + 1, len(turns), (time.time() - began) / made * left if made else None)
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
