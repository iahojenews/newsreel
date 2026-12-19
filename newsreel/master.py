"""The delivered master of each unit and the metadata contract per platform.

One file per unit goes to every platform, so it has to fit all of them. The contract:

- Short (vertical master): 1080x1920, H.264 + AAC, at most 300 MB, `moov` atom before `mdat`
  (fast start, so uploads and players can read it while streaming), captions burned into the image,
  every text inside the safe areas of YouTube Shorts, TikTok and Reels (`SAFE_AREAS`).
  No end card by default: the last frame loops into the first (scenes_short), so its length is the
  narration plus a tail of 0.5-2.6 s, within shorts.min/max_seconds.
- Episode: 1920x1080, H.264 + AAC, fast start; captions as the .srt sidecar (burned only when
  `video.burn_captions_episode` is true).

`newsreel master-check <unit>` measures the real file (duration, size, bitrate, codecs, atom order)
and says which platforms it fits; with `--all` it measures every edition into
data/master-measurements.csv, which is what the duration and size limits were chosen from.
`newsreel metadata <unit>` writes the per-platform metadata (title, description, tags, language,
privacy, schedule, AI label, cover) in one normalized file and checks each platform's limits.
Platform limits change: check them against the platforms' current documentation (`PLATFORMS`).
`texture_cost` measures what the look's grain and dither (newsreel/look.py) add to a master at the same quality
setting (at most TEXTURE_MAX_INCREASE); `scripts/look_cost.py` renders the reference reel both ways to measure it.
"""
from __future__ import annotations

import csv
import struct
from pathlib import Path

from .util import cfg, data_dir, episodes_dir, probe, read, write

MB = 1024 * 1024
CONTRACT = {
    'short': {'width': 1080, 'height': 1920, 'video_codec': 'h264', 'audio_codec': 'aac', 'max_bytes': 300 * MB, 'faststart': True, 'burned_captions': True},
    'episode': {'width': 1920, 'height': 1080, 'video_codec': 'h264', 'audio_codec': 'aac', 'max_bytes': None, 'faststart': True, 'burned_captions': None},
}
# What each destination accepts (checked 2026-12; confirm in the platform's docs before relying on a limit).
PLATFORMS = {
    'youtube': {'formats': ('episode', 'short'), 'max_seconds': 12 * 3600, 'max_bytes': 256 * 1024 * MB,
                'title_max': 100, 'description_max_bytes': 5000, 'tags_max_chars': 500},
    'youtube_shorts': {'formats': ('short',), 'max_seconds': 180, 'max_bytes': 256 * 1024 * MB,
                       'title_max': 100, 'description_max_bytes': 5000, 'tags_max_chars': 500},
    'tiktok': {'formats': ('short',), 'max_seconds': 600, 'max_bytes': 4 * 1024 * MB, 'caption_max': 2200},
    'substack': {'formats': ('episode',), 'max_seconds': None, 'max_bytes': None},
}

# Safe areas of the vertical master: where each app draws its own UI over the video (title and handle at the bottom,
# like/comment/share buttons on the right, the header on top), as [x0, y0, x1, y1] fractions of the 1080x1920 frame.
# Captions, titles and anything the viewer must read stay out of every one of them (kinetic.CAPTION_SHORT, the edit
# check's `safe_area`). Measured on the apps' overlays (checked 2026-12); confirm against the platforms' guides.
SAFE_AREAS = {
    'youtube_shorts': {'top_bar': [0.0, 0.0, 1.0, 0.045], 'bottom': [0.0, 0.83, 1.0, 1.0], 'right_buttons': [0.86, 0.45, 1.0, 0.83]},
    'tiktok': {'top_bar': [0.0, 0.0, 1.0, 0.04], 'bottom': [0.0, 0.835, 1.0, 1.0], 'right_buttons': [0.87, 0.47, 1.0, 0.83]},
    'reels': {'top_bar': [0.0, 0.0, 1.0, 0.04], 'bottom': [0.0, 0.84, 1.0, 1.0], 'right_buttons': [0.88, 0.5, 1.0, 0.83]},
}


def safe_union() -> dict:
    """The masks of all platforms merged by name (the widest of each): one Short fits every app."""
    out: dict = {}
    for areas in SAFE_AREAS.values():
        for name, (x0, y0, x1, y1) in areas.items():
            a = out.get(name)
            out[name] = [x0, y0, x1, y1] if a is None else [min(a[0], x0), min(a[1], y0), max(a[2], x1), max(a[3], y1)]
    return out


def moov_first(path: Path):
    """True if the 'moov' atom comes before 'mdat' (fast start). None if the file is not an MP4/MOV."""
    seen = []
    with open(path, 'rb') as f:
        size = Path(path).stat().st_size; pos = 0
        while pos + 8 <= size:
            f.seek(pos); head = f.read(8)
            if len(head) < 8:
                break
            n, kind = struct.unpack('>I4s', head)
            if n == 1:
                n = struct.unpack('>Q', f.read(8))[0]
            elif n == 0:
                n = size - pos
            kind = kind.decode('latin-1')
            if kind in ('moov', 'mdat'):
                seen.append(kind)
                if len(seen) == 2 or kind == 'moov':
                    break
            if n < 8:
                return None
            pos += n
    if not seen:
        return None
    return seen[0] == 'moov'


def measure(path: Path):
    path = Path(path)
    info = probe(path)
    v = next((s for s in info['streams'] if s['codec_type'] == 'video'), {})
    a = next((s for s in info['streams'] if s['codec_type'] == 'audio'), {})
    dur = float(info['format'].get('duration') or 0); size = path.stat().st_size
    fps = v.get('avg_frame_rate') or '0/1'
    try:
        num, den = (float(x) for x in fps.split('/')); fps = round(num / den, 2) if den else 0
    except ValueError:
        fps = 0
    return {'file': str(path), 'seconds': round(dur, 2), 'bytes': size, 'mb': round(size / MB, 1),
            'mbps': round(size * 8 / dur / 1e6, 2) if dur else None, 'width': v.get('width'), 'height': v.get('height'),
            'fps': fps, 'video_codec': v.get('codec_name'), 'audio_codec': a.get('codec_name'), 'faststart': moov_first(path)}


def burned(fmt):
    return True if fmt == 'short' else bool(cfg('video.burn_captions_episode', False))


def check(m: dict, fmt: str):
    c = CONTRACT[fmt]; problems = []
    if (m['width'], m['height']) != (c['width'], c['height']):
        problems.append(f'size {m["width"]}x{m["height"]}, contract {c["width"]}x{c["height"]}')
    if m['video_codec'] != c['video_codec'] or m['audio_codec'] != c['audio_codec']:
        problems.append(f'codecs {m["video_codec"]}/{m["audio_codec"]}, contract {c["video_codec"]}/{c["audio_codec"]}')
    if c['max_bytes'] and m['bytes'] > c['max_bytes']:
        problems.append(f'{m["mb"]} MB, contract at most {c["max_bytes"] // MB} MB')
    if c['faststart'] and m['faststart'] is not True:
        problems.append('moov atom is not before mdat (render with -movflags +faststart)')
    if c['burned_captions'] and not burned(fmt):
        problems.append('captions are not burned into the image')
    fits = {}
    for name, p in PLATFORMS.items():
        if fmt not in p['formats']:
            continue
        why = []
        if p['max_seconds'] and m['seconds'] > p['max_seconds']: why.append(f'{m["seconds"]:.0f}s > {p["max_seconds"]}s')
        if p['max_bytes'] and m['bytes'] > p['max_bytes']: why.append(f'{m["mb"]} MB > {p["max_bytes"] // MB} MB')
        fits[name] = {'ok': not why, 'why': why}
    return {'ok': not problems, 'problems': problems, 'fits': fits}


TEXTURE_MAX_INCREASE = .15  # the grain and dither of the look (#188) may cost at most this much file size


def texture_cost(plain: Path, textured: Path, fmt: str) -> dict:
    """What the look's texture pass costs: the same render without and with grain and dither, at the same
    quality setting. Fails above TEXTURE_MAX_INCREASE, or when the textured master leaves the platform contract."""
    a, b = measure(plain), measure(textured)
    inc = (b['bytes'] - a['bytes']) / a['bytes'] if a['bytes'] else 0.0
    r = check(b, fmt)
    problems = list(r['problems'])
    if inc > TEXTURE_MAX_INCREASE:
        problems.append(f'grain and dither add {inc:.0%} to the file (at most {TEXTURE_MAX_INCREASE:.0%}); lower video.look.grain')
    return {'ok': not problems, 'increase': round(inc, 4), 'plain_mbps': a['mbps'], 'textured_mbps': b['mbps'],
            'plain_bytes': a['bytes'], 'textured_bytes': b['bytes'], 'fits': r['fits'], 'problems': problems}


def unit_video(unit: Path):
    unit = Path(unit).resolve(); d = read(unit)
    return d, unit.parent / d['outputs']['video']


def master_check(unit: Path):
    d, video = unit_video(unit)
    fmt = 'short' if d.get('format') == 'short' else 'episode'
    if not video.is_file():
        return {'ok': False, 'format': fmt, 'problems': [f'video missing: {video}']}
    m = measure(video); r = check(m, fmt)
    return {'ok': r['ok'], 'format': fmt, 'measured': m, 'contract': {k: v for k, v in CONTRACT[fmt].items()}, **r}


def measure_all(out: Path | None = None):
    rows = []
    for ep in sorted(episodes_dir().glob('*/episode.json')):
        for unit in [ep, *sorted(ep.parent.glob('shorts/*/short.json'))]:
            d, video = unit_video(unit)
            if not video.is_file():
                continue
            fmt = 'short' if d.get('format') == 'short' else 'episode'
            m = measure(video); r = check(m, fmt)
            rows.append({'edition': ep.parent.name, 'unit': unit.parent.name if fmt == 'short' else 'episode', 'format': fmt,
                         **{k: m[k] for k in ('seconds', 'mb', 'mbps', 'width', 'height', 'fps', 'video_codec', 'audio_codec', 'faststart')},
                         'contract_ok': r['ok'], 'problems': '; '.join(r['problems'])})
    out = out or data_dir() / 'master-measurements.csv'
    if rows:
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open('w', newline='', encoding='utf-8') as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

    def span(fmt, key):
        vals = sorted(r[key] for r in rows if r['format'] == fmt and r[key] is not None)
        return {'n': len(vals), 'min': vals[0], 'median': vals[len(vals) // 2], 'max': vals[-1]} if vals else None
    return {'units': len(rows), 'csv': str(out) if rows else None,
            'episode_seconds': span('episode', 'seconds'), 'episode_mb': span('episode', 'mb'),
            'short_seconds': span('short', 'seconds'), 'short_mb': span('short', 'mb'),
            'outside_contract': [f'{r["edition"]}/{r["unit"]}: {r["problems"]}' for r in rows if not r['contract_ok']]}


# ---------------- metadata contract ----------------
def metadata(unit: Path):
    """Normalized metadata for each platform the unit goes to, with each platform's limits checked."""
    from .manifest import load_unit
    unit = Path(unit).resolve(); d, ep, _ = load_unit(unit)
    short = d.get('format') == 'short'; folder = unit.parent; out = d.get('outputs', {})
    yt = d.get('youtube') or {}
    desc_file = folder / out.get('description', '_')
    description = desc_file.read_text(encoding='utf-8') if desc_file.is_file() else ''
    lang = d.get('language') or ep.get('language') or cfg('channel.language')
    common = {'language': lang, 'ai_generated': True, 'video': out.get('video'),
              'cover': out.get('cover') if short else out.get('thumbnail'), 'captions': out.get('captions'),
              'burned_captions': burned('short' if short else 'episode'), 'publication_date': ep.get('publication_date') or ep.get('run_date')}
    targets = {'youtube_shorts' if short else 'youtube': {
        **common, 'title': (d.get('title') if short else yt.get('title')) or yt.get('title') or '', 'description': description,
        'tags': list(yt.get('tags') or []), 'category': cfg('platforms.youtube.category'),
        'made_for_kids': bool(cfg('platforms.youtube.made_for_kids', False)),
        'notify': bool(cfg('platforms.youtube.notify_shorts' if short else 'platforms.youtube.notify_episode'))}}
    if short and cfg('platforms.tiktok.enabled'):
        from .tiktok_api import caption
        try:
            cap = caption(d, ep)
        except ValueError as e:
            cap = str(e)
        targets['tiktok'] = {**common, 'caption': cap, 'privacy': cfg('platforms.tiktok.api.privacy', 'SELF_ONLY')}
    if not short and cfg('platforms.substack.enabled'):
        targets['substack'] = {**common, 'title': yt.get('title') or d.get('title', ''), 'article': 'deliverables/article.md'}
    problems = []
    for name, m in targets.items():
        p = PLATFORMS[name]
        if 'title_max' in p and not 0 < len(m.get('title') or '') <= p['title_max']: problems.append(f'{name}: title must have 1–{p["title_max"]} characters')
        if 'description_max_bytes' in p and len(m.get('description', '').encode('utf-8')) > p['description_max_bytes']:
            problems.append(f'{name}: description over {p["description_max_bytes"]} bytes')
        if 'tags_max_chars' in p and len(','.join(m.get('tags') or [])) > p['tags_max_chars']: problems.append(f'{name}: tags over {p["tags_max_chars"]} characters')
        if 'caption_max' in p and len(m.get('caption') or '') > p['caption_max']: problems.append(f'{name}: caption over {p["caption_max"]} characters')
        for k in ('title', 'description'):
            if any(c in (m.get(k) or '') for c in '<>') and name.startswith('youtube'): problems.append(f'{name}: {k} has < or >')
    stem = Path(out.get('video', 'video.mp4')).stem
    dest = folder / (Path(out.get('video', 'x')).parent / f'{stem}-metadata.json')
    doc = {'schema_version': 1, 'unit': unit.name, 'format': 'short' if short else 'episode', 'platforms': targets}
    write(dest, doc)
    return {'ok': not problems, 'file': str(dest), 'platforms': sorted(targets), 'problems': problems}
