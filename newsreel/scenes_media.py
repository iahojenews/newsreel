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
from . import vision
from .motion import enters
from .scenes import BH, BW, CYAN, GOLD, MINT, PINK, box, mk, txt

C4 = (CYAN, PINK, GOLD, MINT)


def _credit(p, s, x, y, w):
    return f'<div class="pcr" id="{p}cr" style="left:{x}px;top:{y}px;width:{w}px">{escape(i18n.label("image_credit", label=s["credit"]))}</div>'


@enters('grow')
def clip(p, s, t, e, js):
    W_, H_ = s.get('_frame') or (BW, BH); src = escape(s['src'])
    x, y, w, h = (300, 100, 1320, 650) if W_ > BW else (20, 40, BW - 40, BH - 140)  # the episode: the frame itself, as photo()
    out = (f'<div class="pbg" style="left:-120px;top:-120px;width:{W_ + 240}px;height:{H_ + 240}px;background:#070B24"></div>' + box(f'{p}c', x, y, w, h, f'<video class="pim" id="{p}v" src="{src}" muted playsinline data-start="{t:.3f}" data-duration="{max(e - t, .5):.3f}" '
                                   f'data-media-start="{s.get("_media_start") or 0:g}"></video>', 'card pcard') + _credit(p, s, x, y + h + 14, w))
    js.arrive(f'#{p}c', t, from_=dict(scale=.86, rotationX=10, z=-300), d=.8)
    js.f(f'#{p}v', dict(scale=1), dict(scale=1.05), t, max(e - t, .8), 'linear')
    for k in range(len(s['marks'])):
        js.emphasize(f'#{p}c', mk(s['marks'], k, t, e), 1.02)
    return out


@enters('drop')
def gallery(p, s, t, e, js):
    fs = s['srcs'][:4]; n = len(fs); out = ''
    for k, f in enumerate(fs):
        a = mk(s['marks'], k, t, e) if k < len(s['marks']) else t + .1 + .5 * k; q = f'{p}g{k}'
        w, h = 640, 420; x = (BW - w) / 2 + (k - (n - 1) / 2) * 60; y = 90 + k * 50; rot = (-1) ** k * (3 + k)
        out += box(q, x, y, w, h, f'<img class="pim" id="{q}i" src="{escape(f)}">', 'card pcard', f'transform:rotate({rot}deg)')
        js.arrive(f'#{q}', a - .15, to=dict(rotationZ=rot), from_=dict(y=-500, rotationZ=rot * 4, scale=.8), d=.6, ease_name='settle')  # dropped on the pile
        js.f(f'#{q}i', dict(scale=1.12), dict(scale=1), a - .15, max(e - a, .8), 'linear')
        if k:
            js.to(f'#{p}g{k - 1}', dict(opacity=.55, scale=.94), a - .1, .4)
    return out + _credit(p, s, 20, BH - 80, BW - 40)


@enters('grow')
def spotlight(p, s, t, e, js):
    it = s['items'][:3]; n = len(it); src = escape(s['src'])
    out = box(f'{p}c', 20, 40, BW - 40, 470, f'<img class="pim" id="{p}i" src="{src}">', 'card pcard')
    js.arrive(f'#{p}c', t, from_=dict(scale=.86, z=-300))
    js.f(f'#{p}i', dict(scale=1), dict(scale=1.08), t, max(e - t, .8), 'linear')
    w = (BW - 40 - (n - 1) * 24) / max(n, 1)
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}l{k}'; x = 20 + k * (w + 24)
        out += f'<i class="spd" id="{q}d" style="left:{x + w / 2 - 14:.0f}px;top:{200 + (k % 2) * 120}px;background:{C4[k % 4]}"></i>'
        out += f'<i class="spl" id="{q}w" style="left:{x + w / 2 - 2:.0f}px;top:{228 + (k % 2) * 120}px;height:{338 - (k % 2) * 120}px;background:{C4[k % 4]}"></i>'
        out += box(q, x, 566, w, 150, f'<div class="cc">{txt(i["label"], w - 30, 40)}</div>', 'card', f'border-color:{C4[k % 4]}')
        js.f(f'#{q}d', dict(scale=0), dict(scale=1), a - .1, .35, 'settle'); js.f(f'#{q}w', dict(scaleY=0), dict(scaleY=1), a, .3)
        js.arrive(f'#{q}', a + .1, family='from-source', source=(0, -120), from_=dict(scale=.5, z=0), d=.45)
    return out + _credit(p, s, 20, 724, BW - 40)


@enters('slide-from-edge')
def compare(p, s, t, e, js):
    out = ''
    for k, key in enumerate(('left', 'right')):
        a = mk(s['marks'], k, t, e); q = f'{p}s{k}'; x = 20 + k * 430; c = (PINK, CYAN)[k]
        out += box(q, x, 120, 410, 520, f'<img class="pim" src="{escape(s["srcs"][k])}" style="height:400px">'
                   f'<div class="cc" style="top:400px">{txt(s[key]["label"], 370, 42)}</div>', 'card pcard', f'border-color:{c}')
        js.arrive(f'#{q}', a - .15, to=dict(rotationY=(8, -8)[k]), side=(-1, 1)[k], d=.6, ease_name='settle')
    return out + _credit(p, s, 20, 670, BW - 40)


def photo_look(p, s, t, e, js):
    """The official photo with what the visual pack found (vision.prepare): `depth` planes that move apart while the
    camera pushes in, the background out of focus; a `cutout` hero, the subject standing on the stage with a contact
    shadow and the headline's words behind it; or `focus`, the flat photo whose push-in ends on the subject's face
    (in the Short the card is filled, cropped so the face stays whole). Still that photo, with its credit."""
    W_, H_ = s.get('_frame') or (BW, BH); src = escape(s['src']); look = s['_look']
    x, y, w, h = (300, 100, 1320, 650) if W_ > BW else (20, 40, BW - 40, BH - 140)
    wh = s.get('_wh') or (w, h); f = s.get('_focus'); fit, pos = 'contain', (50., 50.)
    if f and look == 'focus' and W_ <= BW:  # the Short: fill the card, cropped around the face
        fit = 'cover'; pos = tuple(float(v[:-1]) for v in vision.object_position(wh, w / h, f).split())
    fx, fy, fw, fh = vision.placed(f, wh, (w, h), fit, pos) if f else (w / 2, h / 2, 0, 0)
    origin = f'{(fx + fw / 2) / w * 100:.1f}% {(fy + fh / 2) / h * 100:.1f}%'
    style = f'object-fit:{fit};object-position:{pos[0]:.1f}% {pos[1]:.1f}%;transform-origin:{origin}'
    out = f'<div class="pbg" id="{p}bg" style="left:-120px;top:-120px;width:{W_ + 240}px;height:{H_ + 240}px;background-image:url(\'{src}\')"></div>'
    inner = f'<img class="pimb" src="{src}">'
    dur = max(e - t, .8)
    if look == 'depth':
        for k, layer in enumerate(s['_layers']):
            inner += f'<img class="pim" id="{p}l{k}" src="{escape(layer)}" style="{style}">'
            js.f(f'#{p}l{k}', dict(scale=1, x=0), dict(scale=1.04 + .05 * k, x=-(12 + 22 * k)), t, dur, 'drift')
    elif look == 'cutout':
        inner = f'<img class="pim" id="{p}im" src="{src}" style="{style};filter:brightness(.42) blur(6px)">'
        words = (s.get('title') or '').replace('*', '')
        if words:
            inner += f'<div class="cbk" id="{p}w" style="top:{h * .18:.0f}px;width:{w}px">{txt(words, w - 60, 150 if W_ > BW else 110, "color:#fff")}</div>'
            js.arrive(f'#{p}w', t + .25, family='slide-from-edge', to=dict(opacity=.92), from_=dict(x=0, y=90, rotationY=0), d=.7, cascade=False)
        b = s.get('_bbox')
        if b:
            bx, by, bw, bh = vision.placed(b, wh, (w, h))
            inner += f'<i class="csh" id="{p}sh" style="left:{bx + bw * .1:.0f}px;top:{by + bh - 26:.0f}px;width:{bw * .8:.0f}px"></i>'
            js.f(f'#{p}sh', dict(opacity=0, scaleX=.5), dict(opacity=1, scaleX=1), t + .35, .6)
        inner += f'<img class="pim cut" id="{p}co" src="{escape(s["_cutout"])}" style="{style}">'
        js.arrive(f'#{p}co', t + .2, family='from-source', source=(0, 40), from_=dict(scale=.9, z=0), d=.6)  # the subject steps out of its photo
        js.f(f'#{p}im', dict(scale=1.06), dict(scale=1), t, dur, 'linear')
        js.to(f'#{p}co', dict(scale=1.05), t + .8, max(e - t - .8, .4), 'linear')
    else:
        inner += f'<img class="pim" id="{p}im" src="{src}" style="{style}">'
        js.f(f'#{p}im', dict(scale=1), dict(scale=1.14 if f else 1.07), t, dur, 'drift' if f else 'linear')
    out += box(f'{p}c', x, y, w, h, inner, 'card pcard') + _credit(p, s, x, y + h + 14, w)
    js.f(f'#{p}bg', dict(opacity=0), dict(opacity=1), t, .6)
    js.arrive(f'#{p}c', t, from_=dict(scale=.86, rotationX=10, z=-300), d=.8)
    for k in range(len(s['marks'])):
        js.emphasize(f'#{p}c', mk(s['marks'], k, t, e), 1.025)
    return out


MORE = (clip, gallery, spotlight, compare)
SOUND = dict(clip='pass', gallery='flip', spotlight='pop', compare='flip')
FIXED_MARKS = {'compare': 2}
EXTRA_MARK: dict = {}
CSS = """
.spd{position:absolute;width:28px;height:28px;border-radius:50%;box-shadow:0 0 0 8px rgba(255,255,255,.25),0 0 30px rgba(255,255,255,.6)}
.spl{position:absolute;width:4px;transform-origin:50% 0}
video.pim{object-fit:cover}
.cbk{position:absolute;left:0;display:flex;justify-content:center;text-shadow:0 10px 40px rgba(2,4,24,.6)}
.csh{position:absolute;height:52px;border-radius:50%;background:radial-gradient(closest-side,rgba(2,4,24,.75),rgba(2,4,24,0))}
img.cut{filter:drop-shadow(0 30px 40px rgba(2,4,24,.55))}
"""


def dress(html: str, s: dict, p: str) -> str:
    """An official photo or video inside a drawn object (a laptop lid, a phone, a browser, a player): the scene keeps
    its cards and shows the real thing behind them."""
    src = s.get('src')
    if not src:
        return html
    media = (f'<video class="dmed" src="{escape(src)}" muted playsinline data-start="{s["_t"]:.3f}" data-duration="{s["_d"]:.3f}" data-media-start="{s.get("_media_start") or 0:g}"></video>'
             if src.endswith('.mp4') else f'<img class="dmed" src="{escape(src)}">')
    phone = '<div class="scr" id="' + p + 'f0s"></div>'
    if phone in html:  # inside the first phone's screen: the photo lights up with it
        return html.replace(phone, phone[:-6] + media.replace('class="dmed"', 'class="dmed" style="opacity:.9"') + '</div>', 1)
    for hook in ('<div class="slots">', '<div class="scr" style="opacity:.55"></div>', '<div class="bd-media"></div>'):
        if hook in html:
            return html.replace(hook, media + hook, 1)
    return html
