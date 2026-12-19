"""Edition: dates, manifest creation, UTM links, description and validation.

A "unit" is whatever becomes one video: the episode (`<edition>/episode.json`, format=episode) or a
Short (`<edition>/shorts/<slug>/short.json`, format=short). Both use the same turn format
(`script_turns`), so voice, voice check, captions, scenes and render are the same commands.
"""
from __future__ import annotations

import hashlib
import math
import re
from datetime import date, datetime, time, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

from . import i18n
from .util import cfg, episodes_dir, probe, read, write

KINDS_DATED = ('news', 'repo', 'paper', 'tool')
EDITION_KINDS = ('daily', 'weekly', 'explainer', 'special')


# ---------------- dates ----------------
def window(today: str, coverage: str | None = None, tz: str | None = None):
    run = date.fromisoformat(today)
    target = date.fromisoformat(coverage) if coverage else run - timedelta(days=1)
    if target >= run:
        raise ValueError('Coverage must be before the run day.')
    zone = ZoneInfo(tz or cfg('channel.timezone'))
    return run, target, datetime.combine(target, time.min, zone), datetime.combine(target + timedelta(days=1), time.min, zone)


def resolve_today(now: datetime | None = None):
    """Night routine: from noon to 23:59 the edition is tomorrow's; after midnight, today's."""
    now = now or datetime.now(ZoneInfo(cfg('channel.timezone')))
    return (now.date() + timedelta(days=1) if now.hour >= 12 else now.date()).isoformat()


def init_edition(today: str, coverage: str | None = None, kind: str = 'daily', suffix: str = ''):
    if kind not in EDITION_KINDS:
        raise ValueError(f'kind must be one of {EDITION_KINDS}')
    run, target, start, end = window(today, coverage)
    folder = episodes_dir() / (target.isoformat() + (f'-{suffix}' if suffix else ''))
    manifest = folder / 'episode.json'
    if manifest.exists():
        old = read(manifest)
        if old.get('coverage_date') != target.isoformat():
            raise ValueError('The existing folder holds another coverage date.')
        return {'action': 'resume', 'episode': str(manifest), 'status': old.get('status')}
    for part in ('research', 'script', 'audio', 'video', 'deliverables', 'shorts'):
        (folder / part).mkdir(parents=True, exist_ok=True)
    stem = f'{slug_channel()}-{target.isoformat()}' + (f'-{suffix}' if suffix else '')
    write(manifest, {
        'schema_version': 1, 'format': 'episode', 'status': 'initialized', 'edition_kind': kind,
        'timezone': cfg('channel.timezone'), 'language': cfg('channel.language'),
        'run_date': run.isoformat(), 'coverage_date': target.isoformat(), 'publication_date': run.isoformat(),
        'historical_reprocess': coverage is not None, 'window_start': start.isoformat(), 'window_end': end.isoformat(),
        'max_duration_seconds': cfg('editorial.max_duration_seconds'),
        'title': '', 'summary': '', 'description_intro': '',
        'sources': [], 'stories': [], 'script_turns': [], 'chapters': [],
        'legal_notice': i18n.setting('editorial.legal_notice'),
        'youtube': {'title': '', 'title_variants': [], 'pinned_comment': '', 'end_screen': {'video_id': ''}, 'tags': []},
        'thumbnail': {'lines': [], 'support': '', 'icon': 'lucide:sparkles'}, 'thumbnail_variants': [],
        'shorts': [], 'performance_changes': [], 'distribution_pending': [],
        'qa': {k: {'status': 'pending', 'method': '', 'notes': ''}
               for k in ('fact_check', 'visual_review', 'audio_review', 'editorial_review')},
        'outputs': {'video': f'deliverables/{stem}.mp4', 'thumbnail': f'deliverables/{stem}-thumb-A.png',
                    'description': f'deliverables/{stem}-description.txt', 'captions': f'deliverables/{stem}.srt',
                    'qa': 'deliverables/QA.md', 'sources': 'sources.json'},
    })
    return {'action': 'created', 'episode': str(manifest), 'coverage_date': target.isoformat(),
            'window_start': start.isoformat(), 'window_end': end.isoformat()}


def init_short(episode: Path, slug: str, story_ids: list[str]):
    ep = read(episode)
    folder = episode.parent / 'shorts' / slug
    path = folder / 'short.json'
    if path.exists():
        return {'action': 'resume', 'short': str(path)}
    stem = Path(ep['outputs']['video']).stem + f'-short-{slug}'
    write(path, {
        'schema_version': 1, 'format': 'short', 'slug': slug, 'parent': '../../episode.json',
        'run_date': ep['run_date'], 'coverage_date': ep['coverage_date'], 'language': ep.get('language'),
        'title': '', 'caption': '', 'story_ids': story_ids, 'source_ids': [], 'script_turns': [],
        'legal_notice': '', 'tiktok': {}, 'youtube': {},
        'outputs': {'video': f'{stem}.mp4', 'cover': f'{stem}-cover.png', 'captions': f'{stem}.srt', 'description': f'{stem}-description.txt'},
    })
    return {'action': 'created', 'short': str(path)}


def slug_channel():
    from .util import slug
    return slug(cfg('channel.name'))


def load_unit(path: Path):
    """The unit's manifest plus the episode's (a Short takes sources and stories from it)."""
    path = Path(path).resolve()
    d = read(path)
    if d.get('format') == 'short':
        parent = (path.parent / d['parent']).resolve()
        return d, read(parent), parent
    return d, d, path


# ---------------- links ----------------
URL_RE = re.compile(r'https?://[^\s)\]>"]+')


UTM_SOURCE = 'newsreel.iahoje.news'  # every link the app writes says it came from newsreel, unless the channel sets its own


def utm_source() -> str:
    return cfg('links.utm_source') or UTM_SOURCE


def with_utm(url):
    src = utm_source()
    if not src:
        return url
    parts = urlsplit(url)
    q = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != 'utm_source'] + [('utm_source', src)]
    return urlunsplit(parts._replace(query=urlencode(q, safe='/:@')))


def is_short(url):
    dom = cfg('links.short_domain')
    return bool(dom) and urlsplit(url or '').netloc.lower() == dom.lower() and bool(urlsplit(url).path.strip('/'))


def link_problems(text):
    src = utm_source(); bad = []
    for url in URL_RE.findall(text):
        url = url.rstrip('.,;:')
        if is_short(url):
            continue
        if src and f'utm_source={src}' not in url:
            bad.append(f'{url} (no utm_source={src})')
    return bad


def used_sources(ep):
    return list(dict.fromkeys(sid for s in ep['stories'] if s.get('included') for sid in s.get('source_ids', [])))


def links_pending(ep):
    srcs = {s['id']: s for s in ep['sources']}; out = []
    need_short = cfg('links.shortener', 'none') != 'none'
    for sid in used_sources(ep):
        s = srcs[sid]; target = with_utm(s['url'])
        ok = (not need_short) or (is_short(s.get('short_url')) and s.get('short_target') == target)
        out.append({'id': sid, 'target': target, 'short_url': s.get('short_url'), 'ok': ok})
    return {'ok': all(o['ok'] for o in out), 'shortener': cfg('links.shortener'), 'links': out}


# ---------------- description ----------------
def stamp(seconds):
    total = int(seconds); h, rest = divmod(total, 3600); m, s = divmod(rest, 60)
    return f'{h:02d}:{m:02d}:{s:02d}' if h else f'{m:02d}:{s:02d}'


def source_link(s):
    return s.get('short_url') or with_utm(s['url'])


def description(path: Path):
    d, ep, _ = load_unit(path); i18n.use(d)
    srcs = {s['id']: s for s in ep['sources']}
    limit = cfg('links.description_max_chars', 2000)
    if d.get('format') == 'short':
        ids = d.get('source_ids') or list(dict.fromkeys(i for s in ep['stories'] if s['id'] in d['story_ids'] for i in s['source_ids']))
        text = [d.get('caption') or d.get('title', ''), '']
        text += [f'{srcs[i].get("description_label") or srcs[i]["publisher"]}: {source_link(srcs[i])}' for i in ids]
        if (ep.get('youtube') or {}).get('url'):
            text += ['', i18n.label('full_episode', url=with_utm(ep['youtube']['url']))]
    else:
        if not ep.get('chapters') or ep['chapters'][0].get('start') != 0:
            raise ValueError('Set chapters with the real video times, starting at zero.')
        text = [(ep.get('description_intro') or ep.get('summary', '')).strip(), '', i18n.label('chapters')]
        text += [f'{stamp(c["start"])} {c["title"]}' for c in ep['chapters']]
        text += ['', i18n.label('sources')] + [f'{srcs[i].get("description_label") or srcs[i]["publisher"]}: {source_link(srcs[i])}' for i in used_sources(ep)]
        text += ['', ep['legal_notice']]
    body = '\n'.join(text).strip() + '\n'
    over = len(body) - limit
    if over > 0 and len(text[0]) > over + 60:  # the intro gives up its last words, at a sentence or a word
        cut = text[0][:len(text[0]) - over - 1]
        cut = cut[:cut.rfind('. ') + 1] if cut.rfind('. ') > len(cut) // 2 else cut[:cut.rfind(' ')].rstrip(',;:') + '…'
        text[0] = cut; body = '\n'.join(text).strip() + '\n'
    if len(body) > limit:
        raise ValueError(f'Description has {len(body)} characters; limit {limit}. Use short labels (description_label) and only the sources shown on screen.')
    if '<' in body or '>' in body:
        raise ValueError('YouTube does not accept < or > in the description.')
    out = path.parent / d['outputs']['description']; out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(body, encoding='utf-8')
    if d.get('format') != 'short':
        write(path.parent / d['outputs'].get('sources', 'sources.json'), d['sources'])
        from .references import export
        write(out.parent / (Path(d['outputs']['video']).stem + '-references.json'), export(d))
    return {'description': str(out), 'chars': len(body)}


# ---------------- validation ----------------
def http_url(v):
    p = urlsplit(v) if isinstance(v, str) else None
    return bool(p) and p.scheme in ('http', 'https') and bool(p.netloc) and not p.username


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


APP_BLOCKING = {'voice_check', 'turn_id', 'turn_text', 'output_missing', 'description', 'closing_phrase'}


def _pipeline_checked(path: Path) -> bool:
    """The edition's facts were checked by the pipeline itself, on its current words (factcheck.passed): the key
    production_pending alone is a word anyone writing the file can add, so it never waives anything by itself."""
    from . import factcheck
    try:
        ep_path = load_unit(Path(path).resolve())[2]
        return factcheck.passed(ep_path) or (Path(ep_path).resolve() != Path(path).resolve() and factcheck.passed(path))
    except (OSError, KeyError, ValueError, SystemExit):
        return False


def publishable(path: Path, check=None) -> dict:
    """The publishers' gate. An edition the app made on its own (it carries production_pending) already passed the app's
    own checks (facts against the sources, speech, voice heard back): only what would break the upload blocks it, and
    only when the pipeline's own record shows a passed fact check of its words (_pipeline_checked). Every other
    edition needs the full release check. `check`: the validator (the publishers pass theirs)."""
    v = (check or validate)(path, release=True)
    try:
        d = load_unit(Path(path).resolve())[0]
    except (OSError, KeyError, ValueError, SystemExit):
        return v
    if v['ok'] or 'production_pending' not in d or not _pipeline_checked(path):
        return v
    errs = [e for e in v['errors'] if e['code'] in APP_BLOCKING and not (e['code'] == 'output_missing' and 'qa' in e['message'])]
    return {'ok': not errs, 'errors': errs, 'waived': [e['code'] for e in v['errors'] if e not in errs]}


def validate(path: Path, release=False):
    path = Path(path).resolve(); d, ep, ep_path = load_unit(path); folder = path.parent; i18n.use(d)
    errors = []

    def err(code, msg):
        errors.append({'code': code, 'message': msg})

    finite = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
    sources = {s.get('id'): s for s in ep.get('sources', [])}
    stories = {s.get('id'): s for s in ep.get('stories', [])}
    selected = {k: s for k, s in stories.items() if s.get('included')}
    cov = ep.get('coverage_date'); kind = ep.get('edition_kind', 'daily')

    # dates and research (always on the episode)
    try:
        run, target, begin, end = window(ep['run_date'], cov, ep.get('timezone'))
        if target != run - timedelta(days=1) and not ep.get('historical_reprocess') and kind == 'daily':
            raise ValueError('Coverage before yesterday without historical_reprocess.')
        if ep.get('window_start') != begin.isoformat() or ep.get('window_end') != end.isoformat():
            raise ValueError('Window does not match the civil coverage day.')
    except (KeyError, ValueError, TypeError) as exc:
        err('dates', str(exc))
    for sid, s in sources.items():
        if not http_url(s.get('url')): err('source_url', f'Invalid URL: {sid}')
        if not s.get('publisher') or not s.get('title') or not s.get('accessed_at'): err('source_metadata', f'Source without title, publisher or accessed_at: {sid}')
    if not any(s.get('kind') != 'context' for s in selected.values()):
        err('empty_edition', 'No eligible story included.')
    for sid, s in selected.items():
        if not s.get('title') or not s.get('summary') or not s.get('selection_reason'): err('story_metadata', f'Story without title, summary or selection_reason: {sid}')
        if not s.get('source_ids') or any(x not in sources for x in s['source_ids']): err('story_source', f'Story without valid sources: {sid}')
        if not s.get('event_key'): err('event_key', f'Story without event_key (needed for the history): {sid}')
        k = s.get('kind')
        if k == 'context':
            if not s.get('anchor_story_ids') or any(a not in selected for a in s['anchor_story_ids']): err('context_anchor', f'Context without an included anchor story: {sid}')
            continue
        if k == 'explainer':
            if kind == 'daily': err('story_kind', f'explainer only in weekly, explainer or special editions: {sid}')
            continue
        if k not in KINDS_DATED: err('story_kind', f'Unknown kind: {sid}'); continue
        if s.get('event_date') != cov or s.get('date_status') != 'verified': err('event_date', f'Event outside the coverage day or date not verified: {sid}')
        if s.get('event_at'):
            try:
                inst = datetime.fromisoformat(s['event_at'].replace('Z', '+00:00'))
                if inst.tzinfo is None or inst.astimezone(ZoneInfo(ep.get('timezone') or cfg('channel.timezone'))).date().isoformat() != cov: raise ValueError('outside the day or without a time zone')
            except (TypeError, ValueError) as exc:
                err('event_date', f'{sid}: event_at {exc}')
        ev = s.get('date_evidence') or {}
        if ev.get('source_id') not in s.get('source_ids', []) or not ev.get('explanation'): err('date_evidence', f'No date evidence: {sid}')

    # turns
    turns = d.get('script_turns', [])
    ids = [t.get('id') for t in turns]
    if len(set(ids)) != len(ids) or not all(ids): err('turn_id', 'Missing or repeated turn IDs.')
    for t in turns:
        if not str(t.get('text', '')).strip(): err('turn_text', f'Empty turn: {t.get("id")}')
        if any(x not in selected for x in t.get('story_ids', [])): err('turn_story', f'Turn uses a story that is not included: {t.get("id")}')
        if any(x not in sources for x in t.get('source_ids', [])): err('turn_source', f'Turn cites a source that does not exist: {t.get("id")}')
        low = str(t.get('text', '')).casefold()
        for x in i18n.setting('editorial.forbidden_closings', []):
            if x.casefold() in low: err('closing_phrase', f'Forbidden sign-off phrase ("{x}"): {t.get("id")}')

    from .experiments import stamp_problems
    for p in stamp_problems(d): err('experiment', p)

    # the first seconds (checks.hook): a content scene opens, moves at once and shows the title's promise
    from .checks import hook
    rep_f = folder / 'video' / 'scene-report.json'
    built = read(rep_f) if rep_f.exists() else ({} if release and (folder / d.get('outputs', {}).get('video', '_')).is_file() else None)
    from . import director
    try:  # the shot list (video/shots.json) is what the build draws: the opening and the coherence are checked on it
        shotlist = director.load(path, d)
    except SystemExit as exc:
        shotlist = None; err('shots', str(exc))
    opened = {**d, 'script_turns': director.apply(turns, shotlist)} if shotlist else d
    from .checks import cover_problems, promise_problems, title_proof
    proof = set(promise_problems(opened) if d.get('format') != 'short' else cover_problems(opened))
    soft = []  # editorial.title_proof: warn (auto when no person approves, or accepted) lists the title and cover proofs (#205) without failing
    for p in hook(opened, built):
        if p in proof and title_proof(path) == 'warn': soft.append({'code': 'title_proof', 'message': p})
        else: err('hook', p)
    for p in director.coherence(shotlist) if shotlist else []: err('shots', p)
    if d.get('format') == 'short':  # the day's Shorts open differently (first shot and opening sound, #181)
        from .checks import short_variety
        for p in short_variety(folder): err('variety', p)
    # on-screen titles: at most kinetic.MAX_WORDS words (the voice says the rest)
    from . import kinetic
    for t in turns:
        for sc in t.get('scenes') or []:
            n = kinetic.count_words(sc.get('title') or '')
            if n > kinetic.MAX_WORDS:
                err('title_words', f'{t.get("id")}: scene title of {n} words (at most {kinetic.MAX_WORDS}, {kinetic.WARN_WORDS} reads best): {kinetic.plain(sc["title"])!r}')
            if sc.get('title_style') and sc['title_style'] not in kinetic.VARIANTS:
                err('title_style', f'{t.get("id")}: title_style "{sc["title_style"]}" is not one of {", ".join(kinetic.VARIANTS)}')

    from . import longform
    if d.get('format') != 'short' and longform.is_longform(d):
        for p in longform.problems(d): err('longform', p)

    if not release:
        return {'ok': not errors, 'errors': errors, **({'warnings': soft} if soft else {})}

    # the mute test: a Short read without sound states its hook in the first seconds (kinetic.mute_problems)
    for p in kinetic.mute_problems(d, built): err('mute_test', p)

    from . import references as refs
    for p in refs.field_problems(ep, turns): err('reference', p)
    if d.get('format') != 'short':
        for p in refs.release_problems(ep, folder): err('reference_check', p)

    # ---- delivery ----
    audio = folder / 'audio'
    vc = audio / 'voice-check.json'; final = audio / 'final.wav'
    if not vc.exists(): err('voice_check', 'Missing audio/voice-check.json: run "newsreel voice-check --fix".')
    else:
        rep = read(vc)
        if not rep.get('pass'): err('voice_check', f'Turns failed the voice check: {rep.get("failed")}')
        elif not final.exists() or rep.get('audio_sha256') != sha(final): err('voice_check', 'voice-check.json belongs to another audio file; run it again.')
    for name, label in (('natural-speech.json', 'natural speech'),):
        f = folder / 'script' / name
        if not f.exists() or not read(f).get('ok'): err('speech', f'{label.capitalize()} check missing or failed (newsreel check-speech).')
    out = d.get('outputs', {})
    video = folder / out.get('video', '_')
    if not video.is_file(): err('output_missing', 'Video missing.')
    else:
        info = probe(video); dur = float(info['format']['duration'])
        v = next(s for s in info['streams'] if s['codec_type'] == 'video'); a = next((s for s in info['streams'] if s['codec_type'] == 'audio'), {})
        want = (1080, 1920) if d.get('format') == 'short' else (1920, 1080)
        if (v.get('width'), v.get('height')) != want or v.get('codec_name') != 'h264' or a.get('codec_name') != 'aac':
            err('video_format', f'Video must be {want[0]}x{want[1]} H.264/AAC.')
        from .master import CONTRACT, moov_first
        if moov_first(video) is not True: err('faststart', 'The moov atom must come before mdat (newsreel render writes it with +faststart).')
        cap = CONTRACT['short' if d.get('format') == 'short' else 'episode']['max_bytes']
        if cap and video.stat().st_size > cap: err('master_size', f'Video has {video.stat().st_size // 2**20} MB; the master contract allows {cap // 2**20} MB.')
        if d.get('format') == 'short':
            lo, hi = cfg('shorts.min_seconds'), cfg('shorts.max_seconds') + 6
            if not lo <= dur <= hi: err('short_duration', f'Short is {dur:.1f}s; range {lo}–{hi}s.')
        elif dur > (d.get('max_duration_seconds') or cfg('editorial.max_duration_seconds')) + .5:
            err('video_duration', f'Video is {dur:.0f}s; limit {d.get("max_duration_seconds") or cfg("editorial.max_duration_seconds")}s.')
        m = folder / 'video' / 'master.json'
        if not m.exists() or abs(read(m).get('output_lufs', 0) - read(m).get('target_lufs', -14)) > .5: err('master', 'Audio not mastered (newsreel render does it).')
    warnings = edit_check(path, video, err)
    if soft: warnings = {'warnings': soft + warnings.get('warnings', [])}
    if d.get('format') == 'short':
        if not (folder / out.get('cover', '_')).is_file(): err('cover', 'Short cover missing (newsreel cover).')
        desc = folder / out.get('description', '_')
        if desc.is_file():
            for p in link_problems(desc.read_text(encoding='utf-8')): err('description_link', p)
        else: err('output_missing', 'Short description missing.')
        return {'ok': not errors, 'errors': errors, **warnings}

    # episode only
    if not turns or turns[-1].get('text', '').strip() != str(ep.get('legal_notice', '')).strip():
        err('legal', 'The last turn must be the legal notice.')
    yt = ep.get('youtube') or {}
    lo, hi = cfg('editorial.title_chars')
    for t in [yt.get('title')] + list(yt.get('title_variants') or []):
        if not t or not lo <= len(t) <= hi: err('title_length', f'Title has {len(t or "")} characters (range {lo}–{hi}): {t!r}')
    if cfg('platforms.youtube.ab_test') == 'title_and_thumbnail':
        tv, th = yt.get('title_variants') or [], ep.get('thumbnail_variants') or []
        if len(tv) != 3 or len(set(tv)) != 3: err('ab_titles', 'A/B test: 3 different titles in youtube.title_variants.')
        hyps = [str(v.get('hypothesis', '')).strip().casefold() for v in th]
        if len(th) != 3 or not all(hyps) or len(set(hyps)) != 3: err('ab_thumbs', 'A/B test: 3 thumbnail_variants with different hypotheses.')
        reg = folder / 'video' / 'thumbnail-variants.json'
        if not reg.exists(): err('ab_registry', 'Missing video/thumbnail-variants.json (newsreel thumbs).')
        else:
            for row in read(reg)['variants']:
                f = folder / row['file']
                if not f.is_file() or sha(f) != row['sha256']: err('ab_stale', f'Thumbnail {row["id"]} missing or changed; generate it again.')
                if row['words'] > cfg('editorial.thumbnail_max_words'): err('ab_words', f'Thumbnail {row["id"]} has {row["words"]} words.')
    for key in ('thumbnail', 'description', 'captions', 'qa', 'sources'):
        if not (folder / out.get(key, '_')).is_file(): err('output_missing', f'Output missing: {key}')
    desc = folder / out.get('description', '_')
    if desc.is_file():
        body = desc.read_text(encoding='utf-8')
        for sid in used_sources(ep):
            if source_link(sources[sid]) not in body: err('description_source', f'Description lacks the link for {sid}')
        for p in link_problems(body): err('description_link', p)
    if kind == 'daily' and cfg('editorial.repo_segment'):
        dossier = folder / 'script' / 'depth.json'
        if not dossier.exists() or not read(dossier).get('ok'): err('depth', 'Depth check missing or failed (newsreel check-depth).')
    ch = ep.get('chapters') or []
    if not ch or ch[0].get('start') != 0 or any(not finite(c.get('start')) for c in ch) or [c['start'] for c in ch] != sorted(c['start'] for c in ch):
        err('chapters', 'Chapters must start at zero and increase.')
    for k in ('fact_check', 'visual_review', 'editorial_review'):
        q = ep.get('qa', {}).get(k, {})
        if q.get('status') != 'pass' or not q.get('method') or not q.get('notes'): err('qa_pending', f'Review pending: qa.{k}')
    return {'ok': not errors, 'errors': errors, **warnings}


def edit_check(path: Path, video: Path, err) -> dict:
    """The edit check (nr check-edit) as part of the release gate: what the viewer sees and hears in the MP4.
    video.check.release (checks.gate): auto (default) warns when the channel publishes without a person and blocks
    otherwise, until a person accepts the edition; block fails the release on any problem; warn lists them under
    `warnings`; off skips it. The page video/edit-report.html shows each problem on the timeline."""
    from .checks import gate
    mode = gate('video.check.release', (cfg('video.check') or {}).get('release'), ('auto', 'block', 'warn', 'off'), path)
    if mode == 'off':
        return {}
    if not video.is_file():
        return {}
    from . import check_edit
    r = check_edit.run(path)
    if mode == 'warn':
        return {'warnings': [{'code': 'edit_check', 'message': p['message']} for p in r['problems']]}
    for p in r['problems']:
        err('edit_check', p['message'])
    return {}


def related_pending():
    """Published Shorts whose 'Related video' does not point to the same edition's episode."""
    pending = []
    for m in sorted(episodes_dir().glob('*/episode.json')):
        ep = read(m); eid = (ep.get('youtube') or {}).get('video_id')
        for s in ep.get('shorts') or []:
            if s.get('video_id') and (not eid or s.get('related_video') != eid):
                pending.append({'edition': m.parent.name, 'short': s['video_id'], 'episode': eid})
    return {'ok': not pending, 'pending': pending}
