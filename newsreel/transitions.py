"""Cuts with meaning: how one scene becomes the next.

Before this module every scene change was the same fly-out and fly-in with the same whoosh, and a story change was an
anonymous gradient sweep. Now each change gets a kind chosen for what it says, planned once for the whole edition
(`plan`, also `scenes.plan_transitions`) and drawn by the stage (`enter`, `leave`, `chapter`, `match`):

  cut             a hard cut, no animation and no whoosh; hard cuts come in bursts, where the shots are short
                  (on the music's beat when there is a beat grid: sound.snap_cuts)
  move            the camera travels from one scene to the next (newsreel/camera.py picks the move; with the
                  camera off, the motion language's `move`)
  match           a shared element: the number, icon, media or subject both scenes show stays alive and travels into
                  its place in the next scene (the two rects are computed here, in Python, from the scene HTML)
  morph           shape to shape: the outgoing scene closes into a rounded shape the next one opens from
  wipe-by-object  the outgoing object's own motion covers the frame and uncovers the next scene behind it
  chapter         a story change: a 0.8-1.2 s full-frame card that names the next story ("2 of 3" and its label) in
                  the story's accent colour, with its own sound
  inset           a small card over the shot before it (a shot list's `insert` size, newsreel/director.py)
  step            a diagram's next step (newsreel/scenes_diagram.py): the same plate goes on, only what changes moves

Rules (checked by `problems`, written to the scene report and measured again by nr check-edit):
  - a story change is always a `chapter`; two adjacent scenes that share a tagged element get `match`;
  - no kind three times in a row, and no kind on more than CAP (40 %) of an edition's transitions;
  - the next scene enters in the direction the outgoing one leaves (direction continuity).

Shared elements are tagged in the HTML with `data-el` ("number:1306", "icon:simple-icons:whatsapp",
"media:photo.jpg", "subject:openai"): `scenes.ico` tags its icons, `tag_html` tags numbers and media, and a hero card's
`data-subject` (the shot list) counts as "subject:<id>". `tags` reads the same things from a scene's fields, so the plan
needs no HTML.

Camera (newsreel/camera.py, #185): with `video.camera` on, `camera.plan` turns each `move` into one of its moves (pan,
push, pull, whip, orbit, rack: the scene's `transition` becomes that name) and the stage draws it with `camera.move`;
the other kinds are cuts for the camera (the world does not move). With the camera off, a `move` pans both scenes
with the motion language's `js.move`.

Everything is a function of timeline time; eases are motion.py tokens.
"""
from __future__ import annotations

import json
import re
from html import escape
from html.parser import HTMLParser

from . import motion

KINDS = ('cut', 'move', 'match', 'morph', 'wipe-by-object', 'chapter')
EXTRA = ('inset', 'step')  # an inset when the shot list asks for it, a diagram's next step (scenes_diagram.link): never chosen by the plan
CAP = .4  # no kind on more than this share of an edition's transitions
RUN = 2  # at most this many of one kind in a row
BURST_SHOT = 2.2  # s: a shot this short (or the one before it) is in a burst, where hard cuts belong
ROTATION = ('move', 'morph', 'wipe-by-object', 'cut')  # the order free changes take turns in
MOVE_WEIGHT = 3  # with the camera on, a move counts a third in the rotation (the camera varies the move itself)
NEUTRAL_ICONS = {'lucide:sparkles', 'lucide:star', 'lucide:circle', 'lucide:circle-dot', 'lucide:check', 'lucide:x',
                 'lucide:plus', 'lucide:minus', 'lucide:arrow-right', 'lucide:arrow-left', 'lucide:layers'}
MAGNITUDE = {'k', 'm', 'bn', 'b', 'thousand', 'million', 'millions', 'billion', 'billions', 'trillion', 'mil', 'milhao', 'milhão',
             'milhoes', 'milhões', 'bilhao', 'bilhão', 'bilhoes', 'bilhões', 'millon', 'millón', 'millones', 'mille', 'milliard',
             'milliards', 'tausend', 'millionen', 'milliarde', 'milliarden', 'mila', 'milione', 'milioni', 'miliardo', 'miliardi'}
PRIORITY = ('subject', 'media', 'number', 'icon')
ACCENTS = ('#55CEED', '#FF7AD9', '#F2C66D', '#83DAB2')  # the story's accent, in the reference palette (scenes.recolor swaps it)
SHORT_CAM = dict(left=70, top=400, width=880, height=800, scale=1)  # the Short's #cam (scenes.LAYOUT)
CHAPTER = (.42, .64)  # the chapter card: s before the story's first frame, s after it (1.06 s in all)


# ---------------------------------------------------------------- tags: what two scenes can share
def _number_key(v) -> str | None:
    from .scenes import number
    if v is None or isinstance(v, (dict, list)):
        return None
    v = str(v)
    if len(re.findall(r'\d[\d.,]*', v)) != 1:
        return None  # a range or no number
    n = number(v)
    if not n:
        return None
    val, _pre, suf, _dec, _dots = n
    words = re.findall(r'[^\W\d_]+', suf.lower())
    mag = words[0] if words and words[0] in MAGNITUDE else ''
    pct = '%' if '%' in suf else ''
    if not (mag or pct) and abs(val) < 10 and float(val).is_integer():
        return None  # a single digit (2 items, 3 steps) is a coincidence, not a shared fact
    return f'number:{val:g}{pct}{mag}'


def _safe(s: str) -> str:
    return re.sub(r'[^a-zA-Z0-9:._-]+', '-', s)[:80]


def tags(scene: dict) -> dict:
    """The elements a scene shows that another scene could share: {tag: what it shows} (a number's text, an icon's
    name, a media path, a subject's id)."""
    out: dict = {}
    if scene.get('subject') and scene.get('type') == 'hero':
        out[f'subject:{_safe(str(scene["subject"]))}'] = str(scene.get('name') or scene['subject'])
    media = [scene.get(k) for k in ('src', 'image', 'video')] + list(scene.get('srcs') or scene.get('images') or [])
    for m in media:
        if isinstance(m, str) and m:
            out.setdefault(f'media:{_safe(m.rsplit("/", 1)[-1])}', m)
    vals = [scene.get(k) for k in ('to', 'value', 'pct')]
    for k in ('then', 'before', 'after', 'left', 'right'):
        if isinstance(scene.get(k), dict):
            vals.append(scene[k].get('value'))
    vals += [i.get('value') for i in scene.get('items') or [] if isinstance(i, dict)]
    for v in vals:
        key = _number_key(v)
        if key:
            out.setdefault(key, str(v))
    icons = [scene.get('icon')] + [i.get('icon') for i in scene.get('items') or [] if isinstance(i, dict)]
    icons += [scene[k].get('icon') for k in ('left', 'right') if isinstance(scene.get(k), dict)]
    for ic in icons:
        if isinstance(ic, str) and ':' in ic and ic not in NEUTRAL_ICONS:
            out.setdefault(f'icon:{_safe(ic)}', ic)
    return out


def shared(a: dict, b: dict) -> str | None:
    """The element two adjacent scenes share, the strongest first (subject, media, number, icon); None if nothing."""
    common = [k for k in tags(a) if k in tags(b)]
    for p in PRIORITY:
        for k in common:
            if k.startswith(p + ':'):
                return k
    return None


# ---------------------------------------------------------------- the plan
def _length(scenes, i, speech=None):
    end = scenes[i + 1]['t'] if i + 1 < len(scenes) else (speech if speech is not None else scenes[i]['t'] + 99)
    return end - scenes[i]['t']


def cap_of(n: int) -> int:
    """How many transitions one kind may take in an edition of `n` transitions."""
    return max(1, int(CAP * n + 1e-9))


def plan(scenes: list, fmt: str = 'episode', speech: float | None = None, camera: bool = False) -> list:
    """A transition kind for each scene change, written to each scene from the 2nd on as `transition` (and the shared
    tag as `_match`). Returns the kinds in order. A story change is a `chapter`; adjacent scenes that share an element
    get `match`; short shots (a burst) get hard cuts; the rest take turns. No kind three times in a row, none on more
    than CAP of the transitions. `camera`: the camera is on (newsreel/camera.py), so a `move` is one of six camera moves
    that never repeat back to back: it is exempt from the cap and the run rule and counts a third in the rotation,
    which leaves most free changes to the camera and the rest to morph and wipe-by-object."""
    n = len(scenes) - 1
    if n <= 0:
        return []
    cap = cap_of(n)
    kinds: list = []
    count: dict = {}

    def ok(k):
        if camera and k == 'move':
            return True
        run = len(kinds) >= RUN and all(x == k for x in kinds[-RUN:])
        return not run and (count.get(k, 0) < cap or k in ('chapter',) + EXTRA)

    for i in range(1, n + 1):
        s, prev = scenes[i], scenes[i - 1]
        s.pop('_match', None)
        asked = s.get('_asked', s.get('transition'))
        s['_asked'] = asked
        tag = shared(prev, s)
        burst = min(_length(scenes, i, speech), _length(scenes, i - 1, speech)) <= BURST_SHOT
        if s.get('_continues'):  # a diagram's next step: the same plate goes on (scenes_diagram.link)
            want = ['step']
        elif s.get('cut'):
            want = ['chapter']
        elif s.get('size') == 'insert' or asked == 'inset':
            want = ['inset']
        else:
            want = [asked] if asked in KINDS and asked != 'chapter' else []
            if tag:
                want += ['match', 'morph']
            # free changes: hard cuts inside a burst, else the least used kind, in a fixed rotation
            free = sorted(ROTATION, key=lambda k: (count.get(k, 0) / (MOVE_WEIGHT if camera and k == 'move' else 1),
                                                   (ROTATION.index(k) - i) % len(ROTATION)))
            if burst:
                free = ['cut'] + [k for k in free if k != 'cut']
            else:
                free = [k for k in free if k != 'cut'] + ['cut']
            want += free + ['match'] * bool(tag)
        k = next((x for x in want if ok(x)), want[0])
        if k == 'match':
            s['_match'] = tag
        s['transition'] = k
        kinds.append(k)
        count[k] = count.get(k, 0) + 1
    scenes[0].pop('transition', None)
    return kinds


def problems(scenes: list) -> list:
    """What breaks the transition rules: a kind on more than CAP of the transitions, a kind three times in a row, a
    story change that is not a chapter."""
    ks = [s.get('transition') for s in scenes[1:]]
    if not ks:
        return []
    out = []
    cap = cap_of(len(ks))
    forced = sum(1 for s in scenes[1:] if s.get('cut'))
    for k in dict.fromkeys(ks):
        if ks.count(k) > cap and k != 'step' and not (k == 'chapter' and ks.count(k) <= forced):
            out.append(f'transition "{k}" on {ks.count(k)} of {len(ks)} scene changes (at most {cap})')
    for i in range(len(ks) - RUN):
        if ks[i] == ks[i + 1] == ks[i + 2] and ks[i] not in ('chapter', 'step'):  # a diagram's steps run on
            out.append(f'transition "{ks[i]}" three times in a row from scene {i + 1}')
    out += [f'story change at {s["t"]:.2f}s is a "{s.get("transition")}", not a chapter' for s in scenes[1:]
            if s.get('cut') and s.get('transition') != 'chapter']
    return out


def report(scenes: list) -> dict:
    """The scene report's `transitions`: the kind of every scene change, the shares, and what breaks the rules."""
    ks = [s.get('transition') for s in scenes[1:]]
    return {'kinds': [{'t': round(s['t'], 3), 'kind': s.get('transition'), 'direction': s.get('_dir'),
                       **({'shared': s['_match']} if s.get('_match') else {}),
                       **({'story': s['_chapter'].get('n')} if s.get('_chapter') else {})} for s in scenes[1:]],
            'shares': {k: round(ks.count(k) / len(ks), 3) for k in sorted(set(ks), key=str)} if ks else {},
            'problems': problems(scenes)}


def sound_entries(scenes: list) -> list:
    """sound-log.json entries naming each scene change's kind (`kind: "transition"`; `sound` stays null: the effect a
    kind plays, if any, has its own `sfx` entry)."""
    from .sound import TRANSITION
    out = []
    for i, s in enumerate(scenes[1:], 1):
        k = s.get('transition') or ('chapter' if s.get('cut') else 'push')
        m = TRANSITION.get(k)
        out.append({'at': round(s['t'], 3), 'kind': 'transition', 'transition': k, 'sound': None, 'scene': f's{i}',
                    'sfx': m[0] if m else None, **({'shared': s['_match']} if s.get('_match') else {})})
    return out


# ---------------------------------------------------------------- direction continuity
def _cam(scene: dict, fmt: str) -> dict:
    from .scenes import FRAMES
    if fmt == 'episode' and scene.get('layout') in FRAMES:
        return FRAMES[scene['layout']]['cam']
    return SHORT_CAM


def directions(scenes: list, fmt: str = 'episode') -> None:
    """The horizontal direction of each change (-1 leftwards, 1 rightwards) as `_dir`: where the object moves to when
    the layout moves; else the way the outgoing scene leaves (a slide exits to the left); else the direction before
    (continuity). The next scene enters moving the same way."""
    cur = -1
    for i in range(1, len(scenes)):
        a, b = _cam(scenes[i - 1], fmt), _cam(scenes[i], fmt)
        ca, cb = a['left'] + a['width'] / 2, b['left'] + b['width'] / 2
        if abs(cb - ca) > 40:
            cur = 1 if cb > ca else -1
        elif scenes[i - 1].get('_family') == 'slide-from-edge':
            cur = -1
        scenes[i]['_dir'] = cur


# ---------------------------------------------------------------- the HTML: tags and rects
_NUM = re.compile(r'<div class="t ([^"]*\bnum\b[^"]*)"([^>]*)>([^<]+)</div>')
_MEDIA = re.compile(r'<(img|video) class="(pim|dmed)\b([^"]*)"([^>]*?)\bsrc="([^"]+)"')


def tag_html(html: str) -> str:
    """Add `data-el` to a scene's numbers and media (icons are tagged by scenes.ico) so a match can find them."""
    def num(m):
        key = _number_key(m.group(3))
        if not key or 'data-el=' in m.group(2):
            return m.group(0)
        return f'<div class="t {m.group(1)}" data-el="{key}"{m.group(2)}>{m.group(3)}</div>'

    def med(m):
        if 'data-el=' in m.group(4):
            return m.group(0)
        return (f'<{m.group(1)} class="{m.group(2)}{m.group(3)}" data-el="media:{_safe(m.group(5).rsplit("/", 1)[-1])}"'
                f'{m.group(4)}src="{m.group(5)}"')
    return _MEDIA.sub(med, _NUM.sub(num, html))


def _px(style: str, key: str):
    m = re.search(rf'(?:^|;)\s*{key}\s*:\s*(-?[\d.]+)px', style or '')
    return float(m.group(1)) if m else None


class _Finder(HTMLParser):
    """The first element carrying a tag, with its rect in the scene's stage (the absolute offsets of its ancestors)."""
    VOID = {'img', 'br', 'hr', 'input', 'source', 'meta', 'link', 'path', 'rect', 'circle', 'line', 'polyline', 'polygon', 'ellipse', 'use', 'stop'}

    def __init__(self, tag):
        super().__init__(convert_charrefs=True)
        self.tag, self.stack, self.hit, self.size = tag, [], None, None

    def handle_starttag(self, name, attrs):
        a = dict(attrs); st = a.get('style') or ''
        x, y, w, h = _px(st, 'left'), _px(st, 'top'), _px(st, 'width'), _px(st, 'height')
        px, py = (self.stack[-1][0], self.stack[-1][1]) if self.stack else (0.0, 0.0)
        box = self.stack[-1][2] if self.stack else None
        ox, oy = px + (x or 0), py + (y or 0)
        if x is not None and y is not None and w and h:
            box = (ox, oy, w, h)
        mine = a.get('data-el') == self.tag or (a.get('data-subject') and self.tag == f'subject:{_safe(a["data-subject"])}')
        if mine and self.hit is None:
            rect = a.get('data-rect')
            if rect:
                bx, by, bw, bh = (float(v) for v in rect.split(','))
                self.hit = (bx, by, bw, bh)
            elif box and box[:2] == (ox, oy) and x is not None:
                self.hit = box
            else:
                fs = _px(st, 'font-size')
                b = box or (0.0, 0.0, 880.0, 800.0)
                cw = w or (b[2] * .8 if fs else b[2]); ch = h or (fs * 1.25 if fs else b[3])
                self.hit = (b[0] + (b[2] - cw) / 2, b[1] + (b[3] - ch) / 2, cw, ch)
            col = re.search(r'(?:^|;)\s*color\s*:\s*([^;]+)', st)
            self.size = dict(font=_px(st, 'font-size'), color=col.group(1).strip() if col else None, el=name)
        if name not in self.VOID:
            self.stack.append((ox, oy, box))

    def handle_endtag(self, name):
        if name not in self.VOID and self.stack:
            self.stack.pop()


def locate(html: str, tag: str):
    """(x, y, w, h) of the tagged element in the scene's stage and what it looks like, or (None, None)."""
    f = _Finder(tag)
    try:
        f.feed(html); f.close()
    except Exception:  # noqa: BLE001 - a scene's HTML that the parser cannot read: the ghost takes the stage centre
        return None, None
    return f.hit, f.size


def to_frame(rect, scene: dict, fmt: str):
    """A stage rect in frame pixels: the scene's camera frame (episode layout) or the Short's stage."""
    cam = _cam(scene, fmt)
    k = cam.get('scale', 1)
    x, y, w, h = rect
    cx = cam['left'] + cam['width'] / 2 + (x + w / 2 - cam['width'] / 2) * k
    cy = cam['top'] + (y + h / 2) * k  # the episode camera scales from its top centre
    return cx, cy, w * k, h * k


# ---------------------------------------------------------------- the stage
def _camera_move(js, out_sel, in_sel, t, direction, d):
    try:
        from . import camera  # issue #185: the camera, when it is there, draws the move
    except ImportError:
        camera = None
    fn = getattr(camera, 'transition', None) if camera else None
    if fn and fn(js, out_sel, in_sel, t, direction, d):
        return 'camera'
    dx = 1100 * direction
    js.move(out_sel, t - d / 2, dict(x=dx), d, 'travel', anticipate=False)
    js.tween(in_sel, dict(x=-dx), dict(x=0), t - d / 2, d, 'travel')
    return 'motion'


def leave(js, scene: dict, sid: str, hid: str, end: float, nxt: dict) -> None:
    """The outgoing scene's exit, in the way the next transition asks for."""
    kind, d = nxt.get('transition') or 'move', nxt.get('_dir', -1)
    fam = scene.get('_family')
    if kind == 'cut':
        js.append(f'tl.set("{sid}",{{autoAlpha:0}},{end:.3f});tl.set("{hid}",{{autoAlpha:0}},{end - .01:.3f});')
        return
    if kind == 'move':
        js._log('leave', fam, sid, end - .28)  # the camera move itself is drawn with the incoming scene (enter)
    elif kind == 'morph':
        js.tween(sid, {'clipPath': 'inset(0% 0% 0% 0% round 0px)'}, {'clipPath': 'inset(36% 34% 36% 34% round 420px)', 'scale': .9}, end - .3, .3, 'exit')
        js._log('leave', fam, sid, end - .3)
    elif kind == 'wipe-by-object':
        js.append(f'tl.to("{sid}",{{...{json.dumps(dict(scale=2.7, x=380 * d, z=260, duration=.34))},ease:{motion.ease("exit")}}},{end - .3:.3f});'
                  f'tl.to("{sid}",{{opacity:0,duration:.12,ease:{motion.ease("linear")}}},{end + .02:.3f});')
        js._log('leave', fam, sid, end - .3)
    else:  # match, chapter, inset: the family's exit, leaving the way the cut goes
        side = -d if fam == 'slide-from-edge' else 1
        to = {} if fam == 'slide-from-edge' else {'x': 160 * d}
        js.leave(sid, end - .24, fam, .26, side=side, to=to)
    js.append(f'tl.set("{sid}",{{autoAlpha:0}},{end + .03:.3f});tl.set("{hid}",{{autoAlpha:0}},{end - .01:.3f});')


def enter(js, scene: dict, sid: str, t: float) -> None:
    """The incoming scene's entrance for its transition (the scene's own objects still arrive on their words)."""
    kind, d = scene.get('transition') or 'move', scene.get('_dir', -1)
    if kind == 'cut':
        return
    if kind == 'move':
        scene['_camera'] = _camera_move(js, scene['_prev_sid'], sid, t, d, .56)
        return
    if kind == 'morph':
        js.tween(sid, {'clipPath': 'inset(36% 34% 36% 34% round 420px)', 'scale': .9},
                 {'clipPath': 'inset(0% 0% 0% 0% round 0px)', 'scale': 1, 'clearProps': 'clipPath'}, t, .45, 'settle')
        return
    if kind == 'wipe-by-object':  # the object left uncovering the frame behind it, from the side it left
        js.reveal(sid, t - .2, 'right' if d < 0 else 'left', .42, 'exit')
        return
    js.f(sid, dict(z=420, rotationX=-9, x=-220 * d, opacity=0), dict(z=0, rotationX=0, x=0, opacity=1), t - .02, 'base')
    js.append(f'tl.fromTo("#disc",{{scale:.94}},{{scale:1,duration:{motion.DUR["base"]},ease:{motion.ease("enter")}}},{t});')


def match(js, i: int, prev: dict, cur: dict, prev_html: str, cur_html: str, fmt: str) -> str:
    """The shared element travels from its place in the outgoing scene to its place in the next one: a frame-level
    ghost carries it while both real copies are hidden. Returns the ghost's HTML."""
    tag = cur.get('_match')
    if not tag:
        return ''
    t = cur['t']; t0, land = t - .28, t + .36
    ra, la = locate(prev_html, tag)
    rb, lb = locate(cur_html, tag)
    ra = ra or (290.0, 250.0, 300.0, 300.0)
    rb = rb or (290.0, 250.0, 300.0, 300.0)
    ax, ay, aw, ah = to_frame(ra, prev, fmt)
    bx, by, bw, bh = to_frame(rb, cur, fmt)
    show = tags(prev).get(tag) or tags(cur).get(tag) or ''
    la, lb = la or {}, lb or {}
    kind = tag.split(':', 1)[0]
    if kind == 'number':
        fs = la.get('font') or max(ah * .7, 40)
        inner = f'<div class="t num" style="font-size:{fs:g}px">{escape(show)}</div>'
    elif kind == 'icon':
        from .scenes import ico
        inner = ico(show, int(min(aw, ah)), 'currentColor')
    elif kind == 'media':
        inner = f'<img src="{escape(show)}" style="width:100%;height:100%;object-fit:contain;border-radius:28px">'
    else:
        inner = f'<div class="t" style="font-size:{max(min(ah * .3, 90), 36):.0f}px">{escape(show)}</div>'
    ca = la.get('color') or '#F7F8FC'; cb = lb.get('color') or ca
    gid = f'tx{i}'
    if kind == 'number':  # it holds in place while the real number counts up under it: the viewer sees one number, never a reset
        land = t + 1.05
    k = max(min(bw / max(aw, 1), bh / max(ah, 1)), .2)
    if kind == 'number' and la.get('font') and lb.get('font'):
        k = lb['font'] / la['font'] * _cam(cur, fmt).get('scale', 1) / _cam(prev, fmt).get('scale', 1)
    html = (f'<div class="tx" id="{gid}" style="left:{ax - aw / 2:.0f}px;top:{ay - ah / 2:.0f}px;width:{aw:.0f}px;height:{ah:.0f}px;'
            f'color:{ca}">{inner}</div>')
    sel_a = f"#s{i - 1} [data-el='{tag}']" if kind != 'subject' else f'#s{i - 1} [data-subject]'
    sel_b = f"#s{i} [data-el='{tag}']" if kind != 'subject' else f'#s{i} [data-subject]'
    js.append(f'tl.set("{sel_a}",{{visibility:"hidden"}},{t0:.3f});tl.set("#{gid}",{{autoAlpha:1}},{t0:.3f});'
              f'tl.set("{sel_b}",{{visibility:"hidden"}},{t - .02:.3f});')
    js.tween(f'#{gid}', dict(x=0, y=0, scale=1, color=ca), dict(x=round(bx - ax), y=round(by - ay), scale=round(k, 3), color=cb), t0, .64, 'travel')
    js.append(f'tl.set("{sel_b}",{{visibility:"visible"}},{land:.3f});'
              f'tl.to("#{gid}",{{opacity:0,duration:{motion.DUR["instant"]},ease:{motion.ease("linear")}}},{land:.3f});'
              f'tl.set("#{gid}",{{autoAlpha:0}},{land + motion.DUR["instant"]:.3f});')
    js._log('match', tag, f'#{gid}', t0)
    js.cue('reveal', t0)  # silent unless it lands on an action word
    return html


def label_of(story: dict | None, fallback: str = '') -> str:
    """A story's 2-4 word label on its chapter card: its `label` (or `chapter`), else the first words of its title."""
    story = story or {}
    lab = str(story.get('label') or story.get('chapter') or '').strip()
    if lab:
        return lab
    words = str(story.get('title') or fallback or '').replace('*', '').split()
    out = words[:4]
    while len(out) > 2 and re.fullmatch(r'[^\w]*\w{1,3}[^\w]*', out[-1]):  # never end on a short connector word ("of", "da")
        out.pop()
    return ' '.join(out).rstrip(' ,;:.-–—')


def chapter(js, i: int, scene: dict, W: int, H: int, fmt: str) -> str:
    """The story-change card: "n of total" and the story's label on its accent colour, in and out across the cut in
    the direction of the edit; sets the story's accent (`--story` on #root). Returns its HTML."""
    from . import i18n
    from .scenes import INK, size
    ch = scene.get('_chapter') or {}
    n, total = ch.get('n') or 2, ch.get('total') or max(ch.get('n') or 2, 2)
    acc = ACCENTS[(n - 1) % len(ACCENTS)]
    idx = i18n.label('story_of', n=n, total=total)
    lab = ch.get('label') or ''
    t, d = scene['t'], scene.get('_dir', -1)
    a, b = t - CHAPTER[0], t + CHAPTER[1]
    cid = f'chap{i}'
    wide = W * (.78 if fmt == 'episode' else .84)
    big = size(lab, wide, 150 if fmt == 'episode' else 120, 56)
    align = 'flex-start' if fmt == 'episode' else 'center'
    html = (f'<div class="chap" id="{cid}" style="align-items:{align};--acc:{acc}">'
            f'<div class="chn t num" style="font-size:{int(H * .055)}px;color:{acc}">{escape(idx)}</div>'
            f'<i class="chb" style="background:{acc}"></i>'
            f'<div class="chl t" style="font-size:{big}px;color:{INK}">{escape(lab)}</div></div>')
    shut = 'inset(0% 0% 0% 100%)' if d < 0 else 'inset(0% 100% 0% 0%)'  # it comes in from the side the edit moves from
    gone = 'inset(0% 100% 0% 0%)' if d < 0 else 'inset(0% 0% 0% 100%)'
    js.append(f'tl.set("#{cid}",{{autoAlpha:1}},{a:.3f});tl.set("#root",{{"--story":"{acc}"}},{t:.3f});')
    js.tween(f'#{cid}', {'clipPath': shut}, {'clipPath': 'inset(0% 0% 0% 0%)'}, a, .3, 'enter')
    js.tween(f'#{cid} .chb', {'scaleX': 0}, {'scaleX': 1}, a + .12, .34, 'settle')
    js.append(f'tl.fromTo("#{cid} .chn, #{cid} .chl",{{opacity:0,x:{-60 * d}}},{{opacity:1,x:0,duration:{motion.DUR["quick"]},'
              f'stagger:.07,ease:{motion.ease("enter")}}},{a + .12:.3f});')
    js.append(f'tl.to("#{cid}",{{clipPath:"{gone}",duration:.28,ease:{motion.ease("exit")}}},{b - .28:.3f});'
              f'tl.set("#{cid}",{{autoAlpha:0}},{b:.3f});')
    js._log('chapter', n, f'#{cid}', a)
    return html


CSS = """
.tx{position:absolute;z-index:6;visibility:hidden;opacity:0;display:flex;align-items:center;justify-content:center;pointer-events:none}
.tx .ic svg{width:100%;height:100%}
.chap{position:absolute;inset:0;z-index:8;visibility:hidden;display:flex;flex-direction:column;justify-content:center;gap:28px;padding:0 8%;
background:radial-gradient(120% 90% at 20% 50%,#1B2A86 0%,#0C1240 55%,#070B24 100%)}
.chap .chb{display:block;width:180px;height:12px;border-radius:6px;transform-origin:0 50%}
"""
