"""More scene kinds for the engine in scenes.py: 20 objects that show what a turn is about (a date on a timeline, a
check list, a risk, a chat, a search, places on a globe...). Each one follows the same contract as the scenes in
scenes.py: `fn(p, s, t, e, js)` returns the HTML of the object (inside the 880x800 object area) and registers its
animation on the paused GSAP timeline; every action sits on a spoken word (mk), nothing runs on its own clock.

Types (number of words in `on`):
  timeline  (n)   items: [{icon,label}]                    points that light up along a line (dates, history)
  checklist (n)   items: [{label}]                         a list that gets checked item by item
  alert     (n)   name, items: [{icon,label}]              a warning sign and the risks under it
  chat      (n)   items: [{label}]                         chat bubbles, one side then the other
  search    (n+1) name, items: [{icon,label}]              a query typed in a search bar, then the results
  globe     (n)   items: [{label}]                         a turning globe and pins on places
  calendar  (1)   name, to, label                          a calendar page that turns to a day
  bars      (n)   items: [{value,label}]                   bars that grow to their numbers
  gauge     (1)   pct, label                               a dial whose needle swings to a percent
  lock      (n+1) name, items: [{icon,label}]              what a padlock protects, and it closes
  stairs    (n)   items: [{icon,label}]                    steps that go up, a token climbing them
  deck      (n)   items: [{icon,label}]                    cards that fan out of a stack
  quote     (1)   text, name                               a quote that appears word by word
  funnel    (n+1) name, items: [{label}]                   items that fall in a funnel, one result out
  launch    (1)   icon, name, label                        a launch: the card takes off with a trail
  orbit     (n)   icon, name, items: [{icon,label}]        a center and what orbits around it
  podium    (n)   items: [{icon,label}]                    a ranking on a podium (2 or 3)
  versus    (2)   left/right: {icon,label}                 two sides face off with a VS
  grid      (n)   items: [{icon,label}]                    a grid of tiles that light up
  clock     (1)   to, label                                a clock whose hands spin to a deadline
"""
import math

from .scenes import BH, BW, CYAN, GOLD, INK, MINT, PINK, RED, SOFT, box, fit, ico, mk, number, row, size, source_line, tile, txt
from html import escape

from .motion import ease, enters

C4 = (CYAN, PINK, GOLD, MINT)


@enters('unfold')
def timeline(p, s, t, e, js):
    it = s['items']; n = len(it); x0, x1, y = 60, BW - 60, 400; step = (x1 - x0) / max(n - 1, 1) if n > 1 else 0
    h = f'<div class="tln" id="{p}ln" style="left:{x0}px;top:{y - 5}px;width:{x1 - x0}px"></div>'
    js.arrive(f'#{p}ln', t, family='grow', axis='x', d=.8)
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); x = x0 + k * step if n > 1 else BW / 2; up = k % 2 == 0; q = f'{p}n{k}'
        w = min(260, (x1 - x0) / max(n, 1) + 60)
        h += f'<i class="tdot" id="{q}d" style="left:{x - 24:.0f}px;top:{y - 24}px"></i>'
        h += box(q, max(10, min(BW - w - 10, x - w / 2)), y - 300 if up else y + 60, w, 230,
                 f'<div class="cc">{ico(i["icon"], 70, C4[k % 4])}{txt(i["label"], w - 20, 40, "margin-top:14px")}</div>')
        js.f(f'#{q}d', dict(scale=0), dict(scale=1), a - .1, .4, 'settle')
        js.arrive(f'#{q}', a - .05, from_=dict(rotationX=-96 if up else 96, transformOrigin='50% 100%' if up else '50% 0%'), d=.6)
    return h


@enters('type-on')
def checklist(p, s, t, e, js):
    it = s['items']; n = len(it); rh = min(150, (BH - 160 - (n - 1) * 24) / n); y0 = (BH - n * rh - (n - 1) * 24) / 2
    h = box(f'{p}c', 40, y0 - 50, 800, n * rh + (n - 1) * 24 + 100, '', 'card')
    js.arrive(f'#{p}c', t, family='grow', to=dict(z=-60), from_=dict(scale=.6, z=-400))  # flat and behind: a tilted card cuts the rows in 3D
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}r{k}'; y = y0 + k * (rh + 24)
        h += (f'<div class="ckrow" id="{q}" style="left:90px;top:{y:.0f}px;width:700px;height:{rh:.0f}px">'
              f'<div class="ckbox"><svg viewBox="0 0 60 60" width="60"><path id="{q}v" d="M12 31 L26 45 L49 16" stroke="{MINT}" stroke-width="9" fill="none" '
              f'stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="60" stroke-dashoffset="60"/></svg></div>{txt(i["label"], 560, 50)}</div>')
        js.arrive(f'#{q}', a - .2, d=.35)  # the row types on
        js.to(f'#{q}v', dict(strokeDashoffset=0), a, .3, 'enter'); js.emphasize(f'#{q} .ckbox', a + .05, 1.2)
    return h


@enters('drop')
def alert(p, s, t, e, js):
    it = s['items']; n = len(it); w, gap, x0 = row(n, 250, 30)
    h = (f'<div class="tri" id="{p}tr"><svg viewBox="0 0 300 260" width="300"><path d="M150 14 L288 246 L12 246 Z" fill="rgba(255,138,138,.16)" '
         f'stroke="{RED}" stroke-width="14" stroke-linejoin="round"/><rect x="138" y="90" width="24" height="90" rx="12" fill="{RED}"/>'
         f'<circle cx="150" cy="210" r="15" fill="{RED}"/></svg></div>')
    h += f'<div class="t" id="{p}nm" style="position:absolute;left:0;width:{BW}px;top:310px;text-align:center;font-size:{size(s.get("name") or "", BW - 80, 54)}px">{escape(fit(s.get("name") or "", BW - 80))}</div>'
    js.arrive(f'#{p}tr', t, from_=dict(rotationZ=-20), d=.6)
    js.reveal(f'#{p}nm', t + .3, 'up', .4)
    js.append(f'tl.to("#{p}tr",{{rotationZ:4,duration:.08,yoyo:true,repeat:5,ease:{ease("drift")}}},{t + .7:.3f});')
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}i{k}'
        h += box(q, x0 + k * (w + gap), 430, w, 300, f'<div class="cc">{ico(i["icon"], 80, RED if k % 2 == 0 else GOLD)}{txt(i["label"], w - 24, 40, "margin-top:16px")}</div>', 'card', f'border-color:{RED}')
        js.arrive(f'#{q}', a - .1, family='from-source', source=(BW / 2 - x0 - k * (w + gap) - w / 2, -300), d=.6, anticipate=f'#{p}tr')
    return h


@enters('from-source')
def chat(p, s, t, e, js):
    it = s['items']; n = len(it); bh = min(170, (BH - 60 - (n - 1) * 30) / n); y0 = BH - 40 - n * bh - (n - 1) * 30; h = ''
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}b{k}'; right = k % 2 == 1; w = 620
        h += box(q, BW - w - 30 if right else 30, y0 + k * (bh + 30), w, bh,
                 f'<div class="rowc" style="gap:24px">{ico("lucide:bot" if right else "lucide:user", 64, CYAN if right else GOLD)}{txt(i["label"], w - 150, 46)}</div>',
                 'card' + (' hot' if right else ''), f'border-radius:{"44px 44px 8px 44px" if right else "44px 44px 44px 8px"}')
        js.arrive(f'#{q}', a - .1, source=(0, 80), from_=dict(scale=.4, z=0, transformOrigin='100% 100%' if right else '0% 100%'), d=.5)  # a bubble grows out of its tail
    return h


@enters('type-on')
def search(p, s, t, e, js):
    it = s['items']; n = len(it); q0 = mk(s['marks'], 0, t, e); name = fit(s.get('name') or '', 600, 40)
    h = box(f'{p}bar', 40, 60, 800, 130, f'<div class="rowc" style="gap:24px">{ico("lucide:search", 64, CYAN)}<div class="cmd" style="font-size:{size(name, 600, 48)}px"><span id="{p}qq">'
            + ''.join(f'<span class="ch">{escape(c) if c != " " else "&nbsp;"}</span>' for c in name) + '</span></div></div>', 'card hot', 'border-radius:65px')
    js.arrive(f'#{p}bar', t, family='grow', axis='x', from_=dict(scaleX=.2), d=.55)
    js.append(f'tl.fromTo("#{p}qq .ch",{{opacity:0}},{{opacity:1,duration:.01,stagger:{min(.04, .9 / max(len(name), 1)):.3f}}},{q0 - .05:.3f});')
    rh = min(150, (BH - 260 - (n - 1) * 22) / max(n, 1))
    for k, i in enumerate(it):
        a = mk(s['marks'], k + 1, t, e); q = f'{p}r{k}'
        h += box(q, 70, 240 + k * (rh + 22), 740, rh, f'<div class="rowc">{ico(i["icon"], 70, C4[k % 4])}{txt(i["label"], 540, 46)}</div>')
        js.arrive(f'#{q}', a - .1, d=.5)  # a result types on under the query
    return h


@enters('grow')
def globe(p, s, t, e, js):
    it = s['items']; n = len(it); cx, cy, r = BW / 2, 430, 280
    mer = ''.join(f'<ellipse cx="300" cy="300" rx="{rx}" ry="280" fill="none" stroke="rgba(85,206,237,.45)" stroke-width="4"/>' for rx in (280, 190, 95, 8))
    par = ''.join(f'<line x1="{300 - math.sqrt(max(280 ** 2 - y ** 2, 0)):.0f}" y1="{300 + y}" x2="{300 + math.sqrt(max(280 ** 2 - y ** 2, 0)):.0f}" y2="{300 + y}" stroke="rgba(85,206,237,.3)" stroke-width="3"/>' for y in (-190, -95, 0, 95, 190))
    h = (f'<div class="free" id="{p}g" style="left:{cx - 300:.0f}px;top:{cy - 300}px;width:600px;height:600px">'
         f'<svg viewBox="0 0 600 600" width="600"><circle cx="300" cy="300" r="280" fill="rgba(17,24,78,.9)" stroke="{CYAN}" stroke-width="6"/>'
         f'<g id="{p}m">{mer}</g>{par}</svg></div>')
    js.arrive(f'#{p}g', t, from_=dict(scale=.5, rotationY=-60), d=.8)
    js.append(f'tl.fromTo("#{p}m",{{scaleX:1}},{{scaleX:-1,duration:{max(e - t, 1):.2f},ease:{ease("linear")},transformOrigin:"300px 300px"}},{t:.3f});')
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); ang = -math.pi * .8 + math.pi * 1.6 * (k + .5) / n
        x, y = cx + r * .62 * math.cos(ang), cy + r * .55 * math.sin(ang) - 20; q = f'{p}q{k}'  # not {p}p{k}: the burst's ids
        h += f'<div class="pin" id="{q}" style="left:{x - 110:.0f}px;top:{y - 120:.0f}px">{ico("lucide:map-pin", 64, C4[k % 4])}{txt(i["label"], 220, 36)}</div>'
        js.arrive(f'#{q}', a - .1, family='drop', from_=dict(y=-200, rotationZ=0), d=.55)
    return h


@enters('unfold')
def calendar(p, s, t, e, js):
    a = mk(s['marks'], 0, t, e); day = str(s.get('to') or '')
    h = box(f'{p}c', 190, 70, 500, 560, f'<div class="calt" style="background:{PINK}">{txt(s.get("name") or "", 440, 54)}</div>'
            f'<div class="cc" style="top:120px">{txt(day, 440, 230, f"color:{INK}", "num", p + "d")}</div>', 'card')
    h += box(f'{p}pg', 190, 70, 500, 560, f'<div class="calt" style="background:{CYAN}"></div>', 'card', 'transform-origin:50% 0%')
    h += f'<div class="t" id="{p}l" style="position:absolute;left:0;width:{BW}px;top:670px;text-align:center;color:{SOFT};font-size:{size(s.get("label") or "", BW - 80, 46)}px">{escape(fit(s.get("label") or "", BW - 80))}</div>'
    js.arrive(f'#{p}c', t, to=dict(rotationY=-6), from_=dict(rotationY=-40, z=-300))
    js.f(f'#{p}pg', dict(opacity=1, rotationX=0), dict(opacity=1, rotationX=0), t, .7, 'settle')
    js.to(f'#{p}pg', dict(rotationX=-110, opacity=0), a - .1, .55, 'exit')
    js.f(f'#{p}d', dict(scale=1.6, opacity=0), dict(scale=1, opacity=1), a + .3, .45, 'settle'); js.reveal(f'#{p}l', a + .4, 'left', .4)
    js.hold(a + .8, 1.0)
    return h + js.burst(p, 440, 380, a + .35, GOLD, p)


@enters('grow')
def bars(p, s, t, e, js):
    it = s['items']; n = len(it); vals = [(number(i['value']) or (0,))[0] for i in it]; top = max(vals) or 1
    rh = min(140, (BH - 100 - (n - 1) * 34) / n); y0 = (BH - n * rh - (n - 1) * 34) / 2; h = ''
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}b{k}'; w = 260 + 520 * vals[k] / top; c = C4[k % 4]; y = y0 + k * (rh + 34)
        h += f'<div class="t" style="position:absolute;left:40px;top:{y - 46:.0f}px;font-size:34px;color:{SOFT}">{escape(fit(i.get("label") or "", 760, 34))}</div>'
        h += box(q, 40, y, w, rh, f'<div class="rowc" style="justify-content:flex-end;padding:0 30px">{txt(i["value"], w - 60, 70, f"color:{INK}", "num", q + "n")}</div>',
                 'card', f'background:linear-gradient(90deg,rgba(17,24,78,.9),{c});border-color:{c};transform-origin:0% 50%')
        js.arrive(f'#{q}', a - .1 if k else t + .05, axis='x', d=.8, ease_name='enter')
        js.count(f'#{q}n', i['value'], a - .05 if k else t + .1, .8)
    return h + source_line(p, s)


@enters('unfold')
def gauge(p, s, t, e, js):
    a = mk(s['marks'], 0, t, e); v = max(0, min(100, (number(s['pct']) or (0,))[0])); L = math.pi * 300
    h = (f'<div class="free" id="{p}g" style="left:90px;top:90px;width:700px;height:420px"><svg viewBox="0 0 700 420" width="700">'
         f'<path d="M50 370 A300 300 0 0 1 650 370" fill="none" stroke="#2A387A" stroke-width="56" stroke-linecap="round"/>'
         f'<path id="{p}arc" d="M50 370 A300 300 0 0 1 650 370" fill="none" stroke="{CYAN}" stroke-width="56" stroke-linecap="round" '
         f'stroke-dasharray="{L:.1f}" stroke-dashoffset="{L:.1f}"/></svg>'
         f'<div class="ndl" id="{p}n" style="left:340px;top:110px"></div><i class="hub" style="left:320px;top:340px"></i></div>')
    h += f'<div class="cc" style="top:520px;height:240px">{txt(s["pct"], 600, 120, f"color:{GOLD}", "num", p + "v")}{txt(s.get("pct_label") or s.get("label") or "", 700, 42, f"color:{SOFT}")}</div>'
    js.arrive(f'#{p}g', t, from_=dict(z=-300))
    js.f(f'#{p}n', dict(rotation=-90), dict(rotation=-90 + 180 * v / 100), a - .05, 1.1, 'spring')
    js.f(f'#{p}arc', dict(strokeDashoffset=L), dict(strokeDashoffset=L * (1 - v / 100)), a - .05, 1.0); js.count(f'#{p}v', s['pct'], a - .05, 1.0)
    js.idle(f'#{p}n', a + 1.1, e, 'tremble')  # the needle trembles at its reading
    return h


@enters('drop')
def lock(p, s, t, e, js):
    it = s['items']; n = len(it); j = mk(s['marks'], n, t, e); w, gap, x0 = row(n, 240, 30)
    h = (f'<div class="free" id="{p}lk" style="left:300px;top:40px;width:280px;height:340px"><div class="shk" id="{p}sh"></div>'
         f'<div class="lkb">{ico("lucide:shield-check", 120, INK)}</div></div>')
    js.arrive(f'#{p}lk', t, from_=dict(y=-200, rotationY=40, rotationZ=0))
    js.f(f'#{p}sh', dict(y=-70, rotationY=0), dict(y=-70), t, .1)
    js.move(f'#{p}sh', j, dict(y=0), .3, 'exit'); js.emphasize(f'#{p}lk', j + .3, 1.12)
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}i{k}'
        h += box(q, x0 + k * (w + gap), 450, w, 280, f'<div class="cc">{ico(i["icon"], 76, C4[k % 4])}{txt(i["label"], w - 24, 40, "margin-top:14px")}</div>')
        js.arrive(f'#{q}', a - .1, family='grow', from_=dict(y=200, scale=.6), d=.55)
        js.to(f'#{q}', dict(borderColor=MINT), j + .2, .3)
    return h + js.burst(p, 440, 220, j + .3, MINT, p)


@enters('grow')
def stairs(p, s, t, e, js):
    it = s['items']; n = len(it); w = (BW - 80) / n; sh = (BH - 260) / n; h = ''
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}s{k}'; ht = sh * (k + 1) + 80
        h += box(q, 40 + k * w, BH - ht - 30, w - 16, ht, f'<div class="top">{ico(i["icon"], 70, C4[k % 4])}{txt(i["label"], w - 40, 38)}</div>', 'card', 'transform-origin:50% 100%')
        js.arrive(f'#{q}', t + .1 * k, axis='y', d=.6)
        js.move(f'#{p}tok', a - .2, dict(x=k * w, y=-(sh * (k + 1) + 80)), .45, 'settle'); js.to(f'#{q}', dict(borderColor=GOLD), a, .3)
    return h + f'<div class="tok" id="{p}tok" style="left:{40 + w / 2 - 36:.0f}px;top:{BH - 30 - 72:.0f}px"></div>'


@enters('drop')
def deck(p, s, t, e, js):
    it = s['items']; n = len(it); cw, ch = 250, 360; h = ''
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}c{k}'; ang = (k - (n - 1) / 2) * min(14, 40 / max(n - 1, 1)); dx = (k - (n - 1) / 2) * min(270, 620 / max(n - 1, 1))
        h += box(q, BW / 2 - cw / 2, 170, cw, ch, f'<div class="cc">{ico(i["icon"], 110, C4[k % 4])}{txt(i["label"], cw - 40, 44, "margin-top:20px")}</div>', 'card', 'transform-origin:50% 120%')
        js.arrive(f'#{q}', t + .1 * k, family='drop', from_=dict(y=300, rotationZ=0), d=.5, ease_name='settle')
        js.move(f'#{q}', a - .1, dict(rotationZ=ang, x=dx, y=abs(ang) * 2.2), .55, 'settle'); js.emphasize(f'#{q} .ic', a + .3)  # each card leaves the stack
    return h


@enters('unfold')
def quote(p, s, t, e, js):
    a = mk(s['marks'], 0, t, e); words = fit(s.get('text') or '', 2800, 44).split()
    fs = 58 if len(words) <= 10 else 48 if len(words) <= 18 else 40
    h = box(f'{p}c', 40, 80, 800, 640, f'<div class="qm" style="color:{PINK}">“</div><div class="qt" style="font-size:{fs}px">'
            + ''.join(f'<span id="{p}w{k}">{escape(w)} </span>' for k, w in enumerate(words)) + '</div>'
            + f'<div class="qa">{txt("— " + (s.get("name") or ""), 700, 38, f"color:{SOFT}")}</div>'
            + (f'<img class="qph" id="{p}ph" src="{escape(s["src"])}">' if s.get('src') else ''), 'card')  # the speaker's official photo
    js.arrive(f'#{p}c', t, to=dict(rotationY=-4), from_=dict(rotationY=-25, z=-300))
    js.append(f'tl.fromTo("#{p}c .qt span",{{opacity:.08}},{{opacity:1,duration:.12,stagger:{min(.18, 2.2 / max(len(words), 1)):.3f}}},{a - .05:.3f});')
    js.f(f'#{p}c .qm', dict(scale=0, rotationZ=-30), dict(scale=1, rotationZ=0), t + .2, .5, 'settle')
    if s.get('src'):
        js.f(f'#{p}ph', dict(scale=.6, opacity=0), dict(scale=1, opacity=1), t + .3, .5, 'settle')
    return h + source_line(p, s, 740)


@enters('drop')
def funnel(p, s, t, e, js):
    it = s['items']; n = len(it); j = mk(s['marks'], n, t, e)
    h = (f'<div class="free" style="left:190px;top:210px;width:500px;height:360px"><svg viewBox="0 0 500 360" width="500">'
         f'<path d="M10 10 H490 L300 250 V350 H200 V250 Z" fill="rgba(85,206,237,.14)" stroke="{CYAN}" stroke-width="8" stroke-linejoin="round"/></svg></div>')
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}i{k}'; x = 80 + k * (720 / max(n, 1))
        h += f'<div class="chip" id="{q}" style="left:{x:.0f}px;top:40px;border-color:{C4[k % 4]}">{txt(i["label"], 220, 34)}</div>'
        js.arrive(f'#{q}', a - .15, from_=dict(y=-160), d=.4, cascade=False)
        js.to(f'#{q}', dict(x=BW / 2 - x - 120, y=330, scale=.3, opacity=0), j - .45 + .06 * k, .45, 'exit')
    h += box(f'{p}r', 200, 600, 480, 150, f'<div class="cc">{txt(s.get("name") or "", 420, 52)}</div>', 'card hot')
    js.arrive(f'#{p}r', j, family='from-source', source=(0, -200), d=.55)  # the result comes out of the funnel
    return h + js.burst(p, 440, 670, j + .1, CYAN, p)


@enters('from-source')
def launch(p, s, t, e, js):
    a = mk(s['marks'], 0, t, e)
    h = f'<div class="trail" id="{p}tr" style="left:410px;top:420px"></div>'
    h += tile(f'{p}c', 260, 380, 360, s.get('icon') or 'lucide:rocket', s.get('name') or '', CYAN, 'card hot')
    h += f'<div class="t" id="{p}l" style="position:absolute;left:0;width:{BW}px;top:700px;text-align:center;color:{SOFT};font-size:{size(s.get("label") or "", BW - 80, 44)}px">{escape(fit(s.get("label") or "", BW - 80))}</div>'
    js.arrive(f'#{p}c', t, family='grow', from_=dict(scale=.5, rotationX=40), d=.6)
    js.append(f'tl.to("#{p}c",{{x:-6,duration:.05,yoyo:true,repeat:7,ease:{ease("linear")}}},{a - .45:.3f});')
    js.move(f'#{p}c', a, dict(y=-330, scale=.8), .7, 'exit'); js.arrive(f'#{p}tr', a + .05, source=(0, -60), axis='y', from_=dict(scale=1, scaleY=0, z=0), d=.6)
    js.reveal(f'#{p}l', a + .5, 'up', .4)
    return h + js.burst(p, 440, 600, a + .1, GOLD, p, 24)


@enters('from-source')
def orbit(p, s, t, e, js):
    it = s['items']; n = len(it); cx, cy, r = BW / 2, 400, 290
    h = f'<div class="ring" id="{p}rg" style="left:{cx - r:.0f}px;top:{cy - r}px;width:{2 * r}px;height:{2 * r}px"></div>'
    h += tile(f'{p}c', cx - 130, cy - 130, 260, s.get('icon') or 'lucide:sparkles', s.get('name') or '', CYAN, 'card hot')
    js.arrive(f'#{p}c', t, family='grow', from_=dict(scale=.3), d=.6); js.arrive(f'#{p}rg', t + .1, family='grow', from_=dict(scale=.4), d=.6, ease_name='enter')
    h += f'<div class="grp" id="{p}sp" style="width:{BW}px;height:{BH}px">'  # grp: its cards stand where they are put
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); ang = -math.pi / 2 + 2 * math.pi * k / n; x, y = cx + r * math.cos(ang), cy + r * math.sin(ang); q = f'{p}o{k}'
        h += box(q, x - 95, y - 80, 190, 160, f'<div class="cc">{ico(i["icon"], 60, C4[k % 4])}{txt(i["label"], 170, 30, "margin-top:8px")}</div>')
        js.arrive(f'#{q}', a - .1, source=(cx - x, cy - y), from_=dict(z=0), d=.5, anticipate=f'#{p}c')  # it leaves the center
    h += '</div>'
    js.append(f'tl.fromTo("#{p}sp",{{rotation:0}},{{rotation:24,duration:{max(e - t, 1):.2f},ease:{ease("linear")},transformOrigin:"{cx:.0f}px {cy}px"}},{t:.3f});')
    for k in range(n):
        js.append(f'tl.fromTo("#{p}o{k}",{{rotation:0}},{{rotation:-24,duration:{max(e - t, 1):.2f},ease:{ease("linear")}}},{t:.3f});')
    return h


@enters('grow')
def podium(p, s, t, e, js):
    it = s['items'][:3]; n = len(it); order = [1, 0, 2][:n] if n == 3 else list(range(n)); hts = [460, 340, 260]; w = 250; h = ''
    xs = {0: BW / 2 - w / 2, 1: BW / 2 - w * 1.5 - 20, 2: BW / 2 + w / 2 + 20} if n == 3 else {k: BW / 2 - n * (w + 20) / 2 + k * (w + 20) for k in range(n)}
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}d{k}'; ht = hts[k] if n == 3 else hts[min(k, 2)]
        h += box(q, xs[k], BH - ht - 30, w, ht, f'<div class="top">{txt(str(k + 1) + "º", w - 40, 90, f"color:{C4[k % 4]}", "num")}{ico(i["icon"], 70, INK)}{txt(i["label"], w - 36, 36)}</div>', 'card', 'transform-origin:50% 100%')
        js.arrive(f'#{q}', a - .1, axis='y', d=.65)
    _ = order
    return h + js.burst(p, 440, 260, mk(s['marks'], 0, t, e) + .2, GOLD, p)


@enters('slide-from-edge')
def versus(p, s, t, e, js):
    a, b = mk(s['marks'], 0, t, e), mk(s['marks'], 1, t, e); h = ''
    for k, (key, x) in enumerate((('left', 20), ('right', 500))):
        i = s[key]; q = f'{p}s{k}'; c = (PINK, CYAN)[k]
        h += box(q, x, 160, 360, 460, f'<div class="cc">{ico(i["icon"], 140, c)}{txt(i["label"], 320, 50, "margin-top:24px")}</div>', 'card', f'border-color:{c}')
        js.arrive(f'#{q}', (a, b)[k] - .15, to=dict(rotationY=(12, -12)[k]), side=(-1, 1)[k], d=.6, ease_name='settle')
    h += f'<div class="vs" id="{p}vs">VS</div>'
    js.f(f'#{p}vs', dict(opacity=0, scale=3, rotationZ=-30), dict(opacity=1, scale=1, rotationZ=0), b + .3, .45, 'settle')
    return h + js.burst(p, 440, 390, b + .35, GOLD, p)


@enters('assemble')
def grid(p, s, t, e, js):
    it = s['items']; n = len(it); cols = 3 if n > 4 else 2; rows_ = math.ceil(n / cols); w = (BW - 80 - (cols - 1) * 26) / cols
    ht = min(300, (BH - 80 - (rows_ - 1) * 26) / rows_); y0 = (BH - rows_ * ht - (rows_ - 1) * 26) / 2; h = ''
    for k, i in enumerate(it):
        a = mk(s['marks'], k, t, e); q = f'{p}g{k}'; x = 40 + (k % cols) * (w + 26); y = y0 + (k // cols) * (ht + 26)
        h += box(q, x, y, w, ht, f'<div class="cc">{ico(i["icon"], 76, C4[k % 4])}{txt(i["label"], w - 30, 38, "margin-top:14px")}</div>')
        js.arrive(f'#{q}', t + .05 * k, to=dict(opacity=.4, scale=.92), side=(-1) ** k, d=.4)
        js.to(f'#{q}', dict(opacity=1, scale=1, borderColor=C4[k % 4]), a - .05, .35, 'settle')
    return h


@enters('assemble')
def clock(p, s, t, e, js):
    a = mk(s['marks'], 0, t, e)
    ticks = ''.join(f'<line x1="250" y1="30" x2="250" y2="{58 if k % 3 else 72}" stroke="{SOFT}" stroke-width="{6 if k % 3 else 10}" stroke-linecap="round" transform="rotate({k * 30} 250 250)"/>' for k in range(12))
    h = (f'<div class="free" id="{p}c" style="left:190px;top:30px;width:500px;height:500px"><svg viewBox="0 0 500 500" width="500">'
         f'<circle cx="250" cy="250" r="236" fill="rgba(17,24,78,.95)" stroke="{CYAN}" stroke-width="12"/>{ticks}</svg>'
         f'<div class="hand" id="{p}h" style="left:241px;top:110px;height:140px;background:{GOLD}"></div>'
         f'<div class="hand" id="{p}m" style="left:243px;top:60px;width:14px;height:190px;background:{INK}"></div><i class="hub" style="left:230px;top:230px"></i></div>')
    h += f'<div class="cc" style="top:540px;height:240px">{txt(s.get("to") or "", 700, 96, f"color:{GOLD}", "num", p + "v")}{txt(s.get("label") or "", 700, 40, f"color:{SOFT}")}</div>'
    js.arrive(f'#{p}c', t, from_=dict(scale=.6, rotationY=-40))
    js.f(f'#{p}m', dict(rotation=0), dict(rotation=720), t + .2, max(a - t, .8), 'travel')
    js.f(f'#{p}h', dict(rotation=0), dict(rotation=60), t + .2, max(a - t, .8), 'travel')
    js.f(f'#{p}v', dict(opacity=0, scale=1.6), dict(opacity=1, scale=1), a, .45, 'settle'); js.emphasize(f'#{p}c', a, 1.06); js.hold(a + .5, 1.0)
    return h


MORE = (timeline, checklist, alert, chat, search, globe, calendar, bars, gauge, lock, stairs, deck, quote, funnel, launch, orbit, podium, versus, grid, clock)
SOUND = dict(timeline='pop', checklist='click', alert='crack', chat='chime', search='click', globe='drop', calendar='flip', bars='rise', gauge='rise',
             lock='thud', stairs='pop', deck='flip', quote='chime', funnel='drop', launch='rise', orbit='pop', podium='rise', versus='crack', grid='pop', clock='click')
# the number of words in `on` beyond one per item (search: the query; lock: closing; funnel: the result), and the fixed ones
EXTRA_MARK = {'search': 1, 'lock': 1, 'funnel': 1}
FIXED_MARKS = {'calendar': 1, 'gauge': 1, 'quote': 1, 'launch': 1, 'clock': 1, 'versus': 2}
CSS = """
.tln{position:absolute;height:10px;border-radius:5px;background:linear-gradient(90deg,#55CEED,#FF7AD9);transform-origin:0 50%}
.tdot{position:absolute;width:48px;height:48px;border-radius:50%;background:#F2C66D;box-shadow:0 0 40px rgba(242,198,109,.8)}
.ckrow{position:absolute;display:flex;align-items:center;gap:34px}.ckbox{width:84px;height:84px;flex:none;border-radius:22px;border:5px solid #8FA4E8;display:flex;align-items:center;justify-content:center;background:rgba(7,11,36,.5)}
.tri{position:absolute;left:290px;top:0}
.pin{position:absolute;width:220px;display:flex;flex-direction:column;align-items:center}
.calt{position:absolute;left:0;top:0;width:100%;height:120px;display:flex;align-items:center;justify-content:center}
.ndl{position:absolute;width:20px;height:240px;border-radius:10px;background:#F2C66D;transform-origin:50% 100%}.hub{position:absolute;width:40px;height:40px;border-radius:50%;background:#F7F8FC}
.shk{position:absolute;left:50px;top:0;width:180px;height:200px;border:30px solid #8FA4E8;border-bottom:none;border-radius:90px 90px 0 0}
.lkb{position:absolute;left:0;top:130px;width:280px;height:210px;border-radius:40px;background:linear-gradient(150deg,#55CEED,#3A1A96);display:flex;align-items:center;justify-content:center}
.qm{position:absolute;left:40px;top:-20px;font:900 220px/1 DISP}.qt{position:absolute;left:60px;right:60px;top:140px;font-family:DISP;font-weight:750;line-height:1.25}.qa{position:absolute;left:60px;bottom:40px}.qph{position:absolute;right:36px;top:14px;width:130px;height:130px;border-radius:50%;object-fit:cover;border:6px solid #8FA4E8}
.chip{position:absolute;width:240px;height:90px;border-radius:45px;border:4px solid;background:rgba(17,24,78,.95);display:flex;align-items:center;justify-content:center}
.trail{position:absolute;width:60px;height:340px;border-radius:30px;background:linear-gradient(#F2C66D,rgba(255,122,217,.6) 50%,transparent);transform-origin:50% 0%}
.ring{position:absolute;border-radius:50%;border:5px dashed rgba(85,206,237,.5)}
.vs{position:absolute;left:340px;top:310px;width:200px;height:200px;border-radius:50%;background:linear-gradient(150deg,#F2C66D,#FF7AD9);display:flex;align-items:center;justify-content:center;font:900 84px/1 DISP;color:#070B24;box-shadow:0 0 60px rgba(242,198,109,.7)}
.hand{position:absolute;width:18px;border-radius:9px;transform-origin:50% 100%}
"""
