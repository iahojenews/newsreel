"""Retention by shot (issue #192): map the YouTube retention curve onto the edit and learn from it.

`metrics-collect` stores the whole retention curve (audienceWatchRatio by elapsedVideoTimeRatio, 100 points) of each
YouTube video on every pull, in data/retention.jsonl, next to the metrics rows. This module lines that curve up with
the edit the viewer saw: the per-shot `timeline` of video/scene-report.json (written by `scenes.build` with
`check_edit.scene_timeline`), turned into shots by `check_edit.shot_timeline`.

- `align`: for every shot, retention at its start and end, what it lost, its slope relative to the video's own
  average slope (`rel_slope`: 0 = the video's average pace, +1 = lost nothing, -1 = lost twice as fast) and whether
  a local bump (a rewatch) falls inside it.
- `nr retention <unit>`: video/retention-report.json and .html (the curve over the shot thumbnails, beats and
  sounds) with the three steepest drops and the three best holds in plain words.
- `nr retention --all`: per-feature relative slopes across editions (scene kind, shot size, transition, shot
  length, beat type, text load, real media, 3D hero, section), each with its sample size and 95 % interval, or
  "not enough data" under the documented minimum. Written to data/retention/table.json.
- `planner_prior` / `suggest`: the table read as a prior by the director and rhythm planners, behind
  `video.learn_from_retention` (suggest | apply | off, default suggest). `apply` only takes effect after
  `nr retention --promote` ran the off-policy gate (`ope.promotion_gate`, the same gate as `nr ope-check`) and it
  passed for the current table; otherwise the planners stay in `suggest` and only list what they would change.

- packaging (#205): each video's shipped packaging (thumbnails.shipped: the thumbnail variant, its concept and how
  the title is built) joined with its click-through (impressions_ctr, metrics-manual) and its retention at 30 s
  (from the stored curve). `nr retention --all` groups both by variant, concept and title pattern under
  `formats.<fmt>.packaging`, with the same minimums, so a packaging choice is measured, not taste.

A correlation between what was on screen and when people left is a hint, never a cause: every number carries its
sample size, and nothing is ranked under the minimum.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from html import escape
from pathlib import Path

from . import check_edit
from .util import cfg, data_dir, episodes_dir, read, write

SCHEMA = 1
MODES = ('suggest', 'apply', 'off')
DEFAULTS = {
    'bump': 0.01,            # a rise of the curve this large between two points is a rewatch bump
    'opening_seconds': 3.0,  # shots starting before this are the opening drop: only the `section` feature sees them
    'min_videos': 5,         # fewer published videos with a curve and a timeline: "not enough data", nothing ranked
    'min_value_videos': 3,   # a feature value needs shots in at least this many videos
    'top': 3,                # drops and holds named in the report
    'prefer': 1.25,          # planner weight of a feature value measured better than average (apply mode)
    'cap': 0.75,             # ... and of one measured worse
}
FEATURES = ('kind', 'shot_size', 'transition', 'length', 'beat', 'text_load', 'evidence', 'hero_3d', 'section')
T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
       12: 2.179, 15: 2.131, 20: 2.086, 25: 2.060, 30: 2.042}


def settings() -> dict:
    conf = cfg('video.retention') or {}
    return {**DEFAULTS, **(conf if isinstance(conf, dict) else {})}


# ------------------------------------------------------------------ storage
def log_file() -> Path:
    return data_dir() / 'retention.jsonl'


def folder() -> Path:
    return data_dir() / 'retention'


def normalize(curve) -> list[list[float]]:
    """[[elapsedVideoTimeRatio, audienceWatchRatio], ...] sorted, numeric, ratio inside 0..1, one value per ratio."""
    pts = {}
    for p in curve or []:
        try:
            r, w = float(p[0]), float(p[1])
        except (TypeError, ValueError, IndexError):
            continue
        if 0 <= r <= 1 and math.isfinite(w):
            pts[round(r, 4)] = w
    return [[r, pts[r]] for r in sorted(pts)]


def store(u: dict, read_at: datetime, curve, source: str = 'youtube_analytics_api', windows=None) -> dict | None:
    """Append one pull of a video's whole curve to data/retention.jsonl (nothing is overwritten)."""
    pts = normalize(curve)
    if not pts:
        return None
    pub = u.get('published_at')
    pub = pub.isoformat() if isinstance(pub, datetime) else pub
    row = {'schema': SCHEMA, 'platform': u.get('platform', 'youtube'), 'format': u.get('format'), 'video': u['video'],
           'edition': u.get('edition'), 'unit': u.get('unit'), 'published_at': pub, 'read_at': read_at.isoformat(),
           'windows': list(windows or []), 'source': source, 'points': len(pts), 'curve': pts}
    f = log_file(); f.parent.mkdir(parents=True, exist_ok=True)
    with f.open('a', encoding='utf-8') as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + '\n')
    return row


def pulls(video: str | None = None) -> list[dict]:
    f = log_file()
    if not f.exists():
        return []
    rows = [json.loads(ln) for ln in f.read_text(encoding='utf-8').splitlines() if ln.strip()]
    return [r for r in rows if video is None or r.get('video') == video]


def latest(video: str) -> dict | None:
    rows = pulls(video)
    return max(rows, key=lambda r: r.get('read_at') or '') if rows else None


# ------------------------------------------------------------------ alignment
def at(curve: list[list[float]], r: float) -> float:
    """The curve at ratio r, linearly interpolated (flat before the first point and after the last)."""
    if r <= curve[0][0]:
        return curve[0][1]
    for (a, wa), (b, wb) in zip(curve, curve[1:]):
        if r <= b:
            return wa + (wb - wa) * ((r - a) / (b - a) if b > a else 0.0)
    return curve[-1][1]


def length_bucket(s: float) -> str:
    return '<2 s' if s < 2 else '2-4 s' if s < 4 else '4-8 s' if s < 8 else '8 s+'


def words_bucket(n) -> str:
    if not isinstance(n, (int, float)):
        return 'unknown'
    return 'none' if n == 0 else '1-5' if n <= 5 else '6-12' if n <= 12 else '13+'


def _flag(shot: dict, *keys):
    for k in keys:
        if k in shot:
            return 'yes' if shot[k] else 'no'
    return 'unknown'


def features(shot: dict, duration: float, s: dict | None = None, evidence_kinds=None) -> dict:
    """The traits a shot is aggregated by. A trait the edit did not record is 'unknown', never guessed; the
    director (#183) adds shot size, beat and 3D hero to the scene timeline as it learns them."""
    s = s or DEFAULTS
    kinds = evidence_kinds if evidence_kinds is not None else check_edit.settings('episode')['evidence_kinds']
    start = shot['start']
    section = shot.get('section') or ('opening' if start < s['opening_seconds'] else 'closing' if start >= .9 * duration else 'body')
    ev = shot.get('evidence')
    return {'kind': shot.get('type') or 'unknown', 'shot_size': shot.get('size') or shot.get('shot_size') or 'unknown',
            'transition': shot.get('transition') or 'none', 'length': length_bucket(shot['length']),
            'beat': shot.get('beat') or 'unknown', 'text_load': words_bucket(shot.get('words')),
            'evidence': ('yes' if ev else 'no') if ev is not None else ('yes' if shot.get('type') in kinds else 'no'),
            'hero_3d': _flag(shot, 'hero_3d', 'three_d'), 'section': section}


def align(curve, shots: list[dict], duration: float, s: dict | None = None) -> dict:
    """Retention at the start and end of every shot, its slope against the video's own average and rewatch bumps.

    `shots`: [{start, end, length, ...}] (check_edit.shot_timeline). Retention values are audienceWatchRatio
    (share of views still watching; above 1 with rewatches)."""
    s = {**DEFAULTS, **(s or {})}
    pts = normalize(curve)
    if not pts or not shots or not duration:
        return {'duration': duration, 'shots': [], 'average_slope': None, 'step_seconds': None}
    first, last = at(pts, 0.0), at(pts, 1.0)
    span = max(duration * (1 - pts[0][0]), 1e-6)
    avg = (last - first) / span  # retention per second over the video (negative: losing viewers)
    step = duration / max(len(pts), 1)
    scale = max(abs(avg), 1e-4)
    out = []
    for i, x in enumerate(shots):
        a, b = max(0.0, x['start']), min(duration, x['end'])
        ln = max(b - a, 1e-6)
        r0, r1 = at(pts, a / duration), at(pts, b / duration)
        slope = (r1 - r0) / ln
        inside = [k for k, (r, _) in enumerate(pts) if a / duration <= r <= b / duration]
        rises = [pts[k][1] - pts[k - 1][1] for k in inside if k > 0]
        bump = max(rises, default=0.0)
        out.append({**x, 'index': i, 'retention_start': round(r0, 4), 'retention_end': round(r1, 4), 'lost': round(r0 - r1, 4),
                    'expected_loss': round(-avg * ln, 4), 'slope': round(slope, 5), 'rel_slope': round((slope - avg) / scale, 3),
                    'points': len(inside), 'measurable': ln >= step, 'rewatch': bump >= s['bump'],
                    'rewatch_gain': round(bump, 4) if bump >= s['bump'] else 0.0,
                    'features': features({**x, 'start': a, 'length': ln}, duration, s)})
    return {'duration': round(duration, 3), 'points': len(pts), 'step_seconds': round(step, 3), 'start': round(first, 4),
            'end': round(last, 4), 'average_slope': round(avg, 6), 'shots': out}


def clock(t: float) -> str:
    t = int(round(t))
    return f'{t // 60}:{t % 60:02d}'


def describe(x: dict) -> str:
    kind = x.get('type') or 'unnamed'
    title = f' "{x["title"]}"' if x.get('title') else ''
    return f'the {x["length"]:.0f} s {kind} shot{title} at {clock(x["start"])}'


def highlights(aligned: dict, s: dict | None = None) -> dict:
    """The steepest drops and the best holds, named in plain words with the shot that was on screen."""
    s = {**DEFAULTS, **(s or {})}
    shots = aligned['shots']
    drops = sorted([x for x in shots if x['lost'] > 0], key=lambda x: -x['lost'])[:s['top']]
    pool = [x for x in shots if x['measurable'] and x['features']['section'] != 'opening'] or shots
    holds = sorted(pool, key=lambda x: (-x['rel_slope'], -x['length']))[:s['top']]
    say_drop = [f'lost {x["lost"] * 100:.1f}% of viewers during {describe(x)}'
                + (f' (the average pace loses {x["expected_loss"] * 100:.1f}% in as long)' if x['expected_loss'] > 0 else '') for x in drops]
    say_hold = [(f'viewers rewatched during {describe(x)} (+{x["rewatch_gain"] * 100:.1f}%)' if x['rewatch'] else
                 f'held during {describe(x)}: lost {max(x["lost"], 0) * 100:.1f}% where the average pace loses {max(x["expected_loss"], 0) * 100:.1f}%')
                for x in holds]
    return {'drops': [{'index': x['index'], 'start': x['start'], 'lost': x['lost'], 'text': t} for x, t in zip(drops, say_drop)],
            'holds': [{'index': x['index'], 'start': x['start'], 'rel_slope': x['rel_slope'], 'text': t} for x, t in zip(holds, say_hold)]}


# ------------------------------------------------------------------ one unit
def unit_shots(unit: Path) -> tuple[dict, list[dict], float, dict]:
    """(manifest, shots, duration, scene report) of a unit, from video/scene-report.json's timeline."""
    p = check_edit.unit_paths(unit)
    sr = read(p['scene_report']) if p['scene_report'].is_file() else {}
    d = p['data']
    duration = float(sr.get('duration') or d.get('duration_seconds') or 0)
    timeline = sr.get('timeline') or []
    shots = check_edit.shot_timeline([], duration, timeline) if timeline and duration else []
    return d, shots, duration, sr


def report(unit: Path, curve_file: Path | None = None, write_files: bool = True) -> dict:
    """`nr retention <unit>`: align the latest stored curve (or `curve_file`) with the unit's edit."""
    unit = Path(unit).resolve()
    d, shots, duration, _ = unit_shots(unit)
    vid = (d.get('youtube') or {}).get('video_id')
    if curve_file:
        raw = read(curve_file); curve = raw.get('curve') if isinstance(raw, dict) else raw; read_at = None
    else:
        row = latest(vid) if vid else None
        curve, read_at = (row or {}).get('curve'), (row or {}).get('read_at')
    if not shots:
        return {'ok': False, 'error': 'No shot timeline: build the scenes first (video/scene-report.json has no timeline).'}
    if not normalize(curve):
        return {'ok': False, 'error': f'No retention curve for {vid or "this unit"}: run "newsreel metrics-collect" after it is published, '
                                      'or pass --curve FILE ([[ratio, audienceWatchRatio], ...]).'}
    s = settings()
    al = align(curve, shots, duration, s)
    rep = {'schema': SCHEMA, 'unit': str(unit), 'video': vid, 'format': 'short' if d.get('format') == 'short' else 'episode',
           'read_at': read_at, **{k: v for k, v in al.items() if k != 'shots'}, 'curve': normalize(curve),
           **highlights(al, s), 'shots': al['shots']}
    rep['packaging'] = packaging_row(d, curve, duration, latest_ctr(vid) if vid else None)
    pr = planner_prior(rep['format'])
    rep['planner'] = {'mode': pr['mode'], 'effective': pr['effective'], 'note': pr['note'],
                      'would_change': suggest(al['shots'], pr) if pr['mode'] != 'off' else []}
    if write_files:
        p = check_edit.unit_paths(unit)
        out = p['folder'] / 'video' / 'retention-report.json'
        write(out, rep)
        log = read(p['sound_log']) if p['sound_log'].is_file() else None
        html = out.with_suffix('.html')
        html.write_text(html_report(rep, p['video'] if p['video'].is_file() else None, log), encoding='utf-8')
        rep['report'], rep['html'] = str(out), str(html)
    return {'ok': True, **rep}


# ------------------------------------------------------------------ across editions
def tcrit(n: int) -> float:
    df = n - 1
    if df < 1:
        return float('nan')
    keys = [k for k in sorted(T95) if k <= df]
    return T95[keys[-1]] if df <= 30 else 1.96


def interval(values: list[float]) -> dict:
    n = len(values); m = sum(values) / n if n else 0.0
    if n < 2:
        return {'n': n, 'mean': round(m, 3), 'ci95': None}
    sd = math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1))
    h = tcrit(n) * sd / math.sqrt(n)
    return {'n': n, 'mean': round(m, 3), 'ci95': [round(m - h, 3), round(m + h, 3)]}


def aggregate(videos: list[dict], s: dict | None = None) -> dict:
    """Relative slope by feature across editions. `videos`: [{'video', 'shots': aligned shots}].

    Shots of one video are not independent, so each video counts once per feature value (the mean of its shots
    with that value) and the 95 % interval is taken across videos (t distribution). The opening drop is left out
    except under `section`, and shots shorter than one curve step are left out (the curve cannot see them)."""
    s = {**DEFAULTS, **(s or {})}
    n_videos = len(videos)
    enough = n_videos >= s['min_videos']
    table = {}
    for feat in FEATURES:
        per: dict = {}
        for v in videos:
            for x in v['shots']:
                if not x.get('measurable', True) or (feat != 'section' and x['features']['section'] == 'opening'):
                    continue
                per.setdefault(x['features'][feat], {}).setdefault(v['video'], []).append(x['rel_slope'])
        rows = []
        for value, by_video in per.items():
            means = [sum(xs) / len(xs) for xs in by_video.values()]
            st = interval(means)
            row = {'value': value, 'videos': len(by_video), 'shots': sum(len(xs) for xs in by_video.values()), **st}
            if not enough or len(by_video) < s['min_value_videos'] or st['ci95'] is None:
                row['reading'] = 'not enough data'
            elif st['ci95'][0] > 0:
                row['reading'] = 'holds better than average'
            elif st['ci95'][1] < 0:
                row['reading'] = 'loses viewers faster than average'
            else:
                row['reading'] = 'no clear difference'
            rows.append(row)
        ranked = enough and any(r['reading'] != 'not enough data' for r in rows)
        rows.sort(key=lambda r: (r['reading'] == 'not enough data', -r['mean'] if ranked else 0, str(r['value'])))
        table[feat] = rows
    return {'videos': n_videos, 'min_videos': s['min_videos'], 'min_value_videos': s['min_value_videos'],
            'status': 'ok' if enough else f'not enough data: {n_videos} video(s) with a curve and a shot timeline, '
                                          f'at least {s["min_videos"]} needed before anything is ranked',
            'features': table}


# ------------------------------------------------------------------ packaging (#205)
PACKAGING = ('variant', 'concept', 'pattern')


def latest_ctr(video: str, rows=None) -> float | None:
    """The latest impressions click-through (%) recorded for a YouTube video (metrics-manual), or None."""
    from . import metrics
    got = [r for r in (rows if rows is not None else metrics.readings()) if r.get('platform') == 'youtube'
           and r.get('video') == video and isinstance((r.get('metrics') or {}).get('impressions_ctr'), (int, float))]
    return float(max(got, key=lambda r: r.get('read_at') or '')['metrics']['impressions_ctr']) if got else None


def packaging_row(d: dict, curve, duration: float, ctr: float | None = None) -> dict:
    """The packaging a video shipped with and what it did: click-through and retention at 30 s (None when unknown)."""
    from .thumbnails import shipped
    sh = shipped(d) or {}
    pts = normalize(curve)
    r30 = round(at(pts, min(30.0 / duration, 1.0)), 4) if pts and duration else None
    variant = sh.get('variant') or ('ab_test' if sh.get('mode') == 'ab_test' else 'unknown')
    return {'variant': variant, 'concept': sh.get('concept') or 'unknown', 'pattern': sh.get('pattern') or 'unknown',
            'title': sh.get('title'), 'ctr': ctr, 'retention_30s': r30}


def packaging_table(rows: list[dict], s: dict | None = None) -> dict:
    """Click-through and 30 s retention by packaging variant, concept and title pattern, one value per video, with
    the 95 % interval across videos and the same "not enough data" minimums as the shot table."""
    s = {**DEFAULTS, **(s or {})}
    enough = len(rows) >= s['min_videos']
    out = {}
    for feat in PACKAGING:
        groups: dict = {}
        for r in rows:
            groups.setdefault(r.get(feat) or 'unknown', []).append(r)
        table = []
        for value, rs in groups.items():
            row = {'value': value, 'videos': len(rs)}
            for m in ('ctr', 'retention_30s'):
                vals = [r[m] for r in rs if isinstance(r.get(m), (int, float))]
                row[m] = interval(vals) if vals else {'n': 0, 'mean': None, 'ci95': None}
            row['reading'] = 'measured' if enough and len(rs) >= s['min_value_videos'] else 'not enough data'
            table.append(row)
        table.sort(key=lambda r: (r['reading'] == 'not enough data', -(r['ctr']['mean'] or 0), str(r['value'])))
        out[feat] = table
    return {'videos': len(rows), 'status': 'ok' if enough else f'not enough data: {len(rows)} video(s), at least {s["min_videos"]} needed',
            'features': out}


def unit_path(u: dict) -> Path:
    ed = episodes_dir() / u['edition']
    return ed / 'episode.json' if u.get('format') == 'episode' or u.get('unit') == 'episode' else ed / 'shorts' / u['unit'] / 'short.json'


def collect_all() -> dict:
    """Every published YouTube video with a stored curve and a shot timeline, aligned, grouped by format."""
    from .metrics import published_units
    from .metrics import readings
    s = settings(); groups: dict = {'episode': [], 'short': []}; skipped = []; packs: dict = {'episode': [], 'short': []}
    rows = readings()
    for u in published_units():
        if u['platform'] != 'youtube':
            continue
        row = latest(u['video'])
        path = unit_path(u)
        if not row or not path.is_file():
            skipped.append({'video': u['video'], 'why': 'no stored curve' if not row else 'manifest not found'}); continue
        d, shots, duration, _ = unit_shots(path)
        packs.setdefault(u['format'], []).append({'video': u['video'], **packaging_row(d, row['curve'], duration or float(u.get('seconds') or 0),
                                                                                         latest_ctr(u['video'], rows))})
        if not shots:
            skipped.append({'video': u['video'], 'why': 'no shot timeline'}); continue
        al = align(row['curve'], shots, duration, s)
        groups.setdefault(u['format'], []).append({'video': u['video'], 'edition': u['edition'], 'unit': u['unit'], 'shots': al['shots']})
    return {'groups': groups, 'packaging': packs, 'skipped': skipped}


def report_all(write_table: bool = True) -> dict:
    """`nr retention --all`: the per-feature table for episodes and for Shorts (data/retention/table.json)."""
    got = collect_all(); s = settings()
    table = {'schema': SCHEMA, 'generated': datetime.now(timezone.utc).isoformat(timespec='seconds'),
             'measure': 'rel_slope: shot slope minus the video average slope, over |average slope| (0 = average, higher holds better)',
             'formats': {fmt: {**aggregate(v, s), 'packaging': packaging_table(got.get('packaging', {}).get(fmt) or [], s)}
                         for fmt, v in got['groups'].items()}, 'skipped': got['skipped']}
    if write_table:
        f = folder() / 'table.json'; write(f, table); table['file'] = str(f)
    return table


# ------------------------------------------------------------------ planner prior
def table_file() -> Path:
    return folder() / 'table.json'


def gate_file() -> Path:
    return folder() / 'gate.json'


def table_sha(table: dict | None = None) -> str | None:
    if table is None:
        f = table_file()
        if not f.is_file():
            return None
        table = read(f)
    body = {k: v for k, v in table.items() if k not in ('generated', 'file')}
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def mode() -> str:
    m = cfg('video.learn_from_retention', 'suggest') or 'suggest'
    if m not in MODES:
        raise SystemExit(f'video.learn_from_retention must be one of {MODES}, not {m!r}')
    return m


def effective_mode(table: dict | None = None) -> tuple[str, str]:
    """'apply' only when configured and the off-policy gate passed for this very table."""
    m = mode()
    if m != 'apply':
        return m, 'suggest only: the planners list what they would change and change nothing' if m == 'suggest' else 'off'
    g = read(gate_file()) if gate_file().is_file() else None
    if not g or not g.get('promote'):
        return 'suggest', 'apply is configured but the off-policy gate has not passed (nr retention --promote): staying in suggest'
    if g.get('table_sha') != table_sha(table):
        return 'suggest', 'apply is configured but the table changed since the gate passed: run nr retention --promote again'
    return 'apply', 'the gate passed for this table'


def planner_prior(fmt: str = 'episode', table: dict | None = None) -> dict:
    """What the director and rhythm planners read: feature values to prefer and to cap, with the mode they run in.
    `weight(prior, feature, value)` gives the multiplier a planner applies to a choice (1.0 unless effective apply)."""
    m = mode()
    if table is None and table_file().is_file():
        table = read(table_file())
    eff, note = effective_mode(table) if m != 'off' else ('off', 'off')
    prefer, cap = [], []
    t = ((table or {}).get('formats') or {}).get(fmt) or {}
    for feat, rows in (t.get('features') or {}).items():
        for r in rows:
            item = {'feature': feat, 'value': r['value'], 'mean': r['mean'], 'ci95': r['ci95'], 'videos': r['videos']}
            if r['reading'] == 'holds better than average':
                prefer.append(item)
            elif r['reading'] == 'loses viewers faster than average':
                cap.append(item)
    if not t:
        note = f'{note}; no retention table yet (nr retention --all)' if m != 'off' else note
    elif t.get('status') != 'ok':
        note = f'{note}; {t["status"]}'
    s = settings()
    return {'format': fmt, 'mode': m, 'effective': eff, 'note': note, 'prefer': prefer, 'cap': cap,
            'weights': {'prefer': s['prefer'], 'cap': s['cap']}}


def weight(prior: dict, feature: str, value) -> float:
    if prior.get('effective') != 'apply':
        return 1.0
    if any(p['feature'] == feature and p['value'] == value for p in prior['cap']):
        return prior['weights']['cap']
    if any(p['feature'] == feature and p['value'] == value for p in prior['prefer']):
        return prior['weights']['prefer']
    return 1.0


def suggest(shots: list[dict], prior: dict) -> list[dict]:
    """The changes the planners would make to this edit, without making them: every shot with a capped trait,
    and the measured alternative for that trait when there is one."""
    out = []
    better = {}
    for p in prior.get('prefer') or []:
        better.setdefault(p['feature'], p)
    for i, x in enumerate(shots):
        f = x.get('features') or features(x, max((y['end'] for y in shots), default=x['end']))
        for c in prior.get('cap') or []:
            if f.get(c['feature']) != c['value']:
                continue
            alt = better.get(c['feature'])
            text = (f'{describe(x)}: {c["feature"].replace("_", " ")} "{c["value"]}" loses viewers faster than average '
                    f'(relative slope {c["mean"]:+.2f}, 95% CI {c["ci95"][0]:+.2f} to {c["ci95"][1]:+.2f}, {c["videos"]} videos)')
            if alt:
                text += f'; prefer "{alt["value"]}" ({alt["mean"]:+.2f})'
            out.append({'shot': x.get('index', i), 'start': x['start'], 'feature': c['feature'], 'value': c['value'],
                        'prefer': alt['value'] if alt else None, 'applied': prior.get('effective') == 'apply', 'text': text})
    return out


def promote(log: Path, policy: dict, incumbent: float, **kw) -> dict:
    """Run the off-policy gate (`ope.promotion_gate`, as `nr ope-check`) for a retention-informed policy and record
    the verdict for the current table. Only a passing verdict lets `apply` take effect."""
    from . import ope
    rows, pending = ope.load_log(log)
    r = ope.promotion_gate(rows, policy, incumbent, **kw)
    rec = {'promote': r['promote'], 'reasons': r['reasons'], 'policy': policy, 'incumbent_value': incumbent,
           'table_sha': table_sha(), 'log': str(log), 'at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
           'pending_without_reward': pending}
    if rec['table_sha'] is None:
        rec['promote'] = False; rec['reasons'] = ['no retention table yet: run nr retention --all first']
    write(gate_file(), rec)
    return {**rec, 'evaluation': r['evaluation'], 'file': str(gate_file())}


# ------------------------------------------------------------------ HTML
def html_report(rep: dict, video: Path | None = None, sound_log: list | None = None) -> str:
    """One page: the retention curve over the shot strip (thumbnails, beats, sounds), drops and holds marked."""
    dur = max(rep['duration'], .1); W = 1200; px = W / dur
    curve = rep['curve']; top = max([1.0] + [w for _, w in curve])
    y = lambda w: 150 - 140 * w / top  # noqa: E731
    pts = ' '.join(f'{r * dur * px:.1f},{y(w):.1f}' for r, w in curve)
    drops = {d['index'] for d in rep['drops']}; holds = {h['index'] for h in rep['holds']}
    thumbs, bands = '', ''
    for x in rep['shots']:
        uri = check_edit.thumbnail(video, x['start'] + .7 * x['length'], 160) if video else ''
        img = f'<img src="{escape(uri)}" alt="">' if uri.startswith('data:image/jpeg;base64,') else '<div class="ph"></div>'
        cls = ' drop' if x['index'] in drops else ' hold' if x['index'] in holds else ''
        label = escape(f'{clock(x["start"])} {x.get("type") or ""} {x["rel_slope"]:+.2f}')
        thumbs += (f'<figure class="{cls.strip()}" style="left:{x["start"] * px:.1f}px;width:{max(x["length"] * px - 2, 6):.1f}px">'
                   f'{img}<figcaption>{label}</figcaption></figure>')
        if cls:
            bands += f'<rect x="{x["start"] * px:.1f}" y="0" width="{x["length"] * px:.1f}" height="150" class="{cls.strip()}"/>'
        bands += f'<line x1="{x["start"] * px:.1f}" x2="{x["start"] * px:.1f}" y1="0" y2="150" class="cut"/>'
        for b in x.get('beats') or []:
            bands += f'<line x1="{float(b) * px:.1f}" x2="{float(b) * px:.1f}" y1="140" y2="150" class="beat"/>'
    sounds = ''.join(f'<circle cx="{float(e.get("at") or 0) * px:.1f}" cy="146" r="3"><title>{escape(str(e.get("sound")))}</title></circle>'
                     for e in (sound_log or []))
    one = f'<line x1="0" x2="{W}" y1="{y(1.0):.1f}" y2="{y(1.0):.1f}" class="one"/>'
    li = lambda xs: ''.join(f'<li>{escape(t["text"])}</li>' for t in xs) or '<li>None.</li>'  # noqa: E731
    would = ''.join(f'<li>{escape(c["text"])}</li>' for c in rep.get('planner', {}).get('would_change', [])) or '<li>Nothing.</li>'
    note = escape(rep.get('planner', {}).get('note') or '')
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Retention by shot: {escape(str(rep.get('video')))}</title><style>
body{{font:14px/1.4 system-ui,sans-serif;margin:24px;background:#0d1024;color:#e8ecff}}h1{{font-size:20px}}
.tl{{position:relative;width:{W}px;height:130px;margin:8px 0}}figure{{position:absolute;top:0;margin:0;overflow:hidden;border-left:1px solid #556}}
figure img,.ph{{height:90px;display:block;background:#223}}figcaption{{font-size:11px;white-space:nowrap;color:#aab}}
figure.drop{{outline:2px solid #f55}}figure.hold{{outline:2px solid #5f8}}svg{{background:#151a3a;display:block}}
polyline{{fill:none;stroke:#55ceed;stroke-width:2}}.cut{{stroke:#445;stroke-width:1}}.beat{{stroke:#ffb347}}.one{{stroke:#667;stroke-dasharray:4}}
rect.drop{{fill:rgba(255,80,80,.25)}}rect.hold{{fill:rgba(80,255,140,.2)}}circle{{fill:#ff7ad9}}</style></head><body>
<h1>Retention by shot: {escape(str(rep.get('video')))}</h1>
<p>Curve read {escape(str(rep.get('read_at') or 'from a file'))}; {rep['points']} points, one every {rep['step_seconds']} s.
Relative slope per shot: 0 is the video's average pace, higher holds better. Red: steepest drops; green: best holds.</p>
<div class="tl">{thumbs}</div>
<svg width="{W}" height="150" viewBox="0 0 {W} 150">{bands}{one}<polyline points="{pts}"/>{sounds}</svg>
<h2>Steepest drops</h2><ul>{li(rep['drops'])}</ul><h2>Best holds</h2><ul>{li(rep['holds'])}</ul>
<h2>What the planners would change ({escape(rep.get('planner', {}).get('effective') or 'off')})</h2><p>{note}</p><ul>{would}</ul>
<p>A drop during a shot is a hint about that shot, never proof of its cause.</p></body></html>"""
