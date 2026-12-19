"""3D scene types drawn with three.js (https://threejs.org, MIT License, Copyright 2010-2026 three.js authors).

Same contract as scenes.py: `def name(p, s, t, e, js)` returns the scene's HTML and pins each action to a spoken word
(`s['marks']`). The HTML is a 2D canvas; the drawing lives in scenes3d.js, which HyperFrames drives through its
`hf-seek` event, so every frame is a function of timeline time.

  spin     (n)   shape: phone|chip, icon, name, items: [{icon,label}] (0–4)   a hero object that rises into view with a
                 turn; each item comes out of it to its place beside it on its word (no items: 1 word, it lights up)
  columns  (n)   items: [{label,value}] (1–5)                                 a chart with depth: each column grows
                 and counts its value on its word
  swarm    (1+)  icon [, label]                                               particles fly in and assemble into the
                 icon on the 1st word; each further word is a pulse

They speak the motion language (newsreel/motion.py): the same named eases (read from GSAP's CustomEase at render time)
and durations, an entrance family each (spin: from-source, columns: grow, swarm: assemble) whose sound plays on the
action word, and a drifting idle. They frame their own shot size (wide, medium, close; director.py) and each reframe
by moving the 3D camera instead of scaling the canvas; an `insert` stays a small card over the previous shot.
They wear the look of the edit (newsreel/look.py, #188): the story's accent pair (`s['_accent']`) colours the rim
lights, the hot edge of a card, the focus column and the particles (in the headline's gradient, acc to acc2); the cards
are drawn like the stage's `.card` in the scene's material (glass, solid, paper); light sweeps over them on arrival and
on each accent (the stage's specular sweep), and their contact shadow lengthens with height (`--lift`). `columns` is
drawn like the diagrams (#195): hairlines that draw themselves, one accent on the column in focus, the others quiet,
body-font labels, no disc under it, its source under it (#189), and its numbers must be in the dossier or the
narration (scenes_diagram.check_data). Colors come from the channel palette (the reference colors are swapped in
recolor()).
"""
import json
import shutil
from pathlib import Path

from . import motion
from . import scenes as S
from .motion import enters
from .util import ENGINE

ASSETS = ('build/three.module.js', 'build/three.core.js', 'examples/jsm/environments/RoomEnvironment.js',
          'examples/jsm/geometries/RoundedBoxGeometry.js', 'LICENSE')
# reference colors (recolor() swaps them for the channel's)
PAL = dict(primary=S.CYAN, accent=S.PINK, highlight=S.GOLD, good=S.MINT, ink=S.INK, soft=S.SOFT, surface='#1B2A86', deep='#10184F')
W, H = S.BW, S.BH  # the stage box, in both formats
SIZES = ('wide', 'medium', 'close')  # drawn by the 3D camera; `insert` keeps the stage's small card


def _specs(js):
    if not hasattr(js, 'three'): js.three = []
    return js.three


def _canvas(p):
    return f'<canvas class="g3" id="{p}g" width="{W}" height="{H}" style="left:0;top:0;width:{W}px;height:{H}px"></canvas>'


def _label(text, most=22):
    if len(text) > most: raise SystemExit(f'3D label too long (max {most} characters): {text!r}. Shorten it.')
    return text


def _look(s):
    """The story's accent pair and the scene's material (look.plan); the brand's primary and accent without the look."""
    a, b = s.get('_accent') or (S.CYAN, S.PINK)
    return dict(acc=[a, b], material=s.get('_material') or 'solid')


def _add(js, p, s, t, e, kind, **extra):
    size = s.get('size') or 'medium'
    if size != 'insert':
        s['_own_frame'] = True  # director.frame leaves the canvas alone: the 3D camera frames the size
    reframes = [(round(a, 3), z) for a, z in (s.get('reframes') or []) if z in SIZES]
    _specs(js).append(dict(id=p, kind=kind, fmt=getattr(getattr(js, 'rig', None), 'fmt', 'short'), t=round(t, 3), end=round(e, 3), marks=s['marks'], first=bool(js.first and t < .2),
                           size=size if size in SIZES else 'medium', reframes=reframes, **_look(s), **extra))
    # the canvas only fades in: the 3D object itself enters in the family inside it (scenes3d.js)
    js.arrive(f'#{p}g', t, from_=dict(opacity=0, x=0, y=0, z=0, scale=1, rotationX=0, rotationY=0, rotationZ=0), d='quick', cascade=False)


def _cue(js, primitive, at):
    """The sound of the action on its word (motion.Motion.cue: off any action mark it stays silent)."""
    js.cue(primitive, at - .05, lead=.3)


@enters('from-source')
def spin(p, s, t, e, js):
    items = s.get('items', [])
    if len(items) > 4: raise SystemExit('spin: at most 4 items.')
    for k in range(max(len(items), 1)): _cue(js, 'arrive' if items else 'emphasize', S.mk(s['marks'], k, t, e))
    shape = s.get('shape', 'phone')
    if shape not in ('phone', 'chip'): raise SystemExit('spin: shape must be "phone" or "chip".')
    acc = _look(s)['acc'][0]
    ink = '#070B24' if _look(s)['material'] == 'paper' else acc  # a paper card takes dark ink, like .m-paper .card
    _add(js, p, s, t, e, 'spin', shape=shape, name=_label(s['name'], 18), icon=S.icon(s['icon'], 256, acc),
         items=[dict(icon=S.icon(i['icon'], 176, ink), label=_label(i['label'], 16)) for i in items])
    return _canvas(p)


@enters('grow')
def columns(p, s, t, e, js):
    items = s['items']
    if not 1 <= len(items) <= 5: raise SystemExit('columns: 1 to 5 items.')
    out = []
    for k, i in enumerate(items):
        _cue(js, 'grow', S.mk(s['marks'], k, t, e))
        n = S.number(i['value'])
        if not n or n[0] <= 0: raise SystemExit(f'columns: "{i["value"]}" is not a positive number.')
        v, pre, suf, dec, _ = n
        out.append(dict(label=_label(i['label'], 16), num=v, pre=pre, suf=_label(suf, 10), dec=dec))
    _add(js, p, s, t, e, 'columns', items=out)
    # a chart stands on the background like a diagram: the studio's disc steps out while it is on screen
    # (a filter, so the layout's own autoAlpha on the disc stays as the framing preset left it)
    js.append(f'tl.to("#disc",{{filter:"opacity(0)",duration:{motion.DUR["quick"]}}},{max(t - .2, 0):.3f});'
              f'tl.to("#disc",{{filter:"opacity(1)",duration:{motion.DUR["quick"]}}},{max(e - .2, 0):.3f});')
    return _canvas(p) + S.source_line(p, s)


@enters('assemble')
def swarm(p, s, t, e, js):
    _cue(js, 'assemble', S.mk(s['marks'], 0, t, e))
    for m in s['marks'][1:]: _cue(js, 'emphasize', m)
    _add(js, p, s, t, e, 'swarm', icon=S.icon(s['icon'], 220, '#FFFFFF'), label=_label(s.get('label', ''), 24))
    return _canvas(p)


TYPES = dict(spin=spin, columns=columns, swarm=swarm)
SOUNDS = dict(spin='pop', columns='rise', swarm='chime')  # the kind's sound when no motion cue took its place


def page(js, project):
    """Copies three.js and the runtime into the project; returns the HTML that goes after the GSAP script."""
    specs = getattr(js, 'three', [])
    if not specs: return ''
    from . import i18n
    lib = ENGINE / 'node_modules' / 'three'
    if not (lib / 'build' / 'three.module.js').exists(): raise SystemExit('three.js is not installed in engine/ (run the installer).')
    dst = project / 'assets' / 'three'; dst.mkdir(parents=True, exist_ok=True)
    for a in ASSETS: shutil.copy2(lib / a, dst / a.rsplit('/', 1)[-1])
    (dst / 'scenes3d.js').write_text(S.recolor((Path(__file__).parent / 'scenes3d.js').read_text(encoding='utf-8')), encoding='utf-8')
    data = dict(w=W, h=H, thousands=i18n.L()['thousands'], decimal=i18n.L()['decimal'], pal=PAL, dur=motion.DUR, scenes=specs)
    return ('<script type="importmap">{"imports":{"three":"./assets/three/three.module.js"}}</script>'
            '<script>window.__hf=window.__hf||{};window.__hf.buildReady=window.__hf.buildReady||{};'
            'window.__hf.buildReady.nr3d=new Promise((ok,no)=>{window.__nr3d={ok,no}});'
            'window.addEventListener("hf-seek",e=>{window.__nr3dDraw&&window.__nr3dDraw(e.detail.time)});</script>'
            '<script type="application/json" id="nr3d">' + json.dumps(data, ensure_ascii=False).replace('</', '<\\/') + '</script>'
            '<script type="module" src="assets/three/scenes3d.js"></script>')
