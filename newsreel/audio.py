"""Voice check, aligned captions and loudness master (.venv environment).

voice-check: synthesis sometimes garbles a word, usually the first one of a turn, and the error changes
with the seed. Each turn is transcribed on its own with Whisper `small` and compared to the script
(onset = first 3 words; whole = word coverage). With --fix, failed turns get a new seed and are
synthesized again, for up to 4 rounds. The report stores the hash of final.wav.
Even when it passes, read the `heard` field of every turn: the transcript catches meaning changes
(a word heard as a similar-sounding one) that the score misses.

captions: transcribes final.wav with word timings, aligns it to the script text (the right spelling
goes into the caption) and writes audio/captions-aligned.json and the .srt.

master: brings the MP4 to -14 LUFS integrated with true peak <= -1 dBTP (constant gain + limiter).
"""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
import warnings
from difflib import SequenceMatcher
from pathlib import Path

from . import i18n
from .util import MODELS, ROOT, cfg, norm_words, read, tool, venv_python, write

ONSET_MIN, WHOLE_MIN, ROUNDS = .80, .80, 4


def numw():
    """Number words of the delivery language (left out of the whole-turn score: digits vs words)."""
    from .checks import number_words
    return number_words() | set(norm_words(' '.join(i18n.L()['speech']['number_glue'])))


def lang():
    return i18n.L().get('whisper') or i18n.L()['code'].split('-')[0]


MLX_REPO = 'mlx-community/whisper-{size}-mlx'  # the same OpenAI weights, converted for Apple's MLX


class MlxWhisper:
    """Whisper on Apple's GPU through MLX (mlx-whisper), with openai-whisper's transcribe(): same weights, same text
    and word timings. Half precision, which MLX runs well on Apple silicon; openai-whisper there stays on the processor,
    because its sparse word timings do not run on Apple's GPU."""

    def __init__(self, path):
        self.path = str(path)

    def transcribe(self, audio, **kw):
        import mlx_whisper
        kw.pop('fp16', None)
        return mlx_whisper.transcribe(str(audio), path_or_hf_repo=self.path, **kw)


def _mlx_model(size, download=None):
    """The MLX copy of Whisper `size` in models/whisper-mlx/, downloaded the first time (~0.3 GB for small)."""
    target = MODELS / 'whisper-mlx' / size
    if not (target / 'config.json').exists():
        print(f'[captions] Downloading Whisper {size} for Apple silicon (once)', flush=True)
        if download is None:
            from huggingface_hub import snapshot_download as download
        download(MLX_REPO.format(size=size), local_dir=str(target))
    return MlxWhisper(target)


MLX_WHISPER = 'mlx-whisper==0.4.3'  # the same pin as install/requirements.txt


def _install_mlx(run=subprocess.run) -> bool:
    """An install made before mlx-whisper joined install/requirements.txt gets it the first time it needs captions
    (an app update does not install the captions step again). One try: a failure is remembered and Whisper stays
    on the processor."""
    tried = MODELS / 'whisper-mlx' / 'install-failed'
    if tried.exists():
        return False
    print('[captions] Installing Whisper for Apple silicon (once)', flush=True)
    r = run([sys.executable, '-m', 'pip', 'install', '--quiet', MLX_WHISPER], capture_output=True, text=True)
    if r.returncode:
        tried.parent.mkdir(parents=True, exist_ok=True); tried.write_text((r.stderr or r.stdout or '')[-2000:], encoding='utf-8')
        return False
    import importlib
    importlib.invalidate_caches()
    return True


def whisper_engine(system=None, machine=None, have=None, install=None) -> str:
    """mlx on Apple silicon, else openai. NEWSREEL_WHISPER=openai or mlx forces it."""
    forced = os.environ.get('NEWSREEL_WHISPER', '').strip().lower()
    if forced in ('mlx', 'openai'):
        return forced
    from .hardware import apple_silicon
    if not apple_silicon(system, machine):
        return 'openai'
    import importlib.util
    have = have or (lambda name: importlib.util.find_spec(name) is not None)
    if have('mlx_whisper') or (install or _install_mlx)():
        return 'mlx'
    return 'openai'


def whisper_model(size):
    if sys.platform == 'darwin':  # numba's compiled word-timing (DTW) crashes on recent macOS; plain Python is fast enough
        os.environ.setdefault('NUMBA_DISABLE_JIT', '1')
    os.environ['PATH'] = str(Path(tool('ffmpeg')).parent) + os.pathsep + os.environ['PATH']
    if whisper_engine() == 'mlx':
        try:
            return _mlx_model(size)
        except Exception as e:  # noqa: BLE001 - no download (offline, Hugging Face down): the processor still works
            print(f'[captions] Whisper for Apple silicon is not available ({e}); using the processor', flush=True)
    import torch
    import whisper
    # CUDA when there is one (NVIDIA, or AMD through ROCm); Whisper's sparse word timings do not run on Apple's GPU
    return whisper.load_model(size, download_root=str(MODELS / 'whisper'), device='cuda' if torch.cuda.is_available() else 'cpu')


def _sim(a, b):
    return difflib.SequenceMatcher(None, ' '.join(a), ' '.join(b), autojunk=False).ratio()


def _cov(exp, heard):
    m = difflib.SequenceMatcher(None, exp, heard, autojunk=False)
    return sum(b.size for b in m.get_matching_blocks()) / max(1, len(exp))


def _plain(ws):
    n = numw()
    return [w for w in ws if not w.isdigit() and w not in n]


def score(variants, heard):
    h = norm_words(heard)
    onset = max(_sim(norm_words(e)[:3], h[:k]) for e in variants for k in (3, 4, 5))
    whole = max(_cov(_plain(norm_words(e)), _plain(h)) for e in variants)
    return round(onset, 3), round(whole, 3)


def check_voice(unit: Path, model=None):
    warnings.filterwarnings('ignore')
    d = read(unit); i18n.use(d); aud = unit.parent / 'audio'; rep = read(aud / 'report.json')
    mixes = {t['turn_id']: t['mix'] for t in rep['turns']}
    model = model or whisper_model('small'); rows = []
    for t in d['script_turns']:
        heard = model.transcribe(str(aud / mixes[t['id']]), language=lang(), fp16=False, condition_on_previous_text=False)['text'].strip()
        onset, whole = score([t['text'], t.get('caption_text', t['text'])] + ([t['voice_text']] if t.get('voice_text') else []), heard)
        rows.append(dict(turn_id=t['id'], seed=t.get('seed'), onset=onset, whole=whole, heard=heard, expected=t.get('caption_text', t['text']),
                         ok=onset >= ONSET_MIN and whole >= WHOLE_MIN))
    final = aud / 'final.wav'
    out = dict(method='Whisper small on each isolated turn', thresholds=dict(onset=ONSET_MIN, whole=WHOLE_MIN),
               audio_sha256=hashlib.sha256(final.read_bytes()).hexdigest(), failed=[r['turn_id'] for r in rows if not r['ok']], turns=rows)
    out['pass'] = not out['failed']; write(aud / 'voice-check.json', out)
    return out, model


def voice_check(unit: Path, fix=False):
    unit = unit.resolve(); res, model = check_voice(unit); rnd = 0
    while fix and not res['pass'] and rnd < ROUNDS:
        rnd += 1; ovp = unit.parent / 'audio' / 'seed-overrides.json'
        ov = read(ovp) if ovp.exists() else {}
        seeds = {t['id']: t.get('seed', 0) for t in read(unit)['script_turns']}
        for tid in res['failed']:
            ov[tid] = int(ov.get(tid, seeds[tid])) + 7919
        write(ovp, ov); print(f'round {rnd}: re-synthesizing {res["failed"]}', flush=True)
        run_tts(unit, quiet=True); res, model = check_voice(unit, model)
    return dict(pass_=res['pass'], failed=res['failed'], rounds=rnd, worst=sorted(res['turns'], key=lambda r: r['onset'])[:3])


def run_tts(unit: Path, quiet=False):
    py = venv_python('.venv-tts')
    if not py: raise SystemExit('Missing .venv-tts environment: run the installer.')
    kw = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) if quiet else {}
    from .previews import VOICE_LOCK_WAIT, voice_lock
    with voice_lock(wait=VOICE_LOCK_WAIT):  # waits for a UI voice preview instead of running beside it
        for attempt in (1, 2):
            from .llm import unload_local
            freed = unload_local()  # the language model leaves memory before the voice loads (and again before a retry)
            if freed:
                print(f'[voice] Freed the memory of {", ".join(freed)} before the voice', flush=True)
            r = subprocess.run([py, '-m', 'newsreel.tts', '--unit', str(unit)], cwd=ROOT, **kw)
            if r.returncode == 0:
                return
            if attempt == 1 and crashed(r.returncode):  # the voice model's native crash: the turns made are kept, go on
                print(f'[voice] The voice model closed unexpectedly ({r.returncode:#x}); trying once more', flush=True)
                continue
            raise subprocess.CalledProcessError(r.returncode, r.args)


CRASH_CODES = {0xC0000005, 0xC0000409, 0xC0000374}  # Windows: access violation, stack overrun, heap corruption


def crashed(code: int) -> bool:
    """A native crash (Windows NTSTATUS, or a signal on macOS and Linux), not an error the code reported."""
    return code < 0 or (code & 0xFFFFFFFF) in CRASH_CODES


# ---------------- captions ----------------
def _n(t):
    return ''.join(norm_words(t))


def align(text, rec, start, end):
    exp = text.split()
    if not exp or not rec: raise SystemExit(f'No recognized words between {start:.1f}s and {end:.1f}s')
    m = SequenceMatcher(None, [_n(x) for x in exp], [_n(x['word']) for x in rec], autojunk=False)
    words, matched, pending = [], 0, []
    for op, i, j, a, b in m.get_opcodes():
        if op == 'equal':
            matched += j - i
            for k, x in enumerate(exp[i:j]):
                w = rec[a + k]; words.append(dict(text=' '.join(pending + [x]), start=max(start, w['start']), end=min(end, w['end']))); pending = []
        elif i < j:
            if a == b: pending += exp[i:j]; continue
            l = max(start, rec[a]['start']); r = min(end, rec[b - 1]['end'])
            if r <= l: r = l + .05 * (j - i)
            for k, x in enumerate(exp[i:j]):
                words.append(dict(text=' '.join(pending + [x]) if not k else x, start=l + (r - l) * k / (j - i), end=l + (r - l) * (k + 1) / (j - i)))
            pending = []
    if pending and words: words[-1]['text'] += ' ' + ' '.join(pending)
    if matched / len(exp) < .55: raise SystemExit(f'Turn and transcript do not match ({matched}/{len(exp)} words): check the audio. Text: {text[:80]}')
    return words


def spread(text, start, end):
    """Each word of a turn timed in proportion to its length, for a turn whose recognized words did not line up."""
    exp = text.split()
    if not exp:
        return []
    total = sum(len(x) + 1 for x in exp); out, t = [], start
    for x in exp:
        d = (end - start) * (len(x) + 1) / total; out.append(dict(text=x, start=t, end=t + d)); t += d
    return out


def stamp(s):
    ms = round(s * 1000); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); sec, ms = divmod(ms, 1000)
    return f'{h:02}:{m:02}:{sec:02},{ms:03}'


def whisperx_words(segments, wav: Path, language: str, fallback: list) -> list:
    """Word timings from WhisperX's forced alignment (BSD-2, optional: `pip install whisperx`, turned on with
    `voice.aligner: whisperx`) of Whisper's own segments, as Whisper's word dicts ({word, start, end}). Whisper's
    timings stay when WhisperX is missing, fails or aligns no word. Adopt it for a language only after
    compare_timings() shows it is tighter there; Whisper stays the default."""
    try:
        import whisperx
    except ImportError:
        print('[voice] voice.aligner is whisperx but WhisperX is not installed: keeping Whisper\'s word timings', flush=True)
        return fallback
    try:
        audio = whisperx.load_audio(str(wav))
        model, meta = whisperx.load_align_model(language_code=language.split('-')[0], device='cpu')
        got = whisperx.align([dict(start=s['start'], end=s['end'], text=s['text']) for s in segments], model, meta, audio, 'cpu',
                             return_char_alignments=False)
    except Exception as e:  # noqa: BLE001 - an optional model: any failure keeps Whisper's timings
        print(f'[voice] WhisperX alignment failed ({e}): keeping Whisper\'s word timings', flush=True)
        return fallback
    words = [dict(word=w['word'], start=float(w['start']), end=float(w['end'])) for w in got.get('word_segments') or []
             if w.get('start') is not None and w.get('end') is not None]
    return words or fallback


def compare_timings(a: list, b: list, truth: list) -> dict:
    """Mean absolute error (s) of the word starts and ends of two aligners against hand-marked `truth`, all lists of
    {word, start, end} in the same order: how to decide whether WhisperX is tighter on a language."""
    def err(x):
        pairs = list(zip(x, truth))
        return round(sum(abs(p['start'] - q['start']) + abs(p['end'] - q['end']) for p, q in pairs) / max(2 * len(pairs), 1), 4)
    ea, eb = err(a), err(b)
    return {'a': ea, 'b': eb, 'tighter': 'b' if eb < ea else 'a'}


def captions(unit: Path):
    unit = unit.resolve(); d = read(unit); i18n.use(d); aud = unit.parent / 'audio'
    model = whisper_model('base')
    prompt = '. '.join(x for x in [cfg('channel.name', ''), cfg('host.name', '')] + list(cfg('voice.pronunciations') or {}) if x)
    res = model.transcribe(str(aud / 'final.wav'), language=lang(), word_timestamps=True, fp16=False, initial_prompt=prompt[:800])
    rec = [w for s in res['segments'] for w in s.get('words', [])]
    if (cfg('voice.aligner') or 'whisper') == 'whisperx':
        rec = whisperx_words(res['segments'], aud / 'final.wav', lang(), rec)
    out = []
    for t in d['script_turns']:
        a, b = t['start'], t['start'] + t['duration']
        mine = [w for w in rec if w['start'] >= a - .15 and w['end'] <= b + .25]
        text = t.get('caption_text', t['text'])
        try:
            words = align(text, mine, a, b)
        except SystemExit as e:  # the voice check already heard this turn alone: only the timing of its words is unsure
            print(f"[voice] Captions of {t['id']} spread over the turn ({e})", flush=True)
            words = spread(text, a, b)
        out.append(dict(turn_id=t['id'], start=a, end=b, words=words))
    write(aud / 'captions-aligned.json', out)
    srt, n = [], 0
    for c in out:
        cur = []
        for w in c['words'] + [None]:
            if w is None or (cur and (len(' '.join(x['text'] for x in cur + [w])) > 42 or re.search(r'[.?!]$', cur[-1]['text']))):
                if cur:
                    n += 1; srt += [str(n), f'{stamp(cur[0]["start"])} --> {stamp(cur[-1]["end"])}', ' '.join(x['text'] for x in cur), '']
                cur = []
            if w: cur.append(w)
    target = unit.parent / d['outputs']['captions']; target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text('\n'.join(srt), encoding='utf-8')
    return dict(captions=str(target), cues=n)


# ---------------- master ----------------
def loud(path):
    r = subprocess.run([tool('ffmpeg'), '-hide_banner', '-i', str(path), '-af', 'loudnorm=I=-14:TP=-1:print_format=json', '-f', 'null', '-'],
                       capture_output=True, text=True, check=True)
    j = json.loads(re.findall(r'\{\s*"input_i".*?\}', r.stderr, re.S)[-1])
    return float(j['input_i']), float(j['input_tp'])


def _swap(src: Path, dst: Path, tries: int = 60, wait: float = 2.0):
    """src.replace(dst), waiting while Windows keeps dst open (the app playing the old video): two minutes at most."""
    import time
    for k in range(tries):
        try:
            return src.replace(dst)
        except PermissionError:
            if k == 0:
                print(f'[render] {dst.name} is open in another program: waiting for it to close', flush=True)
            if k == tries - 1:
                raise SystemExit(f'Could not replace {dst}: it stayed open in another program (close the video and try again).') from None
            time.sleep(wait)


SILENT_LUFS = -50.0  # quieter than this, a whole episode is silence (speech sits near -20)


def master(mp4: Path, report: Path, target=-14.0, max_tp=-1.5):
    raw = mp4.with_suffix('.raw.mp4')
    if not raw.exists() or raw.stat().st_mtime < mp4.stat().st_mtime - 1:
        raw.unlink(missing_ok=True); _swap(mp4, raw)
    i0, tp0 = loud(raw)
    if i0 < SILENT_LUFS:  # a video without its voice never goes on as if it were done
        raise SystemExit(f'The rendered video has no sound ({i0:.1f} LUFS). See {raw}.')
    gain = target - i0; tmp = mp4.with_suffix('.tmp.mp4')
    for lim_db in (-1.6, -2.0, -2.5, -3.0):
        subprocess.run([tool('ffmpeg'), '-y', '-v', 'error', '-i', str(raw), '-map', '0:v', '-map', '0:a', '-c:v', 'copy',
                        '-af', f'volume={gain:.2f}dB,alimiter=limit={10 ** (lim_db / 20):.4f}:attack=5:release=60:level=false:latency=true',
                        '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', str(tmp)], check=True)
        i1, tp1 = loud(tmp)
        if tp1 <= max_tp and abs(i1 - target) <= .5: break
    else:
        raise SystemExit(f'Master did not converge: {i1:.2f} LUFS, {tp1:.2f} dBTP')
    _swap(tmp, mp4); raw.unlink(missing_ok=True)
    info = dict(target_lufs=target, input_lufs=round(i0, 2), gain_db=round(gain, 2), output_lufs=round(i1, 2), output_tp=round(tp1, 2))
    write(report, info); return info
