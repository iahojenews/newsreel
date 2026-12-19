"""Kinetic typography: the words on screen act with the voice (issue #187).

Headline variants. Each scene's title takes one of VARIANTS, chosen by `variants()` or set in the scene as
`title_style`:
  half         the fixed title beside the object (the classic headline); in the episode at most once per story,
               on the story's first scene; in a Short, the title above the object
  lower-third  small, on the side away from the object (episode) or small above it (Short): it anchors the topic
               while the object has the frame
  stamp        2-3 huge words that hit on a spoken word, then get out of the way (the title stays as a lower-third)
  build        the words arrive on the words being spoken (the word timings of audio/captions-aligned.json); in the
               episode the phrase then steps down to the lower third
  label        attached to the object (inside its scene, so it moves with it)

Emphasis markup in a title: `*part*` keeps the gradient highlight, `**part**` gets the stamp treatment (and makes the
scene a `stamp`), and numbers and names (make.entities) are emphasized on their own. A title has at most WARN_WORDS
words (more prints a warning) and fails the build above MAX_WORDS.

Captions v2 (`captions()`): groups of 1-4 words sized by the speech rate (fast speech, short groups), a number never
split from its unit ("20 mil", "1.3 million"), the active word pops (scale and colour), numbers, negations, names and
the turn's key term (the highlighted words of its scene titles) in the accent colour with a heavier group, and a
style per turn `emotion` (surprised: a larger pop; suspense: words arrive one at a time; calm: no pop). The caption
box sits inside the platforms' safe areas (master.SAFE_AREAS).

Everything is a function of timeline time; every tween names a motion token (newsreel/motion.py).
"""
from __future__ import annotations

import re
from html import escape

from . import i18n, motion

VARIANTS = ('half', 'lower-third', 'stamp', 'build', 'label')
WARN_WORDS, MAX_WORDS = 6, 9  # words in an on-screen title: a warning above 6, a failure above 9
SHRINK_FLOOR = .75  # a title may shrink to fit its box down to this share of its size; below it, it is too long
ROTATION = ('build', 'label', 'lower-third')  # the scenes after a story's first take these in turn
NO_LABEL = {'photo', 'clip', 'gallery', 'compare', 'spotlight', 'brand', 'teaser'}  # full-frame media: no tag on them
POP = {'surprised': 1.22, 'calm': 1.0}  # the active word's scale per emotion (default POP_K)
POP_K = 1.12
ACCENT = '#FF7AD9'  # the reference accent (recolor() swaps it for brand.colors.accent)

# the caption box (px of the 1080x1920 frame): inside master.SAFE_AREAS (clear of the bottom UI and the right buttons)
CAPTION_SHORT = dict(left=80, top=1440, width=840, base=78, low=48, longest=24)
CAPTION_EPISODE = dict(left=96, top=880, width=1728, base=44, low=30, longest=60)
STAMP_BOX = {'short': dict(left=60, top=560, width=960, base=150, low=88),
             'episode': dict(left=96, top=380, width=1728, base=168, low=96)}


def _sc():
    from . import scenes
    return scenes


# ------------------------------------------------------------------ title markup
TOKEN = re.compile(r'\*\*(.+?)\*\*|\*(.+?)\*|([^*]+)')


def parts(title: str) -> list[tuple[str, str]]:
    """(text, mark) runs of a title: mark 'stamp' (**...**), 'em' (*...*) or ''."""
    out = []
    for m in TOKEN.finditer(str(title or '')):
        if m.group(1) is not None:
            out.append((m.group(1), 'stamp'))
        elif m.group(2) is not None:
            out.append((m.group(2), 'em'))
        elif m.group(3).strip():
            out.append((m.group(3), ''))
    return out


def plain(title: str) -> str:
    return re.sub(r'\s+', ' ', str(title or '').replace('*', '')).strip()


def count_words(title: str) -> int:
    return len([w for w in plain(title).split() if re.search(r'\w', w)])


def check_title(title: str, where: str = '') -> list[str]:
    """Problems of a title's length: more than MAX_WORDS fails (SystemExit), more than WARN_WORDS is a warning."""
    n = count_words(title)
    if n > MAX_WORDS:
        raise SystemExit(f'{where + ": " if where else ""}scene title of {n} words ({MAX_WORDS} at most, {WARN_WORDS} reads best): '
                         f'{plain(title)!r}. Put the rest in the voice.')
    if n > WARN_WORDS:
        msg = f'{where + ": " if where else ""}scene title of {n} words; {WARN_WORDS} or fewer read at a glance: {plain(title)!r}'
        print(f'[render] {msg}', flush=True)
        return [msg]
    return []


def _key(w: str) -> str:
    return ''.join(_sc().norm(w))


def names_in(text: str) -> set[str]:
    """The normalized words of the names and acronyms found in `text` (make.entities), numbers left out."""
    from .make import entities
    return {_key(x) for e in entities(str(text or '')) if not re.fullmatch(r'[\d.,%]+', e) for x in e.split()} - {''}


def is_number(w: str) -> bool:
    return bool(re.search(r'\d', w)) or _key(w) in _number_words()


def _number_words() -> set[str]:
    return {_key(x) for x in i18n.L().get('speech', {}).get('number_words', [])}


def _type_words(key: str) -> set[str]:
    return {_key(x) for x in (i18n.L().get('type') or {}).get(key, [])} - {''}


def words(title: str) -> list[tuple[str, str]]:
    """(word, class) of each word of a title: 'st' (stamp), 'em' (gradient), 'kx' (a number or a name, emphasized
    on its own) or ''. A lone punctuation mark joins the word before it."""
    names = names_in(plain(title))
    out: list[list[str]] = []
    for text, mark in parts(title):
        for w in text.split():
            if re.fullmatch(r'[?!.,:;…]+', w) and out:
                out[-1][0] += w
                continue
            cls = {'stamp': 'st', 'em': 'em'}.get(mark) or ('kx' if is_number(w) or (_key(w) in names and w[:1].isupper()) else '')
            out.append([w, cls])
    return [(w, c) for w, c in out]


def stamp_text(title: str) -> str:
    """The 2-3 words a stamp shows: the **part**, else the highlighted part, else the emphasized words."""
    ps = parts(title)
    for want in ('stamp', 'em'):
        got = ' '.join(t.strip() for t, m in ps if m == want)
        if got:
            return ' '.join(got.split()[:3])
    hot = [w for w, c in words(title) if c]
    return ' '.join((hot or plain(title).split())[:3])


def spans(title: str) -> str:
    return ''.join(f'<span class="w{" " + c if c else ""}">{escape(w)}</span> ' for w, c in words(title))


def headline(hid: str, text: str, width=900, lines=2, base=72, style='', cls='hd') -> str:
    """The title element: one span per word (classes from words()), sized to its box. A title that would need less
    than SHRINK_FLOOR of its size to fit fails: shorter titles read better than small ones."""
    check_title(text, hid)
    flat = plain(text)
    wide = _sc().textw(flat, base)
    if wide > lines * width:
        px = int(base * lines * width / wide * .95)
        if px < base * SHRINK_FLOOR:
            raise SystemExit(f'Scene title too long for its box ({lines} lines of {width}px): {flat!r}. Use fewer or shorter words.')
        style = f'{style};font-size:{px}px'.lstrip(';')
    st = f' style="{style}"' if style else ''
    return f'<div class="{cls}" id="{hid}"{st}>{spans(text)}</div>'


# ------------------------------------------------------------------ which variant each scene gets
def variants(scenes: list[dict], fmt: str) -> list[dict]:
    """Set `_title` on each scene. Episode: the story's first scene (not full-frame media) gets the half-frame title,
    the others take build, label and lower-third in turn (never the same twice in a row); a `**part**` makes a
    stamp; full-frame media get the lower third. A scene's own `title_style` is kept, except a second `half` in a
    story, which becomes a lower-third. Short: the first scene keeps the title above the object (the feed preview)."""
    story, halves, prev, k = object(), 0, None, 0
    for i, s in enumerate(scenes):
        key = s.get('_story') or story  # a turn with no story stays in the one before
        if key != story:
            story, halves = key, 0
        want = s.get('title_style')
        if want and want not in VARIANTS:
            raise SystemExit(f'Unknown title_style "{want}": use one of {", ".join(VARIANTS)}.')
        if s['type'] in NO_LABEL and want == 'label':
            want = None
        if want is None:
            if fmt == 'episode' and s.get('layout') == 'full':
                want = 'lower-third'
            elif s['type'] == 'brand':
                want = 'lower-third' if fmt == 'episode' else 'half'
            elif any(m == 'stamp' for _, m in parts(s.get('title'))):
                want = 'stamp'
            elif (fmt == 'episode' and halves == 0) or (fmt == 'short' and i == 0):
                want = 'half'
            else:
                for _ in ROTATION:  # the next in turn that is not the previous one (and fits the kind)
                    want = ROTATION[k % len(ROTATION)]; k += 1
                    if want != prev and not (want == 'label' and s['type'] in NO_LABEL):
                        break
        if want == 'half' and fmt == 'episode' and halves:
            print(f'[render] Scene {i}: one half-frame title per story; this one becomes a lower third', flush=True)
            want = 'lower-third'
        halves += want == 'half'
        s['_title'] = prev = want
    return scenes


# ------------------------------------------------------------------ where each variant stands
def place(variant: str, fmt: str, layout: str | None, hd: dict, burned: bool = False):
    """(box kwargs for headline(), inline style, class) of a title variant. `layout` is the episode frame of the
    scene (scenes.FRAMES); `hd` the format's default title box; `burned`: episode captions on screen."""
    sc = _sc()
    if fmt == 'short':
        if variant == 'lower-third':
            return dict(width=900, lines=2, base=50), 'font-size:50px', 'hd'
        if variant == 'label':
            return dict(width=840, lines=1, base=44), 'left:20px;top:-92px;width:840px;text-align:center', 'hd lab'
        return dict(hd), '', 'hd'
    fr = sc.FRAMES[layout or 'right']
    if variant == 'half':
        return dict(fr['hd_box']), fr['hd'], 'hd'
    if layout == 'full':
        return dict(fr['hd_box']), fr['hd'], 'hd lt'
    x = 1000 if layout == 'left' else 96
    if variant == 'label':  # above the object; on the left frame under it (the logo is above it), unless captions use the bottom
        top = 812 if layout == 'left' and not burned else -92
        return dict(width=840, lines=1, base=44), f'left:20px;top:{top}px;width:840px;text-align:center', 'hd lab'
    if layout == 'center':  # the object stands in the middle: the title keeps the band above it, smaller
        base = 64 if variant == 'build' else 46
        return dict(width=1560, lines=1, base=base), f'left:160px;top:{170 if base == 46 else 150}px;width:1600px;text-align:center;font-size:{base}px', 'hd' + (' lt' if base == 46 else '')
    if variant == 'build':
        return dict(width=820, lines=3, base=64), f'left:{x}px;top:300px;width:840px;text-align:left;font-size:64px;line-height:1.1', 'hd'
    top = 700 if burned else 836
    return dict(width=800, lines=2, base=46), f'left:{x}px;top:{top}px;width:840px;text-align:left;font-size:46px;line-height:1.12', 'hd lt'


BUILD_WINDOW = 1.5  # s: a title word said later than this after the scene starts lands in sequence, not on the voice
LOWER_DROP = 536  # px the episode's build title travels down to the lower third (300 -> 836)


# ------------------------------------------------------------------ title on the timeline
def spoken_at(spoken: list[dict], word: str, a: float, b: float):
    """When `word` is first said between a and b (normalized match), or None."""
    k = _key(word)
    if not k:
        return None
    for w in spoken:
        if a - .05 <= w['start'] < b and _key(w['text']) == k:
            return w['start']
    return None


def title(js, i: int, s: dict, end: float, fmt: str, hd: dict, spoken: list[dict], burned: bool = False):
    """The title of scene `i` on the timeline. Returns (html beside the stage, html inside the scene, on-screen text
    events [{at, text, kind}]). `spoken`: the edition's words with their times."""
    variant = s.get('_title') or 'half'
    t, hid, first = s['t'], f'h{i}', js.first
    text = s.get('title') or ''
    box, style, cls = place(variant, fmt, s.get('layout'), hd, burned)
    el = headline(hid, text, **box, style=style, cls=cls)
    ws = [w for w, _ in words(text)]
    seen = [dict(at=t, text=plain(text), kind='title')]
    beside, inside = '', ''
    if variant == 'label':
        inside = el
        js.append(f'tl.set("#{hid}",{{autoAlpha:1}},{t});')
        if not first:
            js.tween(f'#{hid}', dict(y=-18, opacity=0), dict(y=0, opacity=1), t + .18, 'base', 'settle')
        return beside, inside, seen
    beside = el
    js.append(f'tl.set("#{hid}",{{autoAlpha:1}},{t});')
    if variant == 'build':
        seen = []
        prev = t
        for n, w in enumerate(ws):
            said = None if first else spoken_at(spoken, w, t, min(end, t + BUILD_WINDOW))
            at = t if first else (said if said is not None else prev + (.06 if n else .1))
            at = max(at, prev if n else t); prev = at
            seen.append(dict(at=round(at, 3), text=w, kind='title'))
            if not first:
                js.tween(f'#{hid} .w:nth-child({n + 1})', dict(y=26, opacity=0, scale=.92), dict(y=0, opacity=1, scale=1), at, 'quick', 'settle')
        down = prev + 1.2
        if fmt == 'episode' and s.get('layout') in ('right', 'left') and down + .6 < end - .3:
            js.to(f'#{hid}', dict(y=LOWER_DROP, scale=46 / 64, transformOrigin='0% 0%'), down, 'slow', 'travel')
        return beside, inside, seen
    if variant == 'stamp':
        said = stamp_text(text)
        hit = spoken_at(spoken, said.split()[0], t, end) if said else None
        hit = hit if hit is not None else (s['marks'][0] if s.get('marks') else t + .15)
        if first:
            hit = 0.0
        sb = STAMP_BOX[fmt]; fs = _sc().size(said, sb['width'] - 60, sb['base'], sb['low'])
        sid = f'k{i}'
        beside += (f'<div class="stp" id="{sid}" style="left:{sb["left"]}px;top:{sb["top"]}px;width:{sb["width"]}px;font-size:{fs}px">'
                   f'{"".join(f"<span class=w>{escape(w)}</span> " for w in said.split())}</div>')
        js.append(f'tl.set("#{sid}",{{autoAlpha:1}},{hit:.3f});')
        js.tween(f'#{sid}', dict(scale=1.8, opacity=0 if not first else 1), dict(scale=1, opacity=1), hit, 'quick', 'emphasis')
        if hit > .2:
            from . import sound
            sound.motion('drop', hit, cause='stamp')
        seen = [dict(at=round(hit, 3), text=said, kind='stamp')]
        out = min(hit + 1.3, end - .5)
        if out > hit + .5:
            js.append(f'tl.to("#{sid}",{{scale:.55,y:-60,opacity:0,duration:{motion.DUR["quick"]},ease:{motion.ease("exit")}}},{out:.3f});'
                      f'tl.set("#{sid}",{{autoAlpha:0}},{out + motion.DUR["quick"]:.3f});')
            js.append(f'tl.set("#{hid}",{{autoAlpha:0}},{t});tl.set("#{hid}",{{autoAlpha:1}},{out + .05:.3f});')
            js.tween(f'#{hid}', {'clipPath': 'inset(0% 100% 0% 0%)'}, {'clipPath': 'inset(0% 0% 0% 0%)', 'clearProps': 'clipPath'}, out + .05, 'base', 'enter')
            seen.append(dict(at=round(out + .05, 3), text=plain(text), kind='title'))
        else:
            js.append(f'tl.set("#{hid}",{{autoAlpha:0}},{t});')
            js.append(f'tl.set("#{sid}",{{autoAlpha:0}},{end - .01:.3f});')
        return beside, inside, seen
    if first:
        return beside, inside, seen
    if variant == 'lower-third':
        js.tween(f'#{hid}', {'clipPath': 'inset(0% 100% 0% 0%)'}, {'clipPath': 'inset(0% 0% 0% 0%)', 'clearProps': 'clipPath'}, t + .1, 'base', 'enter')
        seen = [dict(at=round(t + .1, 3), text=plain(text), kind='title')]
    else:  # half: the classic word stagger
        js.append(f'tl.fromTo("#{hid} .w",{{y:34,opacity:0}},{{y:0,opacity:1,duration:{motion.DUR["base"]},stagger:.06,ease:{motion.ease("enter")}}},{t});')
    return beside, inside, seen


# ------------------------------------------------------------------ captions v2
def _attach(prev: str, w: str, nxt: str | None, glued: bool) -> bool:
    """Whether `w` stays in the group of `prev`: a number keeps its unit, its scale word and its glue ("20 mil",
    "1.3 million", "vinte e cinco", "R$ 8")."""
    p, k = _key(prev), _key(w)
    nums = _number_words()
    num_prev = is_number(prev) or glued
    if re.fullmatch(r'(R|US|A|C)?\$|€|£', prev):
        return is_number(w)
    if not num_prev or re.search(r'[.,?!:;]$', prev) and not re.search(r'\d[.,]\d', prev[-3:]):
        return False
    units = _type_words('units')
    glue = {_key(g) for x in i18n.L().get('speech', {}).get('number_glue', []) for g in x.split()}
    if k in nums or k in units or w.strip() in ('%',) or re.fullmatch(r'\d[\d.,]*%?', w) and p in nums:
        return True
    return k in glue and nxt is not None and (is_number(nxt) or _key(nxt) in units or _key(nxt) in glue)


FAST, SLOW = 17.0, 12.0  # letters a second: above FAST a group takes 2 words, under SLOW 4 (3 between)


def group_size(ws: list[dict], i: int) -> int:
    """How many words a caption group takes from word i: 2 when the speech is fast, 4 when it is slow (letters a
    second over the next four words, so short words do not read as fast speech)."""
    j = min(i + 3, len(ws) - 1)
    span = ws[j]['end'] - ws[i]['start']
    rate = sum(len(_key(w['text'])) for w in ws[i:j + 1]) / span if span > 0 else 14
    return 2 if rate >= FAST else 3 if rate >= SLOW else 4


def dangling(w: str) -> bool:
    """A short word that should not close a group ("a", "the", "com o"): two letters or fewer, no number."""
    return len(_key(w)) <= 2 and not is_number(w) and not re.search(r'[.,?!:;]$', w)


def groups(aligned: list[dict], longest: int = 24) -> list[list[dict]]:
    """Caption groups: sized by the speech rate, cut after punctuation, never between a number and its unit."""
    out = []
    for c in aligned:
        ws, cur, glued, most = c['words'], [], False, 3
        for n, w in enumerate(ws):
            nxt = ws[n + 1]['text'] if n + 1 < len(ws) else None
            if cur:
                att = _attach(cur[-1]['text'], w['text'], nxt, glued)
                stay = att and len(cur) < 6
                if not stay and (len(cur) >= most or len(' '.join(x['text'] for x in cur + [w])) > longest
                                 or re.search(r'[.,?!:;]$', cur[-1]['text'])):
                    carry = [cur.pop()] if len(cur) > 1 and dangling(cur[-1]['text']) else []  # "the" opens the next group
                    out.append(cur); cur = carry
                    if carry:
                        most = group_size(ws, n - 1)
                glued = att and not is_number(w['text'])  # a glue word ("e", "and") after a number
            if not cur:
                most, glued = group_size(ws, n), False
            cur.append(dict(w, turn_id=c.get('turn_id')))
        if cur:
            out.append(cur)
    return out


def key_terms(turn: dict) -> set[str]:
    """The turn's key term: the highlighted words (*...*, **...**) of its scene titles, and its `key` field."""
    got = set()
    for s in turn.get('scenes') or []:
        for text, mark in parts(s.get('title')):
            if mark:
                got |= {_key(x) for x in text.split()}
    if turn.get('key'):
        got |= {_key(x) for x in str(turn['key']).split()}
    return {k for k in got if len(k) >= 4 or k.isdigit()}


def emphasis(word: str, names: set[str], keys: set[str]) -> str:
    """Why a caption word is emphasized ('num', 'neg', 'name', 'key') or ''."""
    k = _key(word)
    if not k and '%' not in word:
        return ''
    if is_number(word) or '%' in word:
        return 'num'
    if k in _type_words('negations'):
        return 'neg'
    if k in names and word[:1].isupper():
        return 'name'
    if k in keys:
        return 'key'
    return ''


def captions(js, aligned: list[dict], turns: list[dict], fmt: str, speech: float) -> tuple[str, list[dict]]:
    """Captions v2 on the timeline: (html, on-screen text events)."""
    sc = _sc()
    box = CAPTION_SHORT if fmt == 'short' else CAPTION_EPISODE
    by_id = {t.get('id'): t for t in turns}
    said = {c.get('turn_id'): c.get('text') or ' '.join(w['text'] for w in c['words']) for c in aligned}
    names = {tid: names_in(x) for tid, x in said.items()}
    keys = {tid: key_terms(by_id.get(tid) or {}) for tid in said}
    html, seen = '', []
    gs = groups(aligned, box['longest'])
    for i, g in enumerate(gs):
        tid = g[0].get('turn_id'); emo = (by_id.get(tid) or {}).get('emotion') or 'neutral'
        a = g[0]['start']; b = min(gs[i + 1][0]['start'], g[-1]['end'] + .5) if i + 1 < len(gs) else speech
        em = [emphasis(w['text'], names.get(tid, set()), keys.get(tid, set())) for w in g]
        strong = any(em)
        text = ' '.join(w['text'] for w in g)
        fs = sc.size(text, box['width'] - 60, int(box['base'] * (.94 if strong else 1)), box['low'])
        html += (f'<div class="cap{" cx" if strong else ""}" id="c{i}" style="font-size:{fs}px" data-emotion="{escape(emo)}">'
                 + ' '.join(f'<span id="c{i}w{n}"{" class=ke" if em[n] else ""}>{escape(w["text"])}</span>' for n, w in enumerate(g)) + '</div>')
        js.append(f'tl.set("#c{i}",{{autoAlpha:1}},{a:.3f});tl.set("#c{i}",{{autoAlpha:0}},{b:.3f});')
        seen.append(dict(at=round(a, 3), text=text, kind='caption'))
        k = POP.get(emo, POP_K)
        for n, w in enumerate(g):
            sel, at = f'#c{i}w{n}', w['start']
            if emo == 'suspense':
                js.append(f'tl.fromTo("{sel}",{{opacity:0}},{{opacity:1,duration:{motion.DUR["instant"]},ease:{motion.ease("enter")}}},{at:.3f});')
            if not em[n]:
                js.append(f'tl.to("{sel}",{{color:"{sc.CYAN}",duration:.05,ease:{motion.ease("linear")}}},{at:.3f});')
                if n + 1 < len(g):
                    js.append(f'tl.to("{sel}",{{color:"{sc.INK}",duration:.12,ease:{motion.ease("linear")}}},{g[n + 1]["start"]:.3f});')
            kk = k * (1.04 if em[n] and k > 1 else 1)
            if kk > 1:
                js.append(f'tl.to("{sel}",{{scale:{kk:.2f},duration:{motion.DUR["instant"]},ease:{motion.ease("emphasis")}}},{at:.3f})'
                          f'.to("{sel}",{{scale:1,duration:{motion.DUR["base"]},ease:{motion.ease("settle")}}},{at + motion.DUR["instant"]:.3f});')
    return html, seen


CSS = """
.hd .kx{color:#FF7AD9;font-weight:900}
.hd .st{background:linear-gradient(90deg,#F2C66D,#FF7AD9);-webkit-background-clip:text;color:transparent;font-weight:900;padding-bottom:.08em}
.hd.lt{padding-left:26px;border-left:8px solid #55CEED;line-height:1.12}
.hd.lab{white-space:nowrap;text-shadow:0 4px 18px rgba(2,4,24,.9)}
.stp{position:absolute;z-index:4;font:900 150px/1.05 DISP;letter-spacing:-.04em;text-align:center;white-space:nowrap;visibility:hidden;opacity:0;text-shadow:0 12px 40px rgba(2,4,24,.85)}
.stp .w{display:inline-block}
.cap{word-spacing:.12em}.cap>span{transform-origin:50% 70%;margin:0 .05em}.cap.cx{font-weight:900}.cap .ke{color:#FF7AD9}
"""


# ------------------------------------------------------------------ mute test
MUTE_SECONDS = 3.0


def mute_problems(d: dict, report: dict | None) -> list[str]:
    """A Short read without sound: the text on screen in its first MUTE_SECONDS must state the hook (share a word
    with the title). `report`: video/scene-report.json (its `screen_text`)."""
    if d.get('format') != 'short' or report is None:
        return []
    from .checks import keywords
    if 'screen_text' not in report:
        return ['The scene report does not list the on-screen text; build the scenes again (newsreel build).']
    early = [x['text'] for x in report['screen_text'] if x.get('at', 99) < MUTE_SECONDS and str(x.get('text') or '').strip()]
    if not early:
        return [f'Muted, the first {MUTE_SECONDS:g} s show no text: put the hook on screen from the start.']
    title = (d.get('youtube') or {}).get('title') or d.get('title') or ''
    if title and not keywords(' '.join(early)) & keywords(title):
        return [f'Muted, the first {MUTE_SECONDS:g} s ("{" / ".join(early)[:80]}") do not state the hook of the title ("{title}"); '
                'show a word of the promise on screen before the voice explains it.']
    return []
