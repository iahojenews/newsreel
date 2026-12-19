"""Scene engine: 3D objects that do what the narration says, each action pinned to a spoken word.

The same engine builds the episode (1920x1080: object on the right, headline on the left) and the Short
(1080x1920: laid out for the feed by scenes_short.py: object area inside the platforms' safe areas, captions under it). The result is a HyperFrames project (HTML
with a paused GSAP timeline) that `newsreel render` turns into an MP4.

Each script turn may have `scenes`; a turn without `scenes` keeps the previous scene:
  {"id": "t03", "text": "It got eighty thousand stars in one day.", "source_ids": ["s1"],
   "scenes": [{"type": "counter", "title": "*80 thousand* stars in a day", "at": "It", "on": ["stars"],
               "icon": "lucide:star", "name": "owner/repo", "to": "80 thousand", "label": "GitHub stars"}]}
`at` = word where the scene enters (default: start of the turn). `on` = words, in order, that trigger
each action of the object. `beats` (up to 2) = words with a camera accent. `*part*` in the title is
highlighted, `**part**` stamped; the title acts with the voice (newsreel/kinetic.py: half, lower-third, stamp, build, label). A word that is not spoken fails the build, and so does a stretch without action longer than its section of
the edit plan allows (rhythm.max_gap: 3 s in the hook, 3.6 s in the setup, 6 s in the body).

Types (number of words in `on`):
  counter  (1–2) icon, name, sub, to, label [, then: {value,label}] [, reveal]  card with a counter
  merge    (n+1) items: [{icon,label,ui: text|board|table|icon}], into         windows that merge
  replace  (n+1) items: [{icon,label}], icon, name                             items that make way for the hero
  device   (n)   items: [{icon,label}], name                                   files that go into a laptop
  switches (n)   items: [{icon,label}]                                         switches that turn off
  price    (n)   items: [{label,value,note,tone: good|warn|bad|info}]          tags that flip and reveal
  phones   (n+1) items: [{icon,label}], pct, pct_label                         phones + a % ring
  split    (2–3) left/right: {icon,label,value,tone} [, badge]                 a document that splits in two
  terminal (n)   name, lines: [{text,tone}]                                    a terminal that types (addresses, dates, versions)
  towers   (n)   items: [{value,label,icon}]                                   towers that grow
  network  (n)   icon, name, items: [{icon,label}]                             one becomes a team
  flow     (n)   items: [{icon,label}]                                         a token that moves through steps
  strike   (2)   before: {value,label}, after: {value,label}                   a struck-out value that becomes another
  weigh    (2–3) left/right: {icon,label,n}, icon, name                        a scale that tips
  brand    (0)   title, sub                                                    channel logo (identification sting, CTA, notice; never the opening)
  photo    (n)   image (in the episode folder), credit, [look]                 the official photo, full screen, with its credit;
                                                                               look: flat|depth|cutout (visual pack, vision.py)
  evidence (2)   image, page_size, boxes, quote, credit, page [, material]  the official page, the quote highlighted (scenes_evidence.py)
  teaser   (0)   shots: [{label, icon | img}], images              2-3 quick shots of the stories to come (scenes_hook.py)
  hero     (n)   subject, name, icon, size [, value, label, image, items]  the story's subject at a shot size (scenes_hero.py)
  spin, columns, swarm: 3D objects drawn with three.js; they frame their own shot size (scenes3d.py)
A scene may carry `size` (wide, medium, close, insert, full-type, evidence, media); with video/shots.json (make.direct,
director.py) the build draws the shot list: several shots per turn, reframes, and the shot-based variety rules.
  ...and 20 more in scenes_more.py (timeline, checklist, alert, chat, search, globe, calendar, bars, gauge, lock, stairs,
  deck, quote, funnel, launch, orbit, podium, versus, grid, clock).
In the episode each scene stands in one of FRAMES (object right, left or centered under the headline; a photo takes
the whole frame) and two scenes in a row never stand the same way. Each scene change has a kind (cut, move, match,
morph, wipe-by-object; a new story opens with a chapter card): newsreel/transitions.py.
The scenes stand on one stage filmed by one camera (newsreel/camera.py): a `move` is the camera travelling (pan, push,
pull, whip, orbit, rack) and FRAMES are the framing presets it lands on; `on` marks get a lens push.
Icons: any installed Iconify name (lucide:*, tabler:*, simple-icons:*).
Numbers follow the delivery language (decimal and thousands separators from newsreel/locales).
"""
import json, math, random, re, shutil, subprocess, unicodedata
from functools import lru_cache
from html import escape
from pathlib import Path

import numpy as np

from . import camera as _camera
from . import check_edit, i18n, kinetic, motion, rhythm
from . import director as _director
from . import transitions as _tx
from . import look as _look
from . import sound as _sound
from .util import ENGINE, FONTS, cfg, project_path, read, tool, write

W, H, CTA, MAX_GAP = 1080, 1920, 2.6, 3.6
CX, CY, BW, BH = 510, 800, 880, 800
# reference palette: these colors are swapped for the channel's in recolor()
CYAN, GOLD, PINK, MINT, RED, INK, SOFT = '#55CEED', '#F2C66D', '#FF7AD9', '#83DAB2', '#FF8A8A', '#F7F8FC', '#AEBBE0'
TONE = dict(good=MINT, warn=GOLD, bad=RED, info=CYAN)
SOUND = dict(counter='rise', merge='thud', replace='thud', device='drop', switches='click', price='flip', phones='chime',
             split='crack', terminal='click', towers='rise', network='pop', flow='pop', strike='crack', weigh='thud', brand='chime', photo='pop')

_NARROW = set("iljtfrI.,:;'!|()[] ")
_WIDE = set('mwMWQOGD@%')


def textw(s, size, fam='display'):
    """Largura aproximada do texto em px (conservadora)."""
    k = .64 if fam == 'display' else .58
    return sum(.38 if ch in _NARROW else (1.18 if ch in _WIDE else 1.0) for ch in s) * size * k


@lru_cache(None)
def _iconset(prefix):
    f = ENGINE / 'node_modules' / '@iconify-json' / prefix / 'icons.json'
    if not f.exists(): raise SystemExit(f'Icon set {prefix} not installed (run the installer).')
    return json.loads(f.read_text(encoding='utf-8'))


FALLBACK_ICONS = ('sparkles', 'circle-dot', 'circle')  # for a name the writer made up: a neutral icon, not a stop


def icon(name, size=64, color='currentColor'):
    prefix, key = name.split(':', 1); s = _iconset(prefix); seen = 0
    while key not in s['icons']:
        alias = s.get('aliases', {}).get(key)
        if not alias or seen > 5:
            other = next((k for k in FALLBACK_ICONS if k in s['icons']), None)
            if not other: raise SystemExit(f'Unknown icon: {name}')
            print(f'[render] Unknown icon {name}: {prefix}:{other} in its place', flush=True)
            key = other; break
        key = alias['parent']; seen += 1
    ic = s['icons'][key]; w = ic.get('width', s.get('width', 24)); h = ic.get('height', s.get('height', 24))
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{size}" height="{size * h / w:g}">{ic["body"].replace("currentColor", color)}</svg>'


class _ML:
    icon = staticmethod(icon)


ml = _ML()


def norm(s):
    s = unicodedata.normalize('NFKD', s.lower())
    return re.sub(r'[^a-z0-9 ]+', '', ''.join(c for c in s if not unicodedata.combining(c))).split()


def find(words, phrase, after, where):
    """Moment `phrase` starts being spoken, after `after`."""
    target = norm(phrase)
    toks = [(n, w['start']) for w in words for n in norm(w['text'])]
    for i in range(len(toks) - len(target) + 1):
        if toks[i][1] >= after - .01 and [t[0] for t in toks[i:i + len(target)]] == target:
            return toks[i][1]
    raise SystemExit(f'{where}: "{phrase}" is not spoken in this turn after {after:.2f}s. Turn: {" ".join(t[0] for t in toks)}')


def resolve(spec, turns, aligned, zero_first=True):
    """Script + measured speech -> scenes with `t` (entry) and `marks` (actions), in seconds.
    `zero_first`: in a Short the 1st scene starts at frame 0; in the episode, at the start of the turn."""
    out = []
    for turn, line in zip(turns, spec['lines']):
        words = [w for c in aligned if c.get('turn_id') == turn['id'] for w in c['words']]
        prev = turn['start']
        for sc in line.get('scenes', []):
            where = f'{turn["id"]} / {sc["type"]}'

            def at(phrase, after):  # a word the turn no longer says (the text was fixed after the scenes): skipped, not fatal
                try:
                    return find(words, phrase, after, where)
                except SystemExit as e:
                    print(f'[render] {e}: that action is left out', flush=True); return None
            t = (at(sc['at'], prev) if sc.get('at') else None) or prev
            marks, cur = [], t
            for phrase in sc.get('on', []):
                hit = at(phrase, cur)
                if hit is not None:
                    cur = hit; marks.append(round(cur, 3)); cur += .01
            beats = sorted(round(b, 3) for b in (at(ph, t) for ph in sc.get('beats', [])) if b is not None)  # camera accent on a word
            if len(beats) > 2: raise SystemExit(f'{where}: at most 2 words in "beats" per scene; use "on" for the object\'s actions.')
            out.append({**{k: v for k, v in sc.items() if k not in ('at', 'on', 'beats')}, 't': round(t, 3), 'marks': marks, 'beat_marks': beats}); prev = max(cur, t + .01)
    if not out: raise SystemExit('The script has no scenes.')
    if zero_first: out[0]['t'] = 0.0
    return out


def gaps(scenes, speech):
    ev = sorted([s['t'] for s in scenes] + [m for s in scenes for m in s['marks'] + s.get('beat_marks', [])] + [speech])
    return [(round(a, 2), round(b - a, 2)) for a, b in zip(ev, ev[1:]) if b - a > MAX_GAP]


# ---------- pieces ----------
def size(text, avail, base, low=26):
    """The font size that fits `text` in `avail` px, never below `low` (a text still too long is shortened by fit())."""
    s = base if textw(text, base) <= avail else int(avail / max(textw(text, 1), 1e-6))
    return max(s, low)


def fit(text, avail, low=26):
    """`text` as it fits in `avail` px at the smallest size: whole words, then an ellipsis. A scene text a little too
    long no longer stops the render (it used to raise "Text too long for the scene")."""
    text = str(text)
    if textw(text, low) <= avail:
        return text
    words = text.split()
    while len(words) > 1 and textw(' '.join(words) + '…', low) > avail:
        words.pop()
    out = ' '.join(words).rstrip(' ,;:.-–—') + '…'
    while len(out) > 2 and textw(out, low) > avail:  # one long word: cut letters
        out = out[:-2].rstrip() + '…'
    print(f'[render] Text shortened to fit the scene: {text!r} -> {out!r}', flush=True)
    return out


def two_lines(text, avail, base, low=26):
    """(first, second, size) when a text too long for one line fits in two, balanced, at a readable size; else None."""
    words = str(text).split()
    if len(words) < 2:
        return None
    best = min(((' '.join(words[:k]), ' '.join(words[k:])) for k in range(1, len(words))),
               key=lambda ab: max(textw(ab[0], 1), textw(ab[1], 1)))
    s = min(int(avail / max(textw(best[0], 1), textw(best[1], 1), 1e-6)), int(base * .8))  # two lines, not much taller than one
    return (*best, s) if s >= SMALLEST else None


SMALLEST = 18  # px: the smallest type a scene shows before it shortens a text
EDGE = 28  # px kept free around a text in its box: the width estimate is rough, and a bold word must not touch the border


def txt(text, avail, base, style='', cls='', id_='', low=26):
    avail = max(avail - EDGE, 60)
    one = base if textw(str(text), base) <= avail else int(avail / max(textw(str(text), 1), 1e-6))
    two = two_lines(text, avail, base, low) if one < low else None
    if two:  # better two lines than a cut sentence
        a, b, fs = two
        print(f'[render] Text in two lines to fit the scene: {text!r}', flush=True)
        return (f'<div class="t {cls}" {f"id={id_}" if id_ else ""} style="font-size:{fs}px;{style}">'
                f'{escape(a)}<br>{escape(b)}</div>')
    if not two and one >= SMALLEST:  # one word or a few: smaller type rather than a cut word
        return f'<div class="t {cls}" {f"id={id_}" if id_ else ""} style="font-size:{min(one, base)}px;{style}">{escape(str(text))}</div>'
    text = fit(text, avail, low)
    return f'<div class="t {cls}" {f"id={id_}" if id_ else ""} style="font-size:{size(text, avail, base, low)}px;{style}">{escape(text)}</div>'


def box(id_, x, y, w, h, inner='', cls='card', style='', shot=None):
    """An element of a scene at (x, y) in the scene's px. `shot=k`: the camera pushes to it on the scene's k-th mark
    (`data-shot`, newsreel/camera.py)."""
    ds = f' data-shot="{int(shot)}"' if shot is not None else ''
    return f'<div class="{cls}" id="{id_}"{ds} style="left:{x:g}px;top:{y:g}px;width:{w:g}px;height:{h:g}px;{style}">{inner}</div>'


def ico(name, s=72, color=INK):
    return f'<span class="ic" data-el="icon:{_tx._safe(name)}" style="width:{s}px;height:{s}px">{ml.icon(name, s, color)}</span>'


def number(v):
    """'80 thousand' -> (80, '', ' thousand', 0, False); '$8.90' -> (8.9, '$', '', 2, False), with the
    delivery language's separators (pt-BR: 'R$ 8,90', '1.300'). None if there is no number."""
    loc = i18n.L(); dec_s, th_s = loc['decimal'], loc['thousands']
    m = re.search(r'\d[\d' + re.escape(th_s) + r']*(?:' + re.escape(dec_s) + r'\d+)?', v)
    if not m: return None
    raw = m.group(0); dec = len(raw.split(dec_s)[1]) if dec_s in raw else 0
    return float(raw.replace(th_s, '').replace(dec_s, '.')), v[:m.start()], v[m.end():], dec, th_s in raw


def source_line(p, s, top=BH - 40):
    """'Source: <publisher>' under a chart or quote made of the dossier's sourced numbers or words (#189)."""
    if not s.get('source'):
        return ''
    return f'<div class="pcr" id="{p}src" style="left:20px;top:{top}px;width:{BW - 40}px">{escape(i18n.label("source", label=s["source"]))}</div>'


USED = set()  # the marks a scene really animates (mk() was asked for them): only these get a sound effect


class Js(list, motion.Motion):
    """The paused timeline being written: JS statements, plus the motion primitives (newsreel/motion.py)."""
    first = False  # in the 1st scene, what enters at 0 s is already visible (the 1st frame becomes the feed preview)
    cue_marks = USED  # the motion primitives give their sound on the action marks (sound.motion)
    look = None  # the look profile (newsreel/look.py) when the edition draws with it: light on emphasis, depth on accents

    def emphasize(self, sel, t, k=1.18):
        super().emphasize(sel, t, k)
        if self.look:
            _look.sweep(self, sel, t)

    def f(self, sel, a, b, t, d=.6, ease='enter'):
        """A fromTo with an ease token; prefer js.arrive for an entrance."""
        if self.first and t < .2 and a.get('opacity', 1) < 1: a = dict(a, opacity=1, y=a.get('y', 0) * .15, z=a.get('z', 0) * .3, rotationY=a.get('rotationY', 0) * .4, rotationX=a.get('rotationX', 0) * .2)
        self.tween(sel, a, b, t, d, ease)

    def to(self, sel, b, t, d=.5, ease='enter'):
        self.append(f'tl.to("{sel}",{{...{json.dumps(dict(b, duration=round(motion.dur(d), 3)))},ease:{motion.ease(ease)}}},{max(t, 0):.3f});')

    def pulse(self, sel, t, k=1.18):
        """Accent on something already on screen (fromTo would apply the start scale too early)."""
        self.emphasize(sel, t, k)

    def count(self, sel, value, t, d=1.1, start=0):
        if len(re.findall(r'\d[\d.,]*', value)) > 1: return  # a range (60 to 90 days) does not count up, so no false value shows on the way
        n = number(value)
        if not n: return
        v, pre, suf, dec, dots = n
        self.append(f'(()=>{{const o={{v:{start}}},e=document.querySelector("{sel}");const draw=()=>{{e.textContent={json.dumps(pre)}+fmt(o.v,{dec})+{json.dumps(suf)}}};'
                    f'draw();tl.to(o,{{v:{v},duration:{d},ease:{motion.ease("enter")},onUpdate:draw}},{t:.3f});}})();')

    def burst(self, parent, x, y, t, color, seed, n=18):
        r = random.Random(seed); html = ''
        for k in range(n):
            a = 2 * math.pi * (k + r.random() * .6) / n; dist = r.uniform(130, 330); s = r.choice([8, 11, 15]); i = f'{parent}p{k}'
            html += f'<i class="pt" id="{i}" style="left:{x}px;top:{y}px;width:{s}px;height:{s}px;background:{color}"></i>'
            self.append(f'tl.fromTo("#{i}",{{x:0,y:0,scale:0,opacity:0}},{{x:{dist * math.cos(a):.0f},y:{dist * math.sin(a):.0f},scale:1,opacity:1,duration:{motion.DUR["quick"]},ease:{motion.ease("enter")}}},{t:.3f});'
                        f'tl.to("#{i}",{{y:"+=70",opacity:0,scale:.2,duration:.55,ease:{motion.ease("exit")}}},{t + .32:.3f});')
        return html




def mk(m, k, t, end):
    """k-th mark; if the script did not give enough marks, fail (no invented timing)."""
    if k >= len(m): raise SystemExit(f'Scene entering at {t:.2f}s needs at least {k + 1} word(s) in "on".')
    USED.add(round(m[k], 3))
    return m[k]


POP = dict(opacity=1, scale=1, y=0, z=0, rotationX=0, rotationY=0)


# ---------- scenes: return HTML; register the animation in js ----------
@motion.enters('slide-from-edge')
def counter(p, s, t, e, js):
    m = s['marks']; a = mk(m, 0, t, e); v = s['to']
    h = box(f'{p}c', 60, 120, 760, 500,
            f'<div class="row0">{ico(s["icon"], 96, INK)}<div>{txt(s["name"], 560, 62)}{txt(s.get("sub", ""), 560, 34, f"color:{SOFT}") if s.get("sub") else ""}</div></div>'
            f'<div class="pill" id="{p}pill">{ico("lucide:" + s.get("mark", "star"), 92, GOLD)}<div class="t num" id="{p}n" style="font-size:{size(v, 470, 150)}px;color:{GOLD}">{escape(v)}</div></div>'
            f'{txt(s["label"], 660, 46, f"color:{SOFT};margin-top:22px", id_=p + "l")}')
    if t:
        js.arrive(f'#{p}c', t, to=dict(rotationY=8, rotationX=4), from_=dict(rotationX=14, z=-300), d=.9)
    else:  # the opening: the card is already there and turns into place (the 1st frame becomes the feed preview)
        js.f(f'#{p}c', dict(rotationY=-34, rotationX=14, z=150), dict(rotationY=8, rotationX=4, z=0), t, 1.5)
    i0 = 1.5 if not t else .9; js.idle(f'#{p}c', t + i0, e, 'sweep', drift=dict(rotationY=-8, rotationX=2))
    if s.get('reveal') and t:  # the number only appears when spoken (1st word of `on`)
        js.f(f'#{p}n', dict(opacity=0), dict(opacity=1), a - .05, .2); js.count(f'#{p}n', v, a - .05, .9)
        js.hold(a + .9, 1.0)  # the number landed: let it register
    else:
        t and js.count(f'#{p}n', v, t + .15, max(min(a - t, 1.6), .6))  # at the opening the number is already true: the 1st frame becomes the feed preview
    js.pulse(f'#{p}pill', a, 1.08)
    h += js.burst(p, 440, 390, a, GOLD, p)
    if not t:
        js.append(f'tl.fromTo("#{p}pill .ic",{{rotation:-200}},{{rotation:0,duration:1.5,ease:{motion.ease("enter")}}},0);')
        h += js.burst(p + 'o', 440, 390, .25, CYAN, p + 'o', 22); js.pulse(f'#{p}n', .95, 1.1)
    if s.get('then'):
        b = mk(m, 1, t, e); th = s['then']
        h += box(f'{p}th', 250, 570, 520, 170, f'<div class="cc">{txt(th["value"], 440, 78, f"color:{CYAN}", id_=p + "tn")}{txt(th["label"], 440, 34, f"color:{SOFT}")}</div>', 'card hot', shot=1)
        js.arrive(f'#{p}th', b - .1, family='from-source', source=(0, -260), anticipate=f'#{p}pill'); js.count(f'#{p}tn', th['value'], b - .1, .8)
        js.move(f'#{p}c', b - .1, dict(y=-60, z=-70), .6)
    return h


def mini(kind):
    if kind == 'board':
        return ('<svg viewBox="0 0 200 120" width="100%"><rect x="8" y="16" width="62" height="42" rx="8" fill="#F2C66D"/><circle cx="150" cy="38" r="26" fill="#FF7AD9"/>'
                '<path d="M72 40 H122 M40 60 C40 96 90 100 128 92" stroke="#F7F8FC" stroke-width="5" fill="none" stroke-linecap="round"/><rect x="130" y="76" width="54" height="34" rx="8" fill="#83DAB2"/></svg>')
    if kind == 'table':
        cells = ''.join(f'<rect x="{6 + c * 64}" y="{8 + r * 28}" width="58" height="22" rx="4" fill="{"#55CEED" if r == 0 else "#33447F"}"/>' for r in range(4) for c in range(3))
        return f'<svg viewBox="0 0 200 120" width="100%">{cells}</svg>'
    return '<svg viewBox="0 0 200 120" width="100%">' + ''.join(f'<rect x="6" y="{10 + r * 24}" width="{w}" height="12" rx="6" fill="{"#F7F8FC" if r == 0 else "#7D8CC4"}"/>' for r, w in enumerate([110, 188, 170, 184, 96])) + '</svg>'


def body(i, s=150):
    """A window's content: its icon large (ui "icon": a fact, not an app screen) or a sketch of an app screen."""
    return f'<div class="cc">{ico(i["icon"], s, CYAN)}</div>' if i.get('ui') == 'icon' else mini(i.get('ui', 'text'))


def window(id_, x, y, w, h, icon, label, body, style=''):
    return box(id_, x, y, w, h, f'<div class="bar">{ico(icon, 40, CYAN)}{txt(label, w - 130, 34)}</div><div class="bd">{body}</div>', 'card win', style)


@motion.enters('assemble')
def merge(p, s, t, e, js):
    it = s['items']; n = len(it); pos = [(0, 40, 14), (470, 170, -14), (90, 430, 10)][:n]; h = ''; j = mk(s['marks'], n, t, e)
    for k, (i, (x, y, ry)) in enumerate(zip(it, pos)):
        a = mk(s['marks'], k, t, e) if k else min(mk(s['marks'], 0, t, e), t + .1); q = f'{p}w{k}'
        h += window(q, x, y, 400, 336, i['icon'], i['label'], body(i))
        js.arrive(f'#{q}', a - .12, to=dict(rotationY=ry), from_=dict(rotationY=ry * 3, y=120), d=.65, side=(-1) ** k)
        js.idle(f'#{q}', a + .55, j, 'sweep', drift=dict(y=-18 if k % 2 else 18))
        js.to(f'#{q}', dict(x=240 - x, y=230 - y, rotationY=0, rotationZ=(k - 1) * 4, scale=.72, opacity=0), j + .05, .5, 'exit')
    tabs = ''.join(f'<div class="tab">{ico(i["icon"], 40, CYAN)}{txt(i["label"], 170, 30)}</div>' for i in it)
    cols = ''.join(f'<div class="col">{body(i, 90)}</div>' for i in it)
    h += box(f'{p}one', 30, 110, 820, 560, f'<div class="bar">{ico(s.get("icon", "lucide:layers"), 52, GOLD)}{txt(s["into"], 620, 48)}</div><div class="tabs">{tabs}</div><div class="cols">{cols}</div>', 'card win hot')
    js.arrive(f'#{p}one', j + .38, to=dict(rotationY=6), from_=dict(scale=.45, rotationY=-30, z=-200))
    js.idle(f'#{p}one', j + 1.08, e, 'sweep', drift=dict(rotationY=-5))
    return h + js.burst(p, 440, 390, j + .5, CYAN, p)


def tile(id_, x, y, w, icon, label, color=INK, cls='card'):
    return box(id_, x, y, w, w, f'<div class="cc">{ico(icon, int(w * .42), color)}{txt(label, w - 40, 42, "margin-top:20px")}</div>', cls)


SAFE = 50  # px kept free at each side of the object area: a tilted card grows, and the frame's edge cuts it


def row(n, w, gap):
    """Width, gap and left of `n` cards side by side that fit inside the object area (the frame's safe area)."""
    room = BW - 2 * SAFE; k = min(1, room / max(n * w + (n - 1) * gap, 1)); w, gap = w * k, gap * k
    return w, gap, (BW - n * w - (n - 1) * gap) / 2


@motion.enters('from-source')
def replace(p, s, t, e, js):
    it = s['items']; n = len(it); h = ''; w, gap, x0 = row(n, 330, 70); j = mk(s['marks'], n, t, e)
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}i{k}'
        h += tile(q, x0 + k * (w + gap), 60, w, i['icon'], i['label'])
        js.arrive(f'#{q}', a - .12 if k else t + .05, family='assemble', to=dict(rotationY=10 - 20 * k / max(n - 1, 1)), from_=dict(rotationY=80), d=.6)
        if not k: js.pulse(f'#{q} .ic', max(a, t + .7))
        js.to(f'#{q}', dict(z=-380, y=-30, opacity=.32, rotationX=18), j - .05, .6)
    h += tile(f'{p}h', 240, 330, 400, s['icon'], s['name'], CYAN, 'card hot')
    js.arrive(f'#{p}h', j - .1, source=(0, 420), from_=dict(rotationX=-70), d=.75)  # the hero comes out of what it replaces
    return h + js.burst(p, 440, 530, j + .15, CYAN, p)


@motion.enters('drop')
def device(p, s, t, e, js):
    it = s['items']; n = len(it); h = ''
    h += box(f'{p}lap', 90, 190, 700, 560,
             f'<div class="lid" id="{p}lid"><div class="bar">{ico("lucide:hard-drive", 46, MINT)}{txt(s["name"], 480, 40)}</div><div class="slots">'
             + ''.join(f'<div class="slot" id="{p}s{k}">{ico(i["icon"], 76, CYAN)}{txt(i["label"], 162, 30, "margin-top:12px")}</div>' for k, i in enumerate(it))
             + '</div></div><div class="base"></div>', 'free')
    js.f(f'#{p}lap', dict(rotationY=24, y=60), dict(rotationY=-8, y=0), t, 1.0); js.f(f'#{p}lid', dict(rotationX=-38 if js.first else -88), dict(rotationX=-4), 0 if js.first else t + .05, .75, 'settle')
    js.idle(f'#{p}lap', t + 1.0, e, 'breathe', drift=dict(rotationY=8))
    for k in range(n):
        a = mk(s['marks'], k, t, e)
        js.arrive(f'#{p}s{k}', a - .15, from_=dict(y=-520, z=380, rotationZ=(-1) ** k * 26), d=.6, anticipate=f'#{p}lid' if not k else None)
    return h


@motion.enters('unfold')
def switches(p, s, t, e, js):
    it = s['items']; n = len(it); rh = 230; y0 = (BH - n * rh - (n - 1) * 40) / 2; h = ''
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}r{k}'
        h += box(q, 40, y0 + k * (rh + 40), 800, rh, f'<div class="rowc">{ico(i["icon"], 110, INK)}{txt(i["label"], 320, 70)}<div class="sw" id="{q}sw"><b id="{q}k"></b></div></div>', shot=k)
        js.arrive(f'#{q}', t + .1 * k, to=dict(rotationY=6, z=-40 * k), from_=dict(z=-260), d=.6)  # one tilt for all rows: opposite tilts cross in 3D and cut a seam in the card below
        js.to(f'#{q}k', dict(x=-92), a, .28, 'snap'); js.to(f'#{q}sw', dict(backgroundColor='#33447F'), a, .28)
        js.emphasize(f'#{q} .ic', a); js.to(f'#{q}', dict(borderColor=MINT), a + .1, .3)
    return h


@motion.enters('unfold')
def price(p, s, t, e, js):
    it = s['items']; n = len(it); ch = min(350, (BH - (n - 1) * 36) / n); y0 = (BH - n * ch - (n - 1) * 36) / 2; h = ''
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); c = TONE[i.get('tone', 'info')]; q = f'{p}t{k}'
        h += box(q, 60 + 40 * (k % 2), y0 + k * (ch + 36), 740, ch,
                 f'<div class="tag"><div class="hole"></div><div>{txt(i["label"], 560, 42, f"color:{SOFT}")}{txt(i["value"], 560, 108, f"color:{c}", "num", q + "v")}{txt(i["note"], 560, 38) if i.get("note") else ""}</div></div>', 'card', f'border-color:{c}', shot=k)
        js.arrive(f'#{q}', a - .12 if k else t + .05, to=dict(rotationY=(-1) ** k * 8), from_=dict(rotationX=0, rotationY=-120, z=-300, transformOrigin='0% 50%'))  # a tag unfolds on its hole
        if not k: js.f(f'#{q}v', dict(opacity=0), dict(opacity=1), a, .2)  # the label enters with the scene; the value only appears when said
        js.pulse(f'#{q}v', a + .25, 1.12)
        if k: js.move(f'#{p}g', a - .15, dict(y=(n - 1 - k) * (ch + 36) / 2), .5)  # the stack moves up to make room for the next one
        if k: js.to(f'#{p}t{k - 1}', dict(z=-160, rotationY=0), a - .1, .5)
        if number(i['value']): js.count(f'#{q}v', i['value'], a, .6)
    js.append(f'tl.set("#{p}g",{{y:{(n - 1) * (ch + 36) / 2:.0f}}},0);')
    return f'<div class="grp" id="{p}g">{h}</div>'


@motion.enters('slide-from-edge')
def phones(p, s, t, e, js):
    it = s['items']; n = len(it); h = ''; w, gap, x0 = row(n, 270, 110); j = mk(s['marks'], n, t, e) if s.get('pct') else None
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}f{k}'
        h += box(q, x0 + k * (w + gap), 70, w, 530, f'<div class="scr" id="{q}s"></div><div class="notch"></div><div class="cc" id="{q}c">{ico(i["icon"], int(min(120, w * .44)), INK)}{txt(i["label"], w - 60, 42, "margin-top:22px")}</div>', 'phone')
        js.arrive(f'#{q}', t + .1 * k, to=dict(rotationY=16 - 32 * k / max(n - 1, 1)), side=1 if k >= n / 2 else -1)
        js.f(f'#{q}s', dict(opacity=0), dict(opacity=1), a, .25); js.f(f'#{q}c', dict(opacity=.12, scale=.6), dict(opacity=1, scale=1), a, .45, 'settle')
        if j: js.to(f'#{q}', dict(z=-420, y=-70, opacity=.14), j - .25, .55)
    if j:
        v = number(s['pct'])[0]; r = 190; L = 2 * math.pi * r
        h += box(f'{p}ring', 200, 190, 480, 480,
                 f'<svg viewBox="0 0 480 480" width="480" style="position:absolute;left:0;top:0"><circle cx="240" cy="240" r="{r}" fill="#0B1236" stroke="#2A387A" stroke-width="40"/>'
                 f'<circle id="{p}arc" cx="240" cy="240" r="{r}" fill="none" stroke="{CYAN}" stroke-width="40" stroke-linecap="round" stroke-dasharray="{L:.1f}" stroke-dashoffset="{L:.1f}" transform="rotate(-90 240 240)"/></svg>'
                 f'<div class="cc">{txt(s["pct"], 290, 120, "", "num", p + "pn")}{txt(s["pct_label"], 270, 36, f"color:{SOFT}")}</div>', 'free')
        js.arrive(f'#{p}ring', j - .25, family='grow', from_=dict(rotationX=50), d=.65)
        js.f(f'#{p}arc', dict(strokeDashoffset=L), dict(strokeDashoffset=L * (1 - v / 100)), j, 1.1); js.count(f'#{p}pn', s['pct'], j, 1.1)
    return h


@motion.enters('assemble')
def split(p, s, t, e, js):
    h = ''; first = mk(s['marks'], 0, t, e); second = mk(s['marks'], 1, t, e)
    for k, (key, x) in enumerate((('left', 40), ('right', 440))):
        i = s[key]; c = TONE[i.get('tone', 'info')]; q = f'{p}h{k}'; rad = '40px 0 0 40px' if k == 0 else '0 40px 40px 0'
        h += box(q, x, 130, 400, 520, f'<div class="cc">{ico(i["icon"], 130, c)}{txt(i["label"], 330, 50, f"color:{SOFT};margin-top:26px")}{txt(i["value"], 330, 66, f"color:{c};margin-top:10px", id_=q + "v")}</div>', 'card', f'border-radius:{rad}')
        js.arrive(f'#{q}', t + .1 * k, from_=dict(rotationX=40, rotationY=0), side=(-1, 1)[k])
        js.f(f'#{q}v', dict(opacity=0, scale=1.8), dict(opacity=1, scale=1), (first, second)[k], .4, 'settle')
        js.to(f'#{q}', dict(x=(-28, 28)[k], y=(-34, 34)[k], rotationY=(20, -20)[k], rotationZ=(-3, 3)[k], borderColor=c), second - .15, .55, 'settle')
    if s.get('badge'):
        b = mk(s['marks'], 2, t, e)
        h += box(f'{p}b', 130, 600, 620, 130, f'<div class="rowc" style="padding:0 34px">{ico("lucide:search", 64, INK)}{txt(s["badge"], 440, 46)}</div>', 'card hot')
        js.arrive(f'#{p}b', b - .1, family='drop', to=dict(z=160), from_=dict(z=160), d=.6)
    return h


@motion.enters('type-on')
def terminal(p, s, t, e, js):
    ls = s['lines']; rows = ''
    for k, l in enumerate(ls):
        a = mk(s['marks'], k, t, e); q = f'{p}l{k}'; c = TONE.get(l.get('tone'), INK)
        l = {**l, 'text': fit(l['text'], 660)}; fs = size(l['text'], 660, 46)
        rows += f'<div class="cmd" style="font-size:{fs}px;color:{c}"><span id="{q}">' + ''.join(f'<span class="ch">{escape(ch) if ch != " " else "&nbsp;"}</span>' for ch in l['text']) + '</span></div>'
        js.append(f'tl.fromTo("#{q} .ch",{{opacity:0}},{{opacity:1,duration:.01,stagger:{min(.03, 1.1 / max(len(l["text"]), 1)):.3f}}},{a - .05:.3f});')
    h = box(f'{p}c', 30, 130, 820, 520, f'<div class="bar">{ico("lucide:terminal", 44, CYAN)}{txt(s["name"], 600, 38)}</div><div class="bd">{rows}<div class="cmd" style="font-size:46px;color:{CYAN}">{motion.caret(p + "k")}</div></div>', 'card win')
    js.arrive(f'#{p}c', t, to=dict(rotationY=-8, rotationX=3), d=.85)  # the window types itself on, 12 steps a second
    js.idle(f'#{p}k', t + .85, e, 'blink'); js.to(f'#{p}c', dict(rotationY=7), t + .85, max(e - t - .85, .4), 'drift')
    return h


@motion.enters('grow')
def towers(p, s, t, e, js):
    it = s['items']; n = len(it); w, gap, x0 = row(n, 240, 40); top = max(number(i['value'])[0] for i in it); h = ''
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}t{k}'; ht = 300 + 400 * number(i['value'])[0] / top; c = [CYAN, PINK, GOLD, MINT][k % 4]
        h += box(q, x0 + k * (w + gap), BH - ht - 20, w, ht, f'<div class="top">{ico(i["icon"], 70, c)}{txt(i["value"], w - 36, 84, f"color:{c}", "num", q + "n")}{txt(i["label"], w - 30, 34, f"color:{SOFT}")}</div>', 'card', f'border-color:{c};transform-origin:50% 100%')
        js.arrive(f'#{q}', a - .1 if k else t + .05, to=dict(rotationY=-8), from_=dict(rotationY=30), axis='y', d=.8); js.count(f'#{q}n', i['value'], a - .05 if k else t + .1, .9)
    return h + source_line(p, s, BH + 4)


@motion.enters('from-source')
def network(p, s, t, e, js):
    it = s['items']; n = len(it); cx, cy, r = 440, 390, 300; h = f'<svg class="lines" viewBox="0 0 {BW} {BH}" width="{BW}" height="{BH}">'
    pts = [(cx + r * math.cos(-math.pi / 2 + 2 * math.pi * k / n), cy + r * math.sin(-math.pi / 2 + 2 * math.pi * k / n)) for k in range(n)]
    for k, (x, y) in enumerate(pts):
        L = math.hypot(x - cx, y - cy); h += f'<line id="{p}ln{k}" x1="{cx}" y1="{cy}" x2="{x:.0f}" y2="{y:.0f}" stroke="{CYAN}" stroke-width="5" stroke-dasharray="{L:.0f}" stroke-dashoffset="{L:.0f}"/>'
    h += '</svg>' + tile(f'{p}c', cx - 130, cy - 130, 260, s['icon'], s['name'], CYAN, 'card hot')
    js.arrive(f'#{p}c', t, family='grow', from_=dict(scale=1.9, rotationY=-70))
    for k, (i, (x, y)) in enumerate(zip(it, pts)):
        a = mk(s['marks'], k, t, e); q = f'{p}n{k}'
        h += box(q, x - 110, y - 85, 220, 170, f'<div class="cc">{ico(i["icon"], 64, GOLD)}{txt(i["label"], 190, 32, "margin-top:10px")}</div>')
        js.to(f'#{p}ln{k}', dict(strokeDashoffset=0), a - .1, .35); js.arrive(f'#{q}', a - .1, source=(cx - x, cy - y), from_=dict(z=0), d=.6, anticipate=f'#{p}c')
    return h


@motion.enters('slide-from-edge')
def flow(p, s, t, e, js):
    it = s['items']; n = len(it); rh = min(190, (BH - (n - 1) * 44) / n); step = rh + 44; y0 = (BH - n * rh - (n - 1) * 44) / 2
    h = f'<div class="rail" style="top:{y0 + rh / 2:.0f}px;height:{step * (n - 1):.0f}px"></div>'
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}f{k}'
        h += box(q, 170, y0 + k * step, 670, rh, f'<div class="rowc">{ico(i["icon"], 92, CYAN)}{txt(i["label"], 440, 60)}</div>')
        js.arrive(f'#{q}', a - .1, to=dict(rotationY=-5), from_=dict(opacity=.12), d=.55, side=-1)
        js.move(f'#{p}tok', a - .15, dict(y=k * step), .45); js.to(f'#{q}', dict(borderColor=CYAN), a, .3)
    return h + f'<div class="tok" id="{p}tok" style="top:{y0 + rh / 2 - 36:.0f}px"></div>'


@motion.enters('drop')
def strike(p, s, t, e, js):
    a, b = mk(s['marks'], 0, t, e), mk(s['marks'], 1, t, e); o, z = s['before'], s['after']
    h = box(f'{p}o', 70, 60, 740, 300, f'<div class="cc">{txt(o["label"], 640, 44, f"color:{SOFT}")}<div style="position:relative">{txt(o["value"], 640, 130, f"color:{RED}", "num")}<div class="cut" id="{p}x"></div></div></div>', 'card', f'border-color:{RED}')
    h += box(f'{p}z', 70, 420, 740, 320, f'<div class="cc">{txt(z["label"], 640, 44, f"color:{SOFT}")}{txt(z["value"], 640, 140, f"color:{MINT}", "num")}</div>', 'card hot', f'border-color:{MINT}')
    js.arrive(f'#{p}o', t, to=dict(rotationY=7), from_=dict(rotationY=-60, z=-400))
    js.f(f'#{p}x', dict(scaleX=0), dict(scaleX=1), a, .35); js.to(f'#{p}o', dict(opacity=.5, z=-200, rotationX=14), b - .1, .5)
    js.arrive(f'#{p}z', b - .1, family='from-source', source=(0, -360), from_=dict(rotationX=-70), anticipate=f'#{p}o')
    js.hold(b + .6, 1.0)
    return h + js.burst(p, 440, 580, b + .1, MINT, p)


@motion.enters('drop')
def weigh(p, s, t, e, js):
    m = s['marks']; L, R = s['left'], s['right']; ang = max(-13, min(13, (R['n'] - L['n']) * 6)); dy = 300 * math.sin(math.radians(ang))
    h = '<div class="post"></div>' + f'<div class="beam" id="{p}bm"></div>'
    for k, (i, x) in enumerate(((L, 0), (R, 600))):
        a = mk(m, k, t, e); q = f'{p}p{k}'; c = (PINK, CYAN)[k]
        h += box(q, x, 250, 280, 280, f'<div class="cc">{ico(i["icon"], 110, c)}{txt(i["label"], 240, 42, "margin-top:20px")}</div>', 'card', f'border-color:{c}')
        js.arrive(f'#{q}', a - .15, from_=dict(y=-420, rotationZ=(-1) ** k * 20), d=.6)
    last = m[-1] + (.5 if len(m) < 3 else 0)
    js.arrive(f'#{p}bm', t, family='grow', axis='x', d=.5); js.to(f'#{p}bm', dict(rotationZ=ang), last, .9, 'spring')
    js.to(f'#{p}p0', dict(y=-dy), last, .9, 'spring'); js.to(f'#{p}p1', dict(y=dy), last, .9, 'spring')
    return h


@motion.enters('grow')
def photo(p, s, t, e, js):
    """The official photo of what the story is about, full screen: blurred behind, whole in a card, a slow push-in,
    an accent on each action word and the company's credit. With the visual pack (vision.prepare) it has depth,
    a cutout hero or a face-aware push-in instead (scenes_media.photo_look)."""
    if s.get('_look'):
        return _media.photo_look(p, s, t, e, js)
    W_, H_ = s.get('_frame') or (BW, BH); src = escape(s['src'])
    if W_ > BW:  # the episode: the frame itself, the headline below the photo
        x, y, w, h = 300, 100, 1320, 650
    else:
        x, y, w, h = 20, 40, BW - 40, BH - 140
    out = (f'<div class="pbg" id="{p}bg" style="left:-120px;top:-120px;width:{W_ + 240}px;height:{H_ + 240}px;background-image:url(\'{src}\')"></div>'
           + box(f'{p}c', x, y, w, h, f'<img class="pimb" src="{src}"><img class="pim" id="{p}im" src="{src}">', 'card pcard')
           + f'<div class="pcr" id="{p}cr" style="left:{x}px;top:{y + h + 14}px;width:{w}px">{escape(i18n.label("image_credit", label=s["credit"]))}</div>')
    js.f(f'#{p}bg', dict(opacity=0), dict(opacity=1), t, .6)
    js.arrive(f'#{p}c', t, from_=dict(scale=.86, rotationX=10, z=-300), d=.8)
    js.f(f'#{p}im', dict(scale=1), dict(scale=1.07), t, max(e - t, .8), 'linear')
    for k in range(len(s['marks'])):
        js.emphasize(f'#{p}c', mk(s['marks'], k, t, e), 1.025)
    return out


SCENES = {f.__name__: f for f in (photo, counter, merge, replace, device, switches, price, phones, split, terminal, towers, network, flow, strike, weigh)}


@motion.enters(None)
def brand(p, s, t, e, js):
    """Channel logo + short title (opening, mid-video CTA, legal notice). Needs no `on`."""
    h = box(f'{p}b', 90, 170, 700, 460, f'<div class="cc"><img class="blogo" src="assets/logo.svg">'
            f'{txt(s.get("sub", ""), 600, 44, f"color:{SOFT};margin-top:40px") if s.get("sub") else ""}</div>', 'card hot')
    js.arrive(f'#{p}b', t, from_=dict(rotationX=-30, z=-300), d=.8)
    js.idle(f'#{p}b', t + .8, e, 'sweep', drift=dict(rotationY=6))
    return h + js.burst(p, 440, 400, t + .3, CYAN, p)


SCENES['brand'] = brand

# ---------- channel colors ----------
def _rgb(h): h = h.lstrip('#'); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
def _hex(c): return '#%02X%02X%02X' % tuple(max(0, min(255, round(x))) for x in c)
def _mix(a, b, t): a, b = _rgb(a), _rgb(b); return _hex([a[i] + (b[i] - a[i]) * t for i in range(3)])


def palette():
    c = cfg('brand.colors'); bg, sf, ink = c['background'], c['surface'], c['ink']
    roles = {  # cor original -> cor do canal
        '#55CEED': c['primary'], '#FF7AD9': c['accent'], '#F2C66D': c['highlight'], '#83DAB2': c['good'], '#FF8A8A': c['bad'],
        '#F7F8FC': ink, '#AEBBE0': c['soft'], '#8E9BCB': _mix(c['soft'], bg, .25), '#C7D0EE': c['soft'], '#A98BFF': _mix(c['primary'], c['accent'], .5),
        '#070B24': bg, '#0B1236': _mix(bg, sf, .15), '#10184F': _mix(bg, sf, .3), '#121A5A': _mix(bg, sf, .5), '#1B2A86': sf, '#27398F': sf,
        '#2A387A': _mix(sf, bg, .25), '#33447F': _mix(sf, ink, .12), '#4A5DAE': _mix(sf, ink, .2), '#6E83CE': _mix(sf, ink, .35),
        '#7D8CC4': _mix(sf, ink, .4), '#8FA4E8': _mix(sf, ink, .5), '#C3D0FA': _mix(sf, ink, .72), '#C9E9FF': _mix(ink, c['primary'], .2),
        '#0A86D8': _mix(c['primary'], bg, .35), '#3A1A96': _mix(sf, c['accent'], .3), '#C2188F': _mix(c['accent'], bg, .2)}
    rgba = {'85,206,237': c['primary'], '242,198,109': c['highlight'], '255,122,217': c['accent'], '10,134,216': _mix(c['primary'], bg, .35),
            '142,26,176': _mix(c['accent'], bg, .3), '48,66,158': _mix(sf, ink, .1), '17,24,78': _mix(bg, sf, .35), '140,165,255': _mix(sf, ink, .45),
            '2,4,24': _mix(bg, '#000000', .6), '7,11,36': bg}
    return roles, {k: ','.join(map(str, _rgb(v))) for k, v in rgba.items()}


def recolor(html):
    roles, rgba = palette()
    html = re.sub(r'#[0-9A-Fa-f]{6}\b', lambda m: roles.get(m.group(0).upper(), m.group(0)), html)
    return re.sub(r'rgba\((\d+,\d+,\d+)', lambda m: 'rgba(' + rgba.get(m.group(1), m.group(1)), html)


# ---------- page ----------
PIECES_CSS = """
.sc{position:absolute;inset:0;visibility:hidden;opacity:0;transform-style:preserve-3d}.sc>*{position:absolute}
.hd{position:absolute;font:800 72px/1.12 DISP;letter-spacing:-.03em;visibility:hidden;opacity:0;text-wrap:balance}
.hd span{display:inline-block}.hd .em{background:linear-gradient(90deg,#55CEED,#A98BFF 55%,#FF7AD9);-webkit-background-clip:text;color:transparent;padding-bottom:.08em}
.card{border-radius:40px;background:linear-gradient(150deg,rgba(48,66,158,.97),rgba(17,24,78,.98));border:3px solid rgba(140,165,255,.5);box-shadow:0 50px 90px rgba(2,4,24,.6),inset 0 2px 0 rgba(255,255,255,.22);overflow:hidden}
.hot{border-color:#55CEED;box-shadow:0 50px 90px rgba(2,4,24,.65),0 0 70px rgba(85,206,237,.35),inset 0 2px 0 rgba(255,255,255,.3)}
.t{font-family:DISP;font-weight:750;line-height:1.16;white-space:nowrap;letter-spacing:-.02em}.num{font-weight:800;font-variant-numeric:tabular-nums}
.ic{display:inline-flex;flex:none}.ic svg{display:block}.pt{border-radius:50%;opacity:0}
.cc{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center}
.row0{display:flex;align-items:center;gap:30px;padding:44px 48px 0}.pill{display:flex;align-items:center;gap:26px;margin:34px 48px 0;padding:14px 34px;border-radius:32px;background:rgba(242,198,109,.13);border:3px solid rgba(242,198,109,.6)}
.card>.t{padding-left:52px}.rowc{position:absolute;inset:0;display:flex;align-items:center;gap:34px;padding:0 48px}
.bar{display:flex;align-items:center;gap:18px;height:84px;padding:0 28px;background:rgba(7,11,36,.5)}.bd{padding:26px 30px}
.tabs{display:flex;gap:16px;padding:22px 26px}.tab{flex:1;display:flex;align-items:center;gap:12px;padding:14px 16px;border-radius:20px;background:rgba(85,206,237,.14)}.cols{display:flex;gap:22px;padding:22px 26px}.col{flex:1;position:relative;padding:22px;border-radius:24px;background:rgba(7,11,36,.5);height:270px;display:flex;align-items:center}
.free{transform-style:preserve-3d}.grp{inset:0;transform-style:preserve-3d}.grp>*{position:absolute}.lid{position:absolute;left:30px;top:0;width:640px;height:430px;border-radius:30px 30px 8px 8px;border:10px solid #8FA4E8;background:linear-gradient(150deg,#27398F,#10184F);transform-origin:50% 100%;overflow:hidden}
.base{position:absolute;left:-20px;top:430px;width:740px;height:44px;border-radius:8px 8px 40px 40px;background:linear-gradient(#C3D0FA,#6E83CE)}
.slots{display:flex;justify-content:center;gap:24px;padding:40px 20px}.slot{width:190px;height:220px;padding:0 14px;box-sizing:border-box;border-radius:24px;background:rgba(85,206,237,.15);display:flex;flex-direction:column;align-items:center;justify-content:center}
.sw{margin-left:auto;width:190px;height:98px;border-radius:49px;background:#55CEED;position:relative;flex:none}.sw b{position:absolute;left:100px;top:8px;width:82px;height:82px;border-radius:50%;background:#fff}
.tag{position:absolute;inset:0;display:flex;align-items:center;gap:40px;padding:0 44px}.hole{width:56px;height:56px;border-radius:50%;background:#070B24;border:5px solid #8FA4E8;flex:none}
.phone{border-radius:52px;background:#0B1236;border:10px solid #8FA4E8;overflow:hidden;box-shadow:0 50px 90px rgba(2,4,24,.6)}.scr{position:absolute;inset:0;background:linear-gradient(160deg,#0A86D8,#3A1A96 60%,#C2188F)}.notch{position:absolute;left:50%;top:16px;width:90px;height:24px;margin-left:-45px;border-radius:12px;background:#070B24}
.cmd{font-family:DISP;font-weight:650;line-height:1.75;white-space:nowrap}.top{padding:30px 10px;display:flex;flex-direction:column;align-items:center;gap:10px}
.rail{left:76px;width:10px;border-radius:5px;background:#33447F}.tok{left:45px;width:72px;height:72px;border-radius:50%;background:#F2C66D;box-shadow:0 0 50px rgba(242,198,109,.8)}
.cut{position:absolute;left:-4%;top:48%;width:108%;height:16px;border-radius:8px;background:#FF8A8A;transform-origin:0 50%}
.post{left:425px;top:230px;width:30px;height:500px;border-radius:15px;background:linear-gradient(#C3D0FA,#4A5DAE)}.beam{left:100px;top:215px;width:680px;height:26px;border-radius:13px;background:linear-gradient(90deg,#FF7AD9,#55CEED)}
.blogo{max-width:520px;max-height:200px}
.pbg{background-size:cover;background-position:center;filter:blur(38px) brightness(.32) saturate(1.2)}
.pcard{background:#0B1236;padding:0}.pimb{position:absolute;inset:-40px;width:calc(100% + 80px);height:calc(100% + 80px);object-fit:cover;filter:blur(28px) brightness(.7)}.pim{position:absolute;inset:0;width:100%;height:100%;object-fit:contain}
.pcr{text-align:right;font:650 24px/1.2 BODY;color:#AEBBE0}
#plate{position:absolute;inset:0;visibility:hidden;opacity:0;background:#070B24}
#cut{position:absolute;inset:0;z-index:9;visibility:hidden;background:linear-gradient(100deg,#55CEED,#A98BFF 50%,#FF7AD9)}
""" + _tx.CSS

LAYOUT = {
    'short': dict(W=1080, H=1920, hd=dict(width=940, lines=2, base=80), min_types=5, css=''),  # css: scenes_short.layout_css() (#181)
    'episode': dict(W=1920, H=1080, hd=dict(width=820, lines=3, base=70), min_types=8, css="""
#cam{position:absolute;left:1000px;top:150px;width:880px;height:800px;perspective:1500px;transform:scale(.94);transform-origin:50% 0}
.hd{left:96px;top:300px;width:840px;text-align:left;font-size:70px;line-height:1.1}
.logo{position:absolute;left:96px;top:72px;height:56px;z-index:3}.src{position:absolute;z-index:3;left:96px;top:960px;font-size:26px;font-weight:650;color:#AEBBE0;right:96px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;visibility:hidden;opacity:0}
#disc{position:absolute;left:930px;top:820px;width:1020px;height:250px;border-radius:50%;background:radial-gradient(closest-side,rgba(85,206,237,.26),rgba(85,206,237,.05) 70%,transparent)}
#disc i{position:absolute;inset:34px 100px;border:3px solid rgba(85,206,237,.4);border-radius:50%}#disc i+i{inset:70px 230px;border-color:rgba(255,122,217,.5)}
.cap{position:absolute;left:96px;width:1728px;top:880px;text-align:center;white-space:nowrap;font:700 44px/1.2 DISP;visibility:hidden;opacity:0;text-shadow:0 4px 18px rgba(2,4,24,.9)}
.cap span{display:inline-block;margin:0 .02em;color:#8E9BCB}
#end{display:none}
#ga{left:820px;top:-200px}#gb{left:-200px;top:420px}"""),
}


def page_css(fmt, W, H, prof=None):
    base = (f"@font-face{{font-family:NRDisplay;src:url('assets/fonts/display.ttf')}}@font-face{{font-family:NRBody;src:url('assets/fonts/body.ttf')}}"
            f'*{{box-sizing:border-box}}html,body{{margin:0;width:{W}px;height:{H}px;overflow:hidden;background:#070B24;color:#F7F8FC;font-family:BODY}}'
            f'#root{{position:relative;width:{W}px;height:{H}px;overflow:hidden;background:radial-gradient(90% 70% at 60% 42%,#1B2A86 0%,#121A5A 42%,#070B24 100%)}}'
            '.glow{position:absolute;border-radius:50%;width:900px;height:900px}#ga{background:radial-gradient(closest-side,rgba(10,134,216,.5),transparent)}'
            '#gb{background:radial-gradient(closest-side,rgba(142,26,176,.55),transparent)}.star{position:absolute;border-radius:50%;background:#C9E9FF}')
    css = base + PIECES_CSS + LAYOUT[fmt]['css'] + (_look.css(prof) if prof else '')
    if look() == 'minimal':
        css += MINIMAL_CSS + MINIMAL_HD[fmt]
    return fontify(css)


def look() -> str:
    """The channel's look (brand.look): 'standard', or 'minimal' (styles.py: the Minimal style)."""
    return 'minimal' if cfg('brand.look') == 'minimal' else 'standard'


# the minimal look: a near-black field, hairlines instead of cards, two accents, a small label at the top, no disc
MINIMAL_CSS = """
#root{background:#070B24!important}.glow,.star,#disc{display:none!important}#plate{background:#070B24}
.card,.phone{background:transparent!important;border:1.5px solid rgba(174,187,224,.42)!important;box-shadow:none!important;border-radius:12px!important}
.card::after{display:none}.hot{border-color:#55CEED!important}.pill{background:transparent;border-width:1.5px}
.hd .em{background:none;-webkit-background-clip:border-box;color:#55CEED}
#cut{background:#070B24}
"""
MINIMAL_HD = {
    'episode': '.hd{left:240px!important;top:74px!important;width:1440px!important;text-align:center!important;font-size:30px!important;'
               'font-weight:650!important;letter-spacing:.08em;text-transform:uppercase;color:#AEBBE0}',
    'short': '.hd{top:250px!important;font-size:34px!important;font-weight:650!important;letter-spacing:.08em;text-transform:uppercase;color:#AEBBE0}',
}
# in the minimal look the object stands nearer the middle (the label is at the top, not beside it)
MINIMAL_CAM = {'right': dict(left=760, top=190), 'left': dict(left=280, top=190), 'center': dict(left=520, top=220, scale=.84)}


def fontify(css):
    disp, body = cfg('brand.fonts.display'), cfg('brand.fonts.body')
    return css.replace('DISP', f"NRDisplay,'{disp}',sans-serif").replace('BODY', f"NRBody,'{body}',sans-serif")


def headline(hid, text, width=900, lines=2, base=72, style=''):
    """The classic title element (kinetic.headline: emphasis markup, word limits, sized to its box)."""
    return kinetic.headline(hid, text, width, lines, base, style)


# where the object and the headline stand in the episode; a scene without `layout` gets one in turn (never the one before)
FRAMES = {
    'right': dict(cam=dict(left=1000, top=150, width=880, height=800, scale=.94), hd='left:96px;top:300px;width:840px;text-align:left',
                  disc=dict(left=930, top=820, autoAlpha=1), hd_box=dict(width=820, lines=3, base=70)),
    'left': dict(cam=dict(left=40, top=150, width=880, height=800, scale=.94), hd='left:1000px;top:300px;width:840px;text-align:left',
                 disc=dict(left=-30, top=820, autoAlpha=1), hd_box=dict(width=820, lines=3, base=70)),
    'center': dict(cam=dict(left=520, top=330, width=880, height=800, scale=.74), hd='left:160px;top:150px;width:1600px;text-align:center',
                   disc=dict(left=450, top=850, autoAlpha=1), hd_box=dict(width=1560, lines=2, base=70)),
    'full': dict(cam=dict(left=0, top=0, width=1920, height=1080, scale=1), hd='left:96px;top:800px;width:1728px;text-align:left;font-size:60px',
                 disc=dict(autoAlpha=0), hd_box=dict(width=1700, lines=2, base=60)),
}
# a diagram, a stamp or a figure fills the frame on a plain set, with a small label at the top
FRAMES['plate'] = dict(cam=dict(left=0, top=0, width=1920, height=1080, scale=1),
                       hd='left:240px;top:74px;width:1440px;text-align:center;font-size:30px;font-weight:650;letter-spacing:.08em;text-transform:uppercase;color:#AEBBE0',
                       disc=dict(autoAlpha=0), hd_box=dict(width=1440, lines=2, base=30))
SHORT_CAM = dict(left=70, top=400, width=880, height=800)  # LAYOUT['short'] #cam
SHORT_PLATE = dict(cam=dict(left=0, top=330, width=1080, height=900),
                   hd='top:250px;font-size:34px;font-weight:650;letter-spacing:.08em;text-transform:uppercase;color:#AEBBE0')
TURN = ('right', 'left', 'center')
FULL = {'photo', 'clip', 'evidence'}  # the real thing takes the whole frame in the episode
PARALLAX = {'right': dict(x=40), 'left': dict(x=-40), 'center': dict(zoom=1.03), 'full': dict()}  # background camera per frame
CUTS = ('wipe', 'iris', 'wipe-back')


def layouts(scenes):
    """A layout for each episode scene: a photo takes the whole frame, the brand scene keeps the classic one, the
    others take turns so that two scenes in a row never stand the same way."""
    prev, k = None, 0
    for s in scenes:
        if s['type'] in FULL:
            s['layout'] = 'full'
        elif s['type'] in _diagram.FULL:
            s['layout'] = 'plate'
        elif s['type'] == 'brand':
            s.setdefault('layout', 'right')
        elif s.get('size') == 'insert' and prev:  # an inset stands over the shot before it: the camera does not move
            s['layout'] = prev
        elif s.get('layout') not in FRAMES or s['layout'] == prev:
            pick = [x for x in TURN if x != prev]
            s['layout'] = pick[k % len(pick)]; k += 1
        prev = s['layout']
    return scenes


def accent(js, i, b):
    """A camera accent on a word: the scene leans in and settles, its headline gets a small punch."""
    sid, hid = f's{i}', f'h{i}'
    js.append(f'tl.to("#{sid}",{{z:"+=70",rotationY:"+=5",duration:.22,ease:{motion.ease("enter")}}},{b:.3f}).to("#{sid}",{{z:"-=70",rotationY:"-=5",duration:.7,ease:{motion.ease("drift")}}},{b + .22:.3f});')
    js.append(f'tl.to("#{hid}",{{scale:1.04,duration:{motion.DUR["instant"]},ease:{motion.ease("emphasis")}}},{b:.3f}).to("#{hid}",{{scale:1,duration:{motion.DUR["base"]},ease:{motion.ease("settle")}}},{b + .12:.3f});')
    if js.look:
        _look.lean(js, sid, b)


def families(scenes):
    """The entrance family of each scene: the one its kind declares, or (a kind that does not care) one different
    from the previous scene's. Its exit mirrors it."""
    prev, k = None, 0
    for s in scenes:
        fam = getattr(SCENES.get(s['type']), 'family', None)
        if fam is None:
            fam = motion.pick(prev, k); k += 1
        s['_family'] = prev = fam
    return scenes


def plan_transitions(scenes, fmt='episode', speech=None, camera=None):
    """The transition kind of each scene change (newsreel/transitions.py): cut, move, match, morph, wipe-by-object,
    and chapter for a story change. Writes `transition` on each scene from the 2nd on; returns the kinds. `camera`:
    the camera is on (`video.camera`; None reads it), so a free change is mostly a camera move."""
    if camera is None:
        camera = _camera.settings(cfg)[0]
    return _tx.plan(scenes, fmt, speech, camera=camera)


def stage(js, scenes, speech, hd, fmt='short', W=W, spoken=(), burned=False, rig=None):
    """The scenes and their titles on one stage, filmed by one camera (newsreel/camera.py): between two scenes of a
    story the camera moves and the previous object stays in view while it does; a story change, the brand sting and
    the teaser cut. `spoken`: the edition's words with their times (the kinetic titles land on them); `burned`:
    captions are on screen (the episode's titles keep clear of them). `rig`: the camera (a camera.Rig; None: a default
    one, `video.camera` and `video.camera_quality` from the config).
    Sets `js.screen_text`: the text events of the titles ({at, text, kind}), for the mute test."""
    body, heads = '', ''
    if fmt == 'episode':
        layouts(scenes)
    families(scenes)
    kinetic.variants(scenes, fmt)
    js.screen_text = []
    if rig is None:
        on, quality = _camera.settings(cfg)
        rig = _camera.Rig(fmt, quality, (BW, BH)); rig.on = on
    js.rig = rig  # for the rhythm (#184): camera.accent(js, js.rig, t) fills a stretch with a lens accent
    if any('_asked' not in x for x in scenes[1:]):  # build plans before snapping cuts to the beat; a direct call plans here
        plan_transitions(scenes, fmt, speech, rig.on)
    _tx.directions(scenes, fmt)
    Hf = LAYOUT[fmt if fmt in LAYOUT else 'short']['H']
    htmls = []
    _camera.plan(scenes, fmt, FRAMES if fmt == 'episode' else None, rig.on)
    for i, s in enumerate(scenes):  # how long each move takes: what fits between the scenes on both sides
        if s['_move'] in _camera.MOVES:
            e = scenes[i + 1]['t'] if i + 1 < len(scenes) else speech
            s['_move_d'] = _camera.timing(s['_move'], max(min(s['t'] - scenes[i - 1]['t'], e - s['t']) * .6, .3))[0]
    for i, s in enumerate(scenes):
        t = s['t']; end = scenes[i + 1]['t'] if i + 1 < len(scenes) else speech; sid, hid = f's{i}', f'h{i}'
        js.first = i == 0; js.family = s['_family']
        fr = FRAMES[s['layout']] if fmt == 'episode' else None
        plate = s['type'] in _diagram.FULL
        if s['type'] in FULL:
            s['_frame'] = (fr['cam']['width'], fr['cam']['height']) if fr else (BW, BH)
        elif plate:
            s['_frame'] = (fr['cam']['width'], fr['cam']['height']) if fr else (SHORT_PLATE['cam']['width'], SHORT_PLATE['cam']['height'])
        s['_t'], s['_d'] = t, max(end - t, .5)
        n0 = len(js)
        fn = (_short.variant(s) if fmt == 'short' else None) or SCENES[s['type']]  # the Short's vertical arrangement (#181)
        html = fn(sid, s, t, end, js)
        if s.get('src') and s['type'] in DRESSABLE:  # the story's official photo or video inside the drawn object
            html = _media.dress(html, s, sid)
        html = _tx.tag_html(html); htmls.append(html)  # numbers and media carry data-el, so a match finds them
        beside, inside, seen = kinetic.title(js, i, s, end, fmt, hd, list(spoken), burned)
        body += _camera.slot_html(i, s['_slot'], f'<section class="sc{_look.section_class(s)}" id="{sid}">{html}{inside}</section>')
        heads += beside; js.screen_text += seen
        _director.frame(js, s, sid, i == 0)  # the shot's size and the reframes inside it (video/shots.json)
        was_plate = i and scenes[i - 1]['type'] in _diagram.FULL
        if fmt != 'episode' and plate != bool(was_plate):  # a Short's plate takes the frame between the label and the captions
            cam = SHORT_PLATE['cam'] if plate else SHORT_CAM
            js.append(f'tl.set("#cam",{json.dumps(cam)},{max(t - .01, 0):.3f});tl.set("#disc",{{autoAlpha:{0 if plate else 1}}},{max(t - .01, 0):.3f});')
        if plate != bool(was_plate) or (plate and i == 0):  # the plain set behind a plate
            js.append(f'tl.to("#plate",{{autoAlpha:{1 if plate else 0},duration:{motion.DUR["quick"]},ease:{motion.ease("enter")}}},{max(t - .2, 0):.3f});')
        step = _diagram.continues(s)  # the next step of the diagram just before: the same plate goes on
        first, mv = js.first, s['_move']
        nxt = scenes[i + 1] if i + 1 < len(scenes) else None
        if first and s['type'] != 'brand':  # the cold open moves from frame 0: the object starts large and settles
            js.append(f'tl.fromTo("#{sid}",{{scale:{SETTLE}}},{{scale:1,duration:.9,ease:{motion.ease("enter")}}},0);'); s['_settle'] = True
        if mv in _camera.MOVES:  # the camera travels: the move is the transition, the framing follows it
            d = s['_move_d']
            a, _ = _camera.move(js, rig, mv, t, scenes[i - 1]['_slot'], s['_slot'], f'#s{i - 1}', f'#{sid}', d=d,
                                side=1 if i % 2 else -1)
            s['_move_at'] = a
            if fr and scenes[i - 1].get('layout') != s['layout']:  # the framing preset changes with the move
                js.to('#cam', fr['cam'], a, d, 'travel'); js.to('#disc', fr['disc'], a, d, 'travel')
            js.append(f'tl.set("#{sid}",{{autoAlpha:1}},{t});')
            if js.look:  # light runs over the cards as the camera lands (newsreel/look.py)
                _look.arrive(js, sid, t, first)
        else:  # the world does not move: the scene comes in the way its transition kind says (transitions.py)
            if fr and (i == 0 or scenes[i - 1].get('layout') != s['layout']):
                cam_ = {**fr['cam'], **(MINIMAL_CAM.get(s['layout'], {}) if look() == 'minimal' else {})}
                js.append(f'tl.set("#cam",{json.dumps(cam_)},{max(t - .01, 0):.3f});tl.set("#disc",{json.dumps(fr["disc"])},{max(t - .01, 0):.3f});')
                if js.look and not rig.on:  # without the camera the background follows the object to its side, by depth
                    _look.camera(js, t - .01, **PARALLAX.get(s['layout'], {}))
            if i == 0:
                _camera.place(js, rig, s['_slot'], 0)
            elif rig.lens_until > 0:
                _camera.place(js, rig, s['_slot'], t - .01)
            if i and s.get('transition') == 'chapter':  # a story change: the chapter card names the next story
                heads += _tx.chapter(js, i, s, W, Hf, fmt)
            if i and s.get('transition') == 'match':  # the shared element travels into its place
                heads += _tx.match(js, i, scenes[i - 1], s, htmls[i - 1], html, fmt)
            js.append(f'tl.set("#{sid}",{{autoAlpha:1}},{t});')
            if js.look and not step:
                _look.arrive(js, sid, t, first)
            if step:  # the same plate goes on: no exit, no entrance
                js.append(f'tl.set("#{sid}",{{autoAlpha:1}},{t - .02:.3f});')
            elif not first:
                s['_prev_sid'] = f'#s{i - 1}'
                _tx.enter(js, s, f'#{sid}', t)
        for b in s.get('beat_marks', []):
            accent(js, i, b)
        # a shot size inside the scene: the lens pushes to what acts on one of its words, and pulls back after it
        next_move = end - _camera.LEAD * nxt['_move_d'] if nxt is not None and nxt.get('_move') in _camera.MOVES else end
        tg = _camera.targets(html, ''.join(js[n0:]), s.get('marks') or [])
        pick = _camera.pick_push(s, tg, end, next_move) if s['type'] not in _camera.CUT_KINDS else None
        if pick:
            j, back = pick
            _camera.push_to(js, rig, tg[j], s['marks'][j], back, (s['_slot']['w'], s['_slot']['h']))
            s['_push'] = (tg[j] or {}).get('id') or 'object'
        if nxt is not None and _diagram.continues(nxt):  # the diagram goes on: cut to its next step
            js.append(f'tl.set("#{sid}",{{autoAlpha:0}},{end + .01:.3f});tl.set("#{hid}",{{autoAlpha:0}},{end - .01:.3f});')
        elif nxt is not None:
            if nxt.get('size') == 'insert':  # an inset comes over this shot: it stays, dimmed, until the inset ends
                js.to(f'#{sid}', dict(opacity=.4), end - .1, .2)
                end = scenes[i + 2]['t'] if i + 2 < len(scenes) else speech
            if nxt.get('_move') not in _camera.MOVES:  # the exit the next transition asks for (transitions.leave)
                _tx.leave(js, s, f'#{sid}', f'#{hid}', end, nxt)
            else:
                js.append(f'tl.set("#{hid}",{{autoAlpha:0}},{nxt["t"] - .01:.3f});')
    return body, heads


SETTLE = 1.22  # the first scene's start scale: a Short's 880 px stage fills the 1080 px frame at frame 0
MOTION = re.compile(r'tl\.(?:fromTo|to)\("#[sh]\d+[^"]*",.*?\},(\d+(?:\.\d+)?)\)')  # a tween on a scene or a headline


def first_motion(code: str):
    """When the first scene or headline starts to move in the timeline code, in seconds (the background drift and
    the caption colours do not count). None when nothing moves."""
    ts = [float(x) for x in MOTION.findall(code)]
    return round(min(ts), 3) if ts else None


def holds(scenes):
    """The opening's fixed-length scenes: the brand sting lasts STING seconds and the teaser one TEASER_SHOT per shot.
    The next scene comes in when they end (earlier than its word, never before its own actions)."""
    from .checks import STING, TEASER_SHOT
    for i, (s, nxt) in enumerate(zip(scenes, scenes[1:])):
        if s['type'] == 'brand' and s.get('sting'):
            lo, hi, want = STING[0], STING[1], sum(STING) / 2
        elif s['type'] == 'teaser':
            n = max(len(s.get('shots') or []), 1)
            lo, hi, want = TEASER_SHOT[0] * min(n, 2), TEASER_SHOT[1] * n, sum(TEASER_SHOT) / 2 * n
        else:
            continue
        after = scenes[i + 2]['t'] if i + 2 < len(scenes) else float('inf')
        if nxt['t'] > s['t'] + hi:
            nxt['t'] = round(s['t'] + want, 3)
        elif nxt['t'] < s['t'] + lo and all(m >= s['t'] + lo for m in nxt['marks']) and s['t'] + lo < after:
            nxt['t'] = round(s['t'] + lo, 3)
    return scenes


def fill_gaps(scenes, speech, holds=(), limit=None, extra=()):
    """A stretch a little over its limit without action (a pause, a run of words the pacing left to the camera) gets
    camera accents across it instead of stopping the render: a Short stopped on a gap of 3.74 s. A deliberate hold
    (js.hold, a `hold` beat of the edit plan) is not filled. `limit(t, kind)`: the section's longest gap (rhythm.max_gap;
    default MAX_GAP). Returns the accents added, as (scene index, time)."""
    added = []
    for _ in range(3):
        bad = gaps(scenes, speech, holds, limit, extra)
        if not bad:
            break
        for a, n in bad:
            i = next((k for k in range(len(scenes) - 1, -1, -1) if scenes[k]['t'] <= a + .01), 0); s = scenes[i]
            lim = limit(a, s['type']) if limit else MAX_GAP
            k = math.ceil(n / (lim * .8))  # a long stretch gets one every ~0.8 of the limit
            new = [round(a + n * j / k, 3) for j in range(1, k)]
            s.setdefault('beat_marks', []).extend(new); s['beat_marks'].sort(); added += [(i, b) for b in new]
            print(f'[render] {n:.2f}s without action at {a:.2f}s: {k - 1} camera accents across it', flush=True)
    return added


def gaps(scenes, speech, holds=(), limit=None, extra=()):
    """Stretches without action longer than the limit, as (start, length); a deliberate hold (motion.hold) inside a
    stretch does not count as idle time. `limit(t, kind)` -> seconds: the edit plan's per-section limit
    (rhythm.max_gap); default the flat MAX_GAP. `extra`: other visual changes (the plan's cuts and cards)."""
    ev = sorted([s['t'] for s in scenes] + [m for s in scenes for m in s['marks'] + s.get('beat_marks', [])] + list(extra) + [speech])
    free = [(s['t'], (scenes[i + 1]['t'] if i + 1 < len(scenes) else speech)) for i, s in enumerate(scenes) if s['type'] == 'brand']
    inside = lambda a, b: any(x - .05 <= a and b <= y + .05 for x, y in free)
    on = lambda a: next((s['type'] for s in reversed(scenes) if s['t'] <= a + .01), None)
    lim = (lambda a: limit(a, on(a))) if limit else (lambda a: MAX_GAP)
    return [(round(a, 2), round(b - a, 2)) for a, b in zip(ev, ev[1:]) if b - a - motion.held(a, b, holds) > lim(a) and not inside(a, b)]


# ---------- sound (newsreel/sound.py makes it; here only what the stage knows: what moved, where, when) ----------
def reveals_of(scenes, project=None):
    """The reveal beats: a scene marked `reveal` lands on its first spoken mark; an edit plan (video/edit-plan.json)
    may add beats of type `reveal`."""
    out = [s['marks'][0] for s in scenes if s.get('reveal') and s.get('marks') and s['t'] > 0]
    plan = project.parent / 'edit-plan.json' if project else None
    if plan and plan.exists():
        out += [float(b.get('t', b.get('at'))) for b in (read(plan).get('beats') or []) if b.get('type') == 'reveal' and (b.get('t', b.get('at')) is not None)]
    return sorted({round(x, 3) for x in out})


def mix(project, voice, scenes, duration, music=None, music_gain=.18, loop=False):
    """The edition's sound: effects bus (stereo, panned, room send), music in sections that follow the edit, voice
    on top; writes assets/sfx.wav, assets/music.wav, assets/mix.wav and sound-log.json."""
    from . import sound
    g = cfg('brand.sfx_gain'); g = .17 if g is None else float(g)
    num = lambda k, d: d if cfg(k) is None else float(cfg(k))  # noqa: E731
    cap = int(num('brand.sfx_max_repeat', 3)); reveals = reveals_of(scenes, project)
    changes = [s['t'] for i, s in enumerate(scenes) if i and s.get('cut')]
    cues = list(sound.CUES)
    if scenes and scenes[0].get('_settle'):  # a short riser under the cold open's first move (#180)
        cues.append(dict(at=0.0, family='riser', variant='0.5', pan=None, cause='cold open'))
    log = sound.plan(scenes, SOUND, USED, reveals, cues, g, num('brand.sfx_width', .7), cap, CUTS) if g > 0 else []
    fx = sound.bus(log, duration, num('brand.sfx_reverb', .16)) if log else np.zeros((int(duration * sound.SR), 2))
    sound.write_wav(project / 'assets' / 'sfx.wav', fx)
    ins = ['-i', str(voice), '-i', str(project / 'assets' / 'sfx.wav')]
    if music:
        bursts = [b for s in scenes for b in s.get('beat_marks', [])]
        stem, mlog = sound.score(music, duration, changes, bursts, reveals, music_gain, cfg('brand.music_sections') is not False, loop=loop)
        sound.write_wav(project / 'assets' / 'music.wav', stem); log += mlog
        ins += ['-i', str(project / 'assets' / 'music.wav')]
    for e in log:
        e.pop('send', None)
    log += _tx.sound_entries(scenes)  # the kind of every scene change, a silent hard cut included
    write(project / 'sound-log.json', sorted(log, key=lambda e: e['at']))
    subprocess.run([tool('ffmpeg'), '-y', '-v', 'error', *ins, '-filter_complex', sound.mix_filter(duration, bool(music)), '-map', '[o]',
                    '-ac', '2', '-t', str(duration), str(project / 'assets' / 'mix.wav')], check=True)
    return log


# ---------- montagem ----------
def font_file(family):
    hits = sorted(FONTS.glob(f'{family}*.ttf'))
    if not hits: raise SystemExit(f'Font {family} not found in {FONTS} (run the installer or change brand.fonts).')
    return hits[0]


def logo_svg():
    p = project_path(cfg('brand.logo') or 'brand/logo.svg')
    if p.exists() and p.suffix.lower() == '.svg': return p.read_text(encoding='utf-8')
    name = escape(cfg('channel.name'))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {max(200, 42 * len(name))} 80"><text x="0" y="60" font-family="sans-serif" '
            f'font-size="60" font-weight="800" fill="{cfg("brand.colors.ink")}">{name}</text></svg>')


def hf_cli():
    cli = ENGINE / 'node_modules' / 'hyperframes' / 'bin' / 'hyperframes.mjs'
    if not cli.exists(): raise SystemExit('HyperFrames is not installed in engine/ (run the installer).')
    return [tool('node'), str(cli)]


def hf(project, args, log):
    import os
    env = dict(os.environ, HYPERFRAMES_NO_TELEMETRY='1', HYPERFRAMES_SKIP_SKILLS='1', HYPERFRAMES_FFMPEG_PATH=tool('ffmpeg'), HYPERFRAMES_FFPROBE_PATH=tool('ffprobe'))
    r = subprocess.run(hf_cli() + [str(a) for a in args], cwd=project, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
    (project / log).write_text(r.stdout + '\n' + r.stderr, encoding='utf-8')
    if r.returncode:  # the owner reads a plain sentence; the log's place goes to the technical report (the job log)
        tail = ' | '.join(x.strip() for x in (r.stdout + '\n' + r.stderr).strip().splitlines()[-6:] if x.strip())
        print(f'[render] HyperFrames {args[0]} failed ({r.returncode}); log: {project / log}; last lines: {tail}', flush=True)
        raise SystemExit('The video could not be made this time. Try again; if it stops at the same place, copy the technical report.')
    return r


def _chapters(scenes, turns, d, unit, fmt):
    """Each story change's chapter: its index among the stories told, how many there are, and its 2-4 word label."""
    keys = list(dict.fromkeys(tuple(t.get('story_ids') or ([t['story_id']] if t.get('story_id') else [])) for t in turns
                              if t.get('scenes') and (t.get('story_ids') or t.get('story_id'))))
    stories = {st.get('id'): st for st in d.get('stories') or []}
    if not stories and fmt == 'short' and d.get('parent'):
        try:
            stories = {st.get('id'): st for st in read((unit.parent / d['parent']).resolve()).get('stories') or []}
        except (OSError, ValueError):
            stories = {}
    for s in scenes:
        ch = s.get('_chapter')
        if ch is not None and ch.get('key') in keys:
            ch.update(n=keys.index(ch['key']) + 1, total=len(keys), label=_tx.label_of(stories.get(ch['key'][0]), s.get('title', '')))


def dossier_of(unit: Path, d: dict) -> dict:
    """The edition's dossier (script/dossier.json of the episode; a Short reads its parent's), {} when there is none."""
    folder = (unit.parent / d['parent']).resolve().parent if d.get('format') == 'short' and d.get('parent') else unit.parent
    f = folder / 'script' / 'dossier.json'
    try:
        got = read(f) if f.exists() else {}
    except (OSError, ValueError):
        got = {}
    return got if isinstance(got, dict) else {}


def build(unit: Path):
    """HyperFrames project of the unit in <unit>/video/project. Fails idle stretches, unspoken words and oversized text."""
    unit = unit.resolve(); d = read(unit); i18n.use(d); fmt = 'short' if d.get('format') == 'short' else 'episode'
    L = LAYOUT[fmt]; Wd, Hd = L['W'], L['H']
    aligned = read(unit.parent / 'audio' / 'captions-aligned.json')
    shotlist = _director.load(unit, d)  # video/shots.json (make.direct): the build follows it; without one, the turns' scenes
    turns = _director.apply(d['script_turns'], shotlist)
    if not turns[0].get('scenes'): raise SystemExit('The first turn needs "scenes".')
    if fmt == 'episode' and (unit.parent / 'script' / 'natural-speech.json').exists():
        from .checks import digest
        if read(unit.parent / 'script' / 'natural-speech.json').get('hash') != digest(turns): raise SystemExit('The script changed after check-speech; run it again.')
    scenes, reframes = [], []
    story = None
    for t in turns:
        key = tuple(t.get('story_ids') or ([t['story_id']] if t.get('story_id') else []))
        if t.get('scenes'):
            got = resolve(dict(lines=[t]), [t], aligned, zero_first=False)
            if key and story is not None and key != story:
                got[0]['cut'] = True  # the next story starts: a chapter card names it (episode and Short)
                got[0]['_chapter'] = {'key': key}
            for g in got:
                g['_story'], g['_turn'] = (key[0] if key else (d.get('story_ids') or [None])[0]), t.get('id')
            story = key or story; scenes += got
        words = [w for c in aligned if c.get('turn_id') == t['id'] for w in c['words']]
        for rf in t.get('reframes') or []:  # a cut to another size of the scene on screen, on its word
            try:
                reframes.append((round(find(words, rf['at'], t['start'], t['id']), 3), rf['size']))
            except SystemExit as e:
                print(f'[render] {e}: that reframe is left out', flush=True)
    scenes[0]['t'] = 0.0
    for at, sz in reframes:
        on = next((x for x in reversed(scenes) if x['t'] <= at), None)
        if on is not None and at > on['t'] + .3:
            on.setdefault('reframes', []).append((at, sz))
    _chapters(scenes, turns, d, unit, fmt)
    holds(scenes)
    _diagram.link(scenes)
    bad = _diagram.check_data(scenes, dossier_of(unit, d), turns)
    if bad: raise SystemExit('Numbers outside the dossier: ' + '; '.join(bad))
    speech = turns[-1]['start'] + turns[-1]['duration']
    music = cfg('brand.music'); music = project_path(music) if music else None
    music = music if music and music.exists() else None
    ending = _short.ending_style(d) if fmt == 'short' else None  # loop (default) or end_card (#181)
    if ending == 'loop':  # no end card: the video ends on a strong beat after the last word, the replay starts the intro
        g = _sound.grid_of(music) if music and cfg('brand.music_sections') is not False else None
        duration = _sound.loop_end(speech, g, _short.LOOP_LEAST, CTA, _short.LOOP_PLAIN)
    else:
        duration = round(speech + (CTA if fmt == 'short' else .6), 3)
    types = {s['type'] for s in scenes} - {'brand', 'teaser'}
    if fmt == 'episode':
        layouts(scenes)
    shot_rows = _director.rows(scenes, fmt)
    if shotlist is not None:  # a directed edit: size, composition and visual modes vary (director.variety)
        bad = _director.variety(shot_rows)
        if bad: raise SystemExit('The shot list does not vary: ' + '; '.join(bad[:6]))
    else:  # a script without a shot list (an older edition): the kinds vary, as before
        need = cfg(f'video.min_scene_types_{fmt}', L['min_types'])
        if len(types) < need: raise SystemExit(f'Use at least {need} different scene types ({len(types)} now).')
        if fmt == 'episode':
            same = [(a['type'], round(b['t'], 1)) for a, b in zip(scenes, scenes[1:]) if a['type'] == b['type'] and a['type'] != 'brand'
                    and not _diagram.continues(b)]  # the next step of a diagram is the same diagram going on
            if same: raise SystemExit(f'Consecutive scenes of the same type: {same}')
    project = unit.parent / 'video' / 'project'
    if not (project / 'hyperframes.json').exists():
        project.parent.mkdir(parents=True, exist_ok=True); hf(project.parent, ['init', project.name, '--skip-skills'], 'init.log')
    assets = project / 'assets'; (assets / 'fonts').mkdir(parents=True, exist_ok=True)
    shutil.copy2(font_file(cfg('brand.fonts.display')), assets / 'fonts' / 'display.ttf')
    shutil.copy2(font_file(cfg('brand.fonts.body')), assets / 'fonts' / 'body.ttf')
    (assets / 'logo.svg').write_text(logo_svg(), encoding='utf-8')
    shutil.copy2(ENGINE / 'node_modules' / 'gsap' / 'dist' / 'gsap.min.js', assets / 'gsap.min.js')
    shutil.copy2(ENGINE / 'node_modules' / 'gsap' / 'dist' / 'CustomEase.min.js', assets / 'CustomEase.min.js')  # the motion language's eases
    for plug in _diagram.PLUGINS:  # strokes that draw, shapes that morph, a token on a path, type split in words and letters
        shutil.copy2(ENGINE / 'node_modules' / 'gsap' / 'dist' / f'{plug}.min.js', assets / f'{plug}.min.js')
    mg = cfg('brand.music_gain')
    mg = (.5 if fmt == 'short' else .18) if mg is None else float(mg) * (2.5 if fmt == 'short' else 1)
    js, rnd, stars = Js(), random.Random(d.get('title') or unit.parent.name), ''
    prof = js.look = None if look() == 'minimal' else _look.profile()  # the minimal look draws its own field: no sets
    cam_on, quality = _camera.settings(cfg)
    rig = _camera.Rig(fmt, quality, (BW, BH)); rig.on = cam_on
    drift = (f'duration:{duration / 2:.3f},yoyo:true,repeat:1,ease:{motion.ease("drift")}' if ending == 'loop'  # a loop: the sky drifts and comes back to frame 0
             else f'duration:{duration},ease:{motion.ease("linear")}')
    for k in range(34):  # the far layer: with the camera it moves by parallax (camera.py), else a slow drift
        z = rnd.uniform(.3, 1); stars += f'<i class="star" id="st{k}" style="left:{rnd.randint(0, Wd)}px;top:{rnd.randint(0, Hd)}px;width:{3 + 6 * z:.0f}px;height:{3 + 6 * z:.0f}px;opacity:{.15 + .4 * z:.2f}"></i>'
        if not cam_on:
            js.append(f'tl.to("#st{k}",{{y:{-200 * z:.0f},x:{rnd.randint(-60, 60)},{drift}}},0);')
    if not cam_on and not prof:
        js.append(f'tl.to("#ga",{{x:300,y:140,{drift}}},0);tl.to("#gb",{{x:-280,y:-200,{drift}}},0);')
    near = _camera.motes(rnd, Wd, Hd) if cam_on else ''
    USED.clear(); _sound.CUES.clear()
    def bring(rel: str) -> str:  # an official photo or video goes with the project
        f = (unit.parent / rel).resolve()
        if not f.is_file() or unit.parent.resolve() not in f.parents:
            raise SystemExit(f'Photo not found in the episode folder: {rel}')
        (assets / 'photos').mkdir(exist_ok=True); shutil.copy2(f, assets / 'photos' / f.name)
        return f'assets/photos/{f.name}'
    for s in scenes:
        if s.get('video') or s.get('image'):
            s['src'] = bring(s.get('video') or s['image'])
        if s.get('images'):
            s['srcs'] = [bring(x) for x in s['images']]
    blur = bool(cfg('video.motion_blur', False))  # HyperFrames' render-time motion blur replaces the motion language's smear
    js.smear = not blur
    from . import vision  # the visual pack, when installed: depth, cutout, faces, shots (nothing changes without it)
    vision.prepare(scenes, unit.parent, bring, speech)
    if fmt == 'short':
        _short.prepare(scenes, unit.parent)  # the photos' size, for the full-bleed crop
    if fmt == 'episode':
        layouts(scenes)
    families(scenes)
    plan_transitions(scenes, fmt, speech, cam_on)  # before the beat snap: a hard cut lands on the beat too
    if music and cfg('brand.music_sections') is not False:
        _sound.snap_cuts(scenes, _sound.grid_of(music))  # story cuts and bursts on the beat, never more than 80 ms off their word
    ep = read((unit.parent / d['parent']).resolve()) if fmt == 'short' else d
    look_rep = None
    if prof:  # sets, accents and materials per story; the texture pass (newsreel/look.py)
        colors = cfg('brand.colors')
        stories = _look.plan(scenes, prof, colors, [x.get('id') for x in ep.get('stories', [])],
                             {x.get('id'): x.get('backdrop') for x in ep.get('stories', []) if x.get('backdrop')})
        look_rep = _look.report(prof, stories, colors)
        _look.grain_tile(assets / 'look' / 'grain.png')
    burned = fmt == 'short' or bool(cfg('video.burn_captions_episode', False))
    spoken = [w for c in aligned for w in c['words']]
    body, heads = stage(js, scenes, speech, L['hd'], fmt, Wd, spoken, burned and fmt == 'episode', rig)
    if prof:
        _look.switches(js, scenes); _look.drift(js, duration, loop_=ending == 'loop'); _look.grain(js, duration)
        for p in look_rep['contrast']:
            print(f'[render] Look: {p["what"]} gives its {p["text"]} {p["ratio"]}:1 contrast (WCAG AA wants {p["need"]}:1)', flush=True)
    plan = rhythm.load(unit, d)  # video/edit-plan.json (rhythm.write_plan): its sections set the gap rule, its beats play
    secs = plan['sections'] if plan else rhythm.make(turns, rhythm.turn_words(turns, aligned), fmt, beats=False)['sections']
    limit = lambda a, kind: rhythm.max_gap(secs, a, kind)  # noqa: E731
    cards, beat_ev = rhythm.stage(js, plan, scenes, speech, fmt, Wd)  # bursts, interrupts, re-hooks, the story index, holds
    extra = [t for t, _ in beat_ev]
    for i, b in fill_gaps(scenes, speech, js.holds, limit, extra):  # after the scenes: a deliberate hold (js.hold) is not filled
        rhythm.camera_fill(js, i, b, accent)  # the camera's lens accent when the lens is free, else the scene's accent
    bad = gaps(scenes, speech, js.holds, limit, extra)
    if bad: raise SystemExit(f'Stretches without action over the section\'s limit (start, length): {bad}. Add a scene or words in "on".')
    slog = mix(project, unit.parent / 'audio' / 'final.wav', scenes, duration, music, min(mg, 1.0), loop=ending == 'loop')  # after the scenes: their sounds follow what moves
    cap = cfg('brand.sfx_max_repeat'); cap = 3 if cap is None else int(cap)
    bad = _sound.check_log(slog, reveals_of(scenes, project), [s['t'] for i, s in enumerate(scenes) if i and s.get('cut')], cap,
                           bool(music) and cfg('brand.music_sections') is not False and _sound.mood_of(music) is not None)
    if bad: raise SystemExit('The sound misses: ' + '; '.join(bad))
    # source credit of each turn (stays until the next turn with other sources)
    pubs = {s['id']: s.get('screen_label') or s['publisher'] for s in ep.get('sources', [])}
    srcs, last, src_ids = '', None, []
    for i, t in enumerate(turns):
        ids = t.get('source_ids') or []
        label = ' · '.join(dict.fromkeys(pubs[x] for x in ids if x in pubs))
        if label == last: continue
        last = label
        if label:
            srcs += f'<div class="src" id="src{i}">{escape(i18n.label("source", label=label))}</div>'; src_ids.append(f'src{i}')
            js.append(f'tl.set("#src{i}",{{autoAlpha:1}},{t["start"]:.3f});')
        nxt = next((u['start'] for u in turns[i + 1:] if ' · '.join(dict.fromkeys(pubs[x] for x in (u.get('source_ids') or []) if x in pubs)) != label), duration)
        if label: js.append(f'tl.set("#src{i}",{{autoAlpha:0}},{nxt:.3f});')
    caps, screen = '', list(js.screen_text)
    from .checks import on_screen
    screen += [dict(at=s['t'], text=on_screen({k: v for k, v in s.items() if k != 'title' and not k.startswith('_')}), kind='object')
               for s in scenes if s['t'] < 6]
    if burned:  # captions v2 (kinetic.captions): the active word pops, key words in the accent colour
        caps, said = kinetic.captions(js, aligned, turns, fmt, speech)
        screen += said
    end = ''
    if fmt == 'short' and _short.progress_style(d) == 'on':  # the A/B progress cue (#181), off by default
        end += _short.progress(js, d, turns, speech)
    if ending == 'loop':  # the follow line over the last sentence, then the opening shot comes back (#181)
        end += _short.follow(js, aligned, speech, i18n.setting('brand.follow_line') or i18n.label('follow', channel=cfg('channel.name')))
        fn0 = _short.variant(scenes[0]) or SCENES[scenes[0]['type']]
        copy = _short.loop_back(js, scenes, speech, duration, fn0, Js, SETTLE, src_ids)
        s0 = scenes[0].get('_slot')
        if s0:  # the copy stands in the opening's slot and the camera goes back to it: the last frame is frame 0 (#185)
            copy = _camera.slot_html('z', s0, copy)
            tail = duration - speech  # the camera lands a little before the last frame, whatever the render's fps
            _camera.home(js, rig, s0, speech, max(min(tail - .15, tail * .75), .1))
        body += copy
    elif fmt == 'short':
        follow = escape(i18n.setting('brand.follow_line') or i18n.label('follow', channel=cfg('channel.name')))
        end += f'<div id="end"><img src="assets/logo.svg" style="max-width:700px;max-height:260px"><div class="t" style="font-size:{size(follow, 940, 64, 36)}px">{follow}</div></div>'
        js.append(f'tl.set("#end",{{autoAlpha:1}},{speech});tl.fromTo("#end img",{{scale:.7,opacity:0}},{{scale:1,opacity:1,duration:.5,ease:{motion.ease("settle")}}},{speech});')
    code = (motion.preamble() + _diagram.preamble() + 'const tl=gsap.timeline({paused:true});const fmt=(v,d)=>{const p=v.toFixed(d).split(".");p[0]=p[0].replace(/\\B(?=(\\d{3})+$)/g,' + json.dumps(i18n.L()['thousands']) + ');return p.join(' + json.dumps(i18n.L()['decimal']) + ')};'
            + ''.join(js) + f'tl.to({{}},{{duration:.001}},{duration - .001:.3f});window.__timelines=window.__timelines||{{}};window.__timelines.main=tl;')
    for bad_js in ('Math.random', 'Date.now', 'requestAnimationFrame', 'setTimeout', 'setInterval'):
        if bad_js in code: raise SystemExit(f'Animation outside the timeline ({bad_js}).')
    if prof:  # the sets (and the stars) are the camera's far layer; vignette and dither stay on the frame
        backdrop = _look.backdrop([s['_set'] for s in scenes], Wd, Hd, d.get('title') or unit.parent.name, stars, scenes[0]['_set'])
        over = '<div id="vig"></div><div id="dither"></div>'
        backdrop = backdrop.replace(over, '')
        grain, scss = '<div id="grain"></div>', _look.scene_css(scenes)
    else:
        backdrop, over = f'<div class="glow" id="ga"></div><div class="glow" id="gb"></div>{stars}', '<div id="disc"><i></i><i></i></div>'
        grain, scss = '', ''
    lang = escape(i18n.L()['code']); mblur = ' data-motion-blur="on"' if blur else ''
    html = (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><script src="assets/gsap.min.js"></script><script src="assets/CustomEase.min.js"></script>{_diagram.scripts()}<style>{page_css(fmt, Wd, Hd, prof)}{scss}</style></head><body>'
            f'<div id="root" data-composition-id="main" data-start="0" data-duration="{duration}" data-width="{Wd}" data-height="{Hd}" data-fps="30"{mblur}>'
            f'<div id="far">{backdrop}</div>{over}<div id="plate"></div><img class="logo" src="assets/logo.svg">{srcs}'
            f'<div id="pulse"><div id="cam"><div id="lens"><div id="world">{body}</div></div></div><div id="near">{near}</div>{heads}</div>{cards}{caps}{end}<div id="cut"></div>{grain}'
            f'<audio id="voice" src="assets/mix.wav" data-start="0" data-duration="{duration}" data-track-index="6"></audio></div><script>{code}</script>{_three.page(js, project)}</body></html>')
    (project / 'index.html').write_text(recolor(html), encoding='utf-8')
    ev = sorted([s['t'] for s in scenes] + [m for s in scenes for m in s['marks']] + [speech])
    rep = dict(format=fmt, duration=duration, scenes=len(scenes), types=sorted(types), actions=len(ev) - 1,
               longest_without_action=round(max(b - a for a, b in zip(ev, ev[1:])), 2), first_motion=first_motion(code),
               opening=[dict(type=s['type'], t=s['t']) for s in scenes if s['t'] < 30], holds=js.holds,
               families=[s.get('_family') for s in scenes], transitions=_tx.report(scenes), look=look_rep,
               camera=dict(rig.report(), on=cam_on, move_share=_camera.share_of_moves(scenes), problems=_camera.problems(scenes)),
               titles=[s.get('_title') for s in scenes],
               screen_text=sorted([x for x in screen if x['at'] < 6 and str(x['text']).strip()], key=lambda x: x['at']),
               timeline=_director.timeline(check_edit.scene_timeline(scenes, speech, duration, 'loop' if ending == 'loop' else 'end'), scenes),  # per shot, for nr check-edit and the retention report
               shots=[{k: r[k] for k in ('t', 'kind', 'size', 'story', 'shot')} for r in shot_rows],
               shot_stats=_director.stats(shot_rows, speech), directed=shotlist is not None)
    if fmt == 'short':  # what the experiments of #181 read, and the first shot the day's other Shorts must not repeat
        rep.update(ending=ending, progress_cue=_short.progress_style(d), speech=round(speech, 3), opening_shot=_short.opening_of(scenes, slog))
    for row in rep['timeline']:  # the plan's section and beat of each shot: what the retention report aggregates by
        sec = rhythm.section_at(secs, row['t'])
        if sec:
            row['rhythm_section'] = sec['name']
        hit = next((b['type'] for b in (plan or {}).get('beats') or [] if row['t'] - .01 <= float(b['t']) < row['end']), None)
        if hit:
            row.setdefault('beat', hit)
    changes = sorted([(s['t'], 'scene') for s in scenes] + [(m, 'action') for s in scenes for m in s['marks']]
                     + [(b, 'accent') for s in scenes for b in s.get('beat_marks', [])]
                     + [(float(r[0]), 'reframe') for s in scenes for r in s.get('reframes') or []] + beat_ev)
    rep['rhythm'] = dict(plan=plan is not None, speech=round(speech, 3), sections=secs,
                         events=[[round(t, 3), k] for t, k in changes if t <= speech],
                         meaning=rhythm.meaning(scenes, aligned))  # share of actions on a number, a name, a change, a negation
    write(unit.parent / 'video' / 'scene-report.json', rep)
    return project, rep


def snapshot(project, at, out):
    r = hf(project, ['snapshot', '--at', str(at), '--json'], 'snapshot.log')
    data = json.loads(r.stdout[r.stdout.index('{'):]); src = Path(data['frames'][0]['path'])
    shutil.copy2(src if src.is_absolute() else project / src, out); return out


ROOMY_GB = 15  # free disk for 4 render processes, which keep their frames on disk (an 8-minute episode took ~8.5 GB)


def render_workers(project: Path) -> int:
    """4 processes when the disk has room, else 1 (frames go straight into the video: slower, almost no disk).
    video.render_workers in the config decides when set."""
    import tempfile
    forced = cfg('video.render_workers')
    if forced:
        return int(forced)
    free = min(shutil.disk_usage(project).free, shutil.disk_usage(tempfile.gettempdir()).free)
    return 4 if free >= ROOMY_GB * 1024 ** 3 else 1


def _video_bps(mp4: Path) -> float:
    """The video stream's real bitrate in bits per second (the file's size over its length when the stream has none)."""
    out = subprocess.run([tool('ffprobe'), '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                          'stream=bit_rate:format=duration,size', '-of', 'json', str(mp4)], capture_output=True, text=True)
    try:
        data = json.loads(out.stdout or '{}')
        rate = (data.get('streams') or [{}])[0].get('bit_rate')
        if rate and str(rate).isdigit():
            return float(rate)
        f = data.get('format') or {}
        return float(f['size']) * 8 / float(f['duration'])
    except (ValueError, KeyError, ZeroDivisionError, TypeError):
        return 0.0


def _gpu_args(args: list) -> list:
    """The final render's arguments for VideoToolbox: --gpu, and the bitrates raised by VT_BOOST (it undershoots)."""
    from .hardware import VT_BOOST, scale_rate
    out = list(args)
    for flag in ('--video-bitrate', '--max-bitrate'):
        if flag in out:
            i = out.index(flag) + 1
            out[i] = scale_rate(out[i], VT_BOOST)
    return [*out, '--gpu']


def _render(project: Path, args: list, out: Path, log: str, measure=None):
    from .hardware import VT_FLOOR, gpu_encode, rate_bps
    # VideoToolbox on Apple silicon, final render only: an M1 Pro encoded the delivery render in 25 s instead of 46 s,
    # but the draft (no bitrate) came out slower and 3.5x bigger. HyperFrames uses libx264 when no GPU encoder works.
    # VideoToolbox undershoots the bitrate it is asked for (39 MB where libx264 gave 91 MB), so it is asked for more,
    # and a file that still comes out below VT_FLOOR of libx264's rate is rendered again with libx264.
    gpu = '--video-bitrate' in args and gpu_encode(cfg('video.gpu_encode'))
    _render_once(project, _gpu_args(args) if gpu else args, out, log)
    if gpu:
        want = rate_bps(args[args.index('--video-bitrate') + 1])
        got = (measure or _video_bps)(out)
        if got < want * VT_FLOOR:
            print(f'[render] The graphics chip encoded at {got / 1e6:.1f} Mb/s, under the {want / 1e6:g} Mb/s libx264 '
                  'gives: rendering again with libx264 to keep the quality', flush=True)
            _render_once(project, args, out, log)


def _render_once(project: Path, args: list, out: Path, log: str):
    n = render_workers(project)
    if n == 1:
        print('[render] Little free disk: rendering with 1 process (slower, frames not kept on disk)', flush=True)
    try:
        hf(project, ['render', *args, '--workers', str(n), '-o', str(out)], log)
    except SystemExit:
        said = (project / log).read_text(encoding='utf-8', errors='replace').lower() if (project / log).exists() else ''
        if n == 1 or not any(w in said for w in ('disk', 'space', 'enospc')):
            raise
        print('[render] Not enough disk for 4 processes: rendering again with 1', flush=True)
        hf(project, ['render', *args, '--workers', '1', '-o', str(out)], log)


def render(unit: Path, draft=False, preview=False):
    """The MP4 with its master; preview=True is a quick draft in video/preview.mp4 that leaves the real one alone."""
    from .audio import master
    unit = unit.resolve(); d = read(unit); project = unit.parent / 'video' / 'project'
    if not (project / 'index.html').exists(): raise SystemExit('Run "newsreel build" first.')
    out = unit.parent / ('video/preview.mp4' if preview else d['outputs']['video']); out.parent.mkdir(parents=True, exist_ok=True)
    if preview:
        _render(project, ['--quality', 'draft'], out, 'render-preview.log')
        return {'video': str(out)}
    rate = ('8M', '12M') if d.get('format') == 'short' else ('6M', '9M')
    _render(project, ['--quality', 'draft' if draft else 'delivery', *([] if draft else ['--video-bitrate', rate[0], '--max-bitrate', rate[1]])],
            out, 'render.log')
    info = master(out, unit.parent / 'video' / 'master.json')
    return dict(video=str(out), **info)


# the 20 kinds of scenes_more (timeline, checklist, alert, chat, search, globe...): same contract, registered here
from . import scenes_more as _more  # noqa: E402

SCENES.update({f.__name__: f for f in _more.MORE})
SOUND.update(_more.SOUND)
PIECES_CSS += _more.CSS

# and the 34 of scenes_extra (pie, linechart, battery, coin, cart, envelope, cloud, chip, robot, code, target, shield...)
from . import scenes_extra as _extra  # noqa: E402

SCENES.update({f.__name__: f for f in _extra.MORE})
SOUND.update(_extra.SOUND)
PIECES_CSS += _extra.CSS

# and the scenes made of the story's official media (clip, gallery, spotlight, compare)
from . import scenes_media as _media  # noqa: E402

SCENES.update({f.__name__: f for f in _media.MORE})
SOUND.update(_media.SOUND)
PIECES_CSS += motion.CSS + _camera.CSS + _media.CSS + """
.dmed{position:absolute;left:0;top:0;width:100%;height:100%;object-fit:cover;opacity:.6;border-radius:inherit;pointer-events:none}
"""
DRESSABLE = {'device', 'phones', 'browser', 'video'}

# and the document shot (evidence: the official page, scrolled to the passage, the quote highlighted)
from . import scenes_evidence as _evidence  # noqa: E402

SCENES.update({f.__name__: f for f in _evidence.MORE})
SOUND.update(_evidence.SOUND)
PIECES_CSS += _evidence.CSS

# and the scenes of the opening (teaser: the stories to come, in quick shots)
from . import scenes_hook as _hook  # noqa: E402

SCENES.update({f.__name__: f for f in _hook.MORE})
SOUND.update(_hook.SOUND)
PIECES_CSS += _hook.CSS + kinetic.CSS + rhythm.CSS

# and the story's subject at a shot size (hero: planned by newsreel/director.py, video/shots.json)
from . import scenes_hero as _hero  # noqa: E402

SCENES.update({f.__name__: f for f in _hero.MORE})
SOUND.update(_hero.SOUND)
PIECES_CSS += _hero.CSS

# and the full-frame diagrams that build across shots, and the type and number shots (plot, graph, cells, pipeline,
# scale, table, stamp, figure)
from . import scenes_diagram as _diagram  # noqa: E402

SCENES.update({f.__name__: f for f in _diagram.MORE})
SOUND.update(_diagram.SOUND)
PIECES_CSS += _diagram.CSS
FULL_FRAME = {'photo', 'clip'} | _diagram.FULL

# and the 3D scenes drawn with three.js (spin, columns, swarm): a canvas each, drawn from the hf-seek event
from . import scenes3d as _three  # noqa: E402

SCENES.update(_three.TYPES)
SOUND.update(_three.SOUNDS)

# and the Short edited for the feed: its layout, vertical arrangements, loop ending and progress cue (#181)
from . import scenes_short as _short  # noqa: E402

LAYOUT['short']['css'] = _short.layout_css()
