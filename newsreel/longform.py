"""Long-form video pipeline (#96, Phase 6): chaptered script, retention structure, own thumbnails.

A channel whose setup wizard template set `content.type: long-form` (#94) makes one longer video
on a topic instead of a daily news episode. The unit is still an episode manifest -- same turns,
voice, scenes, render and `validate --release` -- with a `longform` block that carries what a
long video needs and a news episode does not:

- a **chaptered outline**: each chapter has a title (it becomes the YouTube chapter), a retention
  beat (`hook`, `context`, `deep-dive`, `example`, `counterpoint`, `payoff`, `recap`), a target
  length, the open loop it raises and where that loop pays off;
- a **retention structure**: the hook lands in the first minute, no stretch runs longer than the
  re-hook interval without a chapter turn or a retention beat, and the last chapter pays off the
  promise the hook made instead of trailing off;
- **long-form thumbnails**: three variants with different archetypes (the bandit's arms, #90) and
  hypotheses, written for a browse surface -- fewer, bigger words than a news thumbnail and never
  the title repeated.

`newsreel longform-init <slug> --topic ...` creates the unit, `longform-plan` writes the outline
skeleton, `longform-check` validates the structure and estimates the runtime from the script
(no render, no voice: structure only). `validate` runs the same check for a long-form unit.
See docs/long-form.md.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from .util import cfg, episodes_dir, read, slug, write

BEATS = ('hook', 'context', 'deep-dive', 'example', 'counterpoint', 'payoff', 'recap')
WORDS_PER_SECOND = 2.5  # narration pace used for the runtime estimate before any voice exists


def settings():
    c = (cfg('content') or {}).get('longform') or {}
    return {'min_minutes': float(c.get('min_minutes', 8)), 'max_minutes': float(c.get('max_minutes', 30)),
            'hook_seconds': float(c.get('hook_seconds', 60)),
            'rehook_seconds': float(c.get('rehook_seconds', 180)),
            'thumbnail_max_words': int(c.get('thumbnail_max_words', 4)),
            'min_chapters': int(c.get('min_chapters', 3))}


def is_longform(d):
    return d.get('edition_kind') == 'long-form' or (d.get('longform') or {}).get('type') == 'long-form'


def outline(topic, chapter_titles, target_minutes=12):
    """The retention skeleton for a topic: hook, one deep-dive per middle chapter, payoff, recap.

    Titles are the owner's; the beats, targets and open loops are the structure to fill. Nothing
    here invents script text -- a chapter with an empty `open_loop` fails `longform-check` until
    the writer says what question keeps the viewer watching.
    """
    titles = [t.strip() for t in chapter_titles if t and t.strip()]
    if len(titles) < settings()['min_chapters']:
        raise ValueError(f'a long-form video needs at least {settings()["min_chapters"]} chapters, got {len(titles)}')
    total = float(target_minutes) * 60
    hook = min(settings()['hook_seconds'], total * 0.08)
    recap = min(60.0, total * 0.06)
    middle = (total - hook - recap) / (len(titles) - 1)
    chapters = []
    for i, title in enumerate(titles):
        if i == 0:
            beat, target = 'hook', hook + middle * 0.5
        elif i == len(titles) - 1:
            beat, target = 'payoff', middle * 0.5 + recap
        elif i == 1:
            beat, target = 'context', middle
        else:
            beat, target = 'deep-dive', middle
        chapters.append({'id': f'ch{i + 1}', 'title': title, 'beat': beat,
                         'target_seconds': round(target), 'open_loop': '', 'payoff_of': ''})
    chapters[-1]['payoff_of'] = 'ch1'
    return {'type': 'long-form', 'topic': topic, 'target_minutes': float(target_minutes),
            'promise': '', 'chapters': chapters, 'retention_beats': []}


def init(slug_name, topic, chapter_titles=(), target_minutes=12, today=None, force=False):
    """Create episodes/<slug>/episode.json for a long-form video (content.type must agree)."""
    ctype = cfg('content.type', 'news-episode')
    if ctype != 'long-form' and not force:
        raise SystemExit(f'content.type is {ctype!r}, not "long-form": pick the long-form template in the '
                         'setup wizard, set content.type, or pass --force for a one-off long video.')
    folder = episodes_dir() / slug(slug_name)
    manifest = folder / 'episode.json'
    if manifest.exists():
        return {'action': 'resume', 'episode': str(manifest)}
    for part in ('research', 'script', 'audio', 'video', 'deliverables'):
        (folder / part).mkdir(parents=True, exist_ok=True)
    day = today or date.today().isoformat()
    stem = f'{slug(slug_name)}'
    plan = outline(topic, list(chapter_titles), target_minutes) if chapter_titles else \
        {'type': 'long-form', 'topic': topic, 'target_minutes': float(target_minutes), 'promise': '',
         'chapters': [], 'retention_beats': []}
    write(manifest, {
        'schema_version': 1, 'format': 'episode', 'status': 'initialized', 'edition_kind': 'long-form',
        'timezone': cfg('channel.timezone'), 'language': cfg('channel.language'),
        'run_date': day, 'coverage_date': day, 'publication_date': day, 'historical_reprocess': True,
        'window_start': f'{day}T00:00:00', 'window_end': f'{day}T23:59:59',
        'max_duration_seconds': int(settings()['max_minutes'] * 60),
        'title': topic, 'summary': '', 'description_intro': '',
        'sources': [], 'stories': [], 'script_turns': [], 'chapters': [],
        'longform': plan, 'legal_notice': '',
        'youtube': {'title': '', 'title_variants': [], 'pinned_comment': '', 'end_screen': {'video_id': ''}, 'tags': []},
        'thumbnail': {'lines': [], 'support': '', 'icon': 'lucide:sparkles'}, 'thumbnail_variants': [],
        'shorts': [], 'performance_changes': [], 'distribution_pending': [],
        'qa': {k: {'status': 'pending', 'method': '', 'notes': ''}
               for k in ('fact_check', 'visual_review', 'audio_review', 'editorial_review')},
        'outputs': {'video': f'deliverables/{stem}.mp4', 'thumbnail': f'deliverables/{stem}-thumb-A.png',
                    'description': f'deliverables/{stem}-description.txt', 'captions': f'deliverables/{stem}.srt',
                    'qa': 'deliverables/QA.md', 'sources': 'sources.json'},
    })
    return {'action': 'created', 'episode': str(manifest), 'topic': topic,
            'next': 'Fill longform.promise and each chapter open_loop, write script_turns with a '
                    'chapter_id per turn, then: newsreel longform-check <episode>'}


def plan(unit: Path, chapter_titles, target_minutes=None):
    """(Re)write the outline skeleton of an existing unit, keeping its topic."""
    d = read(unit)
    lf = d.get('longform') or {}
    d['longform'] = outline(lf.get('topic') or d.get('title') or '', list(chapter_titles),
                            target_minutes or lf.get('target_minutes') or 12)
    d['edition_kind'] = 'long-form'
    write(unit, d)
    return {'unit': str(unit), 'chapters': d['longform']['chapters']}


def _turn_seconds(turn):
    if turn.get('duration_seconds'):
        return float(turn['duration_seconds'])
    return len(str(turn.get('text') or '').split()) / WORDS_PER_SECOND


def chapter_stamps(d):
    """YouTube chapter stamps from the script: cumulative turn time per chapter, first at 0."""
    lf = d.get('longform') or {}
    chapters = lf.get('chapters') or []
    per = {c['id']: 0.0 for c in chapters}
    for t in d.get('script_turns') or []:
        if t.get('chapter_id') in per:
            per[t['chapter_id']] += _turn_seconds(t)
    stamps, at = [], 0.0
    for c in chapters:
        stamps.append({'id': c['id'], 'title': c.get('title', ''), 'start': round(at),
                       'seconds': round(per[c['id']])})
        at += per[c['id']]
    return stamps, at


def problems(d):
    """Structural problems of a long-form unit. Empty list = the structure holds."""
    s = settings()
    lf = d.get('longform') or {}
    out = []
    if not lf:
        return ['no longform block: run newsreel longform-init or longform-plan']
    if not str(lf.get('promise') or '').strip():
        out.append('longform.promise is empty: the one sentence the hook promises and the payoff delivers')
    chapters = lf.get('chapters') or []
    if len(chapters) < s['min_chapters']:
        out.append(f'{len(chapters)} chapters; a long-form video needs at least {s["min_chapters"]} '
                   '(YouTube chapters need 3, the first at 0:00)')
    ids = [c.get('id') for c in chapters]
    if len(set(ids)) != len(ids) or not all(ids):
        out.append('chapter ids must exist and be unique')
    for c in chapters:
        if not str(c.get('title') or '').strip():
            out.append(f'chapter {c.get("id")}: no title (it becomes the YouTube chapter)')
        if c.get('beat') not in BEATS:
            out.append(f'chapter {c.get("id")}: beat must be one of {BEATS}')
        if not c.get('target_seconds'):
            out.append(f'chapter {c.get("id")}: no target_seconds')
    if chapters:
        if chapters[0].get('beat') != 'hook':
            out.append('the first chapter is the hook: beat must be "hook"')
        if chapters[-1].get('beat') not in ('payoff', 'recap'):
            out.append('the last chapter must pay off (beat "payoff" or "recap"), not trail off')
        for c in chapters[:-1]:
            if not str(c.get('open_loop') or '').strip():
                out.append(f'chapter {c.get("id")}: no open_loop (the question that carries into the next chapter)')
        if not str(chapters[-1].get('payoff_of') or '').strip():
            out.append('the last chapter needs payoff_of: which chapter\'s promise it resolves')
    target = sum(float(c.get('target_seconds') or 0) for c in chapters)
    if chapters and not s['min_minutes'] * 60 <= target <= s['max_minutes'] * 60:
        out.append(f'chapters target {target / 60:.1f} min; long-form range is '
                   f'{s["min_minutes"]:.0f}–{s["max_minutes"]:.0f} min (content.longform)')
    # the script against the outline
    turns = d.get('script_turns') or []
    if turns:
        known = set(ids)
        stray = sorted({t.get('chapter_id') for t in turns if t.get('chapter_id') not in known})
        if stray:
            out.append(f'turns without a known chapter_id: {stray}')
        stamps, total = chapter_stamps(d)
        if total and not s['min_minutes'] * 60 <= total <= s['max_minutes'] * 60:
            out.append(f'script estimates {total / 60:.1f} min; long-form range is '
                       f'{s["min_minutes"]:.0f}–{s["max_minutes"]:.0f} min')
        if stamps and stamps[0]['seconds'] > s['hook_seconds'] + 90:
            out.append(f'hook chapter runs {stamps[0]["seconds"]}s before the first turn of the story; '
                       f'the promise must land inside {s["hook_seconds"]:.0f}s')
        beats_at = sorted(float(b.get('at_seconds') or 0) for b in lf.get('retention_beats') or [])
        marks = sorted([0.0, *[float(x['start']) for x in stamps[1:]], *beats_at, total])
        gaps = [(round(b - a), round(a)) for a, b in zip(marks, marks[1:]) if b - a > s['rehook_seconds']]
        if gaps:
            out.append(f'retention gap of {gaps[0][0]}s starting at {gaps[0][1]}s with no chapter turn or '
                       f'retention beat (re-hook every {s["rehook_seconds"]:.0f}s: add a beat or split the chapter)')
        for b in lf.get('retention_beats') or []:
            if not str(b.get('what') or '').strip():
                out.append('a retention beat needs "what" (the turn, reveal or question it lands)')
    # long-form thumbnails: own variants, distinct archetypes, browse-surface words
    variants = d.get('thumbnail_variants') or []
    if variants:
        archetypes = [v.get('archetype') for v in variants]
        if len(variants) != 3 or len(set(archetypes)) != 3 or not all(archetypes):
            out.append('long-form thumbnails: 3 variants with 3 different archetypes (the bandit arms, #90)')
        title = str((d.get('youtube') or {}).get('title') or d.get('title') or '').casefold()
        for v in variants:
            words = sum(len(str(x).split()) for x in v.get('lines') or [])
            if not 1 <= words <= s['thumbnail_max_words']:
                out.append(f'thumbnail {v.get("id")}: {words} words; long-form allows 1–{s["thumbnail_max_words"]}')
            if not str(v.get('hypothesis') or '').strip():
                out.append(f'thumbnail {v.get("id")}: no hypothesis')
            if title and ' '.join(v.get('lines') or []).casefold() in title:
                out.append(f'thumbnail {v.get("id")} repeats the title; the thumbnail must add, not echo')
    return out


def check(unit: Path):
    d = read(unit)
    stamps, total = chapter_stamps(d)
    probs = problems(d)
    return {'ok': not probs, 'unit': str(unit), 'topic': (d.get('longform') or {}).get('topic'),
            'estimated_minutes': round(total / 60, 1) if total else None,
            'chapters': stamps, 'problems': probs,
            'note': 'Structure only: no voice, no render. validate --release stays the release gate.'}


def sync_chapters(unit: Path):
    """Write the manifest `chapters` (description stamps) from the script, so they cannot drift."""
    d = read(unit)
    stamps, _ = chapter_stamps(d)
    if len(stamps) < 3 or any(x['seconds'] < 10 for x in stamps[:-1]):
        raise SystemExit('Chapters need at least 3 stamps, each at least 10 s apart (YouTube rule): '
                         'write the script first, then longform-check.')
    d['chapters'] = [{'start': x['start'], 'title': x['title']} for x in stamps]
    write(unit, d)
    return {'unit': str(unit), 'chapters': d['chapters']}
