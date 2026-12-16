"""The host's voice from many short recordings, for a closer clone with the local voice engine (VoxCPM2).

The owner reads a guided list of short sentences (or uploads one file per sentence). Each take is converted to
mono 24 kHz, trimmed and measured (length, level, clipping, background noise). `build()` then:

- transcribes every take with Whisper and keeps those that say their sentence;
- joins the cleanest takes into `brand/voice/reference.wav` (about 18 s), the reference the engine clones from;
- keeps the best single take with its exact text as the continuation prompt (`voice.prompt_wav`/`voice.prompt_text`):
  given audio plus its transcript, VoxCPM2 follows the timbre and the rhythm more closely than from audio alone;
- writes `samples/manifest.jsonl` ({"audio", "text"}), the format of VoxCPM's LoRA fine-tuning, for a later
  training run on a machine with a large GPU (about 20 GB of video memory; 5 to 10 minutes of speech).

Files live in `brand/voice/samples/` (channel data, outside Git).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .util import ROOT, cfg, read, write

SR = 24000


DIR = None  # tests point this elsewhere; None = the open channel's brand/voice/samples


def _dir():
    from .util import brand_dir
    return DIR if DIR is not None else brand_dir() / 'voice' / 'samples'


MIN_S, MAX_S, REF_S = 1.5, 15.0, 18.0

# Short sentences that together cover the sounds of the language, questions, numbers, foreign names and a news
# tone. Original text, written for this list.
SCRIPTS = {
    'pt': [
        'Bom dia! Aqui estão as principais notícias de hoje.',
        'A empresa anunciou um novo modelo de inteligência artificial.',
        'Será que essa mudança chega ao Brasil ainda este ano?',
        'O lançamento aconteceu na terça-feira, em São Francisco.',
        'São dois milhões e trezentos mil usuários em apenas uma semana.',
        'Os pesquisadores publicaram os resultados nesta manhã.',
        'Isso muda o jogo para quem trabalha com programação.',
        'O preço caiu de quarenta e nove para vinte e nove reais.',
        'Vamos entender o que está por trás dessa decisão.',
        'A ferramenta é gratuita e funciona direto no navegador.',
        'O Google, a OpenAI e a Anthropic disputam o mesmo espaço.',
        'Fique comigo, porque a próxima notícia é surpreendente.',
        'O governo brasileiro discute regras para o setor.',
        'Agora, a parte que mais importa para você.',
        'O código está aberto e qualquer pessoa pode contribuir.',
        'Em resumo: mais rápido, mais barato e mais preciso.',
        'Por que tanta gente está falando disso hoje?',
        'A nova versão chega para iPhone, Android e Windows.',
        'O relatório aponta riscos, mas também oportunidades.',
        'Uma startup de Florianópolis levantou dez milhões de dólares.',
        'Calma, ainda não está disponível para todo mundo.',
        'O assistente agora entende áudio, imagem e vídeo.',
        'Especialistas pedem cuidado com a privacidade dos dados.',
        'É a maior atualização desde o lançamento do produto.',
        'Você já testou? Me conta nos comentários.',
        'O chip novo consome metade da energia do anterior.',
        'A votação ficou para a semana que vem, em Brasília.',
        'Isso foi tudo por hoje. Obrigado pela companhia!',
        'Amanhã tem mais, no mesmo horário. Até lá!',
        'Lembre-se: confira sempre a fonte antes de compartilhar.',
    ],
    'en': [
        "Good morning! Here are today's top stories.",
        'The company announced a new artificial intelligence model.',
        'Will this change reach other countries this year?',
        'The launch happened on Tuesday, in San Francisco.',
        'That is two point three million users in a single week.',
        'The researchers published their results this morning.',
        'This changes the game for anyone who writes code.',
        'The price dropped from forty-nine to twenty-nine dollars.',
        "Let's look at what is behind this decision.",
        'The tool is free and runs right in the browser.',
        'Google, OpenAI and Anthropic are chasing the same market.',
        'Stay with me, because the next story is a surprise.',
        'Lawmakers are debating new rules for the industry.',
        'Now, the part that matters most to you.',
        'The code is open and anyone can contribute.',
        'In short: faster, cheaper and more accurate.',
        'Why is everyone talking about this today?',
        'The new version ships for iPhone, Android and Windows.',
        'The report points to risks, but also to opportunities.',
        'A small startup just raised ten million dollars.',
        'Hold on, it is not available to everyone yet.',
        'The assistant now understands audio, images and video.',
        'Experts urge caution about data privacy.',
        'It is the biggest update since the product launched.',
        'Have you tried it? Tell me in the comments.',
        'The new chip uses half the power of the old one.',
        'The vote was pushed to next week.',
        "That's all for today. Thanks for listening!",
        'More tomorrow, same time. See you then!',
        'Remember: always check the source before you share.',
    ],
}


def language() -> str:
    return str(cfg('channel.language') or 'en')


def script(lang: str | None = None) -> list[str]:
    code = (lang or language()).lower()
    return SCRIPTS.get(code.split('-')[0]) or SCRIPTS['en']


def _ffmpeg() -> str:
    from .util import tool
    try:
        return tool('ffmpeg')
    except Exception:  # noqa: BLE001 - fall back to the one on PATH
        return shutil.which('ffmpeg') or 'ffmpeg'


def _decode(path: Path):
    import numpy as np
    r = subprocess.run([_ffmpeg(), '-v', 'error', '-i', str(path), '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, dtype=np.float32)


def _save(path: Path, x):
    """Writes mono float samples as a 16-bit WAV at SR (FFmpeg: no extra Python package needed)."""
    import numpy as np
    subprocess.run([_ffmpeg(), '-y', '-v', 'error', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', '-', str(path)],
                   input=np.asarray(x, dtype=np.float32).tobytes(), check=True)


def measure(x) -> dict:
    """Length, level, clipping and background noise of one take, with the problems in plain words."""
    import numpy as np
    seconds = len(x) / SR
    if not len(x):
        return {'seconds': 0, 'problems': ['The recording is empty.'], 'ok': False}
    frame = int(SR * .03); n = len(x) // frame
    rms = np.sqrt(np.mean(x[:n * frame].reshape(n, frame) ** 2, axis=1) + 1e-12) if n else np.array([1e-6])
    db = 20 * np.log10(rms)
    level, floor = float(np.percentile(db, 90)), float(np.percentile(db, 10))
    peak = float(np.abs(x).max()); clipped = float(np.mean(np.abs(x) > .985))
    problems = []
    if seconds < MIN_S:
        problems.append('Too short: read the whole sentence.')
    if seconds > MAX_S:
        problems.append('Too long: one sentence per recording.')
    if level < -38:
        problems.append('Too quiet: get closer to the microphone.')
    if clipped > .001:
        problems.append('Distorted: move a little away from the microphone or lower the input volume.')
    if level - floor < 18:
        problems.append('Too much background noise: record in a quieter room.')
    return {'seconds': round(seconds, 2), 'level_db': round(level, 1), 'noise_db': round(floor, 1), 'snr_db': round(level - floor, 1),
            'peak': round(peak, 3), 'problems': problems, 'ok': not problems}


def index() -> dict:
    f = _dir() / 'samples.json'
    return read(f) if f.exists() else {'language': language(), 'takes': {}}


def state() -> dict:
    """The guided list with the take recorded for each sentence, for the page."""
    idx = index(); lang = idx.get('language') or language(); takes = idx.get('takes') or {}
    rows = [{'n': i, 'text': s, **(takes.get(str(i)) or {})} for i, s in enumerate(script(lang))]
    good = [r for r in rows if r.get('ok')]
    return {'language': lang, 'rows': rows, 'recorded': sum(1 for r in rows if r.get('file')), 'good': len(good),
            'seconds': round(sum(r.get('seconds', 0) for r in good), 1), 'built': idx.get('built')}


def save(n: int, data: bytes) -> dict:
    """Converts, trims and measures the take for sentence `n`, and records it."""
    lines = script(index().get('language'))
    if not 0 <= n < len(lines):
        raise ValueError('No such sentence.')
    if len(data) > 25 * 1024 * 1024:
        raise ValueError('The recording must be under 25 MB.')
    _dir().mkdir(parents=True, exist_ok=True)
    out = _dir() / f'{n:02d}.wav'
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / 'in'; src.write_bytes(data)
        trim = 'silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.15,areverse,' \
               'silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.25,areverse'
        r = subprocess.run([_ffmpeg(), '-y', '-v', 'error', '-i', str(src), '-af', f'highpass=f=60,{trim}', '-ac', '1', '-ar', str(SR),
                            '-t', '30', str(out)], capture_output=True, text=True)
    if r.returncode:
        raise ValueError('This file could not be read as audio.')
    m = measure(_decode(out))
    idx = index(); idx.setdefault('language', language())
    idx.setdefault('takes', {})[str(n)] = {'file': out.relative_to(ROOT).as_posix(), **m}
    idx.pop('built', None)
    write(_dir() / 'samples.json', idx)
    return idx['takes'][str(n)]


def remove(n: int):
    idx = index(); t = (idx.get('takes') or {}).pop(str(n), None)
    if t:
        (ROOT / t['file']).unlink(missing_ok=True)
        idx.pop('built', None); write(_dir() / 'samples.json', idx)


def _words(s: str) -> list[str]:
    from .scenes import norm
    return norm(s)


def _match(said: str, text: str) -> float:
    import difflib
    return difflib.SequenceMatcher(None, _words(said), _words(text), autojunk=False).ratio()


def build() -> dict:
    """Checks every good take against its sentence, then writes the reference, the continuation prompt and the
    fine-tuning manifest, and points the voice settings at them."""
    import numpy as np
    from . import config_model as cm
    from .audio import lang as whisper_lang, whisper_model
    st = state(); lines = {r['n']: r for r in st['rows'] if r.get('ok') and r.get('file')}
    if len(lines) < 5:
        raise SystemExit(f'Record at least 5 sentences without problems first ({len(lines)} so far).')
    print(f'Checking {len(lines)} recordings against their sentences…', flush=True)
    model = whisper_model('small'); lang = whisper_lang()
    idx = index(); takes = idx['takes']; kept = []
    for n, r in sorted(lines.items()):
        heard = model.transcribe(str(ROOT / r['file']), language=lang, fp16=False)['text'].strip()
        score = _match(heard, r['text'])
        takes[str(n)].update(heard=heard, match=round(score, 2))
        if score < .8:
            takes[str(n)]['problems'] = [f'It does not say the sentence (heard: "{heard}"). Record it again.']; takes[str(n)]['ok'] = False
            print(f'  {n + 1:02d} ✗ {heard}', flush=True)
        else:
            kept.append((r['snr_db'] + 10 * score, n)); print(f'  {n + 1:02d} ✓', flush=True)
    if len(kept) < 3:
        write(_dir() / 'samples.json', idx)
        raise SystemExit('Fewer than 3 recordings say their sentence clearly. Record them again in a quiet room.')
    kept.sort(reverse=True)
    from .util import brand_dir, brand_rel
    voice = brand_dir() / 'voice'; parts, total, gap = [], 0.0, np.zeros(int(SR * .35), dtype=np.float32)
    for _score, n in kept:
        x = _decode(ROOT / takes[str(n)]['file']); parts += [x, gap]; total += len(x) / SR
        if total >= REF_S:
            break
    ref = np.concatenate(parts[:-1]); ref *= .7 / max(float(np.abs(ref).max()), 1e-6)
    _save(voice / 'reference.wav', ref)
    best = kept[0][1]; prompt = voice / 'prompt.wav'
    x = _decode(ROOT / takes[str(best)]['file']); _save(prompt, x * (.7 / max(float(np.abs(x).max()), 1e-6)))
    with open(_dir() / 'manifest.jsonl', 'w', encoding='utf-8') as f:
        for _score, n in sorted(kept, key=lambda k: k[1]):
            f.write(json.dumps({'audio': str(ROOT / takes[str(n)]['file']), 'text': script(st['language'])[n]}, ensure_ascii=False) + '\n')
    idx['built'] = {'reference_seconds': round(len(ref) / SR, 1), 'takes': len(kept), 'prompt': best}
    write(_dir() / 'samples.json', idx)
    r = cm.save({'voice': {'reference_wav': brand_rel('voice', 'reference.wav'), 'prompt_wav': brand_rel('voice', 'prompt.wav'),
                           'prompt_text': script(st['language'])[best]}})
    print(json.dumps({'reference_seconds': idx['built']['reference_seconds'], 'takes': len(kept),
                      'manifest': str(_dir() / 'manifest.jsonl'), 'saved': r.get('saved')}), flush=True)
    return idx['built']


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ['build']:
        try:
            build()
        except SystemExit as e:
            print(str(e), flush=True); return 1
        return 0
    print(json.dumps(state(), ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
