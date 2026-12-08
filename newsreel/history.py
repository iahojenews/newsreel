"""Editorial history: an index of published stories and a barrier against repeats.

A story repeats another when it has the same `event_key` or shares a source (canonical URL).
A follow-up is allowed only with a documented `follow_up`: the previous references and the new fact
from the coverage day, with a source.
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .util import data_dir, episodes_dir, read, write

LISTINGS = ('https://github.com/trending', 'https://github.com/trending?since=daily')


def canonical(url):
    p = urlsplit(url)
    q = [(k, v) for k, v in parse_qsl(p.query) if not k.lower().startswith('utm_') and k.lower() not in ('fbclid', 'gclid')]
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path.rstrip('/'), urlencode(sorted(q)), ''))


RECURRING = {canonical(u) for u in LISTINGS}


def build(current: Path | None = None):
    entries, incomplete = [], []
    for m in sorted(episodes_dir().glob('*/episode.json')):
        if current and m.resolve() == Path(current).resolve():
            continue
        d = read(m)
        if d.get('status') != 'complete':
            incomplete.append(m.parent.name); continue
        urls = {s['id']: canonical(s['url']) for s in d.get('sources', [])}
        for s in d.get('stories', []):
            if s.get('included'):
                entries.append({'ref': f'{d["coverage_date"]}:{s["id"]}', 'coverage_date': d['coverage_date'],
                                'event_key': s.get('event_key', ''), 'title': s.get('title', ''),
                                'urls': sorted({urls[i] for i in s.get('source_ids', []) if i in urls} - RECURRING)})
    ledger = {'schema_version': 1, 'entries': entries, 'incomplete_editions': incomplete}
    write(data_dir() / 'editorial-history.json', ledger)
    return ledger


def check(manifest: Path):
    d = read(manifest); ledger = build(manifest)
    refs = {e['ref']: e for e in ledger['entries']}
    urls = {s['id']: canonical(s['url']) for s in d.get('sources', [])}
    errors, matches = [], []
    for s in d.get('stories', []):
        if not s.get('included') or s.get('kind') == 'context':
            continue
        key = s.get('event_key', '').strip()
        mine = set() if s.get('kind') == 'explainer' else {urls[i] for i in s.get('source_ids', []) if i in urls} - RECURRING
        dup = {e['ref'] for e in ledger['entries'] if (key and key == e['event_key']) or mine & set(e['urls'])}
        fu = s.get('follow_up') or {}
        prev = set(fu.get('previous_story_refs', []))
        if dup or prev:
            matches.append({'story_id': s['id'], 'previous': sorted(dup | prev)})
            facts = fu.get('new_facts', [])
            ok_facts = bool(facts) and all(f.get('summary') and f.get('source_id') in s.get('source_ids', [])
                                           and f.get('event_date') == d.get('coverage_date') for f in facts)
            ok_refs = bool(prev) and prev <= refs.keys() and dup <= prev
            if not (ok_refs and ok_facts and fu.get('why_material')):
                errors.append(f'{s["id"]}: already covered in {sorted(dup)}; a follow-up needs follow_up with a new fact from today and a source.')
    return {'ok': not errors, 'errors': errors, 'matches': matches,
            'note': 'Compared by event_key and URL. Also read the titles in the history: the same news under another headline gets past this check.'}
