"""Diagrams that draw and build across shots, and full-frame type and number shots (same contract as scenes.py).

A diagram fills the frame on a plain set: thin lines on the background, two accents, a small label at the top, no card.
Its lines draw themselves (DrawSVGPlugin), a curve that rescales morphs (MorphSVGPlugin), a token travels along the
rail (MotionPathPlugin), and type arrives word by word or letter by letter (SplitText). The plugins ship with the
pinned gsap 3.15 and are copied into the project next to gsap.min.js (scenes.build), registered once (preamble()).

Types (number of words in `on`: one per change of the step; more changes than words share the last word):
  plot     (n) series: [{label, points: [[x, y], ...]}], unit     curves that draw, axes that rescale, marked points,
                                                                   a shaded range (no axis numbers: only the data's)
  graph    (n) nodes: [{label}], edges: [[a, b], ...]              nodes and edges that appear, light up, reroute
  cells    (n) n, fill, of, unit                                   n cells that fill, a count that follows
  pipeline (n) stages: [{label}], branch: {at, label}              boxes and arrows, a token that travels, a branch that fails
  scale    (n) items: [{label, value}], unit                       a quantity compared to known ones, zooming out
  table    (n) columns: [...], rows: [[...], ...]                  rows that appear, sort and highlight
  stamp    (n) text (2-3 words), split: words | chars              only type, full frame, per-word or per-letter arrival
  figure   (1) value, unit, source, mode: count | lock             one number alone, counting or locking in, unit, source
Each diagram also takes `items` ([{label, value}]) when it has no data of its own fields.

Steps instead of scenes. A diagram is declared once, with an `id` and a list of `steps`; a later scene with the same
`type` and `id` and a `step` number (1-based) advances it, so it persists across turns and shots:
  {"type": "plot", "id": "growth", "series": [...], "steps": [{"series": [0]}, {"mark": [[0, 3]]}, {"series": [0, 1]}],
   "on": ["drew"]}                                         (step 1: the first series draws)
  {"type": "plot", "id": "growth", "step": 2, "on": ["peak"]}      (a later turn: the peak is marked, the camera pushes in)
A step sets keys of the diagram's state; keys it does not name keep their value. The state of each kind:
  plot     series [i...] (visible), mark [[series, point], ...], range [i0, i1] (x indexes shaded)
  graph    nodes [i...], edges [[a, b]...], lit [i...], cut [[a, b]...] (edges that fail: they turn red and fade)
  cells    fill (a count of cells or a percent of n)
  pipeline upto k (stages shown), token i (where the token is), lit [i...], fail i (the branch that fails there)
  scale    upto k (the k smallest quantities shown: the view zooms out to the largest)
  table    rows k (shown), sort column (largest first; "asc": true for smallest), highlight row (by its declared index)
A diagram without `steps` gets three (default_steps). Each section draws the state before its step as it was (no
entrance when it continues the scene just before) and animates only what the step changes.

Real data only. Every number a diagram, a stamp or a figure shows (values, x labels, counts, cells) must be in the
dossier entry of its story (script/dossier.json, its texts and its `data` series) or in what the narration of that
story says; scenes.build stops on any other (unbacked). The 3D `columns` chart (scenes3d.py) follows the same rule. A diagram with no numbers in the dossier is a qualitative one
(graph, pipeline) and shows no values; plots show no axis ticks, only the values of their data.
"""
from __future__ import annotations

import json
import math
import re
from html import escape

from . import i18n, motion
from .motion import enters
from .scenes import BH, BW, CYAN, GOLD, INK, MINT, PINK, RED, SOFT, USED, fit, number, size

PLUGINS = ('DrawSVGPlugin', 'MorphSVGPlugin', 'MotionPathPlugin', 'SplitText')
DIAGRAMS = ('plot', 'graph', 'cells', 'pipeline', 'scale', 'table')
TYPE_SHOTS = ('stamp', 'figure')
FULL = frozenset(DIAGRAMS + TYPE_SHOTS)
DATA = FULL | {'columns'}  # the scenes whose numbers must be backed (columns: the 3D chart, scenes3d.py)
# how the director (#183) frames them: type shots are the `full-type` size; diagrams fill the frame as a chart
SHOT_SIZE = {**{k: 'full-type' for k in TYPE_SHOTS}, **{k: 'wide' for k in DIAGRAMS}}
SHOT_MODE = {**{k: 'type' for k in TYPE_SHOTS}, **{k: 'chart' for k in DIAGRAMS}}
DECL = ('series', 'unit', 'nodes', 'edges', 'n', 'of', 'stages', 'branch', 'items', 'columns', 'rows', 'steps', 'fill')
LINE, HAIR, FAINT = 4, 1.5, 'rgba(174,187,224,.28)'
A1, A2 = CYAN, PINK  # the two accents


def preamble() -> str:
    """JS that registers the plugins once (their files are loaded after gsap.min.js)."""
    return f'gsap.registerPlugin({",".join(PLUGINS)});'


def scripts() -> str:
    return ''.join(f'<script src="assets/{p}.min.js"></script>' for p in PLUGINS)


# ---------------------------------------------------------------- numbers (the data rule)
NUM = re.compile(r'\d[\d.,]*')


def parse(v) -> float | None:
    """The value of a number written in the delivery language ('1.306' -> 1306 in pt-BR, '8,90' -> 8.9), or a JSON number."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    n = number(str(v))
    return n[0] if n else None


def numbers_in(text) -> set[float]:
    """Every number in a text (as values), read with the delivery language's separators; a year stays a year."""
    loc = i18n.L(); dec, th = loc['decimal'], loc['thousands']
    out = set()
    for m in re.finditer(r'\d[\d' + re.escape(th) + r']*(?:' + re.escape(dec) + r'\d+)?', str(text)):
        raw = m.group(0)
        try:
            out.add(round(float(raw.replace(th, '').replace(dec, '.')), 6))
        except ValueError:
            continue
        out.add(round(float(re.sub(r'\D', '', raw) or 0), 6))  # "2.024" read as a year too, never a false alarm on it
    return out


# fields that are not on screen: timing, structure, indexes into the data
SKIP = {'type', 'id', 'step', 'steps', 'at', 'on', 'beats', 'icon', 'tone', 'mode', 'split', 'source_ids', 'turns', 't', 'marks',
        'beat_marks', 'layout', 'transition', 'entrance', 'cut', 'sting', 'size', 'shot', 'edges', 'asc', 'reframes'}


def _texts(v) -> list[str]:
    out = []
    if isinstance(v, str):
        out.append(v)
    elif isinstance(v, (int, float)) and not isinstance(v, bool):
        out.append(str(v))
    elif isinstance(v, dict):
        for k, x in v.items():
            if k not in SKIP and not k.startswith('_'):
                out += _texts(x)
    elif isinstance(v, list):
        for x in v:
            out += _texts(x)
    return out


def shown(s: dict) -> list[str]:
    """The texts a diagram, stamp or figure scene puts on screen (its declaration included); the title is the
    stage's label and is checked with the script."""
    d = s.get('_decl') or s
    fills = [st.get('fill') for st in d.get('steps') or [] if isinstance(st, dict) and st.get('fill') is not None]
    return _texts({k: v for k, v in {**d, **s}.items() if k != 'title'}) + _texts(fills)


def unbacked(s: dict, allowed: set[float]) -> list[str]:
    """The numbers a scene shows that are not in `allowed` (the dossier's and the narration's numbers)."""
    bad = []
    for tx in shown(s):
        for m in NUM.finditer(tx):
            got = numbers_in(m.group(0))
            if got and not got & allowed:
                bad.append(m.group(0).rstrip('.,'))
    return list(dict.fromkeys(bad))


def allowed_numbers(dossier_entry, narration: list[str]) -> set[float]:
    out = set()
    for tx in _texts(dossier_entry or {}) + list(narration):
        out |= numbers_in(tx)
    return out


def check_data(scenes: list[dict], dossier: dict, turns: list[dict]) -> list[str]:
    """One line per number a diagram, stamp or figure shows that neither the dossier entry of its story nor the
    narration of that story holds (scenes carry `_story`; a scene without one is checked against all of them)."""
    stories = (dossier or {}).get('stories') if isinstance((dossier or {}).get('stories'), dict) else (dossier or {})
    out = []
    for s in scenes:
        if s.get('type') not in DATA:
            continue
        sid = s.get('_story')
        if sid and sid in (stories or {}):
            entry = stories[sid]
            said = [t.get('text') or '' for t in turns if sid in (t.get('story_ids') or [t.get('story_id')])]
        else:
            entry = stories
            said = [t.get('text') or '' for t in turns]
        bad = unbacked(s, allowed_numbers(entry, said))
        if bad:
            out.append(f'{s["type"]} "{s.get("id") or s.get("title") or ""}" at {s.get("t", 0):.1f}s shows {", ".join(bad)}, '
                       f'which the dossier of {sid or "the edition"} and its narration do not hold')
    return out


# ---------------------------------------------------------------- steps
def link(scenes: list[dict]) -> list[dict]:
    """The steps of the diagrams: a scene with the `type` and `id` of an earlier one takes its declaration (`_decl`);
    when it comes right after that diagram's previous section it continues it (`_continues`: no exit, no entrance, the
    same plate). Its step defaults to the previous one + 1."""
    expand(scenes)
    decls, last = {}, {}
    for i, s in enumerate(scenes):
        if s.get('type') not in DIAGRAMS:
            continue
        key = (s['type'], s.get('id'))
        if s.get('id') is None:
            s['_decl'] = {k: s[k] for k in DECL if k in s}
            s['_step'] = int(s.get('step') or 1)
            continue
        if key not in decls:
            decls[key] = {k: s[k] for k in DECL if k in s}
        else:
            decls[key].update({k: s[k] for k in DECL if k in s})
        s['_decl'] = dict(decls[key])
        s['_step'] = int(s.get('step') or (last.get(key, 0) + 1))
        prev = scenes[i - 1] if i else None
        if prev is not None and prev.get('type') == s['type'] and prev.get('id') == s.get('id') and s['_step'] > prev.get('_step', 0):
            s['_continues'] = True
            s.setdefault('transition', 'step')
            s.setdefault('entrance', 'step')
        last[key] = s['_step']
    return scenes


def expand(scenes: list[dict]) -> list[dict]:
    """A diagram scene that names no `step` and whose `id` no other scene uses plays all its steps in its own time:
    it becomes one section per step (the marks shared out in order, at least one each), each continuing the last."""
    ids = [(x.get('type'), x.get('id')) for x in scenes]
    i = 0
    while i < len(scenes):
        s = scenes[i]
        if s.get('type') in DIAGRAMS and s.get('step') is None and not s.get('_expanded') and (s.get('id') is None or ids.count((s['type'], s.get('id'))) == 1):
            n = min(len(steps_of(s['type'], decl(s))), max(len(s.get('marks') or []), 1))
            m = list(s.get('marks') or [])
            if n > 1:
                sid = s.get('id') or f'_d{i}'
                cut = [round(len(m) * k / n) for k in range(n + 1)]
                parts = []
                for k in range(n):
                    mm = m[cut[k]:cut[k + 1]]
                    t0 = s['t'] if k == 0 else max(mm[0] - .35, parts[-1]['t'] + .3)
                    parts.append({**s, 'id': sid, 'step': k + 1, 't': round(t0, 3), 'marks': mm, '_expanded': True,
                                  'beat_marks': [b for b in s.get('beat_marks') or [] if t0 <= b < (m[cut[k + 1]] - .35 if k + 1 < n else 1e9)]})
                scenes[i:i + 1] = parts
                ids = [(x.get('type'), x.get('id')) for x in scenes]
                i += n
                continue
        i += 1
    return scenes


def continues(s: dict) -> bool:
    return bool(s.get('_continues'))


def decl(s: dict) -> dict:
    return s.get('_decl') or {k: s[k] for k in DECL if k in s}


def steps_of(kind: str, d: dict) -> list[dict]:
    st = d.get('steps')
    return [x for x in st if isinstance(x, dict)] if isinstance(st, list) and st else default_steps(kind, d)


def state(kind: str, d: dict, k: int) -> dict:
    """The diagram's state after step `k` (0: nothing shown yet)."""
    out: dict = {}
    for st in steps_of(kind, d)[:max(k, 0)]:
        out.update(st)
    return out


def default_steps(kind: str, d: dict) -> list[dict]:
    """Three steps when the writer gave none: the first build, its development, the conclusion."""
    if kind == 'plot':
        ser = series_of(d)
        n = len(ser[0]['pts']) if ser else 0
        top = max(range(n), key=lambda i: ser[0]['pts'][i][2]) if n else 0
        third = {'series': list(range(min(len(ser), 2)))} if len(ser) > 1 else {'range': [max(n - 2, 0), max(n - 1, 0)]}
        return [{'series': [0]}, {'mark': [[0, top]]}, third]
    if kind == 'graph':
        n = len(nodes_of(d)); es = edges_of(d)
        return [{'nodes': list(range(min(n, 2))), 'edges': [e for e in es if max(e) < 2]},
                {'nodes': list(range(n)), 'edges': es}, {'lit': [n - 1] if n else []}]
    if kind == 'cells':
        fills = [x for x in (d.get('fill') if isinstance(d.get('fill'), list) else [d.get('fill')] if d.get('fill') is not None else [])]
        if not fills:
            fills = [i.get('value') for i in d.get('items') or [] if isinstance(i, dict) and parse(i.get('value')) is not None]
        return [{'fill': f} for f in fills[:4]] or [{'fill': 0}]
    if kind == 'pipeline':
        n = len(stages_of(d)); br = d.get('branch') or {}
        third = {'fail': int(br.get('at', 1))} if br else {'lit': [n - 1]}
        return [{'upto': n, 'token': 0}, {'token': max(n - 1, 0)}, third]
    if kind == 'scale':
        n = len(quantities(d))
        return [{'upto': k} for k in range(1, n + 1)][:4] or [{'upto': 0}]
    if kind == 'table':
        cols, rows = table_of(d)
        num = next((c for c in range(len(cols) - 1, -1, -1) if any(parse(r[c]) is not None for r in rows if c < len(r))), None)
        last = {'sort': num, 'highlight': 0} if num is not None else {'highlight': 0}
        if num is not None and rows:
            best = max(range(len(rows)), key=lambda i: parse(rows[i][num]) if num < len(rows[i]) and parse(rows[i][num]) is not None else -1e18)
            last['highlight'] = best
        return [{'rows': min(2, len(rows))}, {'rows': len(rows)}, last]
    return [{}]


# ---------------------------------------------------------------- data of each kind
def _items(d):
    return [i for i in d.get('items') or [] if isinstance(i, dict)]


def series_of(d: dict) -> list[dict]:
    """[{label, pts: [(x label, y text, y value)]}] from `series` (points as [x, y] or {x, y}) or from `items`."""
    out = []
    for k, se in enumerate(d.get('series') or []):
        if not isinstance(se, dict):
            continue
        pts = []
        for p in se.get('points') or []:
            x, y = (p.get('x'), p.get('y')) if isinstance(p, dict) else (p[0], p[1]) if isinstance(p, (list, tuple)) and len(p) >= 2 else (None, None)
            v = parse(y)
            if v is not None:
                pts.append((str(x if x is not None else len(pts) + 1), str(y), v))
        if pts:
            out.append({'label': str(se.get('label') or ''), 'pts': pts})
    if not out and _items(d):
        pts = [(str(i.get('label') or k + 1), str(i.get('value')), parse(i.get('value'))) for k, i in enumerate(_items(d))]
        pts = [p for p in pts if p[2] is not None]
        if pts:
            out.append({'label': str(d.get('label') or ''), 'pts': pts})
    return out


def nodes_of(d: dict) -> list[str]:
    ns = d.get('nodes') or _items(d)
    return [str(x.get('label') if isinstance(x, dict) else x) for x in ns]


def _ix(v, names):
    if isinstance(v, int):
        return v
    v = str(v)
    return names.index(v) if v in names else int(v) if v.isdigit() else None


def edges_of(d: dict) -> list[list[int]]:
    names = nodes_of(d); ids = [str(x.get('id')) if isinstance(x, dict) and x.get('id') is not None else n for x, n in zip(d.get('nodes') or names, names)]
    out = []
    for e in d.get('edges') or []:
        if isinstance(e, (list, tuple)) and len(e) == 2:
            a, b = _ix(e[0], ids), _ix(e[1], ids)
            if a is not None and b is not None and a < len(names) and b < len(names):
                out.append([a, b])
    if not out:
        out = [[k, k + 1] for k in range(len(names) - 1)]
    return out


def stages_of(d: dict) -> list[str]:
    return [str(x.get('label') if isinstance(x, dict) else x) for x in (d.get('stages') or _items(d))]


def quantities(d: dict) -> list[tuple[str, str, float]]:
    """(label, value text, value) of the scale, smallest first."""
    out = [(str(i.get('label') or ''), str(i.get('value')), parse(i.get('value'))) for i in _items(d)]
    return sorted([q for q in out if q[2] is not None and q[2] > 0], key=lambda q: q[2])


def table_of(d: dict) -> tuple[list[str], list[list[str]]]:
    cols = [str(c) for c in d.get('columns') or []]
    rows = [[str(c) for c in r] for r in d.get('rows') or [] if isinstance(r, (list, tuple))]
    if not rows and _items(d):
        rows = [[str(i.get('label') or ''), str(i.get('value') or '')] for i in _items(d)]
        cols = cols or ['', '']
    return cols, rows


# ---------------------------------------------------------------- the plate
def plate(s: dict) -> tuple[float, float, tuple[float, float, float, float]]:
    """(width, height, drawing area) of the full frame the stage gave the scene (`_frame`)."""
    W_, H_ = s.get('_frame') or (BW, BH)
    if W_ >= 1600:  # the episode: the label at the top, the source credit at the bottom
        return W_, H_, (200, 190, W_ - 400, H_ - 360)
    return W_, H_, (60, 70, W_ - 120, H_ - 150)


class Marks:
    """The step's action times: the k-th spoken mark; past the last one, the changes share it, a beat apart."""

    def __init__(self, s, t):
        self.m, self.t, self.k = list(s.get('marks') or []), t, 0

    def next(self):
        k = self.k; self.k += 1
        if k < len(self.m):
            USED.add(round(self.m[k], 3))
            return self.m[k]
        base = self.m[-1] if self.m else self.t + .3
        return base + .45 * (k - len(self.m) + 1)


def lab(id_, x, y, text, cls='dgl', anchor='c', style=''):
    tr = {'c': '-50%,-50%', 'l': '0,-50%', 'r': '-100%,-50%', 'b': '-50%,-100%', 't': '-50%,0', 'bl': '0,-100%'}[anchor]
    idp = f' id="{id_}"' if id_ else ''
    return (f'<div class="{cls}"{idp} style="left:{x:.0f}px;top:{y:.0f}px;{style}">'
            f'<span style="display:block;transform:translate({tr})">{escape(str(text))}</span></div>')


def draw(js, sel, t, d='slow', ease='travel', stagger=0.0):
    """A stroke that draws itself (DrawSVGPlugin); in the first frame of the video it is already drawn."""
    if js.first and t < .2:
        return
    st = f',stagger:{stagger:.3f}' if stagger else ''
    js.append(f'tl.fromTo("{sel}",{{drawSVG:"0%"}},{{drawSVG:"100%",duration:{motion.dur(d)},ease:{motion.ease(ease)}{st}}},{max(t, 0):.3f});')
    js._log('draw', None, sel, t)


def morph(js, sel, path, t, d='slow'):
    """One shape becomes another (MorphSVGPlugin): a curve on a rescaled axis."""
    js.append(f'tl.to("{sel}",{{morphSVG:{json.dumps(path)},duration:{motion.dur(d)},ease:{motion.ease("travel")}}},{max(t, 0):.3f});')
    js._log('morph', None, sel, t)


def pop(js, sel, t, attr: dict, d='base'):
    """An SVG attribute that grows into place (a dot's radius), with the settle overshoot."""
    a = {k: 0 for k in attr}
    js.append(f'tl.fromTo("{sel}",{{attr:{json.dumps(a)}}},{{attr:{json.dumps(attr)},duration:{motion.dur(d)},ease:{motion.ease("settle")}}},{max(t, 0):.3f});')


def push(js, sel, t, x, y, W_, H_, k=1.12):
    """The camera pushes to the part that changed (a point at x, y of the plate), then holds."""
    js.move(sel, t, dict(scale=k, x=round((W_ / 2 - x) * (k - 1) * 1.6), y=round((H_ / 2 - y) * (k - 1) * 1.6)), 'travel', 'travel')
    js.hold(t + motion.DUR['travel'], 1.0)


def enter_plate(js, p, s, t, d='slow'):
    """The plate's entrance in the scene's family, or nothing when it continues the section before."""
    if continues(s):
        return
    js.arrive(f'#{p}w', t, cascade=False, d=d)


def wrap(p, W_, H_, inner, svg):
    return (f'<div class="dg" id="{p}w" style="left:0;top:0;width:{W_:.0f}px;height:{H_:.0f}px">'
            f'<svg class="dgs" viewBox="0 0 {W_:.0f} {H_:.0f}" width="{W_:.0f}" height="{H_:.0f}">{svg}</svg>{inner}</div>')


def words_of(*texts) -> int:
    return sum(len(re.findall(r'[^\W_]+(?:[.,][^\W_]+)*', str(x))) for x in texts if x)


# ---------------------------------------------------------------- plot
@enters('type-on')
def plot(p, s, t, e, js):
    d = decl(s); W_, H_, (ax, ay, aw, ah) = plate(s); ser = series_of(d)
    if not ser:
        raise SystemExit(f'plot at {t:.1f}s: no series with values (series: [{{label, points: [[x, y], ...]}}]).')
    k = s.get('_step') or int(s.get('step') or 1)
    old, cur = state('plot', d, k - 1 if continues(s) or k > 1 else 0), state('plot', d, k)
    xs = list(dict.fromkeys(x for se in ser for x, _, _ in se['pts']))
    lo = min(0.0, min(v for se in ser for _, _, v in se['pts']))
    vis = lambda st: [i for i in st.get('series', []) if 0 <= i < len(ser)]  # noqa: E731

    def top(st):
        v = vis(st) or [0]
        return max(y for i in v for _, _, y in ser[i]['pts']) or 1.0

    X = lambda i: ax + 60 + (aw - 140) * (i / max(len(xs) - 1, 1))  # noqa: E731
    Y = lambda v, st: ay + ah - 70 - (ah - 150) * (v - lo) / max(top(st) * 1.08 - lo, 1e-9)  # noqa: E731

    def path(i, st):
        return 'M' + ' L'.join(f'{X(xs.index(x)):.1f},{Y(y, st):.1f}' for x, _, y in ser[i]['pts'])
    base = ay + ah - 70
    svg = ''.join(f'<line class="{p}ax" x1="{ax:.0f}" y1="{ay + 40 + (base - ay - 40) * g / 4:.0f}" x2="{ax + aw:.0f}" y2="{ay + 40 + (base - ay - 40) * g / 4:.0f}" '
                  f'stroke="{FAINT if g < 4 else SOFT}" stroke-width="{HAIR}"/>' for g in range(5))
    html = ''.join(lab(f'{p}x{i}', X(i), base + 34, x, 'dgl') for i, x in enumerate(xs))
    if d.get('unit'):
        html += lab(f'{p}u', ax, ay + 10, d['unit'], 'dgl', 'l')
    rng = cur.get('range')
    if isinstance(rng, (list, tuple)) and len(rng) == 2:
        x0, x1 = X(min(rng)), X(max(rng))
        svg += f'<rect id="{p}rg" x="{x0 - 20:.0f}" y="{ay + 30:.0f}" width="{x1 - x0 + 40:.0f}" height="{base - ay - 30:.0f}" fill="rgba(85,206,237,.10)" stroke="none"/>'
    cols = (A1, A2, GOLD, MINT)
    for i in vis(cur):
        before = i in vis(old)
        svg += (f'<path id="{p}s{i}" d="{path(i, old if before else cur)}" fill="none" stroke="{cols[i % 4]}" stroke-width="{LINE}" '
                f'stroke-linecap="round" stroke-linejoin="round"/>')
        x_, _, y_ = ser[i]['pts'][-1]
        if ser[i]['label']:
            html += lab(f'{p}n{i}', X(xs.index(x_)) + 18, Y(y_, old if before else cur) - 30, ser[i]['label'], 'dgv', 'l', f'color:{cols[i % 4]}')
    marks = [m for m in cur.get('mark') or [] if isinstance(m, (list, tuple)) and len(m) == 2 and m[0] < len(ser) and m[1] < len(ser[m[0]]['pts'])]
    for j, (si, pi) in enumerate(marks):
        x_, ytx, y_ = ser[si]['pts'][pi]
        st = old if list((si, pi)) in [list(m) for m in old.get('mark') or []] else cur
        cx, cy = X(xs.index(x_)), Y(y_, st)
        svg += (f'<line id="{p}g{j}" x1="{cx:.0f}" y1="{cy:.0f}" x2="{cx:.0f}" y2="{base:.0f}" stroke="{SOFT}" stroke-width="{HAIR}" stroke-dasharray="6 8"/>'
                f'<circle id="{p}m{j}" cx="{cx:.0f}" cy="{cy:.0f}" r="11" fill="{GOLD}"/>')
        html += lab(f'{p}v{j}', cx - 22, cy - 26, ytx, 'dgv', 'r', f'color:{GOLD}')
    out = wrap(p, W_, H_, html, svg)
    s['_words'] = words_of(*xs, d.get('unit'), *[ser[i]['label'] for i in vis(cur)], *[ser[a]['pts'][b][1] for a, b in marks])
    # the motion: the plate, then what this step changes, one change per spoken mark
    enter_plate(js, p, s, t)
    if not continues(s) and not old:
        draw(js, f'#{p}w .{p}ax', t + .15, 'slow', 'enter', stagger=.06)
        js.cascade(f'#{p}w', t, 3, children='.dgl')
    mk = Marks(s, t)
    if vis(old) and top(old) != top(cur):  # the axis rescales: the curves already there morph to it
        a = mk.next()
        for i in vis(old):
            if i in vis(cur):
                morph(js, f'#{p}s{i}', path(i, cur), a - .1)
                x_, _, y_ = ser[i]['pts'][-1]
                js.to(f'#{p}n{i}', dict(top=f'{Y(y_, cur) - 30:.0f}px'), a - .1, 'slow', 'travel')
        for j, (si, pi) in enumerate(marks):
            if [si, pi] in [list(m) for m in old.get('mark') or []]:
                y_ = ser[si]['pts'][pi][2]
                js.to(f'#{p}m{j}', dict(attr=dict(cy=round(Y(y_, cur)))), a - .1, 'slow', 'travel')
                js.to(f'#{p}g{j}', dict(attr=dict(y1=round(Y(y_, cur)))), a - .1, 'slow', 'travel')
                js.to(f'#{p}v{j}', dict(top=f'{Y(y_, cur) - 26:.0f}px'), a - .1, 'slow', 'travel')
    for i in vis(cur):
        if i not in vis(old):
            a = mk.next()
            draw(js, f'#{p}s{i}', a - .1, 1.4, 'travel')
            if ser[i]['label']:
                js.arrive(f'#{p}n{i}', a + 1.0, family='from-source', source=(-60, 0), cascade=False, d='base')
    if rng and rng != old.get('range'):
        js.reveal(f'#{p}rg', mk.next() - .1, 'left', 'slow')
    for j, (si, pi) in enumerate(marks):
        if [si, pi] in [list(m) for m in old.get('mark') or []]:
            continue
        a = mk.next(); x_, _, y_ = ser[si]['pts'][pi]
        draw(js, f'#{p}g{j}', a - .1, 'base', 'enter')
        pop(js, f'#{p}m{j}', a - .05, dict(r=11))
        js.arrive(f'#{p}v{j}', a, family='drop', from_=dict(y=-60), cascade=False, d='base')
        push(js, f'#{p}w', a + .5, X(xs.index(x_)), Y(y_, cur), W_, H_)
    return out


# ---------------------------------------------------------------- graph
def _layout(n, ax, ay, aw, ah):
    if n <= 4:
        return [(ax + aw * (k + .5) / n, ay + ah * (.38 if k % 2 else .62)) for k in range(n)]
    cx, cy = ax + aw / 2, ay + ah / 2
    return [(cx + aw * .4 * math.cos(-math.pi / 2 + 2 * math.pi * k / n), cy + ah * .38 * math.sin(-math.pi / 2 + 2 * math.pi * k / n)) for k in range(n)]


@enters('from-source')
def graph(p, s, t, e, js):
    d = decl(s); W_, H_, (ax, ay, aw, ah) = plate(s); names = nodes_of(d)
    if not names:
        raise SystemExit(f'graph at {t:.1f}s: no nodes (nodes: [{{label}}]).')
    k = s.get('_step') or int(s.get('step') or 1)
    old, cur = state('graph', d, k - 1), state('graph', d, k)
    pos = _layout(len(names), ax, ay, aw, ah)
    nodes = lambda st: [i for i in st.get('nodes', []) if 0 <= i < len(names)]  # noqa: E731
    edges = lambda st, key='edges': [list(x) for x in st.get(key, []) if isinstance(x, (list, tuple)) and len(x) == 2 and max(x) < len(names)]  # noqa: E731
    lit = lambda st: set(st.get('lit') or [])  # noqa: E731
    svg = html = ''
    every = edges(cur) + [x for x in edges(old) if x not in edges(cur)]
    for j, (a, b) in enumerate(every):
        (x1, y1), (x2, y2) = pos[a], pos[b]; L = math.hypot(x2 - x1, y2 - y1) or 1; r = 30
        failed = [a, b] in edges(cur, 'cut')
        col = RED if failed and [a, b] in edges(old, 'cut') else (A1 if (a in lit(old) and b in lit(old)) else SOFT)
        svg += (f'<path id="{p}e{a}_{b}" d="M{x1 + (x2 - x1) * r / L:.1f},{y1 + (y2 - y1) * r / L:.1f} L{x2 - (x2 - x1) * r / L:.1f},{y2 - (y2 - y1) * r / L:.1f}" '
                f'stroke="{col}" stroke-width="{LINE - 1}" fill="none" stroke-linecap="round"/>')
    for i in sorted(set(nodes(cur)) | set(nodes(old))):
        x, y = pos[i]; on = i in lit(old)
        svg += f'<circle id="{p}c{i}" cx="{x:.0f}" cy="{y:.0f}" r="22" fill="{A1 if on else "#070B24"}" stroke="{A1 if on else INK}" stroke-width="{LINE - 1}"/>'
        html += lab(f'{p}l{i}', x, y + 44, fit(names[i], 360, 24), 'dgl', 't', f'color:{INK if not on else A1};font-size:30px')
    out = wrap(p, W_, H_, html, svg)
    s['_words'] = words_of(*[names[i] for i in nodes(cur)])
    enter_plate(js, p, s, t)
    mk = Marks(s, t)
    for i in nodes(cur):
        if i not in nodes(old):
            a = mk.next()
            draw(js, f'#{p}c{i}', a - .15, 'base', 'enter')
            js.arrive(f'#{p}l{i}', a, family='drop', from_=dict(y=-30), cascade=False, d='base')
    for a_, b_ in edges(cur):
        if [a_, b_] not in edges(old):
            draw(js, f'#{p}e{a_}_{b_}', mk.next() - .1, 'slow', 'travel')
    for i in sorted(lit(cur) - lit(old)):
        if i < len(names):
            a = mk.next()
            js.to(f'#{p}c{i}', dict(attr=dict(fill=A1), stroke=A1), a, 'quick', 'snap')
            js.to(f'#{p}l{i}', dict(color=A1), a, 'quick', 'snap'); js.emphasize(f'#{p}c{i}', a, 1.3)
            for a_, b_ in edges(cur):
                if i in (a_, b_) and ({a_, b_} - {i}) <= lit(cur):
                    js.to(f'#{p}e{a_}_{b_}', dict(stroke=A1), a + .1, 'base', 'enter')
    for a_, b_ in edges(cur, 'cut'):
        if [a_, b_] not in edges(old, 'cut'):
            a = mk.next()
            js.to(f'#{p}e{a_}_{b_}', dict(stroke=RED, strokeDasharray='10 12'), a, 'quick', 'snap')
            js.to(f'#{p}e{a_}_{b_}', dict(opacity=.25), a + .6, 'slow', 'exit')
    return out


# ---------------------------------------------------------------- cells
def _count(v, n):
    x = parse(v)
    if x is None:
        return 0
    if '%' in str(v):
        x = n * x / 100
    return max(0, min(n, int(round(x))))


@enters('assemble')
def cells(p, s, t, e, js):
    d = decl(s); W_, H_, (ax, ay, aw, ah) = plate(s)
    n = int(parse(d.get('n')) or 100); n = max(1, min(n, 1000))
    k = s.get('_step') or int(s.get('step') or 1)
    old, cur = state('cells', d, k - 1), state('cells', d, k)
    c0, c1 = _count(old.get('fill'), n), _count(cur.get('fill'), n)
    gx, gy, gw, gh = (ax + aw * .36, ay, aw * .64, ah) if W_ >= 1600 else (ax, ay + 260, aw, ah - 260)
    cols = max(1, round(math.sqrt(n * gw / gh))); rows = math.ceil(n / cols); c = min(gw / cols, gh / rows); g = max(c * .18, 3)
    x0 = gx + (gw - cols * c) / 2; y0 = gy + (gh - rows * c) / 2
    svg = ''.join(f'<rect class="{p}q" id="{p}q{i}" x="{x0 + (i % cols) * c + g / 2:.1f}" y="{y0 + (i // cols) * c + g / 2:.1f}" width="{c - g:.1f}" height="{c - g:.1f}" '
                  f'rx="{(c - g) * .12:.1f}" fill="{A1 if i < c0 else "none"}" stroke="{A1 if i < c0 else SOFT}" stroke-width="{HAIR}"/>' for i in range(n))
    val = str(cur.get('fill') if cur.get('fill') is not None else '')
    tx, ty = (ax, ay + ah * .42) if W_ >= 1600 else (ax, ay + 110)
    w_num = aw * .32 if W_ >= 1600 else aw
    html = (f'<div class="dgv dgn" id="{p}v" style="left:{tx:.0f}px;top:{ty - 110:.0f}px;font-size:{size(val, w_num, 150)}px;color:{A1}">'
            f'{escape(str(old.get("fill") if old.get("fill") is not None else val))}</div>')
    if d.get('of') or d.get('unit'):
        html += lab(f'{p}o', tx, ty + 70, fit(str(d.get('of') or d.get('unit')), w_num, 26), 'dgl', 'l', 'font-size:34px')
    out = wrap(p, W_, H_, html, svg)
    s['_words'] = words_of(val, d.get('of') or d.get('unit'))
    enter_plate(js, p, s, t)
    if not continues(s) and not old:
        draw(js, f'#{p}w .{p}q', t + .1, 'slow', 'enter', stagger=min(.012, 1.0 / n))
    a = Marks(s, t).next()
    if c1 != c0:
        ids = ','.join(f'#{p}q{i}' for i in (range(c0, c1) if c1 > c0 else range(c1, c0)))
        fill, stroke = (A1, A1) if c1 > c0 else ('none', SOFT)
        js.append(f'tl.to("{ids}",{{attr:{{fill:"{fill}",stroke:"{stroke}"}},duration:{motion.DUR["quick"]},stagger:{min(.03, 1.2 / max(abs(c1 - c0), 1)):.3f},'
                  f'ease:{motion.ease("snap")}}},{a - .05:.3f});')
        js.count(f'#{p}v', val, a - .05, min(1.2, .4 + abs(c1 - c0) * .03), start=parse(old.get('fill')) or 0)
        js.emphasize(f'#{p}v', a + 1.2, 1.08)
    return out


# ---------------------------------------------------------------- pipeline
@enters('slide-from-edge')
def pipeline(p, s, t, e, js):
    d = decl(s); W_, H_, (ax, ay, aw, ah) = plate(s); names = stages_of(d)
    if not names:
        raise SystemExit(f'pipeline at {t:.1f}s: no stages (stages: [{{label}}]).')
    k = s.get('_step') or int(s.get('step') or 1)
    old, cur = state('pipeline', d, k - 1), state('pipeline', d, k)
    n = len(names); wide = W_ >= 1600
    if wide:
        bw = min(340, (aw - 80 * (n - 1)) / n); bh = 150; gap = (aw - n * bw) / max(n - 1, 1)
        boxes = [(ax + i * (bw + gap), ay + ah * .32 - bh / 2) for i in range(n)]
    else:
        bw = aw * .6; bh = min(170, (ah - 70 * (n - 1)) / n * .8); gap = min(110, (ah - n * bh) / max(n - 1, 1))
        y0 = ay + (ah - n * bh - (n - 1) * gap) / 2
        boxes = [(ax + 50, y0 + i * (bh + gap)) for i in range(n)]
    ctr = [(x + bw / 2, y + bh / 2) for x, y in boxes]
    upto = lambda st: max(0, min(n, int(st.get('upto', 0) or 0)))  # noqa: E731
    lit = lambda st: set(st.get('lit') or [])  # noqa: E731
    side = [(x, y + bh / 2 + 46) for x, y in ctr] if wide else [(x - bw / 2 - 30, y) for x, y in ctr]  # the token runs beside the boxes
    rail = 'M' + ' L'.join(f'{x:.1f},{y:.1f}' for x, y in side) if n > 1 else f'M{side[0][0]:.1f},{side[0][1]:.1f} l1,0'
    svg = f'<path id="{p}rail" d="{rail}" fill="none" stroke="none"/>'
    html = ''
    for i in range(upto(cur)):
        x, y = boxes[i]; on = i in lit(old); bad = old.get('fail') == i
        col = RED if bad else A1 if on else INK
        svg += f'<rect id="{p}b{i}" x="{x:.0f}" y="{y:.0f}" width="{bw:.0f}" height="{bh:.0f}" rx="10" fill="none" stroke="{col}" stroke-width="{HAIR + 1}"/>'
        html += lab(f'{p}l{i}', x + bw / 2, y + bh / 2, fit(names[i], bw - 40, 24), 'dgl', 'c', f'color:{col};font-size:{min(40, size(names[i], bw - 40, 40, 24))}px')
        if i:
            (x1, y1), (x2, y2) = ctr[i - 1], ctr[i]
            if wide:
                a0, a1 = (x1 + bw / 2 + 14, y1), (x2 - bw / 2 - 14, y2)
            else:
                a0, a1 = (x1, y1 + bh / 2 + 12), (x2, y2 - bh / 2 - 12)
            hd = (f'M{a1[0] - 16:.0f},{a1[1] - 10:.0f} L{a1[0]:.0f},{a1[1]:.0f} L{a1[0] - 16:.0f},{a1[1] + 10:.0f}' if wide
                  else f'M{a1[0] - 10:.0f},{a1[1] - 16:.0f} L{a1[0]:.0f},{a1[1]:.0f} L{a1[0] + 10:.0f},{a1[1] - 16:.0f}')
            svg += f'<path id="{p}a{i}" d="M{a0[0]:.0f},{a0[1]:.0f} L{a1[0]:.0f},{a1[1]:.0f} {hd}" fill="none" stroke="{SOFT}" stroke-width="{HAIR + 1}" stroke-linecap="round"/>'
    br = d.get('branch') or {}
    fail = cur.get('fail')
    if isinstance(fail, int) and 0 <= fail < upto(cur):
        x, y = ctr[fail]
        bx, by = (x, y + bh / 2 + 230) if wide else (ax + aw - 130, y)
        start = (x, y + bh / 2 + 70) if wide else (x + bw / 2, y)
        svg += (f'<path id="{p}f" d="M{start[0]:.0f},{start[1]:.0f} L{bx - (0 if wide else 34):.0f},{by - (34 if wide else 0):.0f}" fill="none" stroke="{RED}" stroke-width="{LINE - 1}" stroke-dasharray="10 10"/>'
                f'<path id="{p}fx" d="M{bx - 18:.0f},{by - 18:.0f} L{bx + 18:.0f},{by + 18:.0f} M{bx + 18:.0f},{by - 18:.0f} L{bx - 18:.0f},{by + 18:.0f}" stroke="{RED}" stroke-width="{LINE}" stroke-linecap="round"/>')
        if br.get('label'):
            html += lab(f'{p}fl', bx, by + 40, fit(br['label'], 520 if wide else 240, 22), 'dgl', 't', f'color:{RED};font-size:32px;white-space:normal;width:{520 if wide else 240}px;text-align:center')
    has_tok = cur.get('token') is not None and upto(cur)
    if has_tok:
        svg += f'<circle id="{p}tk" cx="0" cy="0" r="18" fill="{GOLD}"/>'
    out = wrap(p, W_, H_, html, svg)
    s['_words'] = words_of(*names[:upto(cur)], br.get('label') if fail is not None else '')
    enter_plate(js, p, s, t)
    mk = Marks(s, t)
    frac = lambda i: 0 if n < 2 else max(0, min(1, i / (n - 1)))  # noqa: E731
    mp = lambda f0, f1: f'motionPath:{{path:"#{p}rail",align:"#{p}rail",alignOrigin:[.5,.5],start:{f0:.4f},end:{f1:.4f}}}'  # noqa: E731
    for i in range(upto(old), upto(cur)):
        a = mk.next() if i == upto(old) or i % 2 == 0 else (mk.m[mk.k - 1] if mk.k and mk.k - 1 < len(mk.m) else t) + .35 * (i % 2)
        draw(js, f'#{p}b{i}', a - .15, 'base', 'enter')
        if i:
            draw(js, f'#{p}a{i}', a - .3, 'quick', 'travel')
        js.arrive(f'#{p}l{i}', a, family='slide-from-edge', from_=dict(x=-40 if wide else 0, y=0 if wide else -30), cascade=False, d='base')
    if has_tok:
        t0, t1 = old.get('token'), cur.get('token')
        at0 = frac(t0 if t0 is not None else t1)
        js.append(f'tl.to("#{p}tk",{{{mp(at0, at0)},duration:.001}},{max(t - .01, 0):.3f});')
        if t0 is None:
            js.append(f'tl.fromTo("#{p}tk",{{autoAlpha:0}},{{autoAlpha:1,duration:{motion.DUR["quick"]},ease:{motion.ease("enter")}}},{max(t + .3, 0):.3f});')
        elif t1 != t0:
            a = mk.next()
            hops = max(abs(int(t1) - int(t0)), 1)
            js.append(f'tl.to("#{p}tk",{{{mp(frac(t0), frac(t1))},duration:{min(.8 * hops, 2.4):.2f},ease:{motion.ease("travel")}}},{a - .1:.3f});')
            js._log('travel', None, f'#{p}tk', a)
            js.to(f'#{p}b{t1}', dict(stroke=A1), a + min(.8 * hops, 2.4) - .2, 'quick', 'snap')
    for i in sorted(lit(cur) - lit(old)):
        if i < upto(cur):
            a = mk.next(); js.to(f'#{p}b{i}', dict(stroke=A1), a, 'quick', 'snap'); js.to(f'#{p}l{i}', dict(color=A1), a, 'quick', 'snap')
            js.emphasize(f'#{p}l{i}', a, 1.12)
    if isinstance(fail, int) and 0 <= fail < upto(cur) and old.get('fail') != fail:
        a = mk.next()
        js.to(f'#{p}b{fail}', dict(stroke=RED), a - .1, 'quick', 'snap'); js.to(f'#{p}l{fail}', dict(color=RED), a - .1, 'quick', 'snap')
        draw(js, f'#{p}f', a, 'base', 'travel'); draw(js, f'#{p}fx', a + .4, 'quick', 'snap')
        if br.get('label'):
            js.arrive(f'#{p}fl', a + .45, family='drop', from_=dict(y=-40), cascade=False, d='base')
        if has_tok:
            js.to(f'#{p}tk', dict(attr=dict(fill=RED)), a, 'quick', 'snap')
        x, y = ctr[fail]
        push(js, f'#{p}w', a + .7, x, y + (bh if wide else 0), W_, H_, 1.1)
    return out


# ---------------------------------------------------------------- scale
@enters('grow')
def scale(p, s, t, e, js):
    d = decl(s); W_, H_, (ax, ay, aw, ah) = plate(s); qs = quantities(d)
    if not qs:
        raise SystemExit(f'scale at {t:.1f}s: no quantities (items: [{{label, value}}]).')
    k = s.get('_step') or int(s.get('step') or 1)
    old, cur = state('scale', d, k - 1), state('scale', d, k)
    upto = lambda st: max(0, min(len(qs), int(st.get('upto', 0) or 0)))  # noqa: E731
    S = min(ah, aw * .9) * .86; vmax = qs[-1][2]
    side = [S * math.sqrt(q[2] / vmax) for q in qs]
    zoom = lambda st: min(S / side[max(upto(st), 1) - 1], 1e6)  # noqa: E731
    ox, oy = ax + 40, ay + ah  # every square stands on the bottom-left corner
    z0 = zoom(old) if upto(old) else zoom(cur)

    def box_(i, z):  # a square at zoom z, in screen space (no CSS scale: the hairlines stay hairlines)
        sd = side[i] * z
        return dict(x=round(ox, 2), y=round(oy - sd, 3), width=round(sd, 3), height=round(sd, 3))

    def spot(i, z):  # its label, at the top-left inside it; hidden once the square is too small to hold it
        sd = side[i] * z
        return dict(left=f'{ox + 16:.0f}px', top=f'{oy - sd + 14:.0f}px', opacity=1 if sd >= 150 else 0)
    svg = html = ''
    for i in range(upto(cur)):
        col = (A1, A2)[i % 2]; z = z0 if i < upto(old) else zoom({'upto': i + 1}); r = box_(i, z); at = spot(i, z)
        svg += (f'<rect id="{p}r{i}" x="{r["x"]}" y="{r["y"]}" width="{r["width"]}" height="{r["height"]}" fill="{col}" fill-opacity=".08" '
                f'stroke="{col}" stroke-width="3"/>')
        html += (f'<div class="dgq" id="{p}q{i}" style="left:{at["left"]};top:{at["top"]};{"" if at["opacity"] else "opacity:0"}">'
                 f'<b style="color:{col}">{escape(qs[i][1])}{(" " + escape(str(d.get("unit")))) if d.get("unit") else ""}</b><br>{escape(fit(qs[i][0], 700, 24))}</div>')
    out = wrap(p, W_, H_, html, svg)
    s['_words'] = words_of(*[f'{q[1]} {q[0]}' for q in qs[:upto(cur)]], d.get('unit'))
    enter_plate(js, p, s, t)
    mk = Marks(s, t)
    z = z0
    for i in range(upto(old), upto(cur)):
        a = mk.next(); zi = zoom({'upto': i + 1})
        if abs(zi - z) > 1e-9:  # zoom out by orders of magnitude: the known quantities shrink into the corner
            for j in range(i):
                js.to(f'#{p}r{j}', dict(attr=box_(j, zi)), a - .2, 1.2, 'travel')
                js.to(f'#{p}q{j}', spot(j, zi), a - .2, 1.2, 'travel')
            js._log('zoom', None, f'#{p}w', a)
            z = zi
        draw(js, f'#{p}r{i}', a, 'slow', 'enter')
        js.arrive(f'#{p}q{i}', a + .5, family='grow', cascade=False, d='base')
    return out


# ---------------------------------------------------------------- table
@enters('unfold')
def table(p, s, t, e, js):
    d = decl(s); W_, H_, (ax, ay, aw, ah) = plate(s); cols, rows = table_of(d)
    if not rows:
        raise SystemExit(f'table at {t:.1f}s: no rows (columns: [...], rows: [[...], ...]).')
    k = s.get('_step') or int(s.get('step') or 1)
    old, cur = state('table', d, k - 1), state('table', d, k)
    nrows = lambda st: max(0, min(len(rows), int(st.get('rows', 0) or 0)))  # noqa: E731
    ncol = max(len(cols), max(len(r) for r in rows))
    widths = [aw * .5] + [aw * .5 / max(ncol - 1, 1)] * (ncol - 1) if ncol > 1 else [aw]
    rh = min(96, (ah - 110) / max(len(rows), 1)); hy = ay + 20

    def order(st):
        vis = list(range(nrows(st)))
        c = st.get('sort')
        if isinstance(c, int) and 0 <= c < ncol:
            key = lambda i: parse(rows[i][c]) if c < len(rows[i]) and parse(rows[i][c]) is not None else float('-inf')  # noqa: E731
            vis.sort(key=key, reverse=not st.get('asc'))
        return vis
    o_old, o_cur = order(old), order(cur)
    fs = min(42, rh * .46)
    html = ''
    x = ax
    for c, w in enumerate(widths):
        if c < len(cols) and cols[c]:
            html += lab(f'{p}h{c}', x + (0 if c == 0 else w - 10), hy + 30, fit(cols[c], w - 20, 22), 'dgl', 'l' if c == 0 else 'r', 'font-size:28px;text-transform:uppercase;letter-spacing:.06em')
        x += w
    svg = f'<line id="{p}hl" x1="{ax:.0f}" y1="{hy + 62:.0f}" x2="{ax + aw:.0f}" y2="{hy + 62:.0f}" stroke="{INK}" stroke-width="{HAIR + .5}"/>'
    hl = cur.get('highlight')
    for i in range(nrows(cur)):
        at = o_old.index(i) if i in o_old else o_cur.index(i)
        y = hy + 80 + at * rh
        on = hl == i and old.get('highlight') == i
        cells_ = ''
        x = 0
        for c, w in enumerate(widths):
            v = rows[i][c] if c < len(rows[i]) else ''
            st = 'left:0;text-align:left' if c == 0 else f'left:{x:.0f}px;width:{w - 10:.0f}px;text-align:right'
            cells_ += f'<div class="dgc" style="{st};font-size:{fs:.0f}px;{"" if c == 0 else "font-variant-numeric:tabular-nums;"}">{escape(fit(v, w - 30, 22))}</div>'
            x += w
        html += (f'<div class="dgr" id="{p}r{i}" style="left:{ax:.0f}px;top:{y:.0f}px;width:{aw:.0f}px;height:{rh:.0f}px;{f"color:{A1}" if on else ""}">'
                 f'<i class="dgh" id="{p}k{i}" style="{"" if on else "opacity:0"}"></i>{cells_}'
                 f'<svg class="dgs" width="{aw:.0f}" height="{rh:.0f}" viewBox="0 0 {aw:.0f} {rh:.0f}"><line id="{p}u{i}" x1="0" y1="{rh - 1:.0f}" x2="{aw:.0f}" y2="{rh - 1:.0f}" stroke="{FAINT}" stroke-width="{HAIR}"/></svg></div>')
    out = (f'<div class="dg" id="{p}w" style="left:0;top:0;width:{W_:.0f}px;height:{H_:.0f}px">'
           f'<svg class="dgs" viewBox="0 0 {W_:.0f} {H_:.0f}" width="{W_:.0f}" height="{H_:.0f}">{svg}</svg>{html}</div>')
    s['_words'] = words_of(*cols, *[c for r in rows[:nrows(cur)] for c in r])
    enter_plate(js, p, s, t)
    if not continues(s) and not old:
        draw(js, f'#{p}hl', t + .1, 'slow', 'enter')
        js.cascade(f'#{p}w', t, 3, children='.dgl')
    mk = Marks(s, t)
    for i in range(nrows(old), nrows(cur)):
        a = mk.next()
        js.arrive(f'#{p}r{i}', a - .1, cascade=False, d='base')
        draw(js, f'#{p}u{i}', a, 'base', 'travel')
    if o_cur != o_old and o_old:
        a = mk.next()
        for i in o_cur:
            if i in o_old and o_cur.index(i) != o_old.index(i):
                js.to(f'#{p}r{i}', dict(y=round((o_cur.index(i) - o_old.index(i)) * rh)), a - .1 + .05 * o_cur.index(i), 'slow', 'travel')
    if isinstance(hl, int) and hl < nrows(cur) and old.get('highlight') != hl:
        a = mk.next() + (.6 if o_cur != o_old else 0)
        js.reveal(f'#{p}k{hl}', a, 'left', 'base')
        js.to(f'#{p}r{hl}', dict(color=A1), a, 'quick', 'snap')
        push(js, f'#{p}w', a + .4, ax + aw / 2, hy + 80 + (o_cur.index(hl) + .5) * rh, W_, H_, 1.08)
    return out


# ---------------------------------------------------------------- stamp and figure
def _split(js, p, sel, chars=True):
    """SplitText: the words (and letters) of a big type element, each with a class of its own (word 1, 2...)."""
    js.append(f'SplitText.create("{sel}",{{type:"{"words,chars" if chars else "words"}",wordsClass:"{p}w++",charsClass:"{p}ch",aria:"none"}});')


@enters('drop')
def stamp(p, s, t, e, js):
    """Only type: two or three words full frame, arriving word by word on the spoken words (split: chars, letter by letter)."""
    W_, H_, (ax, ay, aw, ah) = plate(s)
    text = ' '.join(str(s.get('text') or str(s.get('title') or '').replace('*', '')).split()[:4])
    if not text:
        raise SystemExit(f'stamp at {t:.1f}s: no text.')
    ws = text.split(); lines = ws if len(ws) > 1 and W_ < 1600 else [text]
    fs = min(size(max(lines, key=len), aw - 40, 240 if W_ >= 1600 else 190, 60), int(ah / max(len(lines), 1) * .8))
    html = f'<div class="stamp" id="{p}st" style="left:{ax:.0f}px;top:{ay:.0f}px;width:{aw:.0f}px;height:{ah:.0f}px;font-size:{fs}px"><div class="stw" id="{p}sw">{"<br>".join(escape(x) for x in lines)}</div></div>'
    s['_words'] = words_of(text)
    _split(js, p, f'#{p}sw', chars=s.get('split') == 'chars')
    m = list(s.get('marks') or [])
    for k in range(len(ws)):
        a = m[k] if k < len(m) else (m[-1] if m else t) + .3 * (k - len(m) + 1)
        if k < len(m):
            USED.add(round(a, 3))
        sel = f'#{p}st .{p}w{k + 1}'
        if s.get('split') == 'chars':
            js.tween(f'{sel} .{p}ch', dict(opacity=0, yPercent=-90, rotationX=-80), dict(opacity=1, yPercent=0, rotationX=0, stagger=1 / motion.FPS),
                     max(a - .1, t), 'base', 'settle')
            if k == 0:
                js.arrive(sel, max(a - .12, t), family='drop', from_=dict(y=-60), cascade=False, d='quick')
        else:
            js.arrive(sel, max(a - .12, t), cascade=False, d='base' if k else 'slow')
    last = m[min(len(ws), len(m)) - 1] if m else t
    js.emphasize(f'#{p}st .{p}w{len(ws)}', last + .5, 1.06)
    js.hold(last + .8, 1.2)
    return html


@enters('type-on')
def figure(p, s, t, e, js):
    """One number alone in the frame: it counts up (mode count) or its digits lock in one by one (mode lock), with its
    unit under it and its source."""
    W_, H_, (ax, ay, aw, ah) = plate(s)
    v = str(s.get('value') or s.get('to') or '').strip()
    if not v or not re.search(r'\d', v):
        raise SystemExit(f'figure at {t:.1f}s: "value" needs a number said in the story.')
    mode = s.get('mode') or ('count' if len(NUM.findall(v)) == 1 and number(v) else 'lock')
    fs = size(v, aw - 40, 400 if W_ >= 1600 else 300, 90)
    unit = str(s.get('unit') or s.get('label') or '')
    src = str(s.get('source') or '')
    cy = ay + ah * .45
    html = f'<div class="fig" id="{p}n" style="left:{ax:.0f}px;top:{cy - fs * .62:.0f}px;width:{aw:.0f}px;font-size:{fs}px;color:{A1}">{escape(v)}</div>'
    if unit:
        html += f'<div class="figu" id="{p}u" style="left:{ax:.0f}px;top:{cy + fs * .55:.0f}px;width:{aw:.0f}px;font-size:{size(unit, aw - 80, 64, 30)}px">{escape(fit(unit, aw - 80, 30))}</div>'
    if src:
        html += f'<div class="figs" id="{p}s" style="left:{ax:.0f}px;top:{cy + fs * .55 + 100:.0f}px;width:{aw:.0f}px">{escape(i18n.label("source", label=src))}</div>'
    s['_words'] = words_of(v, unit, src)
    a = Marks(s, t).next()
    if mode == 'lock':
        _split(js, p, f'#{p}n')
        js.arrive(f'#{p}n', t, cascade=False)
        if not (js.first and t < .2):
            js.tween(f'#{p}n .{p}ch', dict(yPercent=-110, opacity=0), dict(yPercent=0, opacity=1, stagger=.09), a - .3, 'base', 'snap')
    else:
        js.arrive(f'#{p}n', t, cascade=False)
        if not (js.first and t < .2):  # at the opening the number is already true: the 1st frame becomes the feed preview
            js.count(f'#{p}n', v, t + .1, max(min(a - t, 1.6), .6))
    js.emphasize(f'#{p}n', a + .05, 1.06)
    if unit:
        js.reveal(f'#{p}u', a + .2, 'left', 'base')
    if src:
        js.arrive(f'#{p}s', a + .5, family='drop', from_=dict(y=-20), cascade=False, d='base')
    js.hold(a + .7, 1.2)
    return html


MORE = (plot, graph, cells, pipeline, scale, table, stamp, figure)
SOUND = dict(plot='rise', graph='pop', cells='click', pipeline='pop', scale='drop', table='flip', stamp='thud', figure='rise')
FIXED_MARKS = {'figure': 1}
CSS = """
.dg{transform-origin:50% 50%}.dg>*{position:absolute}
.dgs{position:absolute;left:0;top:0;overflow:visible}
.dgl{position:absolute;font:600 28px/1.15 BODY;color:#AEBBE0;white-space:nowrap}
.dgv{position:absolute;font:750 40px/1.1 DISP;color:#F7F8FC;white-space:nowrap;font-variant-numeric:tabular-nums;letter-spacing:-.01em}
.dgn{font-weight:800;line-height:1}
.dgq{position:absolute;font:650 30px/1.2 DISP;color:#AEBBE0;white-space:nowrap}.dgq b{font-weight:800;font-size:44px}
.dgr{position:absolute;font-family:DISP;font-weight:650;color:#F7F8FC}.dgr>*{position:absolute}.dgc{top:0;height:100%;display:flex;align-items:center;white-space:nowrap;padding:0 12px}
.dgc[style*="text-align:right"]{justify-content:flex-end}
.dgh{left:-14px;right:-14px;top:4px;bottom:4px;border-radius:8px;background:rgba(85,206,237,.14);border-left:4px solid #55CEED}
.stamp{position:absolute;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;font:850 200px/1.02 DISP;letter-spacing:-.045em;color:#F7F8FC}
.stw{display:block}
.fig{position:absolute;text-align:center;font-family:DISP;font-weight:850;line-height:1.1;letter-spacing:-.05em;font-variant-numeric:tabular-nums;white-space:nowrap}
.figu{position:absolute;text-align:center;font:650 56px/1.2 DISP;color:#F7F8FC;white-space:nowrap}
.figs{position:absolute;text-align:center;font:600 26px/1.2 BODY;color:#AEBBE0;letter-spacing:.04em;text-transform:uppercase}
"""


# ---------------------------------------------------------------- the planner (make.auto_scenes)
PROCESS_DIMS = ('how_it_works', 'usage_example', 'what_to_do')
NUMBER_DIMS = ('what_it_is', 'cost', 'edge', 'context', 'availability', 'risks', 'problem')
KEEP = {'brand', 'teaser', 'evidence', 'terminal', 'photo', 'clip', 'gallery', 'spotlight', 'compare'}  # never replaced by a diagram


def _text(v) -> str:
    return str(v.get('text') or '') if isinstance(v, dict) else str(v or '') if isinstance(v, str) else ''


def _num_labels(text: str) -> list[tuple[str, str]]:
    """(label, value) of each number in a dossier text: the two words before it (else the two after)."""
    out = []
    for m in re.finditer(r'\d[\d.,]*\d%?|\d%?', text):
        val = m.group(0).rstrip('.,')
        before = re.findall(r'[^\W\d_][\w-]*', text[max(0, m.start() - 40):m.start()])
        after = re.findall(r'[^\W\d_][\w-]*', text[m.end():m.end() + 40])
        words = [w for w in before if len(w) > 2][-2:] or [w for w in after if len(w) > 2][:2]
        out.append((' '.join(words)[:22].strip() or val, val))
    return out


def plan_story(entry: dict, sid: str) -> dict | None:
    """The diagram a story's dossier calls for: a series in its `data` (plot), several numbers in one answer (a table,
    or a scale when they span two orders of magnitude), a share of a whole (cells), a process told in steps (a
    pipeline, its risk the branch that fails). None: the story has none of these."""
    from .make import headline
    if not isinstance(entry, dict):
        return None
    data = [x for x in entry.get('data') or [] if isinstance(x, dict) and len(x.get('points') or []) >= 2]
    if data:
        return {'type': 'plot', 'id': f'{sid}-{data[0].get("id") or "data"}', 'unit': data[0].get('unit') or '',
                'series': [{'label': x.get('label') or '', 'points': x['points']} for x in data[:2]], '_about': _texts(data)}
    for dim in NUMBER_DIMS:
        tx = _text(entry.get(dim))
        pairs = [(lb, v) for lb, v in _num_labels(tx) if parse(v) is not None and not re.fullmatch(r'(19|20)\d\d', v)]
        if len(pairs) >= 3:
            vals = [parse(v) for _, v in pairs]
            if min(vals) > 0 and max(vals) / min(vals) >= 100 and not any('%' in v for _, v in pairs):
                return {'type': 'scale', 'id': f'{sid}-scale', 'items': [{'label': lb, 'value': v} for lb, v in pairs[:4]], '_about': [tx]}
            return {'type': 'table', 'id': f'{sid}-table', 'columns': ['', ''], 'rows': [[lb, v] for lb, v in pairs[:5]], '_about': [tx]}
        pct = [v for _, v in pairs if v.endswith('%') and 0 < (parse(v) or 0) <= 100]
        if pct and re.search(r'\b100\b', tx):
            return {'type': 'cells', 'id': f'{sid}-cells', 'n': 100, 'of': headline(tx, 30), 'fill': pct[:3], '_about': [tx]}
    for dim in PROCESS_DIMS:
        tx = _text(entry.get(dim))
        parts = [x.strip() for x in re.split(r'(?<=[.!?;])\s+|,\s+(?:then|depois|e então|entonces|dann|puis|poi)\s+|\s+->\s+', tx) if len(x.strip()) > 3]
        if 3 <= len(parts) <= 6 and not NUM.search(tx):
            risk = _text(entry.get('risks'))
            sc = {'type': 'pipeline', 'id': f'{sid}-flow', 'stages': [{'label': headline(x, 18)} for x in parts], '_about': [tx]}
            if risk and not NUM.search(risk):
                sc['branch'] = {'at': len(parts) // 2, 'label': headline(risk, 24)}
            return sc
    return None


def _talks(text: str, about: list[str]) -> bool:
    from .checks import keywords
    have = numbers_in(text)
    nums = set().union(*(numbers_in(a) for a in about)) if about else set()
    return bool(have & nums) or len(keywords(text) & set().union(*(keywords(a) for a in about))) >= 2


def place(turns: list[dict], dossier: dict | None, most: int = 3) -> list[dict]:
    """A story whose dossier calls for a diagram (plan_story) shows it on the turns that talk about it, up to `most`
    of them in a row, one step each: the diagram persists across those turns."""
    stories = (dossier or {}).get('stories') if isinstance((dossier or {}).get('stories'), dict) else {}
    done = set()
    for sid, entry in (stories or {}).items():
        sc = plan_story(entry, sid)
        if not sc or sid in done:
            continue
        about = sc.pop('_about')
        idx = [k for k, t in enumerate(turns) if k and k < len(turns) - 1 and sid in (t.get('story_ids') or [t.get('story_id')])
               and t.get('scenes') and len(t['scenes']) == 1 and t['scenes'][-1]['type'] not in KEEP and _talks(t.get('text') or '', about)]
        if not idx:
            continue
        run = [idx[0]]
        for k in idx[1:]:
            if k == run[-1] + 1 and len(run) < most:
                run.append(k)
        for n, k in enumerate(run):
            old = turns[k]['scenes'][-1]
            step = {'type': sc['type'], 'id': sc['id'], 'title': old.get('title'), 'at': old.get('at'), 'on': old.get('on') or [],
                    **({'step': n + 1} if len(run) > 1 else {})}  # one turn: the diagram plays all its steps there (expand)
            turns[k]['scenes'][-1] = {**sc, **step} if n == 0 else step
        done.add(sid)
    return turns


def stamp_words(text: str) -> list[str]:
    """The stamp's 2-3 words: a run inside one clause, after the turn's first 5 words, whose words carry the most
    meaning (a number, a name, a verb of change, a negation: rhythm.rank), the later one on a tie. [] when no run fits."""
    from . import rhythm
    raw = text.split()
    clean = [w.strip('.,;:!?"\'()') for w in raw]
    kinds = [k for _, k, _ in rhythm.rank(raw)]  # with their punctuation: a capital after a full stop is no name
    best, key = [], None
    for n in (3, 2):
        for i in range(5, len(clean) - n + 1):
            if not all(clean[i:i + n]) or any(re.search(r'[,;:.!?]$', raw[j]) for j in range(i, i + n - 1)):
                continue  # no clause break inside the stamp
            score = sum(rhythm.SCORE[kinds[j]] for j in range(i, i + n))
            if rhythm.SCORE[kinds[i]] == 0 or rhythm.SCORE[kinds[i + n - 1]] == 0:
                score -= 1  # a stamp neither starts nor ends on a little word
            if key is None or (score, i) >= key:
                best, key = clean[i:i + n], (score, i)
    return best


def type_shots(turns: list[dict]) -> list[dict]:
    """At least one stamp (2-3 of the turn's own words that carry it, full frame) and, when the story says a number, one
    figure (that number alone) per story, each entering late in a turn long enough to show its own scene first."""
    from .make import headline
    seen: dict = {}
    for k, t in enumerate(turns):
        sid = next(iter(t.get('story_ids') or []), None) or t.get('story_id')
        if sid:
            seen.setdefault(sid, []).append(k)
    for sid, ks in seen.items():
        ok = [k for k in ks if 0 < k < len(turns) - 1 and len(turns[k].get('scenes') or []) == 1
              and turns[k]['scenes'][-1]['type'] not in KEEP | FULL and len((turns[k].get('text') or '').split()) >= 8
              and not turns[k]['scenes'][-1].get('image') and not turns[k]['scenes'][-1].get('video')]  # a scene showing official media stays whole
        used = set()
        for k in ok:  # the figure: the turn's number, said after its first words
            ws = (turns[k].get('text') or '').split()
            hit = next((i for i, w in enumerate(ws) if i >= 3 and re.search(r'\d', w) and len(re.sub(r'\D', '', w)) >= 2), None)
            if hit is None:
                continue
            num = ws[hit].strip('.,;:!?()')
            unit = ' '.join(w.strip('.,;:!?') for w in ws[hit + 1:hit + 4] if not re.search(r'\d', w))
            turns[k]['scenes'].append({'type': 'figure', 'title': turns[k]['scenes'][-1].get('title') or headline(turns[k].get('text') or ''),
                                       'value': num, 'unit': unit, 'at': num, 'on': [num]})
            used.add(k)
            break
        for k in reversed(ok):  # the stamp: the 2-3 words of the turn that carry it (rhythm.rank), late in the turn
            if k in used:
                continue
            text = turns[k].get('text') or ''
            words = stamp_words(text)
            if not words:
                continue
            turns[k]['scenes'].append({'type': 'stamp', 'title': turns[k]['scenes'][-1].get('title') or '', 'text': ' '.join(words),
                                       'at': ' '.join(words), 'on': words})
            break
    return turns
