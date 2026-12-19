"""One continuous camera over a stage, instead of swapping a card per scene (issue #185).

The scenes of a unit stand at coordinates on a stage larger than the frame, each in its own slot (`.stg`, the size
of the frame it is drawn for, with a scale). The camera is a rig of three elements inside `#cam`:

    #cam    the frame: where the subject sits once the camera lands (FRAMES / layouts(): framing presets)
    #lens   in-scene shot sizes: a push to the element that acts on a word, and the pull back after it
    #world  the dolly: translated, scaled and turned so that one slot fills the frame

Between two scenes of the same story the camera *moves* (the move is the transition) and the previous object stays
in view while it does, dimmed and (at `video.camera_quality: full`) out of focus:

    pan    travel to the next slot beside it (a Short's stage is vertical: it pans down and up)
    push   dolly in: the next object is a detail standing inside the previous one
    pull   reveal context: the previous object becomes a corner of the next, larger one
    whip   a fast pan with a directional smear at the cut point
    orbit  a small arc around the object (the world turns on Y while it travels)
    rack   focus shift between two depth layers: the previous one blurs, the next one sharpens

A story change, the brand sting, the teaser and an inset keep a cut (the world does not move). Two scene changes in
a row never use the same move. A shot list (video/shots.json, newsreel/director.py) steers the choice when present:
`camera: push-in` or `size: close` asks for a push, `size: wide` for a pull, an official media shot for a rack, and
a scene may name its move with `"camera": "<move>"` (or `"cut"`).

Shot sizes inside a scene: a scene with two or more `on` marks gets a push of the lens to the element that acts on
one of them. A scene names its targets with `data-shot="<mark index>"` on its key elements (`scenes.box(...,
shot=k)`); without one, the target is the element the scene animates on that word (read from the timeline), and
without that, the whole object.

Depth: the background (`#far`: glows and stars) and a few out-of-focus foreground motes (`#near`) move with the
camera, at a fraction and a multiple of its travel (parallax), instead of a linear drift over the whole video.

Everything is a function of the script and its timeline time: the plan is computed in Python and written as tweens
of the paused timeline (no clock, no randomness at render time).
"""
from __future__ import annotations

import json
import re

from . import motion

MOVES = ('pan', 'push', 'pull', 'whip', 'orbit', 'rack')
# duration range (s) and ease token of each move; the move shortens to fit a short scene, never under its minimum
TIMING = {'pan': ((.8, 1.1), 'travel'), 'push': ((.8, 1.0), 'travel'), 'pull': ((.9, 1.2), 'travel'),
          'whip': ((.3, .4), 'travel'), 'orbit': ((1.0, 1.2), 'travel'), 'rack': ((.6, .8), 'travel')}
ROTATION = ('pan', 'push', 'whip', 'pull', 'rack', 'orbit')  # the order the camera takes moves in when nothing asks
CUT_KINDS = ('brand', 'teaser')  # fixed-length opening shots: hard cuts in and out
OTHER_KINDS = ('cut', 'match', 'morph', 'wipe-by-object', 'chapter', 'inset', 'step')  # transitions.py kinds the camera does not travel
PUSH_K = .42  # a pushed-to detail is this size of the previous object (a pull: the inverse)
LEVELS = (-1, 2)  # how far pushes and pulls may nest (pushes minus pulls) before the camera must go the other way
GAP = 1.12  # a pan lands the next object this many half-widths away: the previous one leaves the frame as it lands
LEAD = .3  # the share of a move that happens before the scene's start (its first frame lands as the move slows)
DIM = .42  # the previous object's opacity while the camera leaves it
LINGER = .45  # s it stays in view, dimmed, after the camera lands
QUALITY = ('full', 'lite')  # lite: the previous object dims without blur (slow machines; no filter on large layers)
BLUR = {'dim': 5, 'rack': 9, 'whip': 10}  # px; blur only ever applies to one scene's slot (capped area)
FAR, NEAR = .06, .32  # parallax: the far layer moves this share of the camera's travel, the near layer this share


# ---------------------------------------------------------------- the plan (pure: tests read it)
def frame_of(s: dict, frames: dict | None, box=(880, 800)) -> tuple[float, float]:
    """The size of the frame a scene is drawn for (its slot's size before scale)."""
    if frames and s.get('layout') in frames:
        c = frames[s['layout']]['cam']
        return float(c['width']), float(c['height'])
    return float(box[0]), float(box[1])


def is_cut(prev: dict, s: dict, enabled: bool = True) -> bool:
    """A scene change the camera does not travel: a story change, the brand sting, the teaser, an inset, an explicit
    `camera: cut`, a change the transition plan gave another kind (newsreel/transitions.py: match, morph,
    wipe-by-object, a hard cut, the chapter card), or the camera turned off (`video.camera: false`)."""
    return (not enabled or bool(s.get('cut')) or prev['type'] in CUT_KINDS or s['type'] in CUT_KINDS
            or s.get('size') == 'insert' or s.get('transition') in OTHER_KINDS or s.get('camera') == 'cut')


def wish(s: dict) -> str | None:
    """The move a scene asks for: its own `camera`, else what the shot list's size and camera say."""
    cam = s.get('camera')
    if cam in MOVES:
        return cam
    if cam == 'push-in' or s.get('size') == 'close':
        return 'push'
    if s.get('size') == 'wide':
        return 'pull'
    if s.get('size') == 'media' or s['type'] in ('photo', 'clip', 'gallery', 'spotlight', 'compare'):
        return 'rack'
    return None


def choose(s: dict, prev: str | None, level: int, k: int, room: float = 9.0) -> str:
    """A move for scene `s`: the one it asks for when allowed, else the next in ROTATION; never the previous one,
    never a push or pull past LEVELS, and only a quick one (whip, rack) between scenes too close for a slow move."""
    def ok(m):
        if m == prev or TIMING[m][0][0] > max(room, .3) + .1:
            return False
        if m == 'push' and level >= LEVELS[1]:
            return False
        if m == 'pull' and level <= LEVELS[0]:
            return False
        return True
    w = wish(s)
    if w and ok(w):
        return w
    for j in range(len(ROTATION)):
        m = ROTATION[(k + j) % len(ROTATION)]
        if ok(m):
            return m
    return 'rack' if prev == 'whip' else 'whip'


def _center(sl):
    return sl['x'] + sl['w'] * sl['k'] / 2, sl['y'] + sl['h'] * sl['k'] / 2


def _place(cx, cy, w, h, k):
    return dict(x=round(cx - w * k / 2, 1), y=round(cy - h * k / 2, 1), w=w, h=h, k=round(k, 5))


def slot_after(P: dict, move: str, w: float, h: float, fmt: str, n: int) -> dict:
    """Where the next object stands on the stage after `move` from slot P. `n` alternates the direction (the camera
    goes back and forth, so the stage stays bounded); a Short's stage is vertical: it pans up and down."""
    cx, cy = _center(P); k = P['k']; sgn = 1 if n % 2 == 0 else -1
    pw, ph = P['w'] * k, P['h'] * k
    if move in ('pan', 'whip', 'orbit'):
        vertical = fmt == 'short' and move == 'pan'
        dist = GAP * (.85 if move == 'orbit' else 1.0)
        if vertical:
            return _place(cx, cy + sgn * dist * (ph + h * k) / 2, w, h, k)
        return _place(cx + sgn * dist * (pw + w * k) / 2, cy, w, h, k)
    if move == 'push':
        k2 = k * PUSH_K
        return _place(cx + sgn * pw * .2, cy + pw * .06, w, h, k2)
    if move == 'pull':
        k2 = k / PUSH_K
        return _place(cx - sgn * w * k2 * .34, cy + h * k2 * .3, w, h, k2)  # the previous object: a top corner
    if move == 'rack':
        k2 = k * .82
        return _place(cx + sgn * pw * .58, cy - ph * .08, w, h, k2)
    raise SystemExit(f'Unknown camera move "{move}": use one of {", ".join(MOVES)}.')


def plan(scenes: list[dict], fmt: str = 'short', frames: dict | None = None, enabled: bool = True) -> list[dict]:
    """The camera of each scene: its slot on the stage and how the camera gets there (`first`, `cut` or a move).
    Writes `_slot` and `_move` on each scene and `transition` (the move's name) on the scenes the camera travels to,
    which the sound and the edit check read. A pure function of the scenes."""
    out, prev_move, level, k, n = [], None, 0, 0, 0
    P = None
    for i, s in enumerate(scenes):
        w, h = frame_of(s, frames)
        if i == 0:
            sl, mv = _place(w / 2, h / 2, w, h, 1.0), 'first'
        elif is_cut(scenes[i - 1], s, enabled):
            sl, mv = dict(P, w=w, h=h), 'cut'
        else:
            nxt = scenes[i + 1]['t'] if i + 1 < len(scenes) else s['t'] + 9
            room = min(s['t'] - scenes[i - 1]['t'], nxt - s['t']) * .6
            mv = choose(s, prev_move, level, k, room); k += 1
            level += 1 if mv == 'push' else -1 if mv == 'pull' else 0
            sl = slot_after(P, mv, w, h, fmt, n); n += 1 if mv not in ('push', 'pull') else 0
            if s.get('transition') in (None, 'move'):  # the transition plan's `move` becomes the camera's move
                s['transition'] = mv
        if mv == 'cut':
            level = 0 if s.get('cut') else level
        s['_slot'], s['_move'] = sl, mv
        prev_move = mv if mv != 'first' else None
        out.append(dict(i=i, t=s['t'], move=mv, slot=sl))
        P = sl
    return out


def view(sl: dict) -> dict:
    """The world transform that frames slot `sl` (origin 0 0): x, y and scale."""
    return dict(x=round(-sl['x'] / sl['k'], 2), y=round(-sl['y'] / sl['k'], 2), scale=round(1 / sl['k'], 5))


def problems(scenes: list[dict]) -> list[str]:
    """The camera rules, as the scene report states them: inside a story at least 60% of scene changes are camera
    moves, two changes in a row never use the same move, and every scene with 2 or more `on` marks gets a push."""
    out = []
    changes = [s for i, s in enumerate(scenes) if i and not s.get('cut') and s.get('transition') not in ('match', 'inset')
               and not (s.get('transition') == 'cut' and not s.get('_move'))]  # a match and a burst's hard cut say something else
    moves = [s for s in changes if s.get('_move') in MOVES]
    if len(changes) >= 3 and len(moves) / len(changes) < .6:
        out.append(f'only {len(moves)} of {len(changes)} scene changes inside a story are camera moves (60% or more)')
    for a, b in zip(scenes[1:], scenes[2:]):
        if a.get('_move') in MOVES and a.get('_move') == b.get('_move'):
            out.append(f'{b["t"]:.2f}s: the same move ({a["_move"]}) twice in a row')
    for s in scenes:
        if len(s.get('marks') or []) >= 2 and s['type'] not in CUT_KINDS and not s.get('_push'):
            out.append(f'{s["t"]:.2f}s: a scene with {len(s["marks"])} actions and no push to a target')
    return out


# ---------------------------------------------------------------- targets
_TAG = re.compile(r'<[a-z]+\b[^>]*\bid="([^"]+)"[^>]*>')
_GEOM = re.compile(r'left:(-?[\d.]+)px;top:(-?[\d.]+)px;width:([\d.]+)px;height:([\d.]+)px')
_SHOT = re.compile(r'\bdata-shot="(\d+)"')
_TWEEN = re.compile(r'tl\.(?:fromTo|to)\("#([A-Za-z0-9_-]+)[^"]*",.*?\},(-?\d+(?:\.\d+)?)\)')


def boxes(html: str) -> dict:
    """The elements of a scene with a box (left, top, width, height in px), by id, with their `data-shot` index."""
    out = {}
    for m in _TAG.finditer(html):
        tag = m.group(0); g = _GEOM.search(tag)
        if not g:
            continue
        sh = _SHOT.search(tag)
        out[m.group(1)] = dict(x=float(g.group(1)), y=float(g.group(2)), w=float(g.group(3)), h=float(g.group(4)),
                               shot=int(sh.group(1)) if sh else None)
    return out


def targets(html: str, code: str, marks: list[float]) -> list[dict | None]:
    """The element each mark acts on: the box declared with `data-shot="<k>"`, else the box the timeline animates on
    that word (the longest box id the tweened selector starts with), else None."""
    bx = boxes(html)
    out = []
    tweens = [(sel, float(t)) for sel, t in _TWEEN.findall(code)]
    for j, m in enumerate(marks):
        hit = next((dict(b, id=i) for i, b in bx.items() if b['shot'] == j), None)
        if hit is None:
            near = [sel for sel, t in tweens if m - .35 <= t <= m + .2]
            for sel in near:
                own = max((i for i in bx if sel.startswith(i)), key=len, default=None)
                if own:
                    hit = dict(bx[own], id=own)
                    break
        out.append(hit)
    return out


# ---------------------------------------------------------------- the rig (writes the timeline)
class Rig:
    """The camera while the stage is written: where the world is, when the lens is busy, what it did (the report)."""

    def __init__(self, fmt='short', quality='full', box=(880, 800)):
        self.fmt, self.quality = fmt, quality if quality in QUALITY else 'full'
        self.on = True  # video.camera: false keeps the card swap (every scene change a cut)
        self.box = box
        self.lens_until = 0.0  # the lens is zoomed in until this time (the next move resets it)
        self.lens_busy: list = []  # (start, end) of each lens push, for accents (rhythm) not to collide
        self.log: list = []
        self.depth = dict(fx=0.0, fy=0.0, fs=1.0, nx=0.0, ny=0.0, ns=1.0)

    def report(self) -> dict:
        return dict(quality=self.quality, moves=[x for x in self.log if x['kind'] in MOVES or x['kind'] == 'cut'],
                    pushes=[x for x in self.log if x['kind'] == 'target'])


def blur_ok(rig: Rig) -> bool:
    return rig.quality == 'full'


def _set(js, sel, vars_, t):
    js.append(f'tl.set("{sel}",{json.dumps(vars_)},{max(t, 0):.3f});')


def _depth(js, rig: Rig, sl: dict, t: float, d: float):
    """Parallax: the far layer and the near motes follow the camera's position on the stage, scaled by its zoom."""
    cx, cy = _center(sl); bx, by = rig.box
    zoom = 1 / sl['k']
    st = dict(fx=-FAR * (cx - bx / 2), fy=-FAR * (cy - by / 2), fs=zoom ** .08,
              nx=-NEAR * (cx - bx / 2), ny=-NEAR * (cy - by / 2), ns=zoom ** .35)
    st = {a: round(v, 2 if a[1] != 's' else 4) for a, v in st.items()}
    if st == rig.depth:
        return
    far = dict(x=st['fx'], y=st['fy'], scale=st['fs'])
    near = dict(x=st['nx'], y=st['ny'], scale=st['ns'])
    if d <= 0:
        _set(js, '#far', far, t); _set(js, '#near', near, t)
    else:
        js.to('#far', far, t, d, 'travel'); js.to('#near', near, t, d, 'travel')
    rig.depth = st


def place(js, rig: Rig, sl: dict, t: float):
    """The camera at slot `sl` from time `t`, without moving (the first scene, a cut)."""
    _set(js, '#world', dict(view(sl), rotationY=0), t)
    if rig.lens_until > t - .5:
        _set(js, '#lens', dict(scale=1, x=0, y=0), t)
        rig.lens_until = 0.0
    _depth(js, rig, sl, t, 0)


def home(js, rig: Rig, sl: dict, t: float, d: float):
    """The camera goes back to slot `sl` over `d` s from `t`, lens and depth layers included: a Short that loops ends
    framed as its frame 0 (the opening's slot), so the replay starts without a jump."""
    js.to('#world', dict(view(sl), rotationY=0), t, d, 'travel')
    js.to('#lens', dict(scale=1, x=0, y=0), t, d, 'travel')
    rig.lens_until = 0.0
    rig.depth = None  # force the depth layers back too
    _depth(js, rig, sl, t, d)
    rig.log.append(dict(kind='home', t=round(t, 3), d=round(d, 3)))


def timing(kind: str, room: float) -> tuple[float, str]:
    """The duration of a move that fits `room` seconds (its range's top when there is room, its minimum at least)."""
    (lo, hi), e = TIMING[kind]
    return round(max(lo, min(hi, room)), 3), e


def move(js, rig: Rig, kind: str, t: float, frm: dict, to: dict, prev_sel: str | None = None,
         next_sel: str | None = None, d: float | None = None, room: float = 2.0, side: int = 1) -> tuple[float, float]:
    """The camera moves from slot `frm` to slot `to` so that the next scene is framed at `t` (LEAD of the move
    happens before `t`). The previous object stays in view, dimmed (and out of focus at full quality), and leaves
    LINGER s after the camera lands. Returns (start, end) of the move. Transitions (#186) call it too."""
    if kind not in MOVES:
        raise SystemExit(f'Unknown camera move "{kind}": use one of {", ".join(MOVES)}.')
    if d is None:
        d, e = timing(kind, room)
    else:
        e = TIMING[kind][1]
    a = max(t - LEAD * d, 0.0); b = a + d
    if rig.lens_until > a - .05:  # a push still zoomed in: the lens comes back with the move
        js.to('#lens', dict(scale=1, x=0, y=0), a, d * .8, 'travel'); rig.lens_until = 0.0
    js.to('#world', view(to), a, d, e)
    if kind == 'orbit':
        turn = 10 * side
        js.append(f'tl.to("#world",{{rotationY:{turn},duration:{d / 2:.3f},ease:{motion.ease("drift")}}},{a:.3f})'
                  f'.to("#world",{{rotationY:0,duration:{d / 2:.3f},ease:{motion.ease("drift")}}},{a + d / 2:.3f});')
        js.append(f'tl.to("#cam",{{perspectiveOrigin:"{50 - 18 * side}% 50%",duration:{d / 2:.3f},ease:{motion.ease("drift")}}},{a:.3f})'
                  f'.to("#cam",{{perspectiveOrigin:"50% 50%",duration:{d / 2:.3f},ease:{motion.ease("drift")}}},{a + d / 2:.3f});')
    blur = blur_ok(rig)
    if prev_sel:  # blur only where the layer stays at most frame-sized on screen (a pushed-past object only dims)
        pblur = blur and kind != 'whip' and frm['k'] / to['k'] <= 1.2  # a whip has its own smear
        dim = dict(opacity=DIM, **({'filter': f'blur({BLUR["rack" if kind == "rack" else "dim"]}px)'} if pblur else {}))
        js.append(f'tl.fromTo("{prev_sel}",{{opacity:1{",filter:" + json.dumps("blur(0px)") if pblur else ""}}},'
                  f'{{...{json.dumps(dict(dim, duration=round(d * .6, 3)))},immediateRender:false,ease:{motion.ease("drift")}}},{a:.3f});')
        stay = 0.0 if frm['k'] / to['k'] > 1.2 else LINGER  # pushed past, it grows over the frame: it goes as the camera lands
        js.append(f'tl.to("{prev_sel}",{{opacity:0,duration:{motion.DUR["quick"]},ease:{motion.ease("exit")}}},{b + stay - (.1 if not stay else 0):.3f});')
        js.append(f'tl.set("{prev_sel}",{{autoAlpha:0{",filter:" + json.dumps("none") if pblur else ""}}},{b + stay + motion.DUR["quick"] + .02:.3f});')
    if next_sel:
        _set(js, next_sel, dict(autoAlpha=1), a)
        if kind == 'rack' and blur:
            js.append(f'tl.fromTo("{next_sel}",{{filter:"blur({BLUR["rack"]}px)"}},{{filter:"blur(0px)",duration:{d:.3f},'
                      f'clearProps:"filter",immediateRender:false,ease:{motion.ease("travel")}}},{a:.3f});')
    if kind == 'whip':  # a directional smear at the cut point: blur and a stretch along the move on its fastest frames
        f = 1 / motion.FPS; mid = a + d / 2 - f
        for sel in (x for x in (prev_sel, next_sel) if x):
            if blur:
                js.append(f'tl.fromTo("{sel}",{{filter:"blur(0px)"}},{{filter:"blur({BLUR["whip"]}px)",duration:{f:.3f},immediateRender:false,ease:{motion.ease("linear")}}},{mid:.3f})'
                          f'.to("{sel}",{{filter:"blur(0px)",duration:{2 * f:.3f},ease:{motion.ease("linear")}}},{mid + f:.3f});')
        js.append(f'tl.fromTo("#world",{{scaleX:{view(to)["scale"]}}},{{scaleX:{view(to)["scale"] * 1.06:.5f},duration:{f:.3f},immediateRender:false,ease:{motion.ease("linear")}}},{mid:.3f})'
                  f'.to("#world",{{scaleX:{view(to)["scale"]},duration:{2 * f:.3f},ease:{motion.ease("linear")}}},{mid + f:.3f});')
    _depth(js, rig, to, a, d)
    rig.log.append(dict(kind=kind, t=round(t, 3), start=round(a, 3), end=round(b, 3)))
    return a, b


def push_to(js, rig: Rig, target: dict | None, t: float, back: float | None, frame=(880, 800)) -> dict:
    """A push of the lens to `target` (a box of the scene, in the scene's own px) on the word at `t`; it pulls back at
    `back` (None: the next camera move brings the lens back). Without a target the push goes to the whole object."""
    W_, H_ = frame
    if target:
        cx, cy, bw, bh = target['x'] + target['w'] / 2, target['y'] + target['h'] / 2, target['w'], target['h']
    else:
        cx, cy, bw, bh = W_ / 2, H_ / 2, W_, H_
    z = max(1.12, min(1.5, .86 * W_ / max(bw, 1), .86 * H_ / max(bh, 1)))
    if not target:
        z = 1.12
    beta = .65
    dx, dy = (1 - beta - z) * (cx - W_ / 2), (1 - beta - z) * (cy - H_ / 2)
    a = max(t - .12, 0)
    js.to('#lens', dict(scale=round(z, 3), x=round(dx, 1), y=round(dy, 1)), a, .5, 'enter')
    end = a + .5
    if back is not None and back > end + .25:
        js.to('#lens', dict(scale=1, x=0, y=0), back, .6, 'settle'); end = back + .6
        rig.lens_until = 0.0
    else:
        rig.lens_until = float('inf')
    rig.lens_busy.append((round(a, 3), round(end if back is not None else a + 1e6, 3)))
    rig.log.append(dict(kind='target', t=round(t, 3), target=(target or {}).get('id'), zoom=round(z, 3)))
    from . import sound
    sound.motion('push', t, cause='camera push')  # silent on purpose (sound.MOTION): the object's own action sounds
    return dict(zoom=z, start=a, end=end)


def accent(js, rig: Rig, t: float, k: float = 1.05) -> bool:
    """A small lens punch on a word (a camera accent), when the lens is not pushed in; for the rhythm (#184) to fill
    a stretch. Returns False (and writes nothing) when a push holds the lens at `t`."""
    if any(a - .2 <= t <= b + .2 for a, b in rig.lens_busy) or t < rig.lens_until < float('inf'):
        return False
    if rig.lens_until == float('inf') and rig.lens_busy and t >= rig.lens_busy[-1][0]:
        return False
    js.append(f'tl.to("#lens",{{scale:{k},duration:{motion.DUR["instant"]},ease:{motion.ease("emphasis")}}},{t:.3f})'
              f'.to("#lens",{{scale:1,duration:{motion.DUR["slow"]},ease:{motion.ease("settle")}}},{t + motion.DUR["instant"]:.3f});')
    rig.lens_busy.append((round(t, 3), round(t + motion.DUR['instant'] + motion.DUR['slow'], 3)))
    rig.log.append(dict(kind='accent', t=round(t, 3)))
    return True


def pick_push(s: dict, tg: list, end: float, next_move_start: float) -> tuple[int, float | None] | None:
    """Which mark of a scene with 2+ marks the lens pushes on, and when it pulls back: the last mark with a target that
    leaves room for the push (else the last mark), pulled back 1.6 s later when the scene goes on that long."""
    ms = s.get('marks') or []
    if len(ms) < 2:
        return None
    order = [j for j in range(len(ms) - 1, -1, -1) if tg[j]] + [j for j in range(len(ms) - 1, -1, -1) if not tg[j]]
    for j in order:
        m = ms[j]
        if m + .45 <= next_move_start:
            back = m + 1.6
            nxt = ms[j + 1] if j + 1 < len(ms) else None
            if nxt is not None and tg[j] and tg[j + 1] is not tg[j]:
                back = min(back, nxt - .3)
            return j, (back if back + .6 <= next_move_start - .05 else None)
    return len(ms) - 1, None


# ---------------------------------------------------------------- page
CSS = """
#lens,#world{position:absolute;left:0;top:0;width:100%;height:100%;transform-origin:50% 50%}
#world{transform-origin:0 0}
.stg{position:absolute;transform-origin:0 0;perspective:1500px}
.stg>.sc{transform-style:flat;perspective:1500px}
#far,#near{position:absolute;inset:0;pointer-events:none}
.mote{position:absolute;border-radius:50%;background:radial-gradient(closest-side,rgba(201,233,255,.22),rgba(201,233,255,.06) 60%,transparent)}
"""


def slot_html(i: int, sl: dict, inner: str) -> str:
    return (f'<div class="stg" id="k{i}" style="left:{sl["x"]:g}px;top:{sl["y"]:g}px;width:{sl["w"]:g}px;height:{sl["h"]:g}px;'
            f'transform:scale({sl["k"]:g})">{inner}</div>')


def motes(rnd, W: int, H: int, n: int = 6) -> str:
    """A few large, soft, out-of-focus motes in front of the stage (the near layer)."""
    out = ''
    for k in range(n):
        s = rnd.randint(90, 220)
        out += (f'<i class="mote" style="left:{rnd.randint(-200, W + 100)}px;top:{rnd.randint(-200, H + 100)}px;'
                f'width:{s}px;height:{s}px;opacity:{rnd.uniform(.35, .8):.2f}"></i>')
    return out


def settings(cfg) -> tuple[bool, str]:
    """(camera on, quality) from the configuration: `video.camera` (default true) and `video.camera_quality`
    (`full`, default; `lite`: the previous object only dims, no blur, for slow machines)."""
    on = cfg('video.camera', True)
    q = cfg('video.camera_quality', 'full') or 'full'
    if q not in QUALITY:
        raise SystemExit(f'video.camera_quality must be one of {", ".join(QUALITY)}, not "{q}".')
    return on is not False, q


def share_of_moves(scenes: list[dict]) -> float:
    """The share of scene changes inside a story that are camera moves (the scene report's `camera.move_share`)."""
    ch = [s for i, s in enumerate(scenes) if i and not s.get('cut')]
    return round(sum(s.get('_move') in MOVES for s in ch) / len(ch), 3) if ch else 0.0

