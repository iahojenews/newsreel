"""Scenes made of the story's official media (photos.find(): the company's own announcement page). Same contract as
scenes.py; the files are copied into the project by scenes.build, which sets `src` (one file) or `srcs` (several).
Never a stand-in: a scene of this module is only planned when its files exist. A video always plays without sound.

Types (number of words in `on`):
  clip      (n)   video, credit                       the company's video, muted, in a card; an accent on each word
  gallery   (n)   images, credit                      2 to 4 official photos that come in one by one
  spotlight (n)   image, credit, items: [{label}]     one official photo and labels that point at it
  compare   (2)   images (2), credit, left/right      two official photos side by side, each with its label
"""
from html import escape

from . import i18n
from .scenes import BH, BW, CYAN, GOLD, MINT, PINK, POP, box, mk, txt

C4 = (CYAN, PINK, GOLD, MINT)


def _credit(p, s, x, y, w):
    return f'<div class="pcr" id="{p}cr" style="left:{x}px;top:{y}px;width:{w}px">{escape(i18n.label("image_credit", label=s["credit"]))}</div>'


def clip(p, s, t, e, js):
    W_, H_ = s.get('_frame') or (BW, BH); src = escape(s['src'])
    x, y, w, h = (300, 100, 1320, 650) if W_ > BW else (20, 40, BW - 40, BH - 140)  # the episode: the frame itself, as photo()
    out = (f'<div class="pbg" style="left:-120px;top:-120px;width:{W_ + 240}px;height:{H_ + 240}px;background:#070B24"></div>' + box(f'{p}c', x, y, w, h, f'<video class="pim" id="{p}v" src="{src}" muted playsinline data-start="{t:.3f}" data-duration="{max(e - t, .5):.3f}" '
                                   f'data-media-start="0"></video>', 'card pcard') + _credit(p, s, x, y + h + 14, w))
    js.f(f'#{p}c', dict(opacity=0, scale=.86, rotationX=10, z=-300), POP, t, .8, 'B')
    js.f(f'#{p}v', dict(scale=1), dict(scale=1.05), t, max(e - t, .8), '"none"')
    for k in range(len(s['marks'])):
        js.pulse(f'#{p}c', mk(s['marks'], k, t, e), 1.02)
    return out


def gallery(p, s, t, e, js):
    fs = s['srcs'][:4]; n = len(fs); out = ''
    for k, f in enumerate(fs):
        a = mk(s['marks'], k, t, e) if k < len(s['marks']) else t + .1 + .5 * k; q = f'{p}g{k}'
        w, h = 640, 420; x = (BW - w) / 2 + (k - (n - 1) / 2) * 60; y = 90 + k * 50; rot = (-1) ** k * (3 + k)
        out += box(q, x, y, w, h, f'<img class="pim" id="{q}i" src="{escape(f)}">', 'card pcard', f'transform:rotate({rot}deg)')
        js.f(f'#{q}', dict(opacity=0, y=500, rotationZ=rot * 4, scale=.8), dict(opacity=1, y=0, rotationZ=rot, scale=1), a - .15, .6, 'B')
        js.f(f'#{q}i', dict(scale=1.12), dict(scale=1), a - .15, max(e - a, .8), '"none"')
        if k:
            js.to(f'#{p}g{k - 1}', dict(opacity=.55, scale=.94), a - .1, .4)
    return out + _credit(p, s, 20, BH - 80, BW - 40)


def spotlight(p, s, t, e, js):
    it = s['items'][:3]; n = len(it); src = escape(s['src'])
    out = box(f'{p}c', 20, 40, BW - 40, 470, f'<img class="pim" id="{p}i" src="{src}">', 'card pcard')
    js.f(f'#{p}c', dict(opacity=0, scale=.86, z=-300), POP, t, .7, 'B')
    js.f(f'#{p}i', dict(scale=1), dict(scale=1.08), t, max(e - t, .8), '"none"')
    w = (BW - 40 - (n - 1) * 24) / max(n, 1)
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}l{k}'; x = 20 + k * (w + 24)
        out += f'<i class="spd" id="{q}d" style="left:{x + w / 2 - 14:.0f}px;top:{200 + (k % 2) * 120}px;background:{C4[k % 4]}"></i>'
        out += f'<i class="spl" id="{q}w" style="left:{x + w / 2 - 2:.0f}px;top:{228 + (k % 2) * 120}px;height:{338 - (k % 2) * 120}px;background:{C4[k % 4]}"></i>'
        out += box(q, x, 566, w, 150, f'<div class="cc">{txt(i["label"], w - 30, 40)}</div>', 'card', f'border-color:{C4[k % 4]}')
        js.f(f'#{q}d', dict(scale=0), dict(scale=1), a - .1, .35, 'B'); js.f(f'#{q}w', dict(scaleY=0), dict(scaleY=1), a, .3)
        js.f(f'#{q}', dict(opacity=0, y=120), dict(opacity=1, y=0), a + .1, .45, 'B')
    return out + _credit(p, s, 20, 724, BW - 40)


def compare(p, s, t, e, js):
    out = ''
    for k, key in enumerate(('left', 'right')):
        a = mk(s['marks'], k, t, e); q = f'{p}s{k}'; x = 20 + k * 430; c = (PINK, CYAN)[k]
        out += box(q, x, 120, 410, 520, f'<img class="pim" src="{escape(s["srcs"][k])}" style="height:400px">'
                   f'<div class="cc" style="top:400px">{txt(s[key]["label"], 370, 42)}</div>', 'card pcard', f'border-color:{c}')
        js.f(f'#{q}', dict(opacity=0, x=(-400, 400)[k], rotationY=(50, -50)[k]), dict(opacity=1, x=0, rotationY=(8, -8)[k]), a - .15, .6, 'B')
    return out + _credit(p, s, 20, 670, BW - 40)


MORE = (clip, gallery, spotlight, compare)
SOUND = dict(clip='pass', gallery='flip', spotlight='pop', compare='flip')
FIXED_MARKS = {'compare': 2}
EXTRA_MARK: dict = {}
CSS = """
.spd{position:absolute;width:28px;height:28px;border-radius:50%;box-shadow:0 0 0 8px rgba(255,255,255,.25),0 0 30px rgba(255,255,255,.6)}
.spl{position:absolute;width:4px;transform-origin:50% 0}
video.pim{object-fit:cover}
"""


def dress(html: str, s: dict, p: str) -> str:
    """An official photo or video inside a drawn object (a laptop lid, a phone, a browser, a player): the scene keeps
    its cards and shows the real thing behind them."""
    src = s.get('src')
    if not src:
        return html
    media = (f'<video class="dmed" src="{escape(src)}" muted playsinline data-start="{s["_t"]:.3f}" data-duration="{s["_d"]:.3f}" data-media-start="0"></video>'
             if src.endswith('.mp4') else f'<img class="dmed" src="{escape(src)}">')
    phone = '<div class="scr" id="' + p + 'f0s"></div>'
    if phone in html:  # inside the first phone's screen: the photo lights up with it
        return html.replace(phone, phone[:-6] + media.replace('class="dmed"', 'class="dmed" style="opacity:.9"') + '</div>', 1)
    for hook in ('<div class="slots">', '<div class="scr" style="opacity:.55"></div>', '<div class="bd-media"></div>'):
        if hook in html:
            return html.replace(hook, media + hook, 1)
    return html
