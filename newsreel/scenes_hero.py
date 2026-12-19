"""The story's subject (its hero), drawn at a shot size. Same contract as scenes.py; planned by newsreel/director.py.

Types (number of words in `on`):
  hero  (n)  subject, name, icon, size [, value, label, image | video, credit, items: [{label}]]
             the subject of the story at a size: wide (the whole card, establishing), medium (the card and the labels
             that point at it), close (its media or mark filling the frame), full-type (its name or number as giant
             type), insert (a small card over the previous shot, which stays dimmed behind it)

The subject is the same thing in every shot of its story (the same card, mark, colours and media), so the viewer keeps
recognizing it; its card carries `data-subject` so a transition can carry it from one shot to the next.
"""
from html import escape

from .scenes import BH, BW, CYAN, GOLD, MINT, PINK, POP, SOFT, box, ico, mk, size, txt

C4 = (CYAN, PINK, GOLD, MINT)


def _enter(js, sel, t, d=.55):
    """The entrance: the motion language's arrival when the engine has it, else a plain settle."""
    arrive = getattr(js, 'arrive', None)
    if arrive:
        arrive(sel, t)
    else:
        js.f(sel, dict(opacity=0, scale=.88, z=-260), POP, t, d)


def _media(s, p, cls='pim', style=''):
    src = s.get('src')
    if not src:
        return ''
    st = f' style="{style}"' if style else ''
    if src.endswith('.mp4'):
        return (f'<video class="{cls}" id="{p}m" src="{escape(src)}" muted playsinline data-start="{s["_t"]:.3f}" '
                f'data-duration="{s["_d"]:.3f}" data-media-start="0"{st}></video>')
    return f'<img class="{cls}" id="{p}m" src="{escape(src)}"{st}>'


def hero(p, s, t, e, js):
    sz = s.get('size') or 'medium'
    name, value, label = s.get('name') or '', s.get('value') or '', s.get('label') or ''
    subj = escape(str(s.get('subject') or ''))
    media = _media(s, p)
    items = (s.get('items') or [])[:3]
    if sz == 'full-type':
        big = value or name
        inner = (f'<div class="cc">{ico(s.get("icon") or "lucide:sparkles", 120, CYAN)}'
                 f'<div class="t num" id="{p}n" style="font-size:{size(big, BW - 80, 230, 90)}px;color:{GOLD};margin-top:24px">{escape(big)}</div>'
                 f'{txt(name if value else label, BW - 120, 54, f"color:{SOFT};margin-top:18px") if (name if value else label) else ""}</div>')
        out = box(f'{p}c', 0, 60, BW, BH - 120, inner, 'free', f'data-subject="{subj}"')
    elif sz == 'close':
        inner = media or (f'<div class="cc">{ico(s.get("icon") or "lucide:sparkles", 360, CYAN)}'
                          f'{txt(name, BW - 160, 96, "margin-top:30px")}</div>')
        out = box(f'{p}c', 20, 20, BW - 40, BH - 40, inner, 'card pcard hot' if media else 'card hot', f'data-subject="{subj}"')
    elif sz == 'insert':
        inner = (f'<div class="rowc">{ico(s.get("icon") or "lucide:sparkles", 96, CYAN)}<div>{txt(name, 240, 52)}'
                 f'{txt(value, 240, 44, f"color:{GOLD}") if value else ""}</div></div>')
        out = box(f'{p}c', BW - 440, 0, 420, 220, inner, 'card hot', f'data-subject="{subj}"')
    else:  # wide and medium: the card, its media or mark on top, its name and number below
        w, h, x, y = (720, 560, 80, 120) if sz == 'wide' else (820, 600, 30, 40)
        top = (f'<div style="position:absolute;left:0;top:0;width:100%;height:{h - 230}px">{media}</div>' if media else
               f'<div class="cc" style="height:{h - 230}px">{ico(s.get("icon") or "lucide:sparkles", 200, CYAN)}</div>')
        foot = (f'<div class="cc" style="top:{h - 230}px;height:230px">{txt(name, w - 80, 74)}'
                f'{txt(value or label, w - 80, 44 if value else 34, f"color:{GOLD if value else SOFT};margin-top:10px")}</div>')
        out = box(f'{p}c', x, y, w, h, top + foot, 'card pcard' if media else 'card', f'data-subject="{subj}"')
    _enter(js, f'#{p}c', t)
    if media and sz in ('close', 'wide', 'medium'):  # the camera leans in on the real thing
        js.f(f'#{p}m', dict(scale=1), dict(scale=1.08), t, max(e - t, .8))
    marks = s.get('marks') or []
    if items and sz != 'insert':
        n = len(items); wd = (BW - 40 - (n - 1) * 20) / n
        for k, it in enumerate(items):
            q = f'{p}i{k}'; a = mk(marks, k, t, e) if k < len(marks) else t + .2 + .15 * k
            out += box(q, 20 + k * (wd + 20), BH - 150, wd, 130, f'<div class="cc">{txt(it.get("label") or "", wd - 30, 40)}</div>',
                       'card', f'border-color:{C4[k % 4]}')
            js.f(f'#{q}', dict(opacity=0, y=90), dict(opacity=1, y=0), a - .1, .4)
    else:
        for k in range(len(marks)):
            js.pulse(f'#{p}c', mk(marks, k, t, e), 1.05)
    if s.get('credit') and media:
        from .scenes_media import _credit
        out += _credit(p, s, 20, BH - 16, BW - 40)
    return out


MORE = (hero,)
SOUND = dict(hero='pop')
FIXED_MARKS: dict = {}
EXTRA_MARK: dict = {}
CSS = ''
