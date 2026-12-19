"""The look of the frame (#188): background sets with depth, a colour per story, card materials, light and a texture
pass, so a frame looks shot rather than exported.

Everything is a function of timeline time (no clock, no random at render): the build writes HTML, CSS and `tl.*`
calls; the grain moves to a new place every GRAIN_STEP frames from the timeline's own progress.

Sets (SETS)        grid-floor · soft-studio · data-field · paper · night-city · plain. A set is three depth layers
                   (`.dz-far`, `.dz-mid`, `.dz-near`) that drift slowly and react to the camera by their depth
                   (parallax). The glowing disc under the object is a prop of soft-studio only.
Story accents      each story gets an accent pair derived from the channel palette (`accents`): the first story keeps
                   the brand's primary and accent, the next ones turn the hue by the golden angle and keep its
                   lightness, adjusted until it reads on the background. Highlights, the rim light of the cards, the
                   hot border and the chapter turn (#cut) use it; the brand colours themselves never change.
Materials          glass · solid · paper (MATERIALS). A scene kind may declare one (KIND_MATERIAL), else the style's.
Light              a specular sweep on arrival and on emphasis (motion.py's `--mx-sweep`), shadows that lengthen with
                   height (`--lift`, eased with the scene's z), a rim light in the story's accent.
Depth of field     `focus(js, t)` blurs the far and mid layers while the camera leans in on a word.
Texture            a tiled noise (assets/look/grain.png, made once from a fixed seed) offset every GRAIN_STEP frames from
                   timeline time, a static dither under it against banding in dark gradients, and a soft vignette.

The camera (another issue) moves the layers with `camera(js, t, x, y, zoom)` and blurs them with `focus`; the
look owns how they are drawn. `video.look: false` in the config keeps the classic backdrop (one gradient, two
glows, the dots and the disc) and no texture. `video.look` as an object overrides the style's choice:
{"style": "neon", "sets": [...], "material": "glass", "grain": 0.05, "dither": 0.035, "vignette": 0.5}.
"""
from __future__ import annotations

import colorsys
import json
import random
from pathlib import Path

import numpy as np

from . import motion

SETS = ('grid-floor', 'soft-studio', 'data-field', 'paper', 'night-city', 'plain')
MATERIALS = ('glass', 'solid', 'paper')
DEPTH = {'far': .25, 'mid': .55, 'near': .9}  # how much of a camera move each layer follows
DEFAULT = {'sets': ['soft-studio', 'grid-floor', 'data-field', 'night-city'], 'material': 'solid',
           'grain': .025, 'dither': .03, 'vignette': .5}
GRAIN_TILE = 128  # px of the noise tile, drawn at 4x (GRAIN_SIZE): soft, film-sized grain, far cheaper to encode than 1 px noise
GRAIN_SIZE = 512
GRAIN_STEP = 6    # frames per grain position (5 a second at 30 fps): a new grain every frame tripled the file at CRF
AA_TEXT = 4.5     # WCAG AA for body text; the headline highlight is large text (AA_LARGE)
AA_LARGE = 3.0

# the default material of a scene kind (the style's material for the rest)
KIND_MATERIAL = {k: 'paper' for k in ('quote', 'receipt', 'envelope', 'idcard', 'checklist', 'calendar')}
KIND_MATERIAL.update({k: 'glass' for k in ('chat', 'browser', 'search', 'phones', 'video', 'cloud', 'orbit', 'spin')})
# the set a story leans to when most of its scenes are of one kind of thing (only if the style has that set)
KIND_TOPIC = {
    **{k: 'data-field' for k in ('counter', 'bars', 'pie', 'linechart', 'towers', 'gauge', 'price', 'funnel', 'scoreboard',
                                 'thermometer', 'progress', 'battery', 'rating', 'podium', 'stairs', 'strike', 'columns')},
    **{k: 'paper' for k in ('quote', 'receipt', 'envelope', 'idcard', 'checklist', 'calendar', 'split', 'timeline', 'folder')},
    **{k: 'grid-floor' for k in ('device', 'terminal', 'code', 'chip', 'server', 'robot', 'brain', 'merge', 'flow', 'browser',
                                 'gears', 'conveyor', 'upload', 'cloud')},
    **{k: 'night-city' for k in ('globe', 'route', 'megaphone', 'alert', 'network', 'launch', 'bell', 'shield', 'lock')},
}
TOPIC_SHARE = .5  # a story takes its topic's set when at least this share of its scenes points to it


# ---------------------------------------------------------------- profile
def profile(conf=None, active=None) -> dict | None:
    """The look in use: `video.look` (false: the classic backdrop) over the active style's look over DEFAULT."""
    from .util import cfg
    conf = cfg('video.look', None) if conf is None else conf
    if conf is False:
        return None
    conf = conf if isinstance(conf, dict) else {}
    if conf.get('enabled') is False:
        return None
    from . import styles
    sid = conf.get('style') or (active if active is not None else styles.active())
    base = styles.LOOKS.get(sid) or {}
    if not base and sid:
        own = next((s for s in styles.all_styles() if s['id'] == sid), {})
        base = own.get('video_look') if isinstance(own.get('video_look'), dict) else {}
    out = {**DEFAULT, **base, **{k: v for k, v in conf.items() if k in DEFAULT}}
    out['sets'] = [x for x in out['sets'] if x in SETS] or list(DEFAULT['sets'])
    out['material'] = out['material'] if out['material'] in MATERIALS else 'solid'
    for k in ('grain', 'dither', 'vignette'):
        out[k] = max(0.0, min(float(out[k]), 1.0))
    out['style'] = sid
    return out


# ---------------------------------------------------------------- colour
def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _hex(c) -> str:
    return '#%02X%02X%02X' % tuple(max(0, min(255, round(x))) for x in c)


def luminance(h: str) -> float:
    """WCAG relative luminance of a #RRGGBB colour."""
    def ch(v):
        v /= 255
        return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
    r, g, b = _rgb(h)
    return .2126 * ch(r) + .7152 * ch(g) + .0722 * ch(b)


def contrast(a: str, b: str) -> float:
    la, lb = luminance(a), luminance(b)
    return round((max(la, lb) + .05) / (min(la, lb) + .05), 2)


def over(top: str, alpha: float, below: str) -> str:
    """`top` at `alpha` composited over `below`."""
    t, b = _rgb(top), _rgb(below)
    return _hex([t[i] * alpha + b[i] * (1 - alpha) for i in range(3)])


def mix(a: str, b: str, t: float) -> str:
    return over(b, t, a)


def legible(color: str, bg: str, need: float = AA_LARGE) -> str:
    """`color` with its lightness moved (hue kept) until it reaches `need` contrast on `bg`."""
    r, g, b = (x / 255 for x in _rgb(color))
    h, lum, s = colorsys.rgb_to_hls(r, g, b)
    step = .04 if luminance(bg) < .2 else -.04  # lighter on a dark background, darker on a light one
    for _ in range(25):
        out = _hex([x * 255 for x in colorsys.hls_to_rgb(h, lum, s)])
        if contrast(out, bg) >= need:
            return out
        lum = max(0.0, min(1.0, lum + step))
    return out


def accents(colors: dict, n: int) -> list[tuple[str, str]]:
    """`n` accent pairs from the channel palette: the brand's (primary, accent) first, then the primary's hue turned
    by the golden angle (lightness and saturation kept), each adjusted to read on the background."""
    bg = colors.get('background', '#070B24')
    out = [(colors['primary'], colors.get('accent', colors['primary']))]
    r, g, b = (x / 255 for x in _rgb(colors['primary']))
    h, lum, s = colorsys.rgb_to_hls(r, g, b)
    s = max(s, .55); lum = min(max(lum, .35), .7)
    for k in range(1, max(n, 1)):
        hk = (h + k * .381966) % 1
        a = _hex([x * 255 for x in colorsys.hls_to_rgb(hk, lum, s)])
        b2 = _hex([x * 255 for x in colorsys.hls_to_rgb((hk + .1) % 1, lum, s)])
        out.append((legible(a, bg), legible(b2, bg)))
    return out[:max(n, 1)]


def css_rgb(h: str, alpha: float | None = None) -> str:
    """rgb()/rgba() with spaces, which scenes.recolor() leaves alone (it swaps the reference palette only)."""
    r, g, b = _rgb(h)
    return f'rgb({r}, {g}, {b})' if alpha is None else f'rgba({r}, {g}, {b}, {alpha:g})'


# ---------------------------------------------------------------- plan
def _story_set(kinds: list[str], pref: list[str], prev: str | None, k: int, want: str | None = None) -> str:
    if want in SETS and want != prev:
        return want
    votes: dict[str, int] = {}
    for x in kinds:
        if KIND_TOPIC.get(x) in pref or KIND_TOPIC.get(x) == 'paper':  # documents always lean to paper
            votes[KIND_TOPIC[x]] = votes.get(KIND_TOPIC[x], 0) + 1
    if votes and kinds:
        top = max(sorted(votes), key=votes.get)
        if votes[top] / len(kinds) >= TOPIC_SHARE and top != prev:
            return top
    pick = [x for x in pref if x != prev] or list(pref)
    return pick[k % len(pick)]


def _key(s: dict) -> tuple:
    """A scene's story as a tuple: `_story` is the story id (scenes.build), or a list of ids."""
    v = s.get('_story')
    return (v,) if isinstance(v, str) else tuple(v or ())


def plan(scenes: list[dict], prof: dict, colors: dict, order=(), backdrops: dict | None = None) -> list[dict]:
    """Per story (scenes carry `_story`, the story id of their turn) an accent pair and a set; per scene its set
    (`backdrop` on the scene wins), accent and material (`material` on the scene, else its kind's, else the
    style's). Two stories in a row never share a set. Returns one entry per story."""
    order = list(order); backdrops = backdrops or {}
    runs: list[list[dict]] = []
    for s in scenes:
        key = _key(s)
        if runs and (not key or _key(runs[-1][0]) == key or not runs[-1][0].get('_story')):
            if key and not runs[-1][0].get('_story'):  # the opening before the first story joins that story
                for x in runs[-1]:
                    x['_story'] = key[0]
            runs[-1].append(s)
        else:
            runs.append([s])
    seen = [_key(r[0]) for r in runs]
    idx = {}
    for key in seen:
        if key not in idx:
            first = key[0] if key else None
            idx[key] = order.index(first) if first in order else len(order) + len(idx)
    pairs = accents(colors, max(idx.values(), default=0) + 1)
    out, prev = [], None
    for k, run in enumerate(runs):
        key = _key(run[0])
        name = _story_set([s['type'] for s in run if s['type'] not in ('brand', 'teaser')], prof['sets'], prev, k,
                          backdrops.get(key[0]) if key else None)
        acc = pairs[idx[key] % len(pairs)]
        for s in run:
            s['_set'] = s['backdrop'] if s.get('backdrop') in SETS else name
            s['_accent'] = acc
            s['_material'] = s['material'] if s.get('material') in MATERIALS else KIND_MATERIAL.get(s['type'], prof['material'])
        out.append({'story': list(key), 'set': name, 'accent': list(acc), 'scenes': len(run)})
        prev = name
    return out


# ---------------------------------------------------------------- HTML and CSS
def _layer(depth: str, inner: str) -> str:
    return f'<div class="ly dz-{depth}"><div class="lyd">{inner}</div></div>'


def _city(rnd: random.Random, W: int, H: int, n: int, tall: tuple[float, float], fill: str, lit: float) -> str:
    out, x = '', -40
    while x < W + 40:
        w = rnd.randint(int(W * .04), int(W * .09)); h = rnd.uniform(*tall) * H
        win = (f'radial-gradient(rgba(242,198,109,{lit:g}) 0 1.5px,transparent 2.5px) 0 0/{rnd.choice((14, 16, 18))}px 22px,'
               if lit else '')
        out += f'<i class="nc-b" style="left:{x}px;width:{w}px;height:{h:.0f}px;background:{win}{fill}"></i>'
        x += w + rnd.randint(0, int(W * .015))
    return out


def set_html(name: str, W: int, H: int, seed: str = '', first: bool = False) -> str:
    """One background set: its depth layers. The disc (#disc) is a prop of soft-studio."""
    rnd = random.Random(f'{seed}:{name}')
    vis = ' style="visibility:inherit;opacity:1"' if first else ''
    if name == 'soft-studio':
        far = '<div class="fill ss-base"></div><div class="glow" id="ga"></div><div class="glow" id="gb"></div>'
        mid = '<div class="ss-floor"></div>'
        near = '<div id="disc"><i></i><i></i></div>'
    elif name == 'grid-floor':
        far = '<div class="fill gf-base"></div><div class="fill gf-horizon"></div>'
        mid = '<div class="gf-plane"><div class="gf-grid"></div></div><div class="gf-fade"></div>'
        near = ''
    elif name == 'data-field':
        far = '<div class="fill df-base"></div><div class="fill df-dots"></div>'
        bars = ''.join(f'<i class="df-bar" style="left:{(k + .2) * W / 11:.0f}px;width:{W / 30:.0f}px;height:{rnd.uniform(.12, .42) * H:.0f}px"></i>'
                       for k in range(11))
        mid = bars
        near = '<div class="fill df-big"></div>'
    elif name == 'paper':
        far = '<div class="fill pp-base"></div><div class="fill pp-lamp"></div>'
        sheets = ''
        for k in range(3):
            w, h = W * rnd.uniform(.3, .42), H * rnd.uniform(.42, .6)
            sheets += (f'<i class="pp-sheet" style="left:{rnd.uniform(-.08, .75) * W:.0f}px;top:{rnd.uniform(-.1, .6) * H:.0f}px;'
                       f'width:{w:.0f}px;height:{h:.0f}px;transform:rotate({rnd.uniform(-14, 14):.1f}deg)"></i>')
        mid = sheets
        near = (f'<i class="pp-sheet pp-near" style="left:{-.06 * W:.0f}px;top:{.7 * H:.0f}px;width:{.4 * W:.0f}px;'
                f'height:{.5 * H:.0f}px;transform:rotate({rnd.uniform(6, 12):.1f}deg)"></i>')
    elif name == 'night-city':
        far = '<div class="fill nc-base"></div><div class="fill nc-haze"></div>'
        mid = _city(rnd, W, H, 0, (.16, .38), '#10184F', .4)
        near = _city(rnd, W, H, 0, (.06, .18), '#070B24', .22)
    else:  # plain: a quiet gradient for full-frame type; the grain keeps it from going flat
        far = '<div class="fill pl-base"></div>'
        mid = near = ''
    return (f'<div class="set" id="set-{name}"{vis}>' + _layer('far', far) + (_layer('mid', mid) if mid else '')
            + (_layer('near', near) if near else '') + '</div>')


def backdrop(sets_used: list[str], W: int, H: int, seed: str, stars: str, first: str | None) -> str:
    """The sets the edition uses, the dust over them, the vignette and the dither (the grain goes on top of all)."""
    html = ''.join(set_html(n, W, H, seed, n == first) for n in dict.fromkeys(sets_used))
    if 'soft-studio' not in sets_used:  # the frames still place the disc: it stays in the page, unseen
        html += '<div id="disc" style="display:none"><i></i><i></i></div>'
    return html + stars + '<div id="vig"></div><div id="dither"></div>'


CSS = """
.set{position:absolute;inset:0;overflow:hidden;visibility:hidden;opacity:0}
.ly,.lyd{position:absolute;inset:0}.ly>.lyd>*{position:absolute}.fill{inset:-10%}
.ss-base{background:radial-gradient(90% 70% at 60% 42%,#1B2A86 0%,#121A5A 42%,#070B24 100%)}
.ss-floor{left:-10%;right:-10%;bottom:-18%;height:46%;border-radius:50%;background:radial-gradient(closest-side,rgba(85,206,237,.12),transparent)}
.gf-base{background:linear-gradient(180deg,#070B24 0%,#10184F 46%,#121A5A 58%,#0B1236 100%)}
.gf-horizon{background:radial-gradient(60% 26% at 50% 56%,rgba(85,206,237,.24),transparent 70%)}
.gf-plane{left:-60%;right:-60%;top:56%;height:120%;transform:perspective(520px) rotateX(70deg);transform-origin:50% 0;overflow:hidden}
.gf-grid{position:absolute;left:0;right:0;top:-120px;bottom:0;background-image:linear-gradient(rgba(140,165,255,.34) 3px,transparent 3px),linear-gradient(90deg,rgba(140,165,255,.34) 3px,transparent 3px);background-size:120px 120px}
.gf-fade{left:0;right:0;top:52%;height:22%;background:linear-gradient(#121A5A,rgba(17,24,78,0))}
.df-base{background:radial-gradient(80% 70% at 35% 62%,#1B2A86 0%,#10184F 50%,#070B24 100%)}
.df-dots{background:radial-gradient(circle,rgba(85,206,237,.34) 0 2px,transparent 3px) 0 0/46px 46px}
.df-bar{bottom:0;border-radius:10px 10px 0 0;background:linear-gradient(0deg,rgba(85,206,237,.2),rgba(85,206,237,0))}
.df-big{background:radial-gradient(circle,rgba(255,122,217,.26) 0 3px,transparent 4.5px) 30px 50px/150px 150px}
.pp-base{background:radial-gradient(85% 70% at 40% 35%,#2A387A 0%,#10184F 55%,#070B24 100%)}
.pp-lamp{background:radial-gradient(45% 40% at 78% 12%,rgba(242,198,109,.22),transparent 70%)}
.pp-sheet{border-radius:6px;background:repeating-linear-gradient(180deg,transparent 0 36px,rgba(140,165,255,.16) 36px 38px),rgba(140,165,255,.08);box-shadow:0 30px 60px rgba(2,4,24,.45)}
.pp-near{background:repeating-linear-gradient(180deg,transparent 0 44px,rgba(140,165,255,.2) 44px 46px),rgba(140,165,255,.12)}
.nc-base{background:linear-gradient(180deg,#070B24 0%,#10184F 52%,#3A1A96 100%)}
.nc-haze{background:radial-gradient(70% 34% at 50% 100%,rgba(255,122,217,.2),transparent 75%)}
.nc-b{bottom:0;border-radius:4px 4px 0 0}
.pl-base{background:radial-gradient(70% 60% at 28% 26%,#1B2A86 0%,#121A5A 38%,#070B24 100%)}
#vig{position:absolute;inset:0;pointer-events:none;background:radial-gradient(ellipse 78% 74% at 50% 46%,transparent 52%,rgba(2,4,24,VIG) 100%)}
#dither,#grain{position:absolute;left:-512px;top:-512px;width:calc(100% + 1024px);height:calc(100% + 1024px);pointer-events:none;background:url(assets/look/grain.png) 0 0/512px 512px repeat}
#dither{opacity:DITHER;background-position:197px 83px}#grain{z-index:20;opacity:GRAIN}
.hd .em{background:linear-gradient(90deg,var(--acc,#55CEED),var(--acc2,#FF7AD9));-webkit-background-clip:text;color:transparent}
#cut{background:linear-gradient(100deg,var(--acc,#55CEED),var(--acc2,#FF7AD9))}
.card{box-shadow:0 calc(50px + 80px*var(--lift,0)) calc(90px + 70px*var(--lift,0)) rgba(2,4,24,.62),inset 0 2px 0 rgba(255,255,255,.22),inset 2px 2px 0 var(--rim,transparent),0 0 80px -30px var(--rim,transparent)}
.hot{border-color:var(--acc,#55CEED);box-shadow:0 50px 90px rgba(2,4,24,.65),0 0 70px var(--glow,rgba(85,206,237,.35)),inset 0 2px 0 rgba(255,255,255,.3)}
.m-glass .card{background:linear-gradient(150deg,rgba(48,66,158,.66),rgba(17,24,78,.58));border:2px solid rgba(140,165,255,.6)}
.m-paper .card{background:linear-gradient(170deg,#F7F8FC 0%,#C7D0EE 100%);border:2px solid rgba(140,165,255,.4);color:#070B24}
.m-paper .card *{color:#070B24!important;text-shadow:none!important}
.m-paper .card [stroke="#F7F8FC"],.m-paper .card [stroke="#AEBBE0"]{stroke:#070B24}.m-paper .card [fill="#F7F8FC"],.m-paper .card [fill="#AEBBE0"]{fill:#070B24}
.m-paper .card .bar,.m-paper .card .col,.m-paper .card .tab,.m-paper .card .slot,.m-paper .card .pill{background:rgba(17,24,78,.1);border-color:rgba(17,24,78,.3)}
.m-paper .hot{border-color:var(--acc,#55CEED)}
"""


def css(prof: dict) -> str:
    return (CSS.replace('VIG', f'{.85 * prof["vignette"]:.2f}').replace('DITHER', f'{prof["dither"]:.3f}')
            .replace('GRAIN', f'{prof["grain"]:.3f}'))


def scene_css(scenes: list[dict]) -> str:
    """The story's accent on each scene and its headline (CSS variables the look's rules read)."""
    out = ''
    for i, s in enumerate(scenes):
        a, b = s.get('_accent') or (None, None)
        if not a:
            continue
        out += (f'#s{i},#h{i}{{--acc:{css_rgb(a)};--acc2:{css_rgb(b)};--rim:{css_rgb(a, .5)};'
                f'--glow:{css_rgb(a, .38)}}}')
    return out


def section_class(s: dict) -> str:
    return f' m-{s["_material"]}' if s.get('_material') else ''


# ---------------------------------------------------------------- texture
def grain_tile(path: Path, seed: int = 188) -> Path:
    """The noise tile: white and black specks with Gaussian strength (gray + alpha PNG), same bytes every time."""
    from .vision import save_png
    rng = np.random.default_rng(seed)
    n = rng.standard_normal((GRAIN_TILE, GRAIN_TILE))
    gray = np.where(n > 0, 255, 0).astype(np.uint8)
    alpha = (np.clip(np.abs(n) / 2.2, 0, 1) * 255).astype(np.uint8)
    rgba = np.dstack([gray, gray, gray, alpha])
    path.parent.mkdir(parents=True, exist_ok=True)
    return save_png(path, rgba)


def _snap(prop: str, period: int, mul: int) -> str:
    """A GSAP modifier: the tweened value (frame steps) becomes a jump to a pseudo-random place in the tile."""
    return f'{prop}:v=>(((Math.floor(parseFloat(v))*{mul})%{period})-{period})+"px"'


def grain(js, duration: float, fps: int = motion.FPS):
    """The grain changes place every GRAIN_STEP frames, as a pure function of timeline time."""
    steps = max(1, int(duration * fps / GRAIN_STEP))
    js.append(f'tl.fromTo("#grain",{{x:0,y:0}},{{x:{steps},y:{steps},duration:{duration:.3f},ease:{motion.ease("linear")},'
              f'modifiers:{{{_snap("x", GRAIN_SIZE, 197)},{_snap("y", GRAIN_SIZE, 131)}}}}},0);')


def loop(js, sel: str, prop: str, period: int, speed: float, duration: float, whole: bool = False):
    """A layer that slides for the whole video and wraps every `period` px (the grid floor). `whole`: it travels a
    whole number of periods, so the last frame matches the first (a looping Short)."""
    dist = max(1, round(speed * duration / period)) * period if whole else speed * duration
    js.append(f'tl.fromTo("{sel}",{{{prop}:0}},{{{prop}:{dist:.0f},duration:{duration:.3f},ease:{motion.ease("linear")},'
              f'modifiers:{{{prop}:v=>(parseFloat(v)%{period})+"px"}}}},0);')


# ---------------------------------------------------------------- timeline
def drift(js, duration: float, loop_: bool = False):
    """The layers drift for the whole video, farther ones less (parallax at rest). A looping Short drifts out and
    back, so its last frame matches frame 0."""
    how = (f'duration:{duration / 2:.3f},yoyo:true,repeat:1,ease:{motion.ease("drift")}' if loop_
           else f'duration:{duration:.3f},ease:{motion.ease("linear")}')
    for name, k in DEPTH.items():
        js.append(f'tl.to(".dz-{name}>.lyd",{{x:{-70 * k:.0f},y:{-30 * k:.0f},{how}}},0);')
    js.append(f'tl.to("#ga",{{x:300,y:140,{how}}},0);tl.to("#gb",{{x:-280,y:-200,{how}}},0);')
    loop(js, ".gf-grid", "y", 120, 16, duration, whole=loop_)


def camera(js, t: float, x: float = 0, y: float = 0, zoom: float = 1, d='travel', ease='travel'):
    """Move the background as a camera would: each layer by its depth (a far one barely moves). The camera issue
    drives this; the look calls it when the episode's object changes side and on an accent."""
    for name, k in DEPTH.items():
        js.append(f'tl.to(".dz-{name}",{{x:{-x * k:.1f},y:{-y * k:.1f},scale:{1 + (zoom - 1) * k:.4f},'
                  f'duration:{motion.dur(d):.3f},ease:{motion.ease(ease)}}},{max(t, 0):.3f});')


def focus(js, t: float, hold: float = .6, far: float = 3.0, mid: float = 1.6):
    """Depth of field on a close-up: the far and mid layers go soft, then sharp again."""
    for name, px in (('far', far), ('mid', mid)):
        js.append(f'tl.fromTo(".dz-{name}",{{filter:"blur(0px)"}},{{filter:"blur({px:g}px)",duration:{motion.DUR["quick"]},immediateRender:false,'
                  f'ease:{motion.ease("enter")}}},{t:.3f}).to(".dz-{name}",{{filter:"blur(0px)",duration:{motion.DUR["slow"]},'
                  f'clearProps:"filter",ease:{motion.ease("drift")}}},{t + motion.DUR["quick"] + hold:.3f});')


def sweep(js, sel: str, t: float):
    """The specular sweep across the cards in `sel` (motion.py draws it: `.card::after` reads --mx-sweep)."""
    js.append(f'tl.fromTo("{sel}",{{"--mx-sweep":"-60%"}},{{"--mx-sweep":"160%",duration:.9,immediateRender:false,'
              f'ease:{motion.ease("travel")}}},{max(t, 0):.3f});')


def lift(js, sel: str, t: float, a: float, b: float, d='base', ease='enter'):
    """Shadow length with height: --lift 1 is a card high above the floor, 0 resting on it."""
    js.append(f'tl.fromTo("{sel}",{{"--lift":{a:g}}},{{"--lift":{b:g},duration:{motion.dur(d):.3f},immediateRender:false,'
              f'ease:{motion.ease(ease)}}},{max(t, 0):.3f});')


def arrive(js, sid: str, t: float, first: bool = False):
    """A scene comes in from height (long shadow that shortens as it lands) and light runs over its cards."""
    if not first:
        lift(js, f'#{sid}', t - .02, 1, 0)
    sweep(js, f'#{sid}', t + (.3 if first else .28))


def lean(js, sid: str, b: float):
    """An accent on a word: the scene rises a little (shorter shadow), the background goes soft and leans in."""
    lift(js, f'#{sid}', b, 0, .25, .22)
    lift(js, f'#{sid}', b + .22, .25, 0, .7, 'drift')
    focus(js, b)


def switches(js, scenes: list[dict]):
    """Show each scene's set: a change of set lands when the chapter turn covers the frame, else at the cut."""
    prev = None
    for s in scenes:
        name = s.get('_set')
        if not name or name == prev:
            continue
        at = s['t'] - .02 if s.get('cut') else s['t']
        if prev:
            js.append(f'tl.set("#set-{prev}",{{autoAlpha:0}},{max(at, 0):.3f});')
        js.append(f'tl.set("#set-{name}",{{autoAlpha:1}},{max(at, 0):.3f});')
        prev = name
    for s in scenes:  # the chapter turn sweeps in the colours of the story it opens
        if s.get('cut') and s.get('_accent'):
            a, b = s['_accent']
            js.append(f'tl.set("#cut",{json.dumps({"--acc": css_rgb(a), "--acc2": css_rgb(b)})},{max(s["t"] - .36, 0):.3f});')


# ---------------------------------------------------------------- legibility
def legibility(prof: dict, colors: dict) -> list[dict]:
    """WCAG contrast of the text on each set the look uses and on each material, with the channel's colours (what
    scenes.recolor() makes of the reference palette). Text (ink) needs AA (4.5:1), the highlight AA large (3:1)."""
    bg, sf, ink, soft = colors['background'], colors['surface'], colors['ink'], colors.get('soft', colors['ink'])
    primary = colors['primary']
    lights = {  # the brightest part of each set's background, where a headline may stand
        'soft-studio': sf, 'grid-floor': over(primary, .24, mix(bg, sf, .5)), 'data-field': over(primary, .34, sf),
        'paper': over(colors.get('highlight', primary), .22, mix(sf, bg, .25)),
        'night-city': over(colors.get('accent', primary), .2, mix(sf, colors.get('accent', primary), .3)),
        'plain': sf}
    out = []
    for name in prof['sets']:
        out.append({'what': f'set {name}', 'text': 'ink', 'ratio': contrast(ink, lights[name]), 'need': AA_TEXT})
    cards = {'solid': [mix(sf, ink, .1), mix(bg, sf, .35)],
             'glass': [over(mix(sf, ink, .1), .66, max(lights.values(), key=luminance)), over(mix(bg, sf, .35), .58, bg)],
             'paper': [ink, soft]}
    for m, surfaces in cards.items():
        text = bg if m == 'paper' else ink
        out.append({'what': f'material {m}', 'text': 'background' if m == 'paper' else 'ink',
                    'ratio': min(contrast(text, x) for x in surfaces), 'need': AA_TEXT})
    for k, (a, b) in enumerate(accents(colors, 6)):
        out.append({'what': f'accent {k}', 'text': 'highlight', 'ratio': min(contrast(a, bg), contrast(b, bg)), 'need': AA_LARGE})
    for x in out:
        x['ok'] = x['ratio'] >= x['need']
    return out


def report(prof: dict, stories: list[dict], colors: dict) -> dict:
    return {'style': prof.get('style'), 'sets': sorted({s['set'] for s in stories}), 'stories': stories,
            'grain': prof['grain'], 'dither': prof['dither'], 'vignette': prof['vignette'],
            'contrast': [x for x in legibility(prof, colors) if not x['ok']]}
