"""The episode's article for the podcast post (Substack or another newsletter platform).

The text is written in <edition>/script/article.json:
{"subtitle": "one sentence promising what the article delivers",
 "lead": ["opening paragraph"],
 "sections": [{"story_id": "s-topic", "heading": "Topic heading", "paragraphs": ["..."], "takeaways": ["optional"]}],
 "closing": ["optional"]}
Writes deliverables/<stem>-article.html (body to paste in the editor) and -article.json (title, season,
episode, time, counts). Fails a story without a section, a section without a source, a shortened link
in the text, paragraph fields that are not lists, and an article under 600 words.
"""
from __future__ import annotations

import html
import re
from datetime import date
from pathlib import Path

from . import i18n
from .manifest import with_utm
from .util import cfg, read, write

MIN_WORDS = 600


def esc(t):
    return re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', html.escape(t, quote=False))


def season_episode(d):
    pub = date.fromisoformat(d['publication_date'])
    return pub.year, pub.timetuple().tm_yday


def build(manifest: Path):
    manifest = manifest.resolve(); ep = manifest.parent; d = read(manifest); i18n.use(d)
    art = read(ep / 'script' / 'article.json'); src = {s['id']: s for s in d['sources']}
    stories = {s['id']: s for s in d['stories'] if s.get('included')}
    yt = d.get('youtube') or {}; problems = []
    for k in ('lead', 'closing'):
        if k in art and not (isinstance(art[k], list) and all(isinstance(x, str) for x in art[k])):
            problems.append(f'"{k}" must be a list of paragraphs'); art[k] = [art[k]] if isinstance(art[k], str) else []
    for sec in art['sections']:
        for k in ('paragraphs', 'takeaways'):
            v = sec.get(k)
            if v is not None and not (isinstance(v, list) and all(isinstance(x, str) for x in v)):
                problems.append(f'section {sec.get("story_id")}: "{k}" must be a list'); sec[k] = [v] if isinstance(v, str) else []
    if len(art.get('subtitle', '')) > 200: problems.append('subtitle over 200 characters (platforms reject it)')
    covered = [s['story_id'] for s in art['sections']]
    problems += [f'story {s} has no section in the article' for s in stories if s not in covered and stories[s].get('kind') != 'context']
    problems += [f'section {s} is not an included story' for s in covered if s not in stories]
    link = lambda s: f'<a href="{html.escape(with_utm(s["url"]))}">{esc(s.get("description_label") or s["publisher"] + ": " + s["title"])}</a>'
    parts = [f'<p>{esc(p)}</p>' for p in art.get('lead', [])]; texts = list(art.get('lead', [])) + list(art.get('closing', [])); used = []
    for sec in art['sections']:
        sids = stories.get(sec['story_id'], {}).get('source_ids', [])
        if not sids: problems.append(f'section {sec["story_id"]} has no source')
        parts.append(f'<h2>{esc(sec["heading"])}</h2>'); parts += [f'<p>{esc(p)}</p>' for p in sec['paragraphs']]; texts += sec['paragraphs']
        if sec.get('takeaways'): parts.append('<ul>' + ''.join(f'<li>{esc(t)}</li>' for t in sec['takeaways']) + '</ul>'); texts += sec['takeaways']
        links = [link(src[i]) for i in sids if i in src]; used += [i for i in sids if i in src and i not in used]
        if links: parts.append(f'<p><strong>{esc(i18n.label("sources_inline"))}</strong> ' + ' · '.join(links) + '</p>')
    parts += [f'<p>{esc(p)}</p>' for p in art.get('closing', [])]
    dated = lambda s: f' ({esc(str(s["published_at"])[:10])})' if s.get('published_at') else ''
    parts += [f'<h2>{esc(i18n.label("all_sources"))}</h2>', '<ul>' + ''.join(f'<li>{link(src[i])}{dated(src[i])}</li>' for i in used) + '</ul>']
    if yt.get('url'): parts.append(f'<p>{esc(i18n.label("on_youtube"))} <a href="{html.escape(with_utm(yt["url"]))}">{esc(yt.get("title") or d.get("title", ""))}</a></p>')
    parts.append(f'<p><em>{esc(d["legal_notice"])}</em></p>')
    words = sum(len(t.split()) for t in texts)
    if words < MIN_WORDS: problems.append(f'article has {words} words; minimum {MIN_WORDS}')
    dom = cfg('links.short_domain')
    for t in texts:
        if re.search(r'https?://(bit\.ly|short\.io' + (('|' + re.escape(dom)) if dom else '') + r')/', t): problems.append(f'shortened link in the text: {t[:60]}')
    season, number = season_episode(d); stem = Path(d['outputs']['video']).stem
    cover = ep / 'deliverables' / f'{stem}-podcast-cover.png'
    if not cover.exists(): problems.append('square cover missing (newsreel cover --podcast)')
    meta = dict(title=yt.get('title') or d.get('title'), subtitle=art.get('subtitle', ''), video=str(ep / d['outputs']['video']),
                publish_at=yt.get('scheduled_for') or yt.get('published_at'), words=words, sections=len(art['sections']), sources=len(used),
                season=season, episode=number, episode_type='Bonus' if d.get('edition_kind') == 'special' else 'Full',
                cover=str(cover), ok=not problems, problems=problems)
    (ep / 'deliverables' / f'{stem}-article.html').write_text('\n'.join(parts), encoding='utf-8')
    write(ep / 'deliverables' / f'{stem}-article.json', meta)
    return meta
