"""What the welcome wizard checks before it moves on: whether the chosen writer can work here, which sources
answer with recent news, the voice reference with its consent, and the first topics of a channel that is not news.

Each function returns plain data for the native wizard and the web one; nothing here opens a window.
"""
from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .util import brand_dir, brand_rel, cfg

RECENT_HOURS = 48


# ------------------------------------------------------------------ the writer
def writer_status(writer: str, recommend=None) -> dict:
    """{'ok', 'message', 'hardware'} for a writer choice of the wizard: claude, codex, local, hybrid or cloud:<name>."""
    from . import llm, util
    out = {'ok': True, 'message': '', 'hardware': ''}
    if writer in ('claude', 'hybrid'):
        r = util.claude_ready()
        out.update(ok=r['ok'], message=r['error'] or ('Claude Code is installed and signed in.' if r['signed_in'] else
                                                      'Claude Code is installed.'))
    elif writer == 'codex':
        ok = bool(llm.codex_exe())
        out.update(ok=ok, message='Codex is installed.' if ok else
                   'Codex is not installed on this computer. Install it (npm install -g @openai/codex) and run "codex" once to sign in.')
    elif writer.startswith('cloud:'):
        name = writer[6:]
        have = bool(llm.api_key(name))
        out.update(ok=have, message='The key is on this computer.' if have else 'Paste the key of this service below.')
    if writer in ('local', 'hybrid'):
        out['hardware'] = hardware_line(recommend)
    return out


def hardware_line(recommend=None) -> str:
    """One sentence on this computer and the local model that fits it best."""
    from . import hardware
    try:
        rec = (recommend or hardware.recommend)()
    except Exception as e:  # noqa: BLE001 - detection never stops the wizard
        return f'Could not read this computer: {e}'
    hw = rec.get('hardware') or rec.get('machine') or {}
    gb = 1024 ** 3
    vram = (hw.get('vram_bytes') or 0) / gb
    ram = (hw.get('ram_bytes') or 0) / gb
    best = ((rec.get('tasks') or {}).get('script') or {}).get('best')
    machine = f'{ram:.0f} GB of memory' + (f', {vram:.0f} GB of graphics memory' if vram else ', no dedicated graphics card')
    where = ACCELERATOR.get(hw.get('accelerator') or '', '')
    if not best:
        return f'This computer has {machine}: too little for the local models. Choose Claude Code, Codex or a cloud model.' + where
    return f"This computer has {machine}. The best local model for it is {best['tag']} ({best['size_gb']} GB to download)." + where


# Where the local voice and captions run (hardware.accelerator), said to the person.
ACCELERATOR = {'cuda': ' The voice and captions run on the NVIDIA card.',
               'rocm': ' The voice and captions run on the AMD card.',
               'mps': " The voice and captions run on the Mac's graphics chip.",
               'cpu': ' The voice and captions run on the processor, which is slower.'}


# ------------------------------------------------------------------ sources
def check_source(url: str, now: datetime | None = None, get=None, discover: bool = True) -> dict:
    """Does this address give news? {'url', 'feed', 'items', 'recent', 'title', 'error'}: the feed found (a site's
    own feed is discovered), how many items it lists and how many are from the last 48 hours."""
    import feedparser
    from . import make
    now = now or datetime.now(timezone.utc)
    out = {'url': url, 'feed': None, 'items': 0, 'recent': 0, 'title': '', 'error': None}
    get = get or (lambda u: make._get(u, 15))

    def discovered():  # a site's own feed, looked for only when the address is not a feed itself
        try:
            from trafilatura import feeds
            return [f for f in (feeds.find_feed_urls(url) or [])[:1] if f.startswith('http') and f != url]
        except Exception:  # noqa: BLE001 - discovery is a bonus
            return []
    tries = [url, discovered]
    while tries:
        u = tries.pop(0)
        if callable(u):
            tries = u() if discover else []
            continue
        try:
            parsed = feedparser.parse(get(u))
        except Exception as e:  # noqa: BLE001 - an address that does not answer is reported, not raised
            out['error'] = str(e)[:200]; continue
        if parsed.entries:
            recent = 0
            for e in parsed.entries:
                when = e.get('published_parsed') or e.get('updated_parsed')
                if when and now - datetime(*when[:6], tzinfo=timezone.utc) <= timedelta(hours=RECENT_HOURS):
                    recent += 1
            out.update(feed=u, items=len(parsed.entries), recent=recent, title=(parsed.feed.get('title') or '')[:80], error=None)
            return out
    out['error'] = out['error'] or 'no news feed found at this address'
    return out


def source_entry(check: dict) -> dict:
    """A `sources` item from a checked address (the feed when one was found)."""
    from urllib.parse import urlsplit
    url = check.get('feed') or check['url']
    name = check.get('title') or urlsplit(check['url']).netloc.removeprefix('www.') or check['url']
    return {'name': name[:80], 'url': url, 'kind': 'rss' if check.get('feed') else 'site', 'enabled': True, 'weight': 1.0}


def suggest_sources(spec=None) -> list[str]:
    """Feeds of known outlets for the channel's beat, suggested by the research model and kept only if they answer."""
    from . import make
    return make.suggested_feeds(spec or make._spec('research'))


# ------------------------------------------------------------------ voice
CONSENT = ('This voice is mine, or I have the written consent of the person whose voice it is to use it in AI-generated '
           'content. The videos will be labeled as made with AI.')


def set_reference(src: str | Path, by: str, run=None) -> dict:
    """Copies a recording to brand/voice/reference.wav (converted to WAV when needed) and returns the voice patch,
    with the consent the owner confirmed (rule 5 of the skill: a cloned voice only with consent)."""
    from . import util
    if not (by or '').strip():
        raise ValueError('Confirm the consent for this voice first.')
    src = Path(src)
    d = brand_dir() / 'voice'; d.mkdir(parents=True, exist_ok=True)
    dest = d / 'reference.wav'
    if src.suffix.lower() == '.wav':
        if src.resolve() != dest.resolve():
            shutil.copy2(src, dest)
    else:
        (run or util.run)([util.tool('ffmpeg'), '-y', '-v', 'error', '-i', str(src), '-ac', '1', '-ar', '24000', str(dest)])
    return {'voice': {'reference_wav': brand_rel('voice', 'reference.wav'), 'consent': consent(by)}}


def consent(by: str) -> dict:
    """The consent record kept in voice.consent: who confirmed, when and the sentence they confirmed."""
    if not (by or '').strip():
        raise ValueError('Confirm the consent for this voice first.')
    return {'by': by.strip()[:120], 'at': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'text': CONSENT}


def voice_ok() -> bool:
    """The host's voice is settled: the model's own voice, or a reference with its consent recorded."""
    if not (cfg('voice.reference_wav') or ''):
        return True
    return bool((cfg('voice.consent') or {}).get('by'))


# ------------------------------------------------------------------ topics
def add_topics(text: str) -> list[dict]:
    """One topic per non-empty line, in order, into the channel's queue."""
    from . import topics
    out = []
    for line in (text or '').splitlines():
        if line.strip():
            try:
                out.append(topics.add(line.strip()[:200]))
            except SystemExit:  # already in the queue
                pass
    return out


# ------------------------------------------------------------------ recording from the microphone (ffmpeg)
def microphone_input(system: str | None = None, run=None) -> list[str] | None:
    """ffmpeg's input arguments for the default microphone, or None when none is found.
    Windows: the first DirectShow audio device; macOS: AVFoundation's default; Linux: PulseAudio's default."""
    import platform
    import subprocess
    from . import util
    system = system or platform.system()
    if system == 'Darwin':
        return ['-f', 'avfoundation', '-i', ':0']
    if system != 'Windows':
        return ['-f', 'pulse', '-i', 'default']
    run = run or (lambda cmd: subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace',
                                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)))
    r = run([util.tool('ffmpeg'), '-hide_banner', '-list_devices', 'true', '-f', 'dshow', '-i', 'dummy'])
    import re
    for line in (r.stderr or '').splitlines():
        m = re.search(r'"([^"]+)"\s*\(audio\)', line)
        if m:
            return ['-f', 'dshow', '-i', f'audio={m.group(1)}']
    return None


def record(seconds: int = 25, run=None) -> dict:
    """Records the microphone for `seconds` into brand/voice/recording.wav (mono, 24 kHz) and returns its path.
    The owner listens to it and confirms the consent before it becomes the reference."""
    from . import util
    src = microphone_input()
    if not src:
        raise ValueError('No microphone was found on this computer.')
    d = brand_dir() / 'voice'; d.mkdir(parents=True, exist_ok=True)
    dest = d / 'recording.wav'
    (run or util.run)([util.tool('ffmpeg'), '-y', '-v', 'error', *src, '-t', str(int(seconds)), '-ac', '1', '-ar', '24000', str(dest)],
                      capture_output=True)
    if not dest.exists() or dest.stat().st_size < 10_000:
        raise ValueError('The recording came out empty. Check the microphone and try again.')
    return {'file': str(dest), 'seconds': seconds}
