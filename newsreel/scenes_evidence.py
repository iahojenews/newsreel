"""The document shot (issue #189): the real official page on screen, the camera scrolls to the passage and pushes in,
and a highlighter draws over the exact words the narrator says. Same contract as scenes.py.

The capture is made before the build by newsreel/evidence.py (the renderer's own headless Chrome, the page's scripts
off): a still of one passage of the page (`image`, in the episode folder) and the boxes of the quoted words measured
in the page's DOM (`boxes`: for each word, its rectangles in the still's pixels), so the highlight covers exactly the
quoted words. Never a stand-in: the scene is only planned when the capture found the words.

Types (number of words in `on`):
  evidence (2)  image, page_size: [w, h], boxes, quote, credit, page [, material: paper|browser]
                the official page, scrolled to the passage and pushed in; the highlight starts on the 1st word of
                `on` and has covered the quote by the 2nd. "Source: <credit>" stays for the whole shot.
"""
from __future__ import annotations

from html import escape
from urllib.parse import urlsplit

from . import i18n
from .motion import enters
from .scenes import BH, BW, box, mk

BAR = 54  # px: the browser material's address bar
ZOOM_MAX = 2.4  # the push-in never enlarges the page more than this (the capture's pixels would show)


def lines(boxes: list) -> list[list[float]]:
    """The highlight strokes: the words' rectangles joined line by line, in reading order ([x, y, w, h])."""
    rects = sorted((r for w in boxes for r in w), key=lambda r: (round(r[1] / 6), r[0]))
    out: list[list[float]] = []
    for x, y, w, h in rects:
        last = out[-1] if out else None
        if last and abs(last[1] - y) <= max(4, h * .3) and x >= last[0] - 2:
            right = max(last[0] + last[2], x + w)
            top = min(last[1], y); bottom = max(last[1] + last[3], y + h)
            last[:] = [last[0], top, right - last[0], bottom - top]
        else:
            out.append([float(x), float(y), float(w), float(h)])
    return out


def camera(size, union, view, zoom_max=ZOOM_MAX):
    """Start (the page's top, fit to the width) and end (the passage centred and enlarged) of the move, as
    (x, y, scale) of the page inside a viewport `view` = (w, h); the page never leaves an empty edge."""
    (pw, ph), (vw, vh) = size, view
    s0 = vw / pw
    ux, uy, uw, uh = union
    s1 = max(s0, min(zoom_max, vw * .82 / max(uw, 1), vh * .5 / max(uh, 1)))

    def clamp(v, lo, hi):
        return max(lo, min(hi, v)) if lo <= hi else (lo + hi) / 2
    x1 = clamp(vw / 2 - (ux + uw / 2) * s1, vw - pw * s1, 0)
    y1 = clamp(vh * .46 - (uy + uh / 2) * s1, vh - ph * s1, 0)
    return (0.0, 0.0, s0), (x1, y1, s1)


@enters('grow')
def evidence(p, s, t, e, js):
    W_, H_ = s.get('_frame') or (BW, BH)
    x, y, w, h = (300, 90, 1320, 660) if W_ > BW else (20, 40, BW - 40, BH - 140)  # the episode: the frame itself, as photo()
    browser = s.get('material', 'browser') != 'paper'
    vy = BAR if browser else 0; vw, vh = w, h - vy
    size = s['page_size']; strokes = lines(s['boxes'])
    ux = min(r[0] for r in strokes); uy = min(r[1] for r in strokes)
    union = [ux, uy, max(r[0] + r[2] for r in strokes) - ux, max(r[1] + r[3] for r in strokes) - uy]
    (x0, y0, s0), (x1, y1, s1) = camera(size, union, (vw, vh))
    marks = ''.join(f'<i class="evh" id="{p}m{k}" style="left:{r[0] - 4:.0f}px;top:{r[1] - 2:.0f}px;width:{r[2] + 8:.0f}px;height:{r[3] + 4:.0f}px"></i>'
                    for k, r in enumerate(strokes))
    page = (f'<div class="evp" id="{p}pg" style="width:{size[0]}px;height:{size[1]}px;transform:translate({x0}px,{y0}px) scale({s0:.4f})">'
            f'<img class="evi" src="{escape(s["src"])}" style="width:{size[0]}px;height:{size[1]}px">{marks}</div>')
    bar = ''
    if browser:
        host = urlsplit(s.get('page') or '').netloc.removeprefix('www.')
        bar = (f'<div class="evb"><i></i><i></i><i></i><div class="evu">{escape(host)}</div></div>')
    inner = bar + f'<div class="evv" style="top:{vy}px;width:{vw}px;height:{vh}px">{page}</div>'
    out = box(f'{p}c', x, y, w, h, inner, 'card evc' + ('' if browser else ' evpaper'))
    out += (f'<div class="pcr" id="{p}cr" style="left:{x}px;top:{y + h + 14}px;width:{w}px">'
            f'{escape(i18n.label("source", label=s["credit"]))}</div>')
    a = mk(s['marks'], 0, t, e); b = mk(s['marks'], 1, t, e) if len(s['marks']) > 1 else None
    js.arrive(f'#{p}c', t, from_=dict(scale=.9, rotationX=8, z=-260), d=.7)
    # the scroll and the push-in: from the top of the page to the passage, landing just before the highlight starts
    go = t + .35; land = max(min(a - .1, go + 1.8), go + .9)
    js.f(f'#{p}pg', dict(x=x0, y=y0, scale=s0, transformOrigin='0 0'), dict(x=x1, y=y1, scale=s1, transformOrigin='0 0'), go, land - go, 'travel')
    # the highlighter: line after line, in proportion to their length, from the 1st action word to the 2nd
    end = b if b and b > a + .4 else a + max(.9, min(.16 * len((s.get('quote') or '').split()), e - a - .3))
    total = sum(r[2] for r in strokes) or 1; at = a
    for k, r in enumerate(strokes):
        d = max((end - a) * r[2] / total, .12)
        js.f(f'#{p}m{k}', dict(scaleX=0, transformOrigin='0% 50%'), dict(scaleX=1, transformOrigin='0% 50%'), at, d, 'linear')
        at += d
    js.to(f'#{p}pg', dict(y=y1 - 8, scale=s1 * 1.03), land, max(e - land, .6), 'drift')  # a slow drift (a fromTo would jump the start)
    return out


MORE = (evidence,)
SOUND = dict(evidence='flip')
FIXED_MARKS = {'evidence': 2}
CSS = """
.evc{background:#F4F5F8;padding:0;overflow:hidden}.evpaper{background:#FBFAF6;box-shadow:0 40px 90px rgba(2,4,24,.55)}
.evb{position:absolute;left:0;top:0;right:0;height:54px;background:#E3E6EE;display:flex;align-items:center;gap:10px;padding:0 22px}
.evb i{width:16px;height:16px;border-radius:50%;background:#B9C0D4}.evu{margin-left:18px;flex:1;height:34px;border-radius:17px;background:#fff;color:#3A4260;font:600 20px/34px BODY;padding:0 18px;white-space:nowrap;overflow:hidden}
.evv{position:absolute;left:0;overflow:hidden;background:#fff}.evp{position:absolute;left:0;top:0;transform-origin:0 0}.evi{position:absolute;left:0;top:0}
.evh{position:absolute;background:rgba(255,214,64,.55);mix-blend-mode:multiply;border-radius:4px;transform:scaleX(0);transform-origin:0% 50%}
"""
