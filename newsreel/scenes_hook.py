"""Scenes of the opening (the hook): the teaser strip of the loop turn. Same contract as scenes.py.

Types (number of words in `on`):
  teaser   (0)   shots: [{label, icon | img}], images    2 or 3 quick shots of the stories to come, hard cuts

The teaser is the visual side of the open loop: while the narrator says what the episode will answer, the objects of
the stories ahead flash by, TEASER_SHOT seconds each (checks.TEASER_SHOT), cut on the timeline without a transition.
`img` is the index of the shot's official photo in the scene's `images` (scenes.build copies them into `srcs`).
"""
from html import escape

from .checks import TEASER_SHOT
from .motion import enters
from .scenes import BH, BW, CYAN, GOLD, MINT, PINK, box, ico, txt

C4 = (CYAN, PINK, GOLD, MINT)


def plan(t: float, e: float, n: int) -> list[tuple[float, float]]:
    """(start, length) of each shot between `t` and `e`: as many of the `n` shots as fit at TEASER_SHOT[0] or more,
    none longer than TEASER_SHOT[1]; the last one stays until the scene ends."""
    lo, hi = TEASER_SHOT
    span = max(e - t, 0.0)
    n = max(1, min(n, int(span // lo + 1e-9) or 1))
    d = min(hi, span / n) if span else lo
    return [(round(t + k * d, 3), round(d if k < n - 1 else max(span - k * d, d), 3)) for k in range(n)]


@enters('grow')
def teaser(p, s, t, e, js):
    shots = s.get('shots') or []
    srcs = s.get('srcs') or []
    out = ''
    times = plan(t, e, len(shots))
    for k, (a, d) in enumerate(times):
        sh = shots[k]; q = f'{p}k{k}'; c = C4[k % 4]
        img = sh.get('img')
        if isinstance(img, int) and img < len(srcs):
            inner = (f'<img class="pim" src="{escape(srcs[img])}" style="height:520px">'
                     f'<div class="cc" style="top:520px;height:150px">{txt(sh.get("label") or "", BW - 140, 56)}</div>')
            cls = 'card pcard'
        else:
            inner = (f'<div class="cc">{ico(sh.get("icon") or "lucide:sparkles", 180, c)}'
                     f'{txt(sh.get("label") or "", BW - 140, 92, "margin-top:36px")}</div>')
            cls = 'card hot'
        out += box(q, 40, 60, BW - 80, min(BH - 120, 680), inner, cls, f'border-color:{c};visibility:hidden;opacity:0')
        js.append(f'tl.set("#{q}",{{autoAlpha:1}},{a:.3f});')  # a hard cut: no fade, no fly-in
        js.arrive(f'#{q}', a, from_=dict(opacity=1, scale=1.14), d=d, ease_name='enter')  # grows into place after the cut
        if k < len(times) - 1:
            js.append(f'tl.set("#{q}",{{autoAlpha:0}},{a + d:.3f});')
    return out


MORE = (teaser,)
SOUND = dict(teaser='click')
FIXED_MARKS = {'teaser': 0}
EXTRA_MARK: dict = {}
CSS = ''
