"""Which thumbnail went on air, per video (episode manifest field `thumbnail_published`).

`newsreel thumbs` makes the A/B/C variants and registers them in video/thumbnail-variants.json
(file, sha256, hypothesis). When the video is published, the manifest records what the audience saw:

    "thumbnail_published": {"mode": "single" | "ab_test", "variants": ["A"] | ["A", "B", "C"],
                            "files": {...}, "sha256": {...}, "hypotheses": {...},
                            "set_at": "...", "via": "api" | "browser", "winner": null | "B"}

The YouTube API path records it on upload (the thumbnail it sets is matched by hash); in the browser
the agent runs `newsreel thumb-published`. YouTube's A/B test picks the winner days later:
`newsreel thumb-published <episode> --winner B` adds it. `newsreel thumbs-pending` lists published
episodes without the record, so the metrics never lose which image they belong to.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

from .util import episodes_dir, read, write


def registry(folder: Path):
    f = folder / 'video' / 'thumbnail-variants.json'
    if not f.exists():
        raise SystemExit(f'Missing {f}: run newsreel thumbs first.')
    return {r['id']: r for r in read(f)['variants']}


def by_hash(folder: Path, path: Path):
    h = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    return next((vid for vid, r in registry(folder).items() if r['sha256'] == h), None)


def record(episode: Path, variants=None, mode=None, via='browser', winner=None, now=None):
    episode = Path(episode).resolve(); folder = episode.parent; d = read(episode)
    if d.get('format') == 'short':
        raise SystemExit('Shorts use a cover, not a tested thumbnail.')
    reg = registry(folder); cur = d.get('thumbnail_published') or {}
    if winner and not variants:
        if not cur:
            raise SystemExit('Record the published thumbnail first, then the winner.')
        if winner not in cur.get('variants', []):
            raise SystemExit(f'winner must be one of {cur.get("variants")}')
        cur['winner'] = winner; cur['winner_recorded_at'] = (now or datetime.now(timezone.utc)).isoformat()
        d['thumbnail_published'] = cur; write(episode, d); return cur
    variants = list(variants or [])
    if not variants:
        raise SystemExit('Say which variant went on air (A) or all tested ones (A B C).')
    unknown = [v for v in variants if v not in reg]
    if unknown:
        raise SystemExit(f'Unknown variant {unknown}; registered: {sorted(reg)}')
    for v in variants:
        if hashlib.sha256((folder / reg[v]['file']).read_bytes()).hexdigest() != reg[v]['sha256']:
            raise SystemExit(f'Thumbnail {v} changed after newsreel thumbs; generate it again before recording.')
    mode = mode or ('ab_test' if len(variants) > 1 else 'single')
    rec = {'mode': mode, 'variants': variants, 'files': {v: reg[v]['file'] for v in variants},
           'sha256': {v: reg[v]['sha256'] for v in variants}, 'hypotheses': {v: reg[v].get('hypothesis', '') for v in variants},
           'archetypes': {v: reg[v].get('archetype') for v in variants if reg[v].get('archetype')},
           'set_at': (now or datetime.now(timezone.utc)).isoformat(), 'via': via,
           'winner': winner if winner in variants else (variants[0] if mode == 'single' else None)}
    d['thumbnail_published'] = rec; write(episode, d)
    return rec


def pending():
    out = []
    for m in sorted(episodes_dir().glob('*/episode.json')):
        d = read(m); rec = d.get('thumbnail_published') or {}
        if not (d.get('youtube') or {}).get('video_id'):
            continue
        if not rec:
            out.append({'edition': m.parent.name, 'missing': 'thumbnail_published'})
        elif rec.get('mode') == 'ab_test' and not rec.get('winner'):
            out.append({'edition': m.parent.name, 'missing': 'winner of the A/B test'})
    return {'ok': not out, 'pending': out}
