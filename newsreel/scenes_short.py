"""The Short edited for the feed (issue #181): a vertical-native layout inside the platforms' safe areas, vertical
arrangements of the scene kinds that stand in a row in the episode, official media full-bleed, a loop ending instead
of the end card, and an optional progress cue.

Layout. `BOX` is where every element of the Short stands (pixels of the 1080x1920 frame); none of it overlaps the
platforms' masks (`master.SAFE_AREAS`, one table for the layout, the captions and the check; a test keeps them apart). The
object area (`cam`, with the band above it where kinetic puts a label title: `stage`) takes the safe width left of the
button column and about 60% of the safe height; the headline sits above it, the follow line and the captions (the box
of kinetic.CAPTION_SHORT, #187) below it. `layout_css()` writes it for scenes.LAYOUT['short'].

Vertical kinds. In the Short, `variant(s)` swaps the kinds whose objects stand side by side (towers, phones, split,
versus, timeline, price) for a stacked arrangement of the same objects, actions and entrance family, and shows an
official photo or clip full-bleed with a subject-aware crop (vision.object_position on the face the visual pack found,
else the centre). A photo with a depth or cutout look keeps its staged card.

Ending. `ending_style(unit)` is `loop` by default: no end card; the follow line shows as an overlay during the last
sentence, and after the last word the opening shot comes back (a copy of the first scene in its frame-0 state, the
headline of the first scene, the first source line) so the last frame matches frame 0 and the replay is seamless.
The video ends on a strong beat of the music (sound.loop_end), whose last chord is the intro's. `shorts.end_card:
true` (or `ending.style: end_card` in the Short, the control of experiment `short-loop-vs-end-card`) restores the
2.6 s card. The length check counts the spoken content plus that tail (`tail_least`).

Progress cue. Off by default (`shorts.progress_cue`, or `progress_cue.style: on|off` in the Short: experiment
`short-progress-cue`). On: a thin bar at the top safe edge that fills with the speech, or step segments when
`progress_cue.steps` names the turns that open each step of a numbered structure ("3 steps").

Variety. `opening_of(scenes, sound_log)` is the first shot's composition and the sounds of the first second; the
scene report records it and checks.short_variety compares it with the day's other Shorts.
"""
from __future__ import annotations

import json
import math
import re
from html import escape

from . import i18n, kinetic, vision
from .motion import enters
from .scenes import BH, BW, CYAN, GOLD, INK, MINT, PINK, SOFT, TONE, box, fit, ico, mk, number, size, txt

W, H = 1080, 1920
C4 = (CYAN, PINK, GOLD, MINT)
# x, y, width, height in frame pixels. The masks (master.safe_union(): YouTube Shorts, TikTok and Reels together) are
# the top 0-86, the bottom 1594-1920 and the button column x 929-1080 between y 864 and 1594. The caption box is the
# kinetic captions' (kinetic.CAPTION_SHORT); `stage` is the object area with the band above it where a scene's title
# stands when it is not beside it (kinetic's label variant).
_C = kinetic.CAPTION_SHORT
BOX = {
    'progress': (56, 96, 968, 8),
    'logo': (56, 116, 420, 56),
    'src': (56, 182, 968, 34),
    'hd': (56, 228, 968, 190),
    'cam': (40, 440, BW, BH),
    'stage': (40, 348, BW, BH + 92),
    'follow': (80, 1340, 840, 84),
    'cap': (_C['left'], _C['top'], _C['width'], 96),
}
LOOP_LEAST, LOOP_PLAIN = .5, .8  # s after the last word: the shortest loop tail, and the tail without a beat grid
FOLLOW_LEAST = 1.6  # s: the follow line stays at least this long, even over a short last sentence


def layout_css() -> str:
    """The Short's page layout (scenes.LAYOUT['short']['css']) from BOX."""
    (px, py, pw, ph), (lx, ly, _, lh), (sx, sy, sw, _), (hx, hy, hw, _) = BOX['progress'], BOX['logo'], BOX['src'], BOX['hd']
    (cx, cy, cw, chh), (fx, fy, fw, fh) = BOX['cam'], BOX['follow']
    return f"""
#cam{{position:absolute;left:{cx}px;top:{cy}px;width:{cw}px;height:{chh}px;perspective:1500px}}
.hd{{left:{hx}px;width:{hw}px;top:{hy}px;font-size:80px;text-align:center;text-shadow:0 6px 24px rgba(2,4,24,.55)}}
.logo{{position:absolute;z-index:3;left:{lx}px;top:{ly}px;height:{lh}px}}.src{{position:absolute;z-index:3;left:{sx}px;top:{sy}px;width:{sw}px;font-size:27px;font-weight:650;color:#AEBBE0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;visibility:hidden;opacity:0}}
#disc{{position:absolute;left:-90px;top:{cy + 640}px;width:1200px;height:330px;border-radius:50%;background:radial-gradient(closest-side,rgba(85,206,237,.28),rgba(85,206,237,.05) 70%,transparent)}}
#disc i{{position:absolute;inset:40px 110px;border:3px solid rgba(85,206,237,.4);border-radius:50%}}#disc i+i{{inset:80px 250px;border-color:rgba(255,122,217,.5)}}
.cap{{position:absolute;z-index:4;left:{_C['left']}px;width:{_C['width']}px;top:{_C['top']}px;text-align:center;white-space:nowrap;font:800 78px/1.2 DISP;letter-spacing:-.02em;visibility:hidden;opacity:0;text-shadow:0 6px 24px rgba(2,4,24,.9)}}
.cap span{{display:inline-block;margin:0 .02em;color:#8E9BCB}}
#end{{position:absolute;z-index:6;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:50px;visibility:hidden;opacity:0;background:radial-gradient(90% 60% at 50% 45%,#1B2A86,#070B24)}}
#prog{{position:absolute;z-index:4;left:{px}px;top:{py}px;width:{pw}px;height:{ph}px;display:flex;gap:14px}}
#prog .pseg{{position:relative;flex:1;height:100%;border-radius:{ph // 2}px;background:rgba(247,248,252,.2);overflow:hidden}}
#prog .pseg i{{position:absolute;inset:0;border-radius:inherit;background:linear-gradient(90deg,#55CEED,#FF7AD9);transform-origin:0 50%;transform:scaleX(0)}}
#follow{{position:absolute;z-index:4;left:{fx}px;top:{fy}px;width:{fw}px;height:{fh}px;display:flex;align-items:center;justify-content:center;gap:22px;padding:0 30px;border-radius:{fh // 2}px;background:rgba(7,11,36,.74);border:2px solid rgba(140,165,255,.5);visibility:hidden;opacity:0}}
#follow .t{{white-space:nowrap}}
.bleed{{position:absolute;overflow:hidden;background:#070B24}}.bleed .pim{{object-fit:cover}}
.scrim{{position:absolute;inset:0;background:linear-gradient(180deg,rgba(7,11,36,.8) 0%,rgba(7,11,36,.25) 24%,rgba(7,11,36,0) 34%,rgba(7,11,36,0) 56%,rgba(7,11,36,.6) 66%,rgba(7,11,36,.85) 80%)}}
#ga{{left:-260px;top:300px}}#gb{{left:480px;top:620px}}"""


# ------------------------------------------------------------------ flags (experiments #192)
def _style(d: dict, field: str) -> str | None:
    spec = (d or {}).get(field)
    return spec.get('style') if isinstance(spec, dict) else None


def ending_style(d: dict) -> str:
    """`loop` (default) or `end_card`: the Short's `ending.style`, else config shorts.end_card."""
    from .util import cfg
    st = _style(d, 'ending')
    if st in ('loop', 'end_card'):
        return st
    return 'end_card' if cfg('shorts.end_card', False) else 'loop'


def progress_style(d: dict) -> str:
    """`on` or `off` (default): the Short's `progress_cue.style`, else config shorts.progress_cue."""
    from .util import cfg
    st = _style(d, 'progress_cue')
    if st in ('on', 'off'):
        return st
    return 'on' if cfg('shorts.progress_cue', False) else 'off'


def tail_least(d: dict, card: float) -> float:
    """The least the video runs after the last word: the end card, or the shortest loop tail. The narration plus this
    must reach shorts.min_seconds."""
    return card if ending_style(d) == 'end_card' else LOOP_LEAST


# ------------------------------------------------------------------ vertical kinds
@enters('grow')
def towers(p, s, t, e, js):
    """Towers lie down: one bar per item, stacked, each as long as its value (the row of towers wastes the width)."""
    it = s['items']; n = len(it); gap = 30; rh = min(210, (BH - (n - 1) * gap) / n); y0 = (BH - n * rh - (n - 1) * gap) / 2
    vals = [(number(i['value']) or (0,))[0] for i in it]; top = max(vals + [1e-9]); h = ''
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}t{k}'; c = C4[k % 4]; w = 400 + 420 * max(vals[k], 0) / top
        h += box(q, 30, y0 + k * (rh + gap), w, rh,
                 f'<div class="rowc" style="gap:26px;padding:0 36px">{ico(i["icon"], 80, c)}<div>{txt(i["value"], w - 190, 86, f"color:{c}", "num", q + "n")}'
                 f'{txt(i["label"], w - 190, 36, f"color:{SOFT}")}</div></div>', 'card', f'border-color:{c};transform-origin:0% 50%')
        js.arrive(f'#{q}', a - .1 if k else t + .05, to=dict(rotationY=-6), axis='x', d=.8); js.count(f'#{q}n', i['value'], a - .05 if k else t + .1, .9)
    return h


@enters('slide-from-edge')
def phones(p, s, t, e, js):
    """The phones stack in depth instead of a row: each comes in big on its word and pushes the others back."""
    it = s['items']; n = len(it); w, ht = 380, 720; y = (BH - ht) / 2 - 10; h = ''
    j = mk(s['marks'], n, t, e) if s.get('pct') else None
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}f{k}'; x = (BW - w) / 2 + (k - (n - 1) / 2) * 80
        h += box(q, x, y, w, ht, f'<div class="scr" id="{q}s"></div><div class="notch"></div><div class="cc" id="{q}c">{ico(i["icon"], 150, INK)}{txt(i["label"], w - 60, 50, "margin-top:26px")}</div>', 'phone')
        js.arrive(f'#{q}', a - .15 if k else t + .05, to=dict(rotationZ=(k - (n - 1) / 2) * 4), side=1 if k % 2 else -1)
        js.f(f'#{q}s', dict(opacity=0), dict(opacity=1), a, .25); js.f(f'#{q}c', dict(opacity=.12, scale=.6), dict(opacity=1, scale=1), a, .45, 'settle')
        for b in range(k):
            js.to(f'#{p}f{b}', dict(z=-130 * (k - b), opacity=max(.35, 1 - .3 * (k - b))), a - .12, .45)
        if j: js.to(f'#{q}', dict(z=-420, y=-70, opacity=.14), j - .25, .55)
    if j:
        v = (number(s['pct']) or (0,))[0]; r = 190; L = 2 * math.pi * r
        h += box(f'{p}ring', 200, 160, 480, 480,
                 f'<svg viewBox="0 0 480 480" width="480" style="position:absolute;left:0;top:0"><circle cx="240" cy="240" r="{r}" fill="#0B1236" stroke="#2A387A" stroke-width="40"/>'
                 f'<circle id="{p}arc" cx="240" cy="240" r="{r}" fill="none" stroke="{CYAN}" stroke-width="40" stroke-linecap="round" stroke-dasharray="{L:.1f}" stroke-dashoffset="{L:.1f}" transform="rotate(-90 240 240)"/></svg>'
                 f'<div class="cc">{txt(s["pct"], 290, 120, "", "num", p + "pn")}{txt(s["pct_label"], 270, 36, f"color:{SOFT}")}</div>', 'free')
        js.arrive(f'#{p}ring', j - .25, family='grow', from_=dict(rotationX=50), d=.65)
        js.f(f'#{p}arc', dict(strokeDashoffset=L), dict(strokeDashoffset=L * (1 - v / 100)), j, 1.1); js.count(f'#{p}pn', s['pct'], j, 1.1)
    return h


@enters('assemble')
def split(p, s, t, e, js):
    """The document splits across: a top half and a bottom half that move apart on the second word."""
    h = ''; first = mk(s['marks'], 0, t, e); second = mk(s['marks'], 1, t, e)
    for k, (key, y) in enumerate((('left', 30), ('right', 335))):
        i = s[key]; c = TONE[i.get('tone', 'info')]; q = f'{p}h{k}'; rad = '40px 40px 0 0' if k == 0 else '0 0 40px 40px'
        h += box(q, 50, y, 780, 305, f'<div class="rowc" style="gap:36px">{ico(i["icon"], 130, c)}<div>{txt(i["label"], 520, 52, f"color:{SOFT}")}'
                 f'{txt(i["value"], 520, 76, f"color:{c};margin-top:8px", id_=q + "v")}</div></div>', 'card', f'border-radius:{rad}')
        js.arrive(f'#{q}', t + .1 * k, from_=dict(rotationY=40, rotationX=0), side=(-1, 1)[k])
        js.f(f'#{q}v', dict(opacity=0, scale=1.8), dict(opacity=1, scale=1), (first, second)[k], .4, 'settle')
        js.to(f'#{q}', dict(y=(-26, 26)[k], x=(-14, 14)[k], rotationX=(10, -10)[k], rotationZ=(-2, 2)[k], borderColor=c), second - .15, .55, 'settle')
    if s.get('badge'):
        b = mk(s['marks'], 2, t, e)
        h += box(f'{p}b', 110, 660, 660, 120, f'<div class="rowc" style="padding:0 34px">{ico("lucide:search", 64, INK)}{txt(s["badge"], 480, 46)}</div>', 'card hot')
        js.arrive(f'#{p}b', b - .1, family='drop', to=dict(z=160), from_=dict(z=160), d=.6)
    return h


@enters('slide-from-edge')
def versus(p, s, t, e, js):
    """One side above the other, the VS between them."""
    a, b = mk(s['marks'], 0, t, e), mk(s['marks'], 1, t, e); h = ''
    for k, (key, y) in enumerate((('left', 20), ('right', 450))):
        i = s[key]; q = f'{p}s{k}'; c = (PINK, CYAN)[k]
        h += box(q, 70, y, 740, 330, f'<div class="rowc" style="gap:40px;padding:0 60px">{ico(i["icon"], 150, c)}{txt(i["label"], 480, 60)}</div>', 'card', f'border-color:{c}')
        js.arrive(f'#{q}', (a, b)[k] - .15, to=dict(rotationX=(-8, 8)[k]), side=(-1, 1)[k], d=.6, ease_name='settle')
    h += f'<div class="vs" id="{p}vs" style="left:340px;top:300px">VS</div>'
    js.f(f'#{p}vs', dict(opacity=0, scale=3, rotationZ=-30), dict(opacity=1, scale=1, rotationZ=0), b + .3, .45, 'settle')
    return h + js.burst(p, 440, 400, b + .35, GOLD, p)


@enters('unfold')
def timeline(p, s, t, e, js):
    """The line runs down the left edge; each date is a full-width card beside its dot."""
    it = s['items']; n = len(it); x = 70; gap = 22
    rh = min(190, (BH - 80 - (n - 1) * gap) / max(n, 1)); step = rh + gap; top = (BH - n * rh - (n - 1) * gap) / 2
    h = (f'<div class="tln" id="{p}ln" style="left:{x - 5}px;top:{top + rh / 2:.0f}px;width:10px;height:{step * max(n - 1, 0) + 1:.0f}px;'
         'transform-origin:50% 0;background:linear-gradient(180deg,#55CEED,#FF7AD9)"></div>')
    js.arrive(f'#{p}ln', t, family='grow', axis='y', d=.8)
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}n{k}'; y = top + k * step
        h += f'<i class="tdot" id="{q}d" style="left:{x - 24}px;top:{y + rh / 2 - 24:.0f}px"></i>'
        h += box(q, x + 60, y, BW - x - 90, rh, f'<div class="rowc" style="gap:28px">{ico(i["icon"], 84, C4[k % 4])}{txt(i["label"], BW - x - 300, 52)}</div>')
        js.f(f'#{q}d', dict(scale=0), dict(scale=1), a - .1, .4, 'settle')
        js.arrive(f'#{q}', a - .05, from_=dict(rotationX=-96, transformOrigin='50% 0%'), d=.6)
    return h


@enters('unfold')
def price(p, s, t, e, js):
    """Price tags at the full width of the object area, one under the other, the value large."""
    it = s['items']; n = len(it); g = 30; ch = min(360, (BH - (n - 1) * g) / n); y0 = (BH - n * ch - (n - 1) * g) / 2; h = ''
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); c = TONE[i.get('tone', 'info')]; q = f'{p}t{k}'
        h += box(q, 30, y0 + k * (ch + g), 820, ch,
                 f'<div class="tag"><div class="hole"></div><div>{txt(i["label"], 640, 46, f"color:{SOFT}")}{txt(i["value"], 640, 120, f"color:{c}", "num", q + "v")}'
                 f'{txt(i["note"], 640, 40) if i.get("note") else ""}</div></div>', 'card', f'border-color:{c}')
        js.arrive(f'#{q}', a - .12 if k else t + .05, to=dict(rotationY=(-1) ** k * 6), from_=dict(rotationX=0, rotationY=-120, z=-300, transformOrigin='0% 50%'))
        if not k: js.f(f'#{q}v', dict(opacity=0), dict(opacity=1), a, .2)
        js.pulse(f'#{q}v', a + .25, 1.12)
        if k: js.move(f'#{p}g', a - .15, dict(y=(n - 1 - k) * (ch + g) / 2), .5)
        if k: js.to(f'#{p}t{k - 1}', dict(z=-160, rotationY=0), a - .1, .5)
        if number(i['value']): js.count(f'#{q}v', i['value'], a, .6)
    js.append(f'tl.set("#{p}g",{{y:{(n - 1) * (ch + g) / 2:.0f}}},0);')
    return f'<div class="grp" id="{p}g">{h}</div>'


def _bleed_box(s) -> tuple[str, str]:
    """object-position and transform-origin of an official photo or clip shown over the whole frame: the subject the
    visual pack found (a face) kept whole and above the captions, else the centre."""
    wh, f = s.get('_wh'), s.get('_focus')
    if not (wh and f):
        return '50% 50%', '50% 45%'
    pos = vision.object_position(wh, W / H, f, keep_out_bottom=.3)
    px, py = (float(v[:-1]) for v in pos.split())
    fx, fy, fw, fh = vision.placed(f, wh, (W, H), 'cover', (px, py))
    return pos, f'{(fx + fw / 2) / W * 100:.1f}% {(fy + fh / 2) / H * 100:.1f}%'


def _credit(p, s):
    cx, cy = BOX['cam'][:2]; fx, fy, fw, _ = BOX['follow']
    return (f'<div class="pcr" id="{p}cr" style="left:{fx - cx}px;top:{fy - cy - 44}px;width:{fw}px">'
            f'{escape(i18n.label("image_credit", label=s["credit"]))}</div>')


@enters('grow')
def photo(p, s, t, e, js):
    """The official photo over the whole frame, cropped around its subject, with a slow push-in toward it and a scrim
    that keeps the headline and the captions readable."""
    cx, cy = BOX['cam'][:2]; pos, origin = _bleed_box(s); src = escape(s['src'])
    out = box(f'{p}c', -cx, -cy, W, H, f'<img class="pim" id="{p}im" src="{src}" style="object-position:{pos};transform-origin:{origin}"><i class="scrim"></i>', 'bleed') + _credit(p, s)
    js.arrive(f'#{p}c', t, from_=dict(scale=1.12, opacity=0), d=.8)
    js.f(f'#{p}im', dict(scale=1), dict(scale=1.1 if s.get('_focus') else 1.06), t, max(e - t, .8), 'drift' if s.get('_focus') else 'linear')
    for k in range(len(s['marks'])):
        js.emphasize(f'#{p}c', mk(s['marks'], k, t, e), 1.02)
    return out


@enters('grow')
def clip(p, s, t, e, js):
    """The company's video over the whole frame, muted, cropped around its centre."""
    cx, cy = BOX['cam'][:2]; pos, origin = _bleed_box(s); src = escape(s['src'])
    out = box(f'{p}c', -cx, -cy, W, H, f'<video class="pim" id="{p}v" src="{src}" muted playsinline data-start="{t:.3f}" data-duration="{max(e - t, .5):.3f}" '
              f'data-media-start="{s.get("_media_start") or 0:g}" style="object-position:{pos};transform-origin:{origin}"></video><i class="scrim"></i>', 'bleed') + _credit(p, s)
    js.arrive(f'#{p}c', t, from_=dict(scale=1.12, opacity=0), d=.8)
    js.f(f'#{p}v', dict(scale=1), dict(scale=1.05), t, max(e - t, .8), 'linear')
    for k in range(len(s['marks'])):
        js.emphasize(f'#{p}c', mk(s['marks'], k, t, e), 1.02)
    return out


VERTICAL = {f.__name__: f for f in (towers, phones, split, versus, timeline, price, photo, clip)}


def variant(s: dict):
    """The Short's own arrangement of a scene, or None to use the kind as it is."""
    if s.get('type') == 'photo' and s.get('_look') in ('depth', 'cutout'):
        return None  # a staged photo keeps its card: its planes and its cut-out hero are the composition
    return VERTICAL.get(s.get('type'))


def prepare(scenes: list, folder) -> None:
    """The size of each official photo shown full-bleed (for its crop), when the visual pack did not read it."""
    from pathlib import Path

    from .photos import size as img_size
    for s in scenes:
        if s['type'] == 'photo' and s.get('image') and not s.get('_wh'):
            try:
                wh = img_size((Path(folder) / s['image']).read_bytes())
            except OSError:
                wh = None
            if wh:
                s['_wh'] = list(wh)


# ------------------------------------------------------------------ progress cue
def progress(js, d: dict, turns: list, speech: float) -> str:
    """The progress cue's HTML and timeline: step segments that fill as each step plays (progress_cue.steps: the turn
    ids that open the steps), else one bar that fills with the speech."""
    spec = d.get('progress_cue') if isinstance(d.get('progress_cue'), dict) else {}
    starts = {t.get('id'): float(t.get('start') or 0) for t in turns}
    steps = sorted(starts[x] for x in spec.get('steps') or [] if isinstance(x, str) and x in starts)
    if len(steps) >= 2:
        ends = steps[1:] + [speech]
        for k, (a, b) in enumerate(zip(steps, ends)):
            js.to(f'#pg{k}', dict(scaleX=1), a, max(b - a, .3), 'linear')
        return '<div id="prog">' + ''.join(f'<div class="pseg"><i id="pg{k}"></i></div>' for k in range(len(steps))) + '</div>'
    js.to('#pg0', dict(scaleX=1), 0, max(speech, .3), 'linear')
    return '<div id="prog"><div class="pseg"><i id="pg0"></i></div></div>'


# ------------------------------------------------------------------ loop ending
def last_sentence(aligned: list, speech: float) -> float:
    """When the last spoken sentence starts (the word after the last full stop, question or exclamation mark before
    the final word), at least FOLLOW_LEAST before the end of the speech."""
    words = [w for c in aligned for w in c.get('words') or []]
    start = words[0]['start'] if words else 0.0
    for a, b in zip(words[:-1], words[1:]):
        if re.search(r'[.!?…]["»”)]*$', a['text']):
            start = b['start']
    return round(max(0.0, min(start, speech - FOLLOW_LEAST)), 3)


def follow(js, aligned: list, speech: float, line: str) -> str:
    """The follow line as an overlay of the content during the last sentence, gone when the loop starts back."""
    a = last_sentence(aligned, speech); avail = BOX['follow'][2] - 80
    text = fit(line, avail, 34); fs = size(text, avail, 46, 34)
    js.append(f'tl.set("#follow",{{autoAlpha:1}},{a:.3f});')
    js.f('#follow', dict(y=40, scale=.92), dict(y=0, scale=1), a, .45, 'settle')
    js.to('#follow', dict(autoAlpha=0), speech, .25, 'exit')
    return f'<div id="follow"><div class="t" style="font-size:{fs}px">{escape(text)}</div></div>'


SHIFT = re.compile(r'\},(\d+(?:\.\d+)?)\)')


def shifted(code: str, by: float) -> str:
    """Timeline code moved `by` seconds later (the position argument that ends every tl.* call)."""
    return SHIFT.sub(lambda m: '},%.3f)' % (float(m.group(1)) + by), code)


def loop_back(js, scenes: list, speech: float, duration: float, scene_fn, make_js, settle: float, srcs: list) -> str:
    """The opening shot comes back after the last word: the last scene leaves, a copy of the first scene in its
    frame-0 state (its timeline moved past the end, so only its start state shows) grows to the opening's start scale
    while the headline and the source line of the opening come back. Returns the copy's HTML (for #cam)."""
    from . import scenes as sc
    s0 = scenes[0]; last = len(scenes) - 1; tail = max(duration - speech, .2); end0 = scenes[1]['t'] if len(scenes) > 1 else speech
    sub = make_js(); sub.first = True; sub.family = s0.get('_family'); sub.smear = js.smear; sub.cue_marks = ()
    saved = set(sc.USED); later = duration + 1.0  # past the end: the copy only shows the start state its fromTo tweens render
    copy = {**json.loads(json.dumps({k: v for k, v in s0.items() if not k.startswith('_')})), **{k: v for k, v in s0.items() if k.startswith('_')}}
    copy['beat_marks'] = []
    html = scene_fn('sz', copy, 0.0, end0, sub)
    if copy.get('src') and copy['type'] in sc.DRESSABLE:
        html = sc._media.dress(html, {**copy, '_t': later, '_d': 1.0}, 'sz')
    sc.USED.clear(); sc.USED.update(saved)
    html = re.sub(r'data-start="(\d+(?:\.\d+)?)"', lambda m: f'data-start="{float(m.group(1)) + later:.3f}"', html)
    js.append(shifted(''.join(sub), later))
    if last:
        js.leave(f'#s{last}', speech, scenes[last].get('_family'), .3)
        js.append(f'tl.set("#s{last}",{{autoAlpha:0}},{speech + .3:.3f});tl.set("#h{last}",{{autoAlpha:0}},{speech:.3f});')
        js.to('#h0', dict(autoAlpha=1), speech + .05, .3)
    else:
        js.append(f'tl.set("#s0",{{autoAlpha:0}},{speech:.3f});')
    js.append(f'tl.set("#sz",{{autoAlpha:1}},{speech:.3f});')
    js.f('#sz', dict(scale=1, opacity=0), dict(scale=settle if s0.get('_settle') else 1, opacity=1), speech, max(tail - 1 / 30, .1), 'enter')
    js.to('#disc', dict(scale=.94), speech, .3)
    js.to('#prog i', dict(scaleX=0), speech, min(.3, tail * .6), 'exit')
    for k, sid in enumerate(srcs):  # the opening's source line, as on frame 0
        js.append(f'tl.set("#{sid}",{{autoAlpha:{1 if k == 0 else 0}}},{speech:.3f});')
    return f'<section class="sc" id="sz">{html}</section>'


# ------------------------------------------------------------------ variety across the day's Shorts
def opening_of(scenes: list, sound_log: list | None = None) -> dict:
    """The first shot's composition (its kind and how it stands) and the sounds of the first second."""
    s0 = scenes[0] if scenes else {}
    v = variant(s0) if s0 else None
    how = 'full-bleed' if v in (photo, clip) else 'stacked' if v else 'staged'
    sounds = sorted({str(e.get('sound')) for e in sound_log or [] if float(e.get('at') or 0) <= 1.0 and e.get('kind') != 'music'})
    return {'composition': f'{s0.get("type")}:{how}', 'sound': sounds}
