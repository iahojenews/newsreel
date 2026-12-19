"""The motion language of the scenes: named durations, named eases and a few primitives that scenes call instead of a
raw GSAP `fromTo`, so that every object winds up, arrives, overshoots, settles, holds and leaves the same deliberate way.

Everything here is a function of timeline time (no clock, no random): the primitives only append `tl.*` calls to the
paused timeline the build writes, and the eases are registered once with GSAP's CustomEase (shipped in gsap 3.15).

Tokens
  DUR      instant .12 · quick .24 · base .4 · slow .7 · travel 1.0 (camera, 0.9–1.2)
  EASES    enter    a long-tailed arrival (fast, then a slow landing)
           exit     accelerates away; a cut lands on its fastest frame
           emphasis a quick punch for an accent
           settle   arrives, overshoots a little, settles back (follow-through)
           travel   slow, fast, slow: a camera move or a token going somewhere
           snap     a switch: almost nothing, then all at once
           drift    the slow back-and-forth of an object at rest
           land     a drop that bounces on the floor          spring  a needle or a beam that wobbles to rest
           stepped  12 steps a second, the "type-on" texture  linear  constant speed (a turn, a progress)
  Scenes name eases by these tokens only (`js.f(..., ease='settle')`); a raw GSAP ease string outside this module
  fails tests/test_motion.py.

Primitives (methods of the timeline builder, `scenes.Js`; `js` below)
  js.arrive(sel, t, to=None, family=None, ...)  an entrance of a family (anticipation of its source, overshoot,
                                                settle); the text inside the element trails it (cascade)
  js.leave(sel, t, family=None, ...)            the mirror exit of a family
  js.move(sel, t, vars, ...)                    a move of something already on screen, with a wind-up before it
  js.emphasize(sel, t, k=1.18)                  an accent on something on screen (punch up, settle back)
  js.reveal(sel, t, mask='left')                a clip-path wipe instead of a fade
  js.cascade(sel, t, lag=3, children=TEXT)      overlap: the children trail the parent by 2–4 frames
  js.hold(t, d)                                 a deliberate still: the idle gate does not fill it with accents
  js.idle(sel, t, end, act=..., drift=None)     a living idle: a slow drift plus a small secondary action
                                                (sweep · tremble · blink · breathe)
Entrance families (FAMILIES), chosen by what the object means: from-source, drop, slide-from-edge, grow, unfold,
type-on, assemble. A scene kind declares its family with `@enters(...)`; `scenes.stage` sets it on `js.family` before
the scene runs, and when a kind declares none, picks one different from the previous scene's.

Smear: an arrive or move whose peak speed passes SMEAR_SPEED gets, on its 2–3 fastest frames, a short blur and (when
the tween does not already scale that axis) a stretch along the motion. HyperFrames 0.10 also has a render-time motion
blur (`data-motion-blur="on"` on the composition root) for 2D movers; our movers are 3D and it costs render time, so it
is opt-in with `video.motion_blur: true`, which then replaces this smear.
"""
from __future__ import annotations

import json
import math

FPS = 30
DUR = {'instant': .12, 'quick': .24, 'base': .4, 'slow': .7, 'travel': 1.0}

# CustomEase curves: SVG paths with x = time and y = progress, both from 0 to 1 (y may pass 1: an overshoot)
CURVES = {
    'enter': 'M0,0 C0.1,0.62 0.24,0.94 0.42,0.985 C0.6,1.01 0.78,1 1,1',
    'exit': 'M0,0 C0.42,0 0.78,0.3 1,1',
    'emphasis': 'M0,0 C0.08,0.7 0.2,1.04 0.38,1.02 C0.6,1 0.8,1 1,1',
    'settle': 'M0,0 C0.12,0.68 0.24,1.1 0.42,1.075 C0.58,1.05 0.7,0.985 1,1',
    'travel': 'M0,0 C0.44,0 0.56,1 1,1',
    'snap': 'M0,0 C0.78,0 0.22,1 1,1',
    'drift': 'M0,0 C0.37,0 0.63,1 1,1',
}
# GSAP's own curves that have no better custom shape: kept here so that no scene writes a GSAP name
BUILTIN = {'land': 'bounce.out', 'spring': 'elastic.out(1,.5)', 'stepped': 'steps(12)', 'linear': 'none'}
# peak slope (progress per unit of time) and where it happens, for the builtins (measured once from GSAP's formulas)
BUILTIN_PEAK = {'land': (2.75 * 2 * .36, 0.0), 'spring': (3.0, 0.0), 'stepped': (0.0, 0.0), 'linear': (1.0, 0.0)}
EASES = (*CURVES, *BUILTIN)

# the sound.motion primitive an entrance family plays when it lands on an action word (sound.MOTION)
FAMILY_SOUND = {'drop': 'drop', 'grow': 'grow', 'unfold': 'unfold', 'type-on': 'type-on', 'assemble': 'assemble',
                'slide-from-edge': 'whip', 'from-source': 'arrive'}
FAMILIES = ('from-source', 'drop', 'slide-from-edge', 'grow', 'unfold', 'type-on', 'assemble')
TEXT = '.t:not([id])'  # the texts of a card that have no animation of their own: these trail the card
SMEAR_SPEED = 2400  # px/s at the fastest frame (80 px a frame at 30 fps): past this a move smears
HOLD_MAX = 2.0  # s: a longer still is not a hold, it is an idle stretch
_NEUTRAL = dict(opacity=1, autoAlpha=1, scale=1, scaleX=1, scaleY=1, x=0, y=0, z=0, rotation=0, rotationX=0, rotationY=0, rotationZ=0,
                xPercent=0, yPercent=0, clipPath='inset(0% 0% 0% 0%)')


def ease(name: str) -> str:
    """The JS literal of an ease token (`"nr-settle"`, `"none"`); an unknown name stops the build."""
    if name in CURVES:
        return json.dumps('nr-' + name)
    if name in BUILTIN:
        return json.dumps(BUILTIN[name])
    raise SystemExit(f'Unknown ease "{name}": use one of {", ".join(EASES)} (newsreel/motion.py).')


def dur(d) -> float:
    """A duration token or a number of seconds."""
    if isinstance(d, str):
        if d not in DUR:
            raise SystemExit(f'Unknown duration "{d}": use one of {", ".join(DUR)} or seconds.')
        return DUR[d]
    return float(d)


def preamble() -> str:
    """JS that registers the eases once, before the timeline is built (CustomEase.min.js is loaded after gsap)."""
    return 'gsap.registerPlugin(CustomEase);' + ''.join(f'CustomEase.create("nr-{k}","{v}");' for k, v in CURVES.items())


def _segments(path: str):
    nums = [float(x) for x in path.replace('M', ' ').replace('C', ' ').replace(',', ' ').split()]
    p0, rest = (nums[0], nums[1]), nums[2:]
    for i in range(0, len(rest), 6):
        c = rest[i:i + 6]
        yield p0, (c[0], c[1]), (c[2], c[3]), (c[4], c[5])
        p0 = (c[4], c[5])


def peak(name: str) -> tuple[float, float]:
    """(peak slope, time of the peak) of an ease, both in units of the tween: speed = distance / d * slope."""
    if name in BUILTIN_PEAK:
        return BUILTIN_PEAK[name]
    best = (0.0, 0.0)
    for a, b, c, d in _segments(CURVES[name]):
        for k in range(1, 200):
            u = k / 200; v = 1 - u
            dx = 3 * v * v * (b[0] - a[0]) + 6 * v * u * (c[0] - b[0]) + 3 * u * u * (d[0] - c[0])
            dy = 3 * v * v * (b[1] - a[1]) + 6 * v * u * (c[1] - b[1]) + 3 * u * u * (d[1] - c[1])
            if dx > 1e-6 and dy / dx > best[0]:
                x = v ** 3 * a[0] + 3 * v * v * u * b[0] + 3 * v * u * u * c[0] + u ** 3 * d[0]
                best = (dy / dx, x)
    return best


def family_from(name: str, side: int = 1, source=(0, 160), axis: str = 'xy') -> tuple[dict, str, str]:
    """(start vars, ease token, duration token) of an entrance family. `side` is the edge it comes from (-1 left,
    1 right), `source` the offset of what produced it, `axis` the axis a `grow` scales."""
    if name == 'from-source':
        return dict(opacity=0, x=source[0], y=source[1], scale=.2, z=-160), 'settle', 'slow'
    if name == 'drop':
        return dict(opacity=0, y=-460, rotationZ=side * 7), 'land', 'slow'
    if name == 'slide-from-edge':
        return dict(opacity=0, x=side * 760, rotationY=-side * 28), 'enter', 'slow'
    if name == 'grow':
        k = {'x': 'scaleX', 'y': 'scaleY'}.get(axis, 'scale')
        return {'opacity': 0, k: .04}, 'settle', 'slow'
    if name == 'unfold':
        return dict(opacity=0, rotationX=-96, transformOrigin='50% 0%'), 'settle', 'slow'
    if name == 'type-on':
        return dict(clipPath='inset(0% 100% 0% 0%)'), 'stepped', 'slow'
    if name == 'assemble':
        return dict(opacity=0, z=-620, rotationY=side * 64, scale=.78), 'settle', 'slow'
    raise SystemExit(f'Unknown entrance family "{name}": use one of {", ".join(FAMILIES)}.')


def family_to(name: str, side: int = 1) -> tuple[dict, str]:
    """(end vars, ease token) of the exit that mirrors a family: what dropped falls away, what slid in leaves by the
    other edge, what grew shrinks, what unfolded folds, what came from a source goes back into it."""
    return {
        'from-source': dict(opacity=0, scale=.25, z=-400),
        'drop': dict(opacity=0, y=360, rotationZ=-side * 5),
        'slide-from-edge': dict(opacity=0, x=-side * 700, rotationY=side * 24),
        'grow': dict(opacity=0, scale=.3),
        'unfold': dict(opacity=0, rotationX=90, transformOrigin='50% 0%'),
        'type-on': dict(clipPath='inset(0% 0% 0% 100%)'),
        'assemble': dict(opacity=0, z=-900, rotationX=12),
    }[name], 'exit'


def pick(prev: str | None, k: int = 0) -> str:
    """A family for a scene that does not care, never the previous scene's."""
    options = [f for f in FAMILIES if f not in (prev, 'type-on')]
    return options[k % len(options)]


def enters(family: str | None):
    """Decorator: the entrance family a scene kind uses (None: the stage picks one)."""
    if family is not None and family not in FAMILIES:
        raise SystemExit(f'Unknown entrance family "{family}".')

    def deco(fn):
        fn.family = family
        return fn
    return deco


def _distance(a: dict) -> tuple[float, str]:
    """How far (px) a start state is from rest, and along which axis it mostly moves ('x', 'y' or '')."""
    x, y, z = abs(a.get('x', 0) or 0), abs(a.get('y', 0) or 0), abs(a.get('z', 0) or 0) * .5
    x = x if isinstance(x, (int, float)) else 0; y = y if isinstance(y, (int, float)) else 0; z = z if isinstance(z, (int, float)) else 0
    axis = 'x' if x > 2 * max(y, z) else 'y' if y > 2 * max(x, z) else ''
    return math.sqrt(x * x + y * y + z * z), axis


def _jsnum(v):
    return json.dumps(v)


class Motion:
    """The primitives, mixed into the timeline builder (scenes.Js, a list of JS statements)."""
    family = None  # the current scene's entrance family (set by scenes.stage)
    first = False
    smear = True  # off when HyperFrames' own motion blur is on (video.motion_blur)
    cue_marks = ()  # the action marks of the edition (scenes.USED): a primitive that lands on one gives its sound

    def cue(self, primitive, t, direction=None, lead=.25):
        """Tell the sound (sound.motion) that `primitive` moved on the action mark it lands on (between `t` and
        `t + lead`): its own effect takes the place of the scene kind's. Off any mark it stays silent."""
        hit = [m for m in self.cue_marks if t - .05 <= m <= t + lead]
        if not hit:
            return
        from . import sound
        sound.motion(primitive, min(hit), direction=direction, cause=f'{primitive} {self.family or ""}'.strip())

    @property
    def used(self):
        """What the primitives did, as (primitive, family or detail, selector, time): read by tests and the edit check."""
        if not hasattr(self, '_used'):
            self._used = []
        return self._used

    def _log(self, *rec):
        self.used.append(rec)

    @property
    def holds(self):
        if not hasattr(self, '_holds'):
            self._holds = []
        return self._holds

    def tween(self, sel, a, b, t, d, ease_name):
        """A raw fromTo with token ease and duration (what js.f does)."""
        b = dict(b, duration=round(dur(d), 3))
        self.append(f'tl.fromTo("{sel}",{json.dumps(a)},{{...{json.dumps(b)},ease:{ease(ease_name)}}},{max(t, 0):.3f});')

    def arrive(self, sel, t, to=None, family=None, d=None, ease_name=None, side=1, source=None, axis='xy', from_=None,
               anticipate=None, cascade=True, lag=3):
        """Entrance of `sel` at `t` in a family (default: the scene's). `to`: the rest state (a tilt the scene wants);
        `from_`: start vars that override the family's; `anticipate`: a selector that winds up before it lets the
        object out (the source); `cascade`: the element's texts trail it by `lag` frames."""
        fam = family or self.family or 'assemble'
        a, e_, d_ = family_from(fam, side, source if source is not None else (0, 160), axis)
        if from_:
            a = {**a, **from_}
        e_ = ease_name or e_; d = dur(d if d is not None else d_)
        b = {k: _NEUTRAL[k] for k in a if k in _NEUTRAL}
        b.update(to or {})
        if fam == 'type-on':
            b.setdefault('clearProps', 'clipPath')
        if self.first and t < .2:  # the 1st frame becomes the feed preview: what enters at 0 s is already there
            a = {**a, 'opacity': 1, **({'clipPath': b['clipPath']} if 'clipPath' in a else {})}
            for k in ('x', 'y', 'z', 'rotationX', 'rotationY', 'rotationZ'):
                if isinstance(a.get(k), (int, float)):
                    a[k] = a[k] * .2
            for k in ('scale', 'scaleX', 'scaleY'):
                if k in a:
                    a[k] = max(a[k], .8)
            cascade = False
        if anticipate and t > .2:
            self.wind(anticipate, t)
        self.tween(sel, a, b, t, d, e_)
        self._log('arrive', fam, sel, t)
        self.cue(FAMILY_SOUND.get(fam, 'arrive'), t, 'left' if side < 0 else 'right')
        self._smear(sel, a, t, d, e_)
        if cascade and sel.startswith('#') and ' ' not in sel:
            self.cascade(sel, t, lag)
        return fam

    def leave(self, sel, t, family=None, d='quick', side=1, to=None):
        """The exit that mirrors a family; shorter than the entrance and cut on its fastest frame."""
        fam = family or self.family or 'assemble'
        b, e_ = family_to(fam, side)
        b = {**b, **(to or {}), 'duration': dur(d)}
        self.append(f'tl.to("{sel}",{{...{json.dumps(b)},ease:{ease(e_)}}},{max(t, 0):.3f});')
        self._log('leave', fam, sel, t)

    def wind(self, sel, t, k=.94):
        """Anticipation: `sel` gathers itself (a small squash) just before `t`, then springs back."""
        a = max(t - DUR['instant'], 0)
        self.append(f'tl.to("{sel}",{{scale:{k},duration:{DUR["instant"]},ease:{ease("exit")}}},{a:.3f})'
                    f'.to("{sel}",{{scale:1,duration:{DUR["base"]},ease:{ease("settle")}}},{a + DUR["instant"]:.3f});')

    def move(self, sel, t, vars_, d='base', ease_name='travel', anticipate=True):
        """A move of something already on screen: a short wind-up the other way, then the move (with smear)."""
        d = dur(d)
        lead = {k: (-.08 * v) for k, v in vars_.items() if k in ('x', 'y') and isinstance(v, (int, float))}
        if anticipate and lead and t > DUR['instant']:
            self.append(f'tl.to("{sel}",{{...{json.dumps({k: f"+={v:.1f}" if v >= 0 else f"-={-v:.1f}" for k, v in lead.items()})},'
                        f'duration:{DUR["instant"]},ease:{ease("drift")}}},{t - DUR["instant"]:.3f});')
        self.append(f'tl.to("{sel}",{{...{json.dumps(dict(vars_, duration=round(d, 3)))},ease:{ease(ease_name)}}},{max(t, 0):.3f});')
        self._log('move', None, sel, t)
        if self._smear(sel, vars_, t, d, ease_name):  # a fast move whips
            self.cue('whip', t, 'left' if (vars_.get('x') or 0) < 0 else 'right')

    def emphasize(self, sel, t, k=1.18):
        """An accent on something already on screen: a punch up, then it settles back."""
        self.append(f'tl.to("{sel}",{{scale:{k},duration:{DUR["instant"]},ease:{ease("emphasis")}}},{t:.3f})'
                    f'.to("{sel}",{{scale:1,duration:{DUR["base"]},ease:{ease("settle")}}},{t + DUR["instant"]:.3f});')
        self._log('emphasize', None, sel, t)
        self.cue('emphasize', t, lead=.05)

    def reveal(self, sel, t, mask='left', d='slow', ease_name='enter'):
        """A clip-path wipe (left, right, up, down or circle) instead of a fade."""
        start = {'left': 'inset(0% 100% 0% 0%)', 'right': 'inset(0% 0% 0% 100%)', 'up': 'inset(100% 0% 0% 0%)',
                 'down': 'inset(0% 0% 100% 0%)', 'circle': 'circle(0% at 50% 50%)'}[mask]
        end = 'circle(75% at 50% 50%)' if mask == 'circle' else 'inset(0% 0% 0% 0%)'
        if self.first and t < .2:
            start = end
        self.tween(sel, {'clipPath': start}, {'clipPath': end, 'clearProps': 'clipPath'}, t, d, ease_name)
        self._log('reveal', mask, sel, t)
        self.cue('reveal', t)

    def cascade(self, sel, t, lag=3, children=TEXT, d='quick'):
        """Overlap: the children of `sel` trail it by `lag` frames (2–4), each a frame after the other."""
        lag = max(2, min(4, lag)) / FPS
        self.append(f'tl.fromTo("{sel} {children}",{{opacity:0,y:14}},{{opacity:1,y:0,duration:{dur(d)},stagger:{1 / FPS:.3f},'
                    f'ease:{ease("enter")}}},{t + lag:.3f});')
        self._log('cascade', None, sel, t)

    def hold(self, t, d):
        """A deliberate still after a reveal (at most HOLD_MAX s): the idle gate leaves it alone."""
        d = min(float(d), HOLD_MAX)
        if d > 0:
            self.holds.append((round(t, 3), round(d, 3)))
        self._log('hold', None, '', t)

    def idle(self, sel, t, end, act='sweep', drift=None, every=3.2):
        """A living idle from `t` to `end`: an optional slow drift (`drift`: the vars it eases to) plus a small action
        every `every` s that belongs to the object (a light sweeping a card, a needle trembling, a caret blinking, a
        glow breathing). All of it repeats on the timeline: no clock."""
        span = end - t
        if span <= .3:
            return
        if drift:
            self.append(f'tl.to("{sel}",{{...{json.dumps(dict(drift, duration=round(span, 3)))},ease:{ease("drift")}}},{t:.3f});')
        n = int((span - .2) // every)
        if act == 'sweep' and n >= 0 and span > 1.2:
            self.append(f'tl.fromTo("{sel}",{{"--mx-sweep":"-60%"}},{{"--mx-sweep":"160%",duration:.9,ease:{ease("travel")},'
                        f'repeat:{n},repeatDelay:{every - .9:.2f}}},{t + .2:.3f});')
        elif act == 'tremble' and span > .6:
            for k in range(max(n, 0) + 1):
                self.append(f'tl.to("{sel}",{{rotation:"+=1.6",duration:.05,yoyo:true,repeat:3,ease:{ease("linear")}}},{t + .2 + k * every:.3f});')
        elif act == 'blink' and span > .6:
            m = max(int(span / .5) - 1, 0)
            self.append(f'tl.fromTo("{sel}",{{opacity:1}},{{opacity:0,duration:.01,repeat:{m},yoyo:true,repeatDelay:.49,ease:{ease("linear")}}},{t:.3f});')
        elif act == 'breathe' and span > 1.2:
            m = max(int(span / 1.6) - 1, 0)
            self.append(f'tl.to("{sel}",{{scale:1.025,duration:.8,repeat:{m},yoyo:true,ease:{ease("drift")}}},{t:.3f});')
        self._log('idle', act, sel, t)

    def _smear(self, sel, vars_, t, d, ease_name):
        """Blur (and a stretch along the move when the tween does not scale that axis) on the 2–3 fastest frames."""
        if not self.smear or d <= 0:
            return False
        dist, axis = _distance(vars_)
        slope, at = peak(ease_name)
        speed = dist / d * slope
        if speed < SMEAR_SPEED:
            return False
        f = 1 / FPS; t0 = max(t + at * d - f, t)
        px = min(10, round(speed / FPS / 12, 1))
        self.append(f'tl.fromTo("{sel}",{{filter:"blur(0px)"}},{{filter:"blur({px}px)",duration:{f:.3f},immediateRender:false,ease:{ease("linear")}}},{t0:.3f})'
                    f'.to("{sel}",{{filter:"blur(0px)",duration:{2 * f:.3f},clearProps:"filter",ease:{ease("linear")}}},{t0 + f:.3f});')
        k = 'scaleX' if axis == 'x' else 'scaleY' if axis == 'y' else None
        if k and not ({'scale', k} & set(vars_)):
            self.append(f'tl.fromTo("{sel}",{{{k}:1}},{{{k}:1.14,duration:{f:.3f},immediateRender:false,ease:{ease("linear")}}},{t0:.3f})'
                        f'.to("{sel}",{{{k}:1,duration:{2 * f:.3f},ease:{ease("settle")}}},{t0 + f:.3f});')
        self._log('smear', axis, sel, t)
        return True


CSS = """
.card::after{content:"";position:absolute;inset:0;border-radius:inherit;pointer-events:none;background:linear-gradient(105deg,transparent 42%,rgba(255,255,255,.13) 50%,transparent 58%) no-repeat;background-size:250% 100%;background-position:var(--mx-sweep,-60%) 0}
.mx-caret{display:inline-block;width:.5em;height:1em;margin-left:.08em;vertical-align:-.12em;background:currentColor;border-radius:3px}
"""


def caret(id_: str) -> str:
    """A text caret that `js.idle(..., act='blink')` makes blink."""
    return f'<i class="mx-caret" id="{id_}"></i>'


def held(a: float, b: float, holds) -> float:
    """How much of the stretch a..b is a deliberate hold."""
    return sum(max(0.0, min(b, h + d) - max(a, h)) for h, d in holds)
