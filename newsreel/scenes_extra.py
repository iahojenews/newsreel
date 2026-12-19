"""34 more scene kinds (same contract as scenes.py and scenes_more.py): charts, money, devices, the web, AI, safety and
media, so that each turn can show the object it talks about.

Types (number of words in `on`):
  pie        (n) items: [{value,label}]           a pie whose slices open        linechart (n) items: [{value,label}]   a line that climbs point by point
  thermometer(1) pct, label                       a thermometer that fills       battery   (1) pct, label               a battery that charges
  progress   (n) items: [{value,label}]           progress bars (percents)       scoreboard(2) left/right: {label,value} a scoreboard
  coin       (1) value, label                     a coin that flips to a value   cart      (n) items: [{icon,label}]    items dropped in a cart
  receipt    (n) name, items: [{label,value}]     a receipt that prints          envelope  (1) name, label              an envelope that opens
  bell       (n) items: [{label}]                 notifications under a bell     upload    (1) name, label              a file going up to the cloud
  cloud      (n) items: [{icon,label}]            services hanging from a cloud  server    (n) items: [{label}]         a rack whose servers light up
  chip       (1) name, label                      a chip whose circuits light    brain     (n) items: [{label}]         a neural net that lights up
  robot      (n) name, items: [{label}]           a robot that says things       code      (n) name, items: [{label}]   an editor that writes code
  browser    (n) name, items: [{icon,label}]      a browser page that loads      magnifier (n) items: [{icon,label}]    a lens that inspects items
  target     (1) name, label                      an arrow that hits the target  trophy    (1) name, label              a trophy that rises
  puzzle     (n) items: [{icon,label}]            pieces that fit together       gears     (n) items: [{label}]         gears that start turning
  conveyor   (n) name, items: [{icon,label}]      a belt that carries items      shield    (n) name, items: [{label}]   a shield that blocks threats
  eye        (n) items: [{icon,label}]            an eye that opens and sees     idcard    (n) name, items: [{label}]   an ID card filled in
  route      (n) items: [{label}]                 a route with stops             sliders   (n) items: [{label,value}]   sliders set to values
  folder     (n) name, items: [{icon,label}]      files that fly into a folder   megaphone (1) name, label              an announcement
  rating     (1) value, label                     stars that fill to a rating    video     (1) name, label              a player that starts playing
"""
import math

from .scenes import BH, BW, CYAN, GOLD, INK, MINT, PINK, RED, SOFT, box, fit, ico, mk, number, row, size, source_line, tile, txt
from html import escape

from .motion import ease, enters

C4 = (CYAN, PINK, GOLD, MINT)


def _num(v, default=0.0):
    n = number(str(v)) if v is not None else None
    return n[0] if n else default


def _cap(p, text, top, fs=46, color=SOFT):
    text = text or ''
    return (f'<div class="t" id="{p}cap" style="position:absolute;left:0;width:{BW}px;top:{top}px;text-align:center;color:{color};'
            f'font-size:{size(text, BW - 80, fs)}px">{escape(fit(text, BW - 80))}</div>')


def _enter(js, sel, t, kind=0):
    """The object's entrance, in the scene's family (motion.arrive); `kind` only sets the side it comes from."""
    js.arrive(sel, t, side=(1, -1, 1)[kind % 3])


# ---------- charts ----------
@enters('grow')
def pie(p, s, t, e, js):
    it = s['items']; n = len(it); vals = [max(_num(i['value'], 1), .01) for i in it]; tot = sum(vals); r = 220; L = 2 * math.pi * r
    h = f'<div class="free" id="{p}g" style="left:40px;top:120px;width:560px;height:560px"><svg viewBox="0 0 560 560" width="560"><circle cx="280" cy="280" r="{r}" fill="none" stroke="#2A387A" stroke-width="120"/>'
    acc = 0
    for k, v in enumerate(vals):
        h += (f'<circle id="{p}s{k}" cx="280" cy="280" r="{r}" fill="none" stroke="{C4[k % 4]}" stroke-width="120" stroke-dasharray="0 {L:.1f}" '
              f'transform="rotate({-90 + 360 * acc / tot:.1f} 280 280)"/>'); acc += v
    h += '</svg></div>'
    _enter(js, f'#{p}g', t, 2)
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); seg = L * vals[k] / tot; q = f'{p}l{k}'
        js.f(f'#{p}s{k}', dict(strokeDasharray=f'0 {L:.1f}'), dict(strokeDasharray=f'{seg:.1f} {L:.1f}'), a - .1, .6, 'enter')
        h += box(q, 620, 160 + k * 170, 250, 140, f'<div class="cc">{txt(i["value"], 220, 60, f"color:{C4[k % 4]}", "num")}{txt(i["label"], 220, 32, f"color:{SOFT}")}</div>')
        js.arrive(f'#{q}', a, family='slide-from-edge', from_=dict(x=120, rotationY=0), d=.45, ease_name='settle')
    return h


@enters('unfold')
def linechart(p, s, t, e, js):
    it = s['items']; n = len(it); vals = [_num(i['value']) for i in it]; top = max(vals) or 1; lo = min(0, min(vals))
    pts = [(80 + k * (720 / max(n - 1, 1)), 640 - 460 * (v - lo) / (top - lo or 1)) for k, v in enumerate(vals)]
    d = 'M' + ' L'.join(f'{x:.0f} {y:.0f}' for x, y in pts); L = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:])) or 1
    h = (f'<div class="free" id="{p}ch" style="left:0;top:0;width:{BW}px;height:{BH}px"><svg viewBox="0 0 {BW} {BH}" width="{BW}">'
         + ''.join(f'<line x1="60" y1="{y}" x2="840" y2="{y}" stroke="#2A387A" stroke-width="3"/>' for y in (180, 335, 490, 645))
         + f'<path id="{p}ln" d="{d}" fill="none" stroke="{CYAN}" stroke-width="12" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="{L:.0f}" stroke-dashoffset="{L:.0f}"/></svg></div>')
    js.arrive(f'#{p}ch', t, from_=dict(rotationX=-60), d=.6)  # the chart's grid unfolds; the line draws on the words
    done = 0
    for k, (i, (x, y)) in enumerate(zip(it, pts)):
        a = mk(s['marks'], k, t, e); q = f'{p}d{k}'
        if k:
            done += math.hypot(x - pts[k - 1][0], y - pts[k - 1][1]); js.to(f'#{p}ln', dict(strokeDashoffset=L - done), a - .3, .4, 'travel')
        h += f'<i class="tdot" id="{q}" style="left:{x - 24:.0f}px;top:{y - 24:.0f}px"></i>'
        h += f'<div class="pin" id="{q}l" style="left:{min(max(x - 110, 0), BW - 220):.0f}px;top:{y - 130 if y > 200 else y + 30:.0f}px">{txt(i["value"], 220, 46, f"color:{GOLD}", "num")}{txt(i.get("label") or "", 220, 28, f"color:{SOFT}")}</div>'
        js.f(f'#{q}', dict(scale=0), dict(scale=1), a, .35, 'settle'); js.arrive(f'#{q}l', a, family='from-source', source=(0, 60), from_=dict(scale=.5, z=0), d=.4)
    return h + source_line(p, s)


@enters('grow')
def thermometer(p, s, t, e, js):
    a = mk(s['marks'], 0, t, e); v = max(0, min(100, _num(s['pct'])))
    h = (f'<div class="free" id="{p}g" style="left:340px;top:40px;width:200px;height:560px"><div class="thb"></div>'
         f'<div class="thf" id="{p}f" style="background:linear-gradient(0deg,{RED},{GOLD})"></div><i class="thc" style="background:{RED}"></i></div>')
    h += f'<div class="cc" style="top:600px;height:200px">{txt(s["pct"], 600, 96, f"color:{GOLD}", "num", p + "v")}{txt(s.get("label") or "", 760, 38, f"color:{SOFT}")}</div>'
    _enter(js, f'#{p}g', t, 1)
    js.f(f'#{p}f', dict(scaleY=0), dict(scaleY=max(v / 100, .04)), a - .05, 1.0, 'enter'); js.count(f'#{p}v', s['pct'], a - .05, 1.0)
    return h


@enters('slide-from-edge')
def battery(p, s, t, e, js):
    a = mk(s['marks'], 0, t, e); v = max(0, min(100, _num(s['pct']))); c = MINT if v >= 50 else GOLD if v >= 20 else RED
    h = (f'<div class="free" id="{p}g" style="left:140px;top:150px;width:600px;height:300px"><div class="bat"></div><i class="batn"></i>'
         f'<div class="batf" id="{p}f" style="background:{c}"></div>{ico("lucide:zap", 120, INK)}</div>')
    h += f'<div class="cc" style="top:520px;height:240px">{txt(s["pct"], 600, 110, f"color:{c}", "num", p + "v")}{txt(s.get("label") or "", 760, 40, f"color:{SOFT}")}</div>'
    _enter(js, f'#{p}g', t, 0)
    js.f(f'#{p}f', dict(scaleX=0), dict(scaleX=max(v / 100, .03)), a - .05, 1.0, 'enter'); js.count(f'#{p}v', s['pct'], a - .05, 1.0)
    return h


@enters('slide-from-edge')
def progress(p, s, t, e, js):
    it = s['items']; n = len(it); rh = min(150, (BH - 80 - (n - 1) * 40) / n); y0 = (BH - n * rh - (n - 1) * 40) / 2; h = ''
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}r{k}'; v = max(0, min(100, _num(i['value']))); y = y0 + k * (rh + 40)
        h += box(q, 40, y, 800, rh, f'<div style="position:absolute;left:36px;top:18px">{txt(i["label"], 520, 38)}</div>'
                 f'<div style="position:absolute;right:36px;top:14px">{txt(i["value"], 200, 44, f"color:{C4[k % 4]}", "num", q + "v")}</div>'
                 f'<div class="pgt"><div class="pgf" id="{q}f" style="background:{C4[k % 4]}"></div></div>')
        js.arrive(f'#{q}', t + .1 * k, from_=dict(x=-160, rotationY=0), d=.5)
        js.f(f'#{q}f', dict(scaleX=0), dict(scaleX=max(v / 100, .02)), a - .05, .8, 'enter'); js.count(f'#{q}v', i['value'], a - .05, .8)
    return h


@enters('unfold')
def scoreboard(p, s, t, e, js):
    h = box(f'{p}b', 40, 120, 800, 520, '', 'card hot')
    _enter(js, f'#{p}b', t, 2)
    for k, key in enumerate(('left', 'right')):
        i = s[key]; a = mk(s['marks'], k, t, e); q = f'{p}s{k}'; x = 70 + k * 400
        h += (f'<div class="cc" id="{q}" style="left:{x}px;top:150px;width:340px;height:460px;right:auto;bottom:auto">{txt(i["label"], 320, 46, f"color:{SOFT}")}'
              f'<div class="sbd">{txt(i["value"], 280, 130, f"color:{(PINK, CYAN)[k]}", "num", q + "v")}</div></div>')
        js.f(f'#{q}', dict(opacity=0, rotationX=-90), dict(opacity=1, rotationX=0), a - .1, .55, 'settle'); js.count(f'#{q}v', i['value'], a, .7)
    return h + f'<i class="sbx" style="left:438px;top:200px"></i>'


# ---------- money and shopping ----------
@enters('drop')
def coin(p, s, t, e, js):
    a = mk(s['marks'], 0, t, e)
    h = (f'<div class="coin" id="{p}c" style="left:240px;top:60px"><div class="cc">{txt(s["value"], 320, 120, "color:#070B24", "num", p + "v")}</div></div>')
    h += _cap(p, s.get('label'), 560)
    js.arrive(f'#{p}c', t, from_=dict(y=-400, rotationZ=0), d=.6, cascade=False)
    js.to(f'#{p}c', dict(rotationY=720), a - .5, .6, 'travel'); js.hold(a + .7, 1.0); js.count(f'#{p}v', s['value'], a, .6)
    js.reveal(f'#{p}cap', a + .2, 'left', .4)
    return h + js.burst(p, 440, 260, a + .1, GOLD, p)


@enters('drop')
def cart(p, s, t, e, js):
    it = s['items']; n = len(it)
    h = (f'<div class="free" id="{p}k" style="left:170px;top:330px;width:540px;height:420px"><svg viewBox="0 0 540 420" width="540">'
         f'<path d="M10 30 H90 L150 300 H460 L510 110 H120" fill="none" stroke="{CYAN}" stroke-width="18" stroke-linejoin="round" stroke-linecap="round"/>'
         f'<circle cx="190" cy="370" r="34" fill="{GOLD}"/><circle cx="420" cy="370" r="34" fill="{GOLD}"/></svg></div>')
    _enter(js, f'#{p}k', t, 0)
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}i{k}'; x = 470 + (k - (n - 1) / 2) * min(110, 300 / max(n - 1, 1))
        h += (f'<div class="chip" id="{q}" style="left:{x - 100:.0f}px;top:{530 - k * 55}px;width:200px;border-color:{C4[k % 4]};'
              f'transform:rotate({(-1) ** k * 6}deg)">{ico(i["icon"], 44, C4[k % 4])}{txt(i["label"], 130, 30)}</div>')
        js.arrive(f'#{q}', a - .15, from_=dict(y=-420), d=.55)
    return h


@enters('type-on')
def receipt(p, s, t, e, js):
    it = s['items']; n = len(it); rh = 92
    h = (f'<div class="rcp" id="{p}r" style="left:190px;top:40px;width:500px;height:{170 + n * rh}px"><div class="cc" style="height:120px;bottom:auto">{txt(s.get("name") or "", 440, 46, "color:#070B24")}</div>')
    for k, i in enumerate(it):
        h += (f'<div class="rcl" id="{p}l{k}" style="top:{130 + k * rh}px">{txt(i["label"], 280, 34, "color:#33447F")}'
              f'{txt(i.get("value") or "", 160, 40, "color:#070B24", "num")}</div>')
    h += '</div>'
    js.f(f'#{p}r', dict(opacity=1, clipPath='inset(0 0 100% 0)'), dict(clipPath='inset(0 0 0% 0)'), t, max(mk(s['marks'], n - 1, t, e) - t, .6), 'linear')
    for k in range(n):
        js.arrive(f'#{p}l{k}', mk(s['marks'], k, t, e) - .05, d=.3)
    return h


# ---------- messages ----------
@enters('unfold')
def envelope(p, s, t, e, js):
    a = mk(s['marks'], 0, t, e)
    h = (f'<div class="free" id="{p}g" style="left:150px;top:180px;width:580px;height:400px">'
         f'<div class="ltr" id="{p}l">{txt(s.get("name") or "", 420, 46, "color:#070B24")}</div><div class="env"></div>'
         f'<div class="envf" id="{p}f"></div></div>')
    h += _cap(p, s.get('label'), 640)
    _enter(js, f'#{p}g', t, 1)
    js.f(f'#{p}f', dict(rotationX=0), dict(rotationX=180), a - .2, .45, 'travel')
    js.to(f'#{p}l', dict(zIndex=5), a + .2, .01); js.move(f'#{p}l', a + .2, dict(y=-230), .6, 'settle'); js.reveal(f'#{p}cap', a + .5, 'left', .4)
    return h


@enters('drop')
def bell(p, s, t, e, js):
    it = s['items']; n = len(it)
    h = f'<div class="free" id="{p}b" style="left:380px;top:20px;width:120px;height:120px">{ico("lucide:bell", 120, GOLD)}</div>'
    _enter(js, f'#{p}b', t, 2)
    rh = min(150, (BH - 220 - (n - 1) * 24) / n)
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}n{k}'
        h += box(q, 60, 190 + k * (rh + 24), 760, rh, f'<div class="rowc">{ico("lucide:bell-ring", 60, C4[k % 4])}{txt(i["label"], 580, 44)}</div>')
        js.arrive(f'#{q}', a - .1, source=(0, -140), from_=dict(scale=.8, z=0), family='from-source', d=.5, anticipate=f'#{p}b')
        js.append(f'tl.to("#{p}b",{{rotation:16,duration:.07,yoyo:true,repeat:5,transformOrigin:"50% 10%"}},{a - .1:.3f});')
    return h


@enters('from-source')
def upload(p, s, t, e, js):
    a = mk(s['marks'], 0, t, e)
    h = f'<div class="free" id="{p}cl" style="left:300px;top:0;width:280px;height:280px">{ico("lucide:cloud", 280, CYAN)}</div>'
    h += tile(f'{p}f', 330, 500, 220, 'lucide:file-up', s.get('name') or '', GOLD)
    h += f'<div class="pgt" style="left:140px;top:300px;width:600px;position:absolute"><div class="pgf" id="{p}pb" style="background:{MINT}"></div></div>'
    h += _cap(p, s.get('label'), 360)
    _enter(js, f'#{p}cl', t, 2); js.arrive(f'#{p}f', t + .15, family='drop')
    js.f(f'#{p}pb', dict(scaleX=0), dict(scaleX=1), a - .1, .9, 'travel')
    js.leave(f'#{p}f', a + .5, 'from-source', .55, to=dict(y=-400))  # it goes into the cloud; js.emphasize(f'#{p}cl', a + 1, 1.1); js.reveal(f'#{p}cap', a + .9, 'left', .4)
    return h


# ---------- infrastructure and AI ----------
@enters('drop')
def cloud(p, s, t, e, js):
    it = s['items']; n = len(it); w, gap, x0 = row(n, 220, 30)
    h = f'<div class="free" id="{p}cl" style="left:300px;top:0;width:280px;height:280px">{ico("lucide:cloud", 280, CYAN)}</div>'
    _enter(js, f'#{p}cl', t, 2)
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}i{k}'; x = x0 + k * (w + gap)
        h += f'<i class="wire" id="{q}w" style="left:{x + w / 2 - 3:.0f}px;top:240px;height:{220:.0f}px"></i>'
        h += box(q, x, 460, w, 260, f'<div class="cc">{ico(i["icon"], 76, C4[k % 4])}{txt(i["label"], w - 24, 36, "margin-top:12px")}</div>')
        js.f(f'#{q}w', dict(scaleY=0), dict(scaleY=1), a - .2, .3); js.arrive(f'#{q}', a - .05, from_=dict(y=-200), d=.5)
    return h


@enters('slide-from-edge')
def server(p, s, t, e, js):
    it = s['items']; n = len(it); rh = min(150, (BH - 100 - (n - 1) * 20) / n); y0 = (BH - n * rh - (n - 1) * 20) / 2; h = ''
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}r{k}'
        h += box(q, 120, y0 + k * (rh + 20), 640, rh, f'<div class="rowc">' + ''.join(f'<i class="led" id="{q}l{j}"></i>' for j in range(3))
                 + f'{txt(i["label"], 380, 44)}<div class="vents"></div></div>', 'card', 'border-radius:18px')
        js.arrive(f'#{q}', t + .1 * k, to=dict(rotationY=-6), d=.55)
        for j in range(3):
            js.to(f'#{q}l{j}', dict(backgroundColor=(MINT, CYAN, GOLD)[j]), a + .08 * j, .15)
    return h


@enters('assemble')
def chip(p, s, t, e, js):
    a = mk(s['marks'], 0, t, e); lines = ''
    for k in range(6):
        for side in range(4):
            o = 210 + k * 32
            x1, y1, x2, y2 = [(o, 230, o, 60), (o, 570, o, 740), (230, o, 60, o), (650, o, 820, o)][side]
            lines += f'<line class="{p}tr" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{CYAN}" stroke-width="6" stroke-dasharray="180" stroke-dashoffset="180" stroke-linecap="round"/>'
    h = f'<div class="free" style="left:0;top:0;width:{BW}px;height:{BH}px"><svg viewBox="0 0 {BW} {BH}" width="{BW}">{lines}</svg></div>'
    h += box(f'{p}c', 230, 230, 420, 340, f'<div class="cc">{ico("lucide:cpu", 120, GOLD)}{txt(s.get("name") or "", 380, 48, "margin-top:14px")}</div>', 'card hot')
    h += _cap(p, s.get('label'), 750, 38)
    _enter(js, f'#{p}c', t, 2)
    js.append(f'tl.to(".{p}tr",{{strokeDashoffset:0,duration:.6,stagger:.015,ease:{ease("enter")}}},{a - .1:.3f});')
    js.emphasize(f'#{p}c', a + .4, 1.08); js.reveal(f'#{p}cap', a + .3, 'left', .4)
    return h


@enters('assemble')
def brain(p, s, t, e, js):
    it = s['items']; n = len(it); nodes = [(70, 200), (70, 400), (70, 600), (270, 130), (270, 320), (270, 510), (270, 700), (470, 280), (470, 520)]
    links = [(a, b) for a in range(3) for b in range(3, 7)] + [(a, b) for a in range(3, 7) for b in range(7, 9)]
    h = f'<div class="free" id="{p}net" style="left:0;top:0;width:{BW}px;height:{BH}px"><svg viewBox="0 0 {BW} {BH}" width="{BW}">'
    for k, (a_, b_) in enumerate(links):
        (x1, y1), (x2, y2) = nodes[a_], nodes[b_]; h += f'<line class="{p}ln" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#33447F" stroke-width="5"/>'
    h += ''.join(f'<circle class="{p}nd" cx="{x}" cy="{y}" r="30" fill="#17206A" stroke="{CYAN}" stroke-width="6"/>' for x, y in nodes) + '</svg></div>'
    js.f(f'.{p}nd', dict(scale=0, transformOrigin='50% 50%'), dict(scale=1, transformOrigin='50% 50%', stagger=1 / 30), t + .2, .5, 'settle')  # the net assembles node by node
    js.arrive(f'#{p}net', t, from_=dict(scale=.9), cascade=False)
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}o{k}'
        js.append(f'tl.to(".{p}ln",{{stroke:"{C4[k % 4]}",duration:.25,stagger:.01}},{a - .1:.3f});')
        y = (BH - n * 130 + 30) / 2 + k * 130
        h += f'<div class="chip" id="{q}" style="left:540px;top:{y:.0f}px;width:330px;height:100px;border-color:{C4[k % 4]}">{txt(i["label"], 300, 44)}</div>'
        js.arrive(f'#{q}', a, family='grow', from_=dict(scale=.5), d=.4)
    return h


@enters('assemble')
def robot(p, s, t, e, js):
    it = s['items']; n = len(it)
    h = box(f'{p}r', 40, 300, 300, 330, f'<div class="cc">{ico("lucide:bot", 200, CYAN)}{txt(s.get("name") or "", 260, 40)}</div>', 'card hot')
    _enter(js, f'#{p}r', t, 0)
    bh = min(160, (BH - 60 - (n - 1) * 26) / n); y0 = (BH - n * bh - (n - 1) * 26) / 2
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}b{k}'
        h += box(q, 370, y0 + k * (bh + 26), 480, bh, f'<div class="rowc" style="padding:0 30px">{txt(i["label"], 420, 40)}</div>', 'card', 'border-radius:44px 44px 44px 8px')
        js.arrive(f'#{q}', a - .1, family='from-source', source=(-120, 0), from_=dict(scale=.3, z=0), d=.45)  # a speech bubble out of the robot; js.emphasize(f'#{p}r .ic', a, 1.1)
    return h


@enters('type-on')
def code(p, s, t, e, js):
    it = s['items']; rows = ''
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}l{k}'; text = fit(i['label'], 640, 44)
        rows += (f'<div class="cdl"><span class="cdn">{k + 1}</span><span style="color:{C4[k % 4]}">›</span><span id="{q}">'
                 + ''.join(f'<span class="ch">{escape(c) if c != " " else "&nbsp;"}</span>' for c in text) + '</span></div>')
        js.append(f'tl.fromTo("#{q} .ch",{{opacity:0}},{{opacity:1,duration:.01,stagger:{min(.035, 1 / max(len(text), 1)):.3f}}},{a - .05:.3f});')
    h = box(f'{p}c', 30, 100, 820, 600, f'<div class="bar"><i class="dot3" style="background:{RED}"></i><i class="dot3" style="background:{GOLD}"></i><i class="dot3" style="background:{MINT}"></i>'
            f'{txt(s.get("name") or "", 520, 34)}</div><div class="bd">{rows}</div>', 'card win')
    _enter(js, f'#{p}c', t, 0)
    return h


@enters('unfold')
def browser(p, s, t, e, js):
    it = s['items']; n = len(it); url = fit(s.get('name') or '', 560, 32)
    h = box(f'{p}c', 30, 70, 820, 660, f'<div class="bar"><i class="dot3" style="background:{RED}"></i><i class="dot3" style="background:{GOLD}"></i><i class="dot3" style="background:{MINT}"></i>'
            f'<div class="url">{ico("lucide:lock", 30, MINT)}<span class="t" style="font-size:{size(url, 520, 32)}px">{escape(url)}</span></div></div>'
            '<div class="bd-media"></div>', 'card win')
    _enter(js, f'#{p}c', t, 1)
    rh = min(150, (520 - (n - 1) * 22) / n)
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}r{k}'
        h += box(q, 80, 190 + k * (rh + 22), 720, rh, f'<div class="rowc">{ico(i["icon"], 66, C4[k % 4])}{txt(i["label"], 520, 44)}</div>', 'card', 'background:rgba(7,11,36,.6)')
        js.arrive(f'#{q}', a - .1, family='type-on', d=.4)  # the page loads block by block
    return h


@enters('slide-from-edge')
def magnifier(p, s, t, e, js):
    it = s['items']; n = len(it); w, gap, x0 = row(n, 240, 30); h = ''
    for k, i in enumerate(it):
        q = f'{p}i{k}'
        h += box(q, x0 + k * (w + gap), 420, w, 280, f'<div class="cc">{ico(i["icon"], 80, SOFT)}{txt(i["label"], w - 24, 38, "margin-top:12px")}</div>')
        js.arrive(f'#{q}', t + .1 * k, family='drop', to=dict(opacity=.55), from_=dict(y=-160), d=.45, ease_name='settle')
    h += f'<div class="free" id="{p}m" style="left:{x0 + w / 2 - 150:.0f}px;top:120px;width:300px;height:300px">{ico("lucide:search", 300, GOLD)}</div>'
    js.arrive(f'#{p}m', t, from_=dict(scale=.4), d=.5)
    for k in range(n):
        a = mk(s['marks'], k, t, e)
        js.move(f'#{p}m', a - .3, dict(x=k * (w + gap)), .4); js.to(f'#{p}i{k}', dict(opacity=1, borderColor=GOLD, scale=1.06), a, .3)
    return h


# ---------- goals ----------
@enters('from-source')
def target(p, s, t, e, js):
    a = mk(s['marks'], 0, t, e)
    rings = ''.join(f'<circle cx="300" cy="300" r="{r}" fill="{c}"/>' for r, c in ((280, RED), (210, INK), (140, RED), (70, INK)))
    h = f'<div class="free" id="{p}tg" style="left:140px;top:60px;width:600px;height:600px"><svg viewBox="0 0 600 600" width="600">{rings}</svg></div>'
    h += f'<div class="arrow" id="{p}ar" style="left:430px;top:340px"></div>'
    h += _cap(p, s.get('name') or s.get('label'), 690, 50, INK)
    _enter(js, f'#{p}tg', t, 2)
    js.arrive(f'#{p}ar', a - .25, source=(700, -500), from_=dict(scale=1, z=0), d=.3, ease_name='exit')  # the arrow flies in and hits
    js.emphasize(f'#{p}tg', a + .05, 1.05); js.reveal(f'#{p}cap', a + .2, 'left', .4)
    return h + js.burst(p, 440, 360, a + .05, GOLD, p)


@enters('grow')
def trophy(p, s, t, e, js):
    a = mk(s['marks'], 0, t, e)
    h = f'<div class="free" id="{p}tr" style="left:240px;top:40px;width:400px;height:400px">{ico("lucide:trophy", 400, GOLD)}</div>'
    h += box(f'{p}b', 190, 470, 500, 140, f'<div class="cc">{txt(s.get("name") or "", 440, 54)}</div>', 'card hot')
    h += _cap(p, s.get('label'), 650, 40)
    js.arrive(f'#{p}b', t, family='slide-from-edge', from_=dict(x=0, y=200, rotationY=0), d=.5)
    js.arrive(f'#{p}tr', a - .1, from_=dict(y=300, scale=.4), anticipate=f'#{p}b'); js.hold(a + .7, 1.0)
    js.reveal(f'#{p}cap', a + .3, 'left', .4)
    return h + js.burst(p, 440, 220, a + .4, GOLD, p, 26)


@enters('assemble')
def puzzle(p, s, t, e, js):
    it = s['items'][:4]; n = len(it); pos = [(150, 140), (450, 140), (150, 440), (450, 440)]; h = ''
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}z{k}'; x, y = pos[k]; c = C4[k % 4]
        h += box(q, x, y, 290, 290, f'<div class="cc">{ico(i["icon"], 90, c)}{txt(i["label"], 250, 38, "margin-top:12px")}</div>', 'card', f'border-color:{c};border-radius:30px')
        js.arrive(f'#{q}', a - .2, from_=dict(x=(-1) ** k * 400, y=(-1) ** (k // 2) * 300, rotationZ=(-1) ** k * 40, rotationY=0, z=0, scale=1), d=.55)
    return h + js.burst(p, 440, 440, mk(s['marks'], n - 1, t, e) + .3, CYAN, p)


@enters('assemble')
def gears(p, s, t, e, js):
    it = s['items']; n = len(it); h = ''
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}g{k}'; cw = (BW - 40) / n; sz = min(300, cw - 10)
        x = 20 + k * cw + (cw - sz) / 2; y = 120 + (k % 2) * 160
        h += (f'<div class="free" id="{q}" style="left:{x:.0f}px;top:{y}px;width:{sz:.0f}px;height:{sz + 110:.0f}px">{ico("lucide:cog", sz, C4[k % 4])}'
              f'<div style="text-align:center">{txt(i["label"], sz, 44)}</div></div>')
        js.arrive(f'#{q}', t + .1 * k, from_=dict(scale=.3), side=(-1) ** k, d=.5)
        js.append(f'tl.fromTo("#{q} .ic",{{rotation:0}},{{rotation:{(-1) ** k * 360},duration:{max(e - a, .8):.2f},ease:{ease("linear")}}},{a:.3f});')
    return h


@enters('slide-from-edge')
def conveyor(p, s, t, e, js):
    it = s['items']; n = len(it)
    h = f'<div class="belt" id="{p}bt" style="left:20px;top:520px;width:640px"></div>'
    h += tile(f'{p}x', 640, 400, 220, 'lucide:package', s.get('name') or '', GOLD, 'card hot')
    _enter(js, f'#{p}bt', t, 1); _enter(js, f'#{p}x', t + .1, 2)
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}i{k}'
        h += box(q, 30, 370, 150, 150, f'<div class="cc">{ico(i["icon"], 60, C4[k % 4])}{txt(i["label"], 130, 26, "margin-top:6px")}</div>')
        js.arrive(f'#{q}', a - .3, family='drop', from_=dict(y=-200), d=.3)
        js.move(f'#{q}', a + .1, dict(x=520, scale=.5, opacity=0), .9, 'exit', anticipate=False); js.emphasize(f'#{p}x', a + 1, 1.08)
    return h


# ---------- safety and identity ----------
@enters('grow')
def shield(p, s, t, e, js):
    it = s['items']; n = len(it)
    h = f'<div class="free" id="{p}sh" style="left:260px;top:140px;width:360px;height:420px">{ico("lucide:shield-check", 360, MINT)}</div>'
    h += _cap(p, s.get('name'), 640, 46, INK)
    _enter(js, f'#{p}sh', t, 2); js.reveal(f'#{p}cap', t + .3, 'left', .4)
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}a{k}'; left = k % 2 == 0; y = 120 + k * 170
        h += f'<div class="chip" id="{q}" style="left:{0 if left else 640}px;top:{y}px;width:240px;border-color:{RED}">{txt(i["label"], 210, 30)}</div>'
        js.arrive(f'#{q}', a - .3, family='slide-from-edge', to=dict(x=60 if left else -60), from_=dict(x=-300 if left else 300, rotationY=0), d=.3, ease_name='exit', cascade=False)
        js.to(f'#{q}', dict(x=-200 if left else 200, opacity=.25, rotationZ=-25 if left else 25), a, .35, 'enter'); js.emphasize(f'#{p}sh', a, 1.08)
    return h


@enters('unfold')
def eye(p, s, t, e, js):
    it = s['items']; n = len(it); w, gap, x0 = row(n, 240, 30)
    h = (f'<div class="free" id="{p}e" style="left:190px;top:40px;width:500px;height:300px"><svg viewBox="0 0 500 300" width="500">'
         f'<path d="M20 150 Q250 -40 480 150 Q250 340 20 150 Z" fill="rgba(17,24,78,.95)" stroke="{CYAN}" stroke-width="12"/>'
         f'<circle id="{p}pu" cx="250" cy="150" r="70" fill="{CYAN}"/><circle cx="250" cy="150" r="30" fill="#070B24"/></svg>'
         f'<div class="lid2" id="{p}lid"></div></div>')
    js.arrive(f'#{p}e', t, family='grow', from_=dict(scale=.6), d=.5); js.f(f'#{p}lid', dict(scaleY=1), dict(scaleY=0), t + .4, .4, 'enter')
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}i{k}'; x = x0 + k * (w + gap)
        h += box(q, x, 430, w, 280, f'<div class="cc">{ico(i["icon"], 80, C4[k % 4])}{txt(i["label"], w - 24, 38, "margin-top:12px")}</div>')
        js.arrive(f'#{q}', a - .1, from_=dict(rotationX=-96), d=.45)
        js.move(f'#{p}e', a - .15, dict(x=(x + w / 2 - BW / 2) * .25), .35)
    return h


@enters('type-on')
def idcard(p, s, t, e, js):
    it = s['items']; n = len(it)
    h = box(f'{p}c', 60, 110, 760, 560, f'<div class="bar">{ico("lucide:id-card", 50, CYAN)}{txt(s.get("name") or "", 560, 42)}</div>'
            f'<div class="idp">{ico("lucide:user-round", 150, SOFT)}</div>', 'card')
    _enter(js, f'#{p}c', t, 0)
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}f{k}'
        h += f'<div class="idf" id="{q}" style="left:330px;top:{230 + k * 120}px">{txt(i["label"], 440, 40)}</div>'
        js.arrive(f'#{q}', a - .05, d=.45)
    return h


@enters('type-on')
def route(p, s, t, e, js):
    it = s['items']; n = len(it); pts = [(100 + k * (680 / max(n - 1, 1)), 560 - (k % 2) * 300 if n > 1 else 400) for k in range(n)]
    d = 'M' + ' '.join(f'{x:.0f} {y:.0f}' if k == 0 else f'Q {(pts[k - 1][0] + x) / 2:.0f} {(y if k % 2 else pts[k - 1][1]):.0f} {x:.0f} {y:.0f}' for k, (x, y) in enumerate(pts))
    h = (f'<div class="free" style="left:0;top:0;width:{BW}px;height:{BH}px"><svg viewBox="0 0 {BW} {BH}" width="{BW}">'
         f'<path id="{p}rt" d="{d}" fill="none" stroke="{SOFT}" stroke-width="10" stroke-dasharray="22 18" pathLength="1000"/></svg></div>')
    js.arrive(f'#{p}rt', t, d=.5)  # the road types itself on
    for k, (i, (x, y)) in enumerate(zip(it, pts)):
        a = mk(s['marks'], k, t, e); q = f'{p}s{k}'
        h += f'<div class="pin" id="{q}" style="left:{min(max(x - 110, 0), BW - 220):.0f}px;top:{y - 150:.0f}px">{ico("lucide:map-pin", 80, C4[k % 4])}{txt(i["label"], 220, 34)}</div>'
        js.arrive(f'#{q}', a - .1, family='drop', from_=dict(y=-120, rotationZ=0), d=.5)
        js.move(f'#{p}car', a - .4, dict(x=x - pts[0][0], y=y - pts[0][1]), .45)
    return h + f'<div class="tok" id="{p}car" style="left:{pts[0][0] - 36:.0f}px;top:{pts[0][1] - 36:.0f}px"></div>'


@enters('slide-from-edge')
def sliders(p, s, t, e, js):
    it = s['items']; n = len(it); rh = min(170, (BH - 80 - (n - 1) * 30) / n); y0 = (BH - n * rh - (n - 1) * 30) / 2; h = ''
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}s{k}'; v = max(0, min(100, _num(i.get('value'), 50))); y = y0 + k * (rh + 30)
        h += (f'<div class="free" id="{q}" style="left:60px;top:{y:.0f}px;width:760px;height:{rh:.0f}px">{txt(i["label"], 600, 40)}'
              f'<div class="sltr"><div class="slf" id="{q}f" style="background:{C4[k % 4]}"></div></div><i class="slk" id="{q}k"></i></div>')
        js.arrive(f'#{q}', t + .1 * k, from_=dict(x=-300 if k % 2 else 300, rotationY=0), side=-1 if k % 2 else 1, d=.55)
        js.f(f'#{q}f', dict(scaleX=.5), dict(scaleX=max(v / 100, .02)), a - .1, .6, 'travel')
        js.f(f'#{q}k', dict(x=380), dict(x=760 * v / 100), a - .1, .6, 'travel')
    return h


@enters('from-source')
def folder(p, s, t, e, js):
    it = s['items']; n = len(it)
    h = f'<div class="free" id="{p}fd" style="left:250px;top:300px;width:380px;height:380px">{ico("lucide:folder-open", 380, GOLD)}</div>'
    h += _cap(p, s.get('name'), 700, 46, INK)
    _enter(js, f'#{p}fd', t, 2); js.reveal(f'#{p}cap', t + .3, 'left', .4)
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}f{k}'; x = 40 + k * (640 / max(n, 1))
        h += box(q, x, 40, 190, 200, f'<div class="cc">{ico(i["icon"], 70, C4[k % 4])}{txt(i["label"], 170, 30, "margin-top:8px")}</div>')
        js.arrive(f'#{q}', a - .35, family='drop', from_=dict(y=-120, rotationZ=0), d=.3, ease_name='settle')
        js.move(f'#{q}', a + .05, dict(x=345 - x, y=330, scale=.35, opacity=0, rotationZ=(-1) ** k * 30), .5, 'exit'); js.emphasize(f'#{p}fd', a + .5, 1.06)
    return h


# ---------- media ----------
@enters('from-source')
def megaphone(p, s, t, e, js):
    a = mk(s['marks'], 0, t, e)
    h = f'<div class="free" id="{p}m" style="left:60px;top:160px;width:360px;height:360px">{ico("lucide:megaphone", 360, PINK)}</div>'
    h += ''.join(f'<i class="wave" id="{p}w{k}" style="left:{400 + k * 70}px;top:{340 - 60 - k * 50}px;width:{120 + k * 100}px;height:{120 + k * 100}px"></i>' for k in range(3))
    h += box(f'{p}b', 360, 540, 480, 170, f'<div class="cc">{txt(s.get("name") or "", 420, 54)}</div>', 'card hot')
    h += _cap(p, s.get('label'), 740, 36)
    _enter(js, f'#{p}m', t, 0)
    js.append(f'tl.fromTo("#{p}w0,#{p}w1,#{p}w2",{{opacity:0,scale:.3}},{{opacity:1,scale:1,duration:.45,stagger:.12,ease:{ease("enter")}}},{a - .1:.3f});')
    js.arrive(f'#{p}b', a + .2, source=(-260, 0), from_=dict(scale=.4, z=0), d=.5, anticipate=f'#{p}m'); js.reveal(f'#{p}cap', a + .5, 'left', .4)
    return h


@enters('grow')
def rating(p, s, t, e, js):
    a = mk(s['marks'], 0, t, e); v = max(0, min(5, _num(s['value']))); h = ''
    for k in range(5):
        q = f'{p}s{k}'; fill = max(0, min(1, v - k))
        h += (f'<div class="free" id="{q}" style="left:{40 + k * 165}px;top:180px;width:150px;height:150px">{ico("lucide:star", 150, "#33447F")}'
              f'<div class="stf" id="{q}f" style="width:0%">{ico("lucide:star", 150, GOLD)}</div></div>')
        js.arrive(f'#{q}', t + .06 * k, from_=dict(y=100, rotationZ=-40), d=.45)
        if fill: js.to(f'#{q}f', dict(width=f'{fill * 100:.0f}%'), a + .12 * k, .25)
    h += f'<div class="cc" style="top:400px;height:300px">{txt(s["value"], 600, 130, f"color:{GOLD}", "num", p + "v")}{txt(s.get("label") or "", 760, 40, f"color:{SOFT}")}</div>'
    js.count(f'#{p}v', s['value'], a, .8)
    return h


@enters('unfold')
def video(p, s, t, e, js):
    a = mk(s['marks'], 0, t, e)
    h = box(f'{p}v', 40, 90, 800, 470, f'<div class="scr" style="opacity:.55"></div><div class="cc">{txt(s.get("name") or "", 700, 56)}</div>'
            f'<div class="play" id="{p}pl">{ico("lucide:play", 110, "#070B24")}</div>'
            f'<div class="pgt" style="position:absolute;left:40px;right:40px;bottom:30px;top:auto;width:auto"><div class="pgf" id="{p}pb" style="background:{RED}"></div></div>', 'card')
    h += _cap(p, s.get('label'), 620, 42)
    _enter(js, f'#{p}v', t, 0)
    js.to(f'#{p}pl', dict(scale=0, opacity=0), a, .35, 'exit'); js.f(f'#{p}pb', dict(scaleX=0), dict(scaleX=1), a, max(e - a, .8), 'linear')
    js.reveal(f'#{p}cap', a + .2, 'left', .4)
    return h


MORE = (pie, linechart, thermometer, battery, progress, scoreboard, coin, cart, receipt, envelope, bell, upload, cloud, server, chip, brain,
        robot, code, browser, magnifier, target, trophy, puzzle, gears, conveyor, shield, eye, idcard, route, sliders, folder, megaphone, rating, video)
SOUND = dict(pie='pop', linechart='rise', thermometer='rise', battery='rise', progress='rise', scoreboard='flip', coin='flip', cart='drop',
             receipt='click', envelope='flip', bell='chime', upload='rise', cloud='drop', server='click', chip='rise', brain='pop', robot='chime',
             code='click', browser='pop', magnifier='click', target='thud', trophy='chime', puzzle='thud', gears='click', conveyor='drop',
             shield='thud', eye='pop', idcard='click', route='pop', sliders='click', folder='drop', megaphone='crack', rating='chime', video='pop')
FIXED_MARKS = {'thermometer': 1, 'battery': 1, 'coin': 1, 'envelope': 1, 'upload': 1, 'chip': 1, 'target': 1, 'trophy': 1, 'megaphone': 1,
               'rating': 1, 'video': 1, 'scoreboard': 2}
CSS = """
.thb{position:absolute;left:60px;top:0;width:80px;height:440px;border-radius:40px;background:#17206A;border:6px solid #8FA4E8}
.thf{position:absolute;left:78px;top:18px;width:44px;height:410px;border-radius:22px;transform-origin:50% 100%}
.thc{position:absolute;left:20px;top:400px;width:160px;height:160px;border-radius:50%;border:6px solid #8FA4E8}
.bat{position:absolute;left:0;top:0;width:560px;height:300px;border-radius:44px;border:16px solid #8FA4E8;box-sizing:border-box}.batn{position:absolute;left:560px;top:100px;width:40px;height:100px;border-radius:0 16px 16px 0;background:#8FA4E8}
.batf{position:absolute;left:30px;top:30px;width:500px;height:240px;border-radius:24px;transform-origin:0 50%}.bat~.ic{position:absolute;left:220px;top:90px}
.pgt{position:absolute;left:36px;right:36px;bottom:22px;height:26px;border-radius:13px;background:#17206A;overflow:hidden}.pgf{width:100%;height:100%;border-radius:13px;transform-origin:0 50%}
.sbd{margin-top:20px;padding:10px 30px;border-radius:24px;background:rgba(7,11,36,.7)}.sbx{position:absolute;width:6px;height:400px;background:#33447F}
.coin{position:absolute;width:400px;height:400px;border-radius:50%;background:radial-gradient(circle at 35% 30%,#FFF1C2,#F2C66D 45%,#B8862F);border:14px solid #FFE08A;box-shadow:0 40px 80px rgba(2,4,24,.6)}
.rcp{position:absolute;background:#F7F8FC;border-radius:16px 16px 0 0;box-shadow:0 40px 80px rgba(2,4,24,.6);overflow:hidden}
.rcl{position:absolute;left:36px;right:36px;height:80px;display:flex;align-items:center;justify-content:space-between;border-top:3px dashed #AEBBE0}
.env{position:absolute;left:0;top:120px;width:580px;height:280px;border-radius:20px;background:linear-gradient(150deg,#30429E,#11184E);border:4px solid #8FA4E8}
.envf{position:absolute;left:0;top:120px;width:580px;height:200px;background:#55CEED;clip-path:polygon(0 0,100% 0,50% 100%);transform-origin:50% 0}
.ltr{position:absolute;left:60px;top:140px;width:460px;height:220px;border-radius:14px;background:#F7F8FC;display:flex;align-items:center;justify-content:center}
.wire{position:absolute;width:6px;background:#55CEED;transform-origin:50% 0}
.led{width:22px;height:22px;border-radius:50%;background:#33447F;flex:none}.vents{margin-left:auto;width:90px;height:50px;background:repeating-linear-gradient(90deg,#33447F 0 8px,transparent 8px 16px)}
.dot3{width:20px;height:20px;border-radius:50%;flex:none}.url{flex:1;display:flex;align-items:center;gap:12px;margin-left:20px;padding:8px 20px;border-radius:24px;background:rgba(7,11,36,.7)}
.cdl{display:flex;gap:22px;align-items:center;font:650 44px/2.1 DISP;white-space:nowrap}.cdn{color:#33447F;width:40px;text-align:right}
.arrow{position:absolute;width:330px;height:16px;border-radius:8px;background:#F2C66D;transform:rotate(-38deg);transform-origin:0 50%}
.belt{position:absolute;height:60px;border-radius:30px;background:repeating-linear-gradient(90deg,#33447F 0 30px,#4A5DAE 30px 60px);border:6px solid #8FA4E8}
.lid2{position:absolute;inset:0;background:#070B24;transform-origin:50% 0;border-radius:50%}
.idp{position:absolute;left:50px;top:150px;width:220px;height:260px;border-radius:24px;background:rgba(7,11,36,.6);display:flex;align-items:center;justify-content:center}
.idf{position:absolute;width:420px;height:84px;border-radius:18px;background:rgba(85,206,237,.14);display:flex;align-items:center;padding-left:24px}
.sltr{position:absolute;left:0;top:90px;width:760px;height:22px;border-radius:11px;background:#17206A;overflow:hidden}.slf{width:100%;height:100%;transform-origin:0 50%}
.slk{position:absolute;left:-30px;top:71px;width:60px;height:60px;border-radius:50%;background:#F7F8FC;box-shadow:0 8px 24px rgba(2,4,24,.6)}
.stf{position:absolute;left:0;top:0;height:150px;overflow:hidden}
.wave{position:absolute;border-radius:50%;border:10px solid #FF7AD9;border-left-color:transparent;border-bottom-color:transparent;transform:rotate(45deg)}
.play{position:absolute;left:330px;top:165px;width:140px;height:140px;border-radius:50%;background:#F7F8FC;display:flex;align-items:center;justify-content:center}
"""
