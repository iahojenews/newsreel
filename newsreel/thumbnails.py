"""Which thumbnail went on air, per video (episode manifest field `thumbnail_published`).

`newsreel thumbs` makes the A/B/C variants and registers them in video/thumbnail-variants.json
(file, sha256, hypothesis). When the video is published, the manifest records what the audience saw:

    "thumbnail_published": {"mode": "single" | "ab_test", "variants": ["A"] | ["A", "B", "C"],
                            "files": {...}, "sha256": {...}, "hypotheses": {...},
                            "titles": {"A": "..."}, "patterns": {"A": "question"}, "concepts": {"A": "paradox"},
                            "title": "...", "set_at": "...", "via": "api" | "browser", "winner": null | "B"}

`titles`/`patterns`/`concepts` pair each variant with its title (title_options, the same letter), how the title is
built (question, duel, number) and the thumbnail's concept (paradox, big-number, evidence, ...), so the retention
report (`nr retention --all`, #192) groups click-through and 30 s retention by the packaging that shipped (#205).
`shipped()` names it: the single variant, or the A/B test's winner once recorded.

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


def title_pattern(title: str) -> str:
    from .packaging import title_pattern as tp
    return tp(title)


def shipped(d: dict) -> dict | None:
    """The packaging the audience got: {variant, title, pattern, concept, mode}; variant None while an A/B test has
    no winner (the test's arms were shown alike). None when nothing was recorded."""
    rec = d.get('thumbnail_published') or {}
    if not rec.get('variants'):
        return None
    v = rec.get('winner') or (rec['variants'][0] if rec.get('mode') == 'single' else None)
    title = (rec.get('titles') or {}).get(v) if v else None
    if v == 'A' and not title:
        title = rec.get('title') or d.get('title')
    return {'variant': v, 'mode': rec.get('mode'), 'title': title,
            'pattern': (rec.get('patterns') or {}).get(v) or (title_pattern(title) if title else None),
            'concept': (rec.get('concepts') or {}).get(v) or ((rec.get('archetypes') or {}).get(v) or {}).get('concept')}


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
    titles = {o.get('id'): o for o in d.get('title_options') or [] if o.get('id') and o.get('title')}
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
           'titles': {v: titles[v]['title'] for v in variants if v in titles},
           'patterns': {v: titles[v].get('pattern') or title_pattern(titles[v]['title']) for v in variants if v in titles},
           'concepts': {v: reg[v].get('concept') or (reg[v].get('archetype') or {}).get('concept') or
                        (reg[v].get('archetype') or {}).get('archetype') for v in variants},
           'title': d.get('title'),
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
