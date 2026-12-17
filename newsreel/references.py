"""References as first-class data: each source the edition uses, checked to exist and to say what we cite.

A reference is a `sources[]` entry of the episode: `url`, `title`, `publisher`, `published_at` (or
`undated_reason` when the page has no date, e.g. a repository), `type` (TYPES) and `accessed_at`.
Rules (references/research.md §References):

- no reference, no fact: every turn that tells a story cites at least one source (`source_ids`);
- an invented reference is an error: `newsreel check-references <episode>` opens every used URL and
  confirms the page answers and its title matches the recorded one. A page that cannot be read
  automatically (paywall, bot wall) needs a person's check recorded in the source as
  `reference_check: {"status": "manual", "by": "...", "note": "..."}`;
- `validate --release` requires that report, for the current sources, with every reference passing.

The references are exported with the description (`deliverables/<stem>-references.json`) and listed in the
description and the podcast article.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import urllib.error
import urllib.request
from pathlib import Path

from .util import read, write

TYPES = ('article', 'paper', 'repo', 'release', 'announcement', 'docs', 'video', 'dataset', 'social', 'filing', 'other')
UA = 'Mozilla/5.0 (compatible; newsreel reference check)'
STOP = {'the', 'a', 'an', 'of', 'and', 'to', 'in', 'for', 'on', 'with', 'de', 'da', 'do', 'e', 'o', 'os', 'as', 'para', 'com', 'em', 'el', 'la', 'los', 'y'}


def used_ids(ep):
    return list(dict.fromkeys(sid for s in ep.get('stories', []) if s.get('included') for sid in s.get('source_ids', [])))


def reference(s):
    return {'id': s.get('id'), 'url': s.get('url'), 'title': s.get('title'), 'publisher': s.get('publisher'),
            'date': s.get('published_at'), 'undated_reason': s.get('undated_reason'), 'type': s.get('type'),
            'accessed_at': s.get('accessed_at'), 'check': (s.get('reference_check') or {}).get('status')}


def export(ep):
    srcs = {s['id']: s for s in ep.get('sources', [])}
    return [reference(srcs[i]) for i in used_ids(ep) if i in srcs]


def sources_hash(ep):
    keep = [{k: s.get(k) for k in ('id', 'url', 'title')} for s in ep.get('sources', []) if s.get('id') in used_ids(ep)]
    return hashlib.sha256(json.dumps(keep, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def field_problems(ep, turns=None):
    """Structural rules, no network."""
    out = []
    srcs = {s.get('id'): s for s in ep.get('sources', [])}
    for sid in used_ids(ep):
        s = srcs.get(sid) or {}
        if s.get('type') not in TYPES: out.append(f'{sid}: type must be one of {TYPES}')
        if not s.get('published_at') and not s.get('undated_reason'): out.append(f'{sid}: published_at missing (or undated_reason when the page has no date)')
        if not s.get('title') or not s.get('url'): out.append(f'{sid}: title and url are required')
    legal = str(ep.get('legal_notice', '')).strip()
    for t in turns if turns is not None else ep.get('script_turns', []):
        if t.get('story_ids') and not t.get('source_ids') and str(t.get('text', '')).strip() != legal:
            out.append(f'turn {t.get("id")} tells a story without citing a source (source_ids)')
    return out


def words(s):
    return {w for w in re.findall(r'[a-z0-9]+', html.unescape(str(s)).casefold()) if w not in STOP and len(w) > 2}


def page_title(body: str):
    m = re.search(r'<title[^>]*>(.*?)</title>', body, re.S | re.I) or re.search(r'property=["\']og:title["\'][^>]*content=["\']([^"\']+)', body, re.I)
    return ' '.join(html.unescape(m[1]).split()) if m else ''


def fetch(url, timeout=20):
    """(status, final url, first 400 KB of the body as text). Network errors give status 0."""
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html,application/xhtml+xml,*/*;q=0.5'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.geturl(), r.read(400_000).decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, url, ''
    except (urllib.error.URLError, OSError, ValueError) as e:
        return 0, url, str(e)


def judge(s, status, final, body):
    manual = (s.get('reference_check') or {})
    if manual.get('status') == 'manual' and manual.get('by') and manual.get('note'):
        return 'manual', 'checked by a person'
    if status in (401, 402, 403, 429, 451) or (status == 200 and not body.strip()):
        return 'unverifiable', f'HTTP {status}: record a manual check (reference_check) after opening it in the browser'
    if status == 0:
        return 'unreachable', body[:200] or 'network error'
    if status >= 400:
        return 'unreachable', f'HTTP {status}'
    want = words(s.get('title', ''))
    if not want:
        return 'title_mismatch', 'the source has no title to compare'
    seen = words(page_title(body)) | words(body[:60_000])
    share = len(want & seen) / len(want)
    if share < 0.6:
        return 'title_mismatch', f'only {share:.0%} of the recorded title is on the page ({page_title(body)[:80]!r})'
    return 'verified', f'{share:.0%} of the title found' + (f'; redirected to {final}' if final and final != s.get('url') else '')


def check(manifest: Path, get=fetch):
    manifest = Path(manifest).resolve(); ep = read(manifest)
    srcs = {s['id']: s for s in ep.get('sources', [])}
    rows = []
    for sid in used_ids(ep):
        s = srcs.get(sid)
        if not s:
            rows.append({'id': sid, 'status': 'missing', 'detail': 'used by a story but not in sources'}); continue
        status, final, body = get(s['url']) if s.get('url') else (0, '', 'no url')
        verdict, detail = judge(s, status, final, body)
        rows.append({'id': sid, 'url': s.get('url'), 'http': status, 'status': verdict, 'detail': detail})
    fields = field_problems(ep)
    ok = not fields and all(r['status'] in ('verified', 'manual') for r in rows)
    rep = {'ok': ok, 'sources_sha256': sources_hash(ep), 'references': rows, 'field_problems': fields}
    write(manifest.parent / 'script' / 'references.json', rep)
    return rep


def release_problems(ep, folder: Path):
    f = folder / 'script' / 'references.json'
    if not f.exists():
        return ['reference check missing (newsreel check-references)']
    rep = read(f)
    if rep.get('sources_sha256') != sources_hash(ep):
        return ['references.json belongs to other sources; run newsreel check-references again']
    out = [f'{r["id"]}: {r["status"]} ({r.get("detail", "")})' for r in rep.get('references', []) if r['status'] not in ('verified', 'manual')]
    return out
