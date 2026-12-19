"""The pacing arc of the edit (issue #184): an edit plan per unit, action words chosen by meaning, `nr check-rhythm`.

A flat rhythm (one action every 2.4 s from the first second to the last, on whatever word falls there) is as easy to
tune out as no rhythm. The edit plan gives the edition an arc: a dense opening, a calmer setup, a body that breathes,
and beats that break the steady passages.

`video/edit-plan.json` (written before the build by `make_plan`/`write_plan`, `nr edit-plan <unit>`; a person may edit
it, and an edited plan is kept while the script's words stay the same):

    sections  hook, setup, story n, payoff, close: {name, start, end, density (hook | setup | body), change_seconds
              [lo, hi] (one visual change every lo-hi s), max_gap (the longest stretch without a change), story}
    beats     {type, t, ...}, sorted by time:
              burst      4-6 quick cuts under 1 s each (`cuts`, `every`): the start of each story and the two-thirds moment
              hold       `d` s of deliberate stillness before a reveal (no accent is added, the music ducks)
              reveal     the word the hold leads to (sound.py plays the riser, the duck and the impact on it)
              interrupt  a change of visual mode for `d` s: the spoken key word in full-frame type, inverted colours
              rehook     a 1-1.5 s teaser of what is coming (`text`: the next story's headline) on the re-hook sentence
              progress   the story index (`n` of `of`) at a story's start
    shots     with a shot list (video/shots.json, the director), each shot's section and the beats that fall in it
    retention what the retention prior (retention.planner_prior) says about the beats, and the suggestions it makes

Everything is a function of the script and the measured voice: the same words and times give the same plan.

Action words (`kind_of`, `rank`): a number, a name (entity), a verb of change or a negation carries the sentence;
`pace()` and the automatic scenes put the object's actions on those words, by rank, and leave a stretch with nothing
worth an action to the camera (`scenes.fill_gaps`, the camera module's move when it exists) instead of a filler word.

`check(unit)` (`nr check-rhythm`, part of `produce` before the render) reads the scene report the build wrote and
fails when a section misses its density range by more than `tolerance` (30%), when there is no `interrupt` in the
25-40 s window, when more than `reset_seconds` (120 s) pass without an `interrupt` or a `rehook`, or when every gap
between visual changes falls inside a `monotony_band` (1 s). It prints a text timeline of the edit.

Settings: `video.rhythm` (DEFAULTS below), then `video.rhythm.<format>`; a reference profile's
`video.rhythm.<format>.<hook|setup|body>.shot_seconds` (nr reference-profile --apply) becomes that section's
`change_seconds`. Industry starting values, not measured on this channel: the retention table replaces them.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re
import unicodedata
from pathlib import Path

from . import i18n
from .util import cfg, read, write

VERSION = 1
DENSITY = ('hook', 'setup', 'body')
BEATS = ('burst', 'hold', 'reveal', 'interrupt', 'rehook', 'progress')
MEANING = ('number', 'entity', 'change', 'negation')
TYPE_SHOTS = ('stamp', 'figure')  # scenes_diagram.TYPE_SHOTS: words that arrive as they are said
CONTRAST = ('cut', 'interrupt', 'rehook', 'progress')  # the beats' own changes: contrast on top of the steady density
SCORE = {'number': 4, 'entity': 3, 'change': 2, 'negation': 2, 'content': 1, 'filler': 0}
MOVING = {'photo', 'clip', 'gallery', 'spotlight', 'compare', 'linechart', 'bars', 'towers'}  # moves by itself
DEFAULTS = {
    'hook_seconds': 15.0,        # the hook: one visual change every 1.5-2.5 s
    'setup_seconds': 60.0,       # the setup, to 60 s: every 2.5-4 s
    'hook': {'change_seconds': [1.5, 2.5], 'max_gap': 3.0},
    'setup': {'change_seconds': [2.5, 4.0], 'max_gap': 3.6},
    'body': {'change_seconds': [3.0, 6.0], 'max_gap': 6.0, 'moving_hold': 8.0},  # a moving photo, clip or chart: 8 s
    'burst_cuts': 4,             # 4-6 cuts...
    'burst_cut_seconds': 0.55,   # ...under 1 s each
    'hold_seconds': 1.0,         # stillness before a reveal
    'max_holds': 3,
    'interrupt_window': [25.0, 40.0],
    'interrupt_seconds': 1.0,
    'reset_seconds': 120.0,      # never longer than this without an interrupt or a rehook
    'rehook_seconds': 1.2,
    'progress_seconds': 1.6,
    'tolerance': 0.3,            # a section's density may miss its range by this share
    'monotony_band': 1.0,        # every gap inside a band this wide: monotonous
    'merge_seconds': 0.45,       # changes closer than this count as one
    'check': 'warn',             # fail | warn | off: what a failed nr check-rhythm does to produce (fail once milestone #193 is in)
}


def _num(x, d):
    try:
        return float(x)
    except (TypeError, ValueError):
        return d


def settings(fmt: str = 'episode', override: dict | None = None) -> dict:
    """DEFAULTS, then `video.rhythm`, then `video.rhythm.<format>` (a reference profile's shot_seconds included)."""
    out = copy.deepcopy(DEFAULTS)

    def merge(src):
        if not isinstance(src, dict):
            return
        for k, v in src.items():
            if k in DENSITY and isinstance(v, dict):
                sec = out[k]
                for x in ('change_seconds', 'max_gap', 'moving_hold'):
                    if v.get(x) is not None:
                        sec[x] = v[x]
                if isinstance(v.get('shot_seconds'), (list, tuple)) and len(v['shot_seconds']) == 2:
                    sec['change_seconds'] = [float(v['shot_seconds'][0]), float(v['shot_seconds'][1])]
                    sec['source'] = 'reference profile'
                    sec['max_gap'] = max(float(sec['max_gap']), round(float(v['shot_seconds'][1]) * 1.3, 2))
            elif k in DEFAULTS and k not in DENSITY:
                out[k] = v
    conf = cfg('video.rhythm') or {}
    merge({k: v for k, v in conf.items() if k not in ('episode', 'short')} if isinstance(conf, dict) else {})
    merge(conf.get(fmt) if isinstance(conf, dict) else None)
    merge(override)
    return out


# ------------------------------------------------------------------ words by meaning
def fold(w: str) -> str:
    w = unicodedata.normalize('NFKD', str(w).lower())
    return re.sub(r"[^a-z0-9]+", '', ''.join(c for c in w if not unicodedata.combining(c)))


def clean(w: str) -> str:
    """A word as said, without the punctuation around it ("dia." -> "dia", "(OpenUI)" -> "OpenUI")."""
    return re.sub(r'^[^\w$€£]+|[^\w%]+$', '', str(w))


def lexicon(loc: dict | None = None) -> dict:
    loc = loc or i18n.L()
    sp, vo, r = loc.get('speech') or {}, loc.get('voice') or {}, loc.get('rhythm') or {}
    amb = {fold(x) for x in vo.get('ambiguous_number_words') or []}
    nums = {fold(x) for x in (sp.get('number_words') or []) + (vo.get('number_words_extra') or [])} - amb - {''}
    weak = {fold(x) for x in vo.get('fillers') or []}
    change = re.compile('^(?:' + '|'.join(f'(?:{p})' for p in r.get('change_verbs') or ['(?!)']) + ')$')
    return {'numbers': nums, 'weak': weak, 'change': change, 'neg': {fold(x) for x in r.get('negations') or []},
            'cues': [c.lower() for c in r.get('rehook_cues') or []]}


def kind_of(word: str, prev: str | None = None, lex: dict | None = None) -> str:
    """What a spoken word is: number, entity (a name: capitalized not at a sentence's start, an acronym, a mixed-case
    brand), change (a verb of change), negation, content (a long word) or filler. `prev`: the word said before it
    (None at the start of a turn)."""
    lex = lex or lexicon()
    w = clean(word)
    f = fold(w)
    if not f:
        return 'filler'
    if re.search(r'\d', w) or f in lex['numbers']:
        return 'number'
    starts = prev is None or bool(re.search(r'[.!?:;]["»”)]*$', str(prev)))
    if (len(w) >= 2 and w.isupper() and w.isalpha()) or any(c.isupper() for c in w[1:]):
        return 'entity'
    if w[:1].isupper() and not starts:
        return 'entity'
    if f in lex['neg']:
        return 'negation'
    if lex['change'].match(f):
        return 'change'
    if len(f) >= 5 and f not in lex['weak']:
        return 'content'
    return 'filler'


def rank(words: list[str], lex: dict | None = None) -> list[tuple[str, str, int]]:
    """[(word, kind, score)] for a turn's words in spoken order."""
    lex = lex or lexicon()
    return [(w, k, SCORE[k]) for w, k in ((w, kind_of(w, words[i - 1] if i else None, lex)) for i, w in enumerate(words))]


def tokens(text: str) -> list[str]:
    return [w for w in (clean(x) for x in str(text or '').split()) if fold(w)]


def action_words(text: str, most: int = 5, lex: dict | None = None) -> list[str]:
    """The words an automatic scene's actions land on, before the voice exists: by rank (number, entity, change verb,
    negation), at least 3 words apart, in spoken order; every sixth word only as the last resort."""
    ws = tokens(text)
    if not ws:
        return []
    n = max(1, min(most, math.ceil(len(ws) / 6)))
    rk = rank(ws, lex)
    order = sorted((i for i, (_, _, s) in enumerate(rk) if s >= SCORE['negation']), key=lambda i: (-rk[i][2], i))
    pick: list[int] = []
    for i in order:
        if len(pick) < n and all(abs(i - j) >= 3 for j in pick) and fold(ws[i]) not in {fold(ws[j]) for j in pick}:
            pick.append(i)
    for i in (i for i in range(len(ws)) if i % 6 == 0 and len(ws[i]) > 2):  # the last resort
        if len(pick) < n and all(abs(i - j) >= 2 for j in pick) and fold(ws[i]) not in {fold(ws[j]) for j in pick}:
            pick.append(i)
    return [ws[i] for i in sorted(pick)] or ws[:1]


def pick_actions(cand: list[tuple[float, str, int]], start: float, every, need: int = 0, avoid=(),
                 spoken: list[tuple[float, str]] | None = None) -> list[int]:
    """Indices into `cand` ([(time, phrase, score)], in time order) for a scene's actions: one in each window of the
    section's interval (`every(t)` -> seconds) on its best word by meaning; a window with nothing better than a filler
    or a plain word gets no action (the camera fills it). Then the scene's items that still need a word take the best
    remaining ones. `avoid`: (start, length) holds no action falls inside. `spoken`: [(time, phrase)] of the whole
    turn (a word said again before the pick would be found there instead)."""
    spoken = spoken or [(a, p) for a, p, _ in cand]
    held = lambda at: any(h < at < h + d for h, d in avoid)  # noqa: E731
    ok = lambda i, last: not any(last < t0 < cand[i][0] and p0 == cand[i][1] for t0, p0 in spoken) and not held(cand[i][0])  # noqa: E731
    last, pick = start, []
    end = cand[-1][0] if cand else start
    while cand and last < end:
        gap = float(every(last))
        lo, hi = last + gap * .6, last + gap * 1.35
        win = [i for i, (at, _, sc) in enumerate(cand) if lo < at <= hi and sc >= SCORE['negation'] and ok(i, last)]
        if win:
            i = max(win, key=lambda i: (cand[i][2], -abs(cand[i][0] - (last + gap))))
            pick.append(i); last = cand[i][0]
        else:
            last = hi
    while len(pick) < min(need, len(cand)):
        times = [start] + [cand[i][0] for i in pick]
        rest = [i for i in range(len(cand)) if i not in pick and not held(cand[i][0])] or [i for i in range(len(cand)) if i not in pick]
        pick.append(max(rest, key=lambda i: (min(cand[i][2], SCORE['change']), min(abs(cand[i][0] - x) for x in times))))
    return sorted(set(pick))


# ------------------------------------------------------------------ the plan
def turn_words(turns: list[dict], aligned: list[dict] | None) -> dict[str, list[tuple[str, float]]]:
    """Each turn's spoken words with their start: the aligned captions, else the text spread over the estimate."""
    from .checks import WPM, est_starts
    starts = est_starts(turns)
    out = {}
    for k, t in enumerate(turns):
        ws = [(w['text'], float(w['start'])) for c in aligned or [] if c.get('turn_id') == t['id'] for w in c['words']]
        if not ws:
            toks = str(t.get('text') or '').split()
            dur = t.get('duration') if isinstance(t.get('duration'), (int, float)) else len(toks) / WPM * 60
            step = float(dur) / max(len(toks), 1)
            ws = [(x, round(starts[k] + i * step, 3)) for i, x in enumerate(toks)]
        out[t['id']] = ws
    return out


def _spans(turns: list[dict], words: dict) -> list[tuple[float, float]]:
    from .checks import est_starts
    starts = est_starts(turns)
    out = []
    for k, t in enumerate(turns):
        ws = words.get(t['id']) or []
        a = ws[0][1] if ws else starts[k]
        if isinstance(t.get('duration'), (int, float)) and isinstance(t.get('start'), (int, float)):
            b = float(t['start']) + float(t['duration'])
        else:
            b = starts[k + 1] if k + 1 < len(starts) else ((ws[-1][1] + .6) if ws else a + 1)
        out.append((round(a, 3), round(max(b, a + .1), 3)))
    return out


def story_of(t: dict):
    return next(iter(t.get('story_ids') or []), None) or t.get('story_id')


def _target(S: dict, density: str) -> dict:
    sec = S[density]
    return {'change_seconds': [float(sec['change_seconds'][0]), float(sec['change_seconds'][1])], 'max_gap': float(sec['max_gap']),
            **({'moving_hold': float(sec['moving_hold'])} if sec.get('moving_hold') else {}),
            **({'source': sec['source']} if sec.get('source') else {})}


def sections(turns: list[dict], spans: list[tuple[float, float]], speech: float, S: dict) -> list[dict]:
    """hook (0 to hook_seconds), setup (to setup_seconds), one `story n` section per story after the setup, the
    `payoff` (the turn marked so, else the last turn before the close, after the setup) and the `close` (the sign-off,
    the last turn)."""
    order: list = []
    for t in turns:
        sid = story_of(t)
        if sid and sid not in order:
            order.append(sid)
    hook = min(float(S['hook_seconds']), speech)
    setup = min(float(S['setup_seconds']), speech)
    pts = [(0.0, 'hook', None)]
    if hook < speech:
        pts.append((hook, 'setup', None))
    if setup < speech:
        pts.append((setup, 'story', None))
    prev = None
    for k, t in enumerate(turns):
        sid = story_of(t)
        if k and sid and sid != prev and spans[k][0] > setup + 1:
            pts.append((spans[k][0], 'story', sid))
        prev = sid or prev
    n = len(turns)
    close = spans[-1][0] if n >= 3 and spans[-1][0] > hook + 1 and speech - spans[-1][0] >= 1.5 else None
    pay = next((k for k, t in enumerate(turns) if t.get('part') == 'payoff'), None)
    if pay is None and n >= 4:
        pay = n - 2
    if pay is not None and spans[pay][0] > setup + 1 and (close is None or spans[pay][0] < close - 1.5):
        pts.append((spans[pay][0], 'payoff', None))
    if close is not None:
        pts.append((close, 'close', None))
    prio = {'hook': 0, 'setup': 1, 'story': 2, 'payoff': 3, 'close': 4}
    pts.sort(key=lambda p: (p[0], prio[p[1]]))
    out: list = []
    for p in pts:
        if out and p[0] - out[-1][0] < 4.0 and out[-1][0] > 0:
            if prio[p[1]] >= prio[out[-1][1]] or p[1] == 'story':
                out[-1] = (out[-1][0], p[1], p[2] or out[-1][2])
            continue
        out.append(p)
    res = []
    for i, (a, kind, sid) in enumerate(out):
        b = out[i + 1][0] if i + 1 < len(out) else speech
        if b - a <= .05:
            continue
        if sid is None:  # the story being told at that time
            k = max((k for k in range(len(turns)) if spans[k][0] <= a + .01), default=0)
            sid = next((story_of(t) for t in reversed(turns[:k + 1]) if story_of(t)), None)
        density = 'hook' if kind == 'hook' else 'setup' if kind == 'setup' else 'body'
        name = f'story {order.index(sid) + 1}' if kind == 'story' and sid in order else ('story' if kind == 'story' else kind)
        res.append({'name': name, 'start': round(a, 2), 'end': round(b, 2), 'density': density, 'story': sid, **_target(S, density)})
    return res


def section_at(secs: list[dict], t: float) -> dict | None:
    return next((s for s in reversed(secs) if s['start'] <= t + 1e-6), secs[0] if secs else None)


def every_fn(secs: list[dict]):
    """The interval pace() aims at, at time t: the middle of the section's range."""
    def f(t):
        s = section_at(secs, t)
        return sum(s['change_seconds']) / 2 if s else 2.4
    return f


def max_gap(secs: list[dict], t: float, kind: str | None = None) -> float:
    """The longest stretch without a visual change allowed from time t (a moving photo, clip or chart in the body may
    hold up to `moving_hold`)."""
    s = section_at(secs, t)
    if not s:
        return 3.6
    if kind in MOVING and s.get('moving_hold'):
        return max(s['max_gap'], s['moving_hold'])
    return s['max_gap']


def _flat(turns, words, lex):
    """[(time, word, kind, score, turn index)] of the whole script."""
    out = []
    for k, t in enumerate(turns):
        ws = words.get(t['id']) or []
        for (w, at), (_, kind, sc) in zip(ws, rank([w for w, _ in ws], lex)):
            out.append((at, clean(w), kind, sc, k))
    return out


def _near(flat, aim, lo, hi, min_score=SCORE['change'], avoid=()):
    pool = [x for x in flat if lo <= x[0] <= hi and x[3] >= min_score and not any(abs(x[0] - a) < r for a, r in avoid)]
    return min(pool, key=lambda x: (abs(x[0] - aim), -x[3])) if pool else None


def make(turns: list[dict], words: dict, fmt: str = 'episode', S: dict | None = None, shots: list[dict] | None = None,
         retention_beats: list[dict] | None = None, prior: dict | None = None, beats: bool = True) -> dict:
    """The plan (sections and beats) of a script and its spoken words. `beats=False`: the sections only."""
    S = S or settings(fmt)
    lex = lexicon()
    spans = _spans(turns, words)
    speech = spans[-1][1] if spans else 0.0
    secs = sections(turns, spans, speech, S) if turns else []
    out = {'speech': round(speech, 2), 'sections': secs, 'beats': []}
    if not beats or not turns:
        return out
    flat = _flat(turns, words, lex)
    w = (lambda kind: _weight(prior, kind)) if prior else (lambda kind: 1.0)
    bl: list[dict] = []
    order = list(dict.fromkeys(s for s in (story_of(t) for t in turns) if s))
    cuts = int(S['burst_cuts']) if w('burst') >= 1 else max(4, int(S['burst_cuts']) - 1)
    burst = lambda t, why: {'type': 'burst', 't': round(t, 2), 'cuts': cuts, 'every': float(S['burst_cut_seconds']), 'why': why}  # noqa: E731
    prev, starts = None, []
    for k, t in enumerate(turns):
        sid = story_of(t)
        if sid and sid != prev and (k or spans[k][0] > 1):
            starts.append((spans[k][0], sid))
            if shots:  # the director's first shot of the story
                a = min((x['start'] for x in shots if x.get('story') == sid and x.get('start') is not None), default=spans[k][0])
                starts[-1] = (max(a, spans[k][0] - .5), sid)
        prev = sid or prev
    for a, sid in starts:
        bl.append(burst(a, f'story {order.index(sid) + 1} starts'))
        if len(order) >= 2:
            bl.append({'type': 'progress', 't': round(a, 2), 'n': order.index(sid) + 1, 'of': len(order), 'd': float(S['progress_seconds'])})
    # the two-thirds moment: the best word near it gets a burst (the retention prior may drop it)
    aim = speech * 2 / 3
    x = _near(flat, aim, aim - speech * .08, aim + speech * .08, avoid=[(b['t'], 4.0) for b in bl if b['type'] == 'burst'])
    if x and speech >= 20 and w('burst') >= 1:
        bl.append(burst(x[0], 'the two-thirds moment'))
    # holds before reveals: a scene marked reveal, or a surprised / suspense turn's first number or name
    holds: list[float] = []
    for k, t in enumerate(turns):
        if len(holds) >= int(S['max_holds']):
            break
        ws = [(clean(a), at) for a, at in words.get(t['id']) or []]
        r = None
        rev = next((s for s in t.get('scenes') or [] if s.get('reveal') and s.get('on')), None)
        if rev:
            target = fold(rev['on'][0])
            r = next((at for a, at in ws if fold(a) == target or (target and fold(a).startswith(target))), None)
        elif t.get('emotion') in ('surprised', 'suspense'):
            r = next((x[0] for x in flat if x[4] == k and x[3] >= SCORE['entity'] and x[0] >= spans[k][0] + 1.3), None)
        if r is None or r < 3.0 or any(abs(r - h) < 6 for h in holds):
            continue
        holds.append(r)
        d = float(S['hold_seconds'])
        bl.append({'type': 'hold', 't': round(r - d, 2), 'd': d, 'turn': t['id']})
        bl.append({'type': 'reveal', 't': round(r, 3), 'turn': t['id']})
    # re-hooks: the turn marked so, or the locale's cues; the teaser shows what comes next
    for k, t in enumerate(turns):
        text = str(t.get('text') or '').lower()
        if t.get('part') != 'rehook' and not any(c in text for c in lex['cues']):
            continue
        sid = story_of(t)
        nxt = next((u for u in turns[k + 1:] if story_of(u) and story_of(u) != sid and u.get('scenes')), None)
        title = str(((nxt or {}).get('scenes') or [{}])[0].get('title') or '').replace('*', '').strip()
        if title:
            bl.append({'type': 'rehook', 't': round(spans[k][0], 2), 'd': float(S['rehook_seconds']), 'text': title, 'turn': t['id']})
    # interrupts: one in the 25-40 s window, then before every reset_seconds without one (long-form: its retention beats)
    lo, hi = (float(v) for v in S['interrupt_window'])
    avoid = [(a, 1.0) for a, _ in spans] + [(b['t'], 3.0) for b in bl if b['type'] == 'burst'] + [(h, 1.6) for h in holds]

    def interrupt(t, why):
        y = _near(flat, t, t - 6, t + 6, avoid=avoid) or _near(flat, t, t - 6, t + 6, SCORE['content'], avoid=avoid) or \
            _near(flat, t, t - 6, t + 6, 0)
        if y:
            bl.append({'type': 'interrupt', 't': round(y[0], 2), 'd': float(S['interrupt_seconds']), 'word': y[1], 'why': why})
            avoid.append((y[0], 4.0))
            return y[0]
        return None
    for rb in retention_beats or []:
        at = _num(rb.get('at_seconds'), None)
        if at is not None and 0 < at < speech - 2:
            interrupt(at, 'retention beat' + (f': {rb.get("what")}' if rb.get('what') else ''))
    if speech >= lo + 5 and not any(b['type'] == 'interrupt' and lo <= b['t'] <= hi for b in bl):
        y = _near(flat, (lo + hi) / 2 - 2.5, lo + .5, min(hi, speech - 2), avoid=avoid) or \
            _near(flat, (lo + hi) / 2 - 2.5, lo + .5, min(hi, speech - 2), 0, avoid=avoid) or \
            _near(flat, (lo + hi) / 2 - 2.5, lo, min(hi, speech - 1), 0)
        if y:
            bl.append({'type': 'interrupt', 't': round(y[0], 2), 'd': float(S['interrupt_seconds']), 'word': y[1], 'why': 'pattern interrupt'})
            avoid.append((y[0], 4.0))
    reset = float(S['reset_seconds'])
    for _ in range(200):
        marks = sorted([0.0] + [b['t'] for b in bl if b['type'] in ('interrupt', 'rehook')] + [speech])
        long = next(((a, b) for a, b in zip(marks, marks[1:]) if b - a > reset * .75 and b - a > 20 and (b < speech or speech - a > reset * .75)), None)
        if not long:
            break
        a, b = long
        if interrupt(min(a + reset * .75, (a + b) / 2 if b < speech else a + reset * .75), 'reset') is None:
            break
    out['beats'] = sorted(bl, key=lambda b: (b['t'], BEATS.index(b['type'])))
    if shots:
        out['shots'] = [{'id': x.get('id'), 'start': x.get('start'), 'end': x.get('end'), 'beat': x.get('beat'),
                         'section': (section_at(secs, x.get('start') or 0) or {}).get('name'),
                         'rhythm': sorted({b['type'] for b in out['beats'] if (x.get('start') or 0) - .01 <= b['t'] < (x.get('end') or 0)})}
                        for x in shots]
        for s in secs:
            ln = [(x['end'] - x['start']) for x in shots if x.get('start') is not None and x.get('end') is not None and s['start'] <= x['start'] < s['end']]
            if ln:
                s['shot_seconds'] = round(sum(ln) / len(ln), 2)
    return out


def _weight(prior: dict | None, beat: str) -> float:
    try:
        from .retention import weight
        return weight(prior or {}, 'beat', beat)
    except Exception:  # noqa: BLE001 - a broken table never stops the plan
        return 1.0


def digest(turns: list[dict]) -> str:
    from .checks import digest as _d
    return _d(turns)


def _hash(plan: dict) -> str:
    return hashlib.sha256(json.dumps({'sections': plan.get('sections'), 'beats': plan.get('beats')}, sort_keys=True,
                                     ensure_ascii=False).encode('utf-8')).hexdigest()[:16]


def path_of(unit: Path) -> Path:
    return Path(unit).resolve().parent / 'video' / 'edit-plan.json'


def build_plan(unit: Path) -> dict:
    """The edit plan of a unit from its script, its measured voice (else an estimate), its shot list when the director
    wrote one, a long-form unit's retention beats and the retention prior. Nothing is written."""
    from .manifest import load_unit
    unit = Path(unit).resolve()
    d, _ep, _ = load_unit(unit)
    i18n.use(d)
    turns = d.get('script_turns') or []
    fmt = 'short' if d.get('format') == 'short' else 'episode'
    af = unit.parent / 'audio' / 'captions-aligned.json'
    aligned = read(af) if af.exists() else None
    sf = unit.parent / 'video' / 'shots.json'
    shots = None
    if sf.exists():
        try:
            got = read(sf)
            shots = got.get('shots') if got.get('script') in (None, digest(turns)) else None
        except (OSError, ValueError):
            shots = None
    prior, note = None, None
    try:
        from . import retention
        prior = retention.planner_prior(fmt)
    except Exception as e:  # noqa: BLE001 - no table yet, or a broken one: the plan goes on without it
        note = f'no retention prior: {e}'
    S = settings(fmt)
    plan = make(turns, turn_words(turns, aligned), fmt, S, shots, (d.get('longform') or {}).get('retention_beats'), prior)
    ret = {'mode': (prior or {}).get('mode', 'off'), 'effective': (prior or {}).get('effective', 'off'),
           'note': note or (prior or {}).get('note')}
    if prior and shots:
        try:
            from . import retention
            dur = max((x.get('end') or 0) for x in shots) or plan['speech']
            rows = [{**x, 'length': (x.get('end') or 0) - (x.get('start') or 0), 'type': x.get('kind'),
                     'section': (section_at(plan['sections'], x.get('start') or 0) or {}).get('density')} for x in shots]
            ret['suggestions'] = [s['text'] for s in retention.suggest(rows, prior)][:12] if dur else []
        except Exception:  # noqa: BLE001
            pass
    out = {'version': VERSION, 'format': fmt, 'script': digest(turns), 'timed': bool(aligned), 'directed': shots is not None,
           **plan, 'retention': ret,
           'targets': {k: _target(S, k) for k in DENSITY} | {k: S[k] for k in ('interrupt_window', 'reset_seconds', 'tolerance', 'monotony_band')}}
    out['planned'] = _hash(out)
    return out


def write_plan(unit: Path, force: bool = False) -> dict:
    """make_plan: writes video/edit-plan.json. A plan a person edited (it no longer matches what was planned) is kept
    while the script's words stay the same."""
    f = path_of(unit)
    d = read(Path(unit).resolve())
    if f.exists() and not force:
        try:
            old = read(f)
        except (OSError, ValueError):
            old = {}
        if old.get('script') == digest(d.get('script_turns') or []) and old.get('planned') != _hash(old):
            return old
    out = build_plan(unit)
    write(f, out)
    return out


make_plan = write_plan


def load(unit: Path, d: dict | None = None) -> dict | None:
    """The unit's edit plan when it has one; a plan written for other words is planned again (an edit to it would
    point at words the script no longer says)."""
    f = path_of(unit)
    if not f.exists():
        return None
    d = d if d is not None else read(Path(unit).resolve())
    try:
        got = read(f)
    except (OSError, ValueError):
        got = {}
    if got.get('script') != digest(d.get('script_turns') or []):
        print('[render] The script changed after the edit plan: planning it again (video/edit-plan.json)', flush=True)
        got = write_plan(unit, force=True)
    return got


# ------------------------------------------------------------------ the build follows the plan
CSS = """
#pulse{position:absolute;inset:0}
.rk{position:absolute;inset:0;z-index:8;visibility:hidden;display:flex;align-items:center;justify-content:center;background:#F7F8FC;color:#070B24}
.rk b{font:800 200px/1 DISP;letter-spacing:-.04em;white-space:nowrap}
.rh{position:absolute;inset:0;z-index:8;visibility:hidden;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:28px;background:#070B24;text-align:center;padding:0 90px}
.rh i{font:700 40px/1 DISP;font-style:normal;letter-spacing:.14em;text-transform:uppercase;color:#55CEED}
.rh b{font:800 84px/1.1 DISP;letter-spacing:-.02em;color:#F7F8FC;text-wrap:balance}
.pg{position:absolute;z-index:4;top:112px;right:70px;visibility:hidden;font:800 34px/1 DISP;color:#F7F8FC;padding:12px 22px;border-radius:30px;background:rgba(17,24,78,.85);border:2px solid #55CEED}
"""
ORIGINS = ('50% 40%', '30% 45%', '70% 55%', '50% 60%', '40% 35%', '60% 50%')
SCALES = (1.14, 1.08, 1.18, 1.1, 1.16, 1.06)


def stage(js, plan: dict | None, scenes: list[dict], speech: float, fmt: str, W: int) -> tuple[str, list[tuple[float, str]]]:
    """The plan's beats on the timeline: bursts as punch-in cuts of the frame (`#pulse`), interrupts and re-hooks as
    full-frame cards, the story index as a chip, holds declared (`js.hold`: no accent fills them). Returns the cards'
    HTML and the visual changes it added, as (time, what)."""
    from . import motion
    from .scenes import escape, size
    if not plan:
        return '', []
    html, ev = '', []
    cutin = [s['t'] for s in scenes if s.get('cut')]
    for n, b in enumerate(plan.get('beats') or []):
        t, kind = float(b['t']), b.get('type')
        if t >= speech - .2 or t < 0:
            continue
        if kind == 'burst':
            t0 = max([t] + [c + .4 for c in cutin if c - .1 <= t < c + .4])
            every = min(float(b.get('every') or .55), .95)
            k = max(2, int(b.get('cuts') or 4))
            for j in range(k):
                at = t0 + j * every
                if at >= speech:
                    break
                js.append(f'tl.set("#pulse",{{scale:{SCALES[j % len(SCALES)]},transformOrigin:"{ORIGINS[(n + j) % len(ORIGINS)]}"}},{at:.3f});')
                ev.append((round(at, 3), 'cut'))
            end = min(t0 + k * every, speech)
            js.append(f'tl.set("#pulse",{{scale:1,transformOrigin:"50% 50%"}},{end:.3f});')
            ev.append((round(end, 3), 'cut'))
        elif kind == 'hold':
            js.hold(t, float(b.get('d') or 1.0))
        elif kind == 'interrupt':
            word = str(b.get('word') or '').strip()
            if not word:
                continue
            d = float(b.get('d') or 1.0)
            fs = size(word, W - 160, 200 if fmt == 'episode' else 190, 64)
            html += f'<div class="rk" id="rk{n}"><b style="font-size:{fs}px">{escape(word)}</b></div>'
            js.append(f'tl.set("#rk{n}",{{autoAlpha:1}},{t:.3f});tl.fromTo("#rk{n} b",{{scale:1.3}},{{scale:1,duration:.45,ease:{motion.ease("enter")}}},{t:.3f});'
                      f'tl.set("#rk{n}",{{autoAlpha:0}},{t + d:.3f});')
            ev += [(round(t, 3), 'interrupt'), (round(t + d, 3), 'interrupt')]
        elif kind == 'rehook':
            text = str(b.get('text') or '').strip()
            if not text:
                continue
            d = float(b.get('d') or 1.2)
            fs = size(text, 2 * (W - 260), 84 if fmt == 'short' else 96, 48)
            html += (f'<div class="rh" id="rh{n}"><i>{escape(i18n.label("next"))}</i><b style="font-size:{fs}px">{escape(text)}</b></div>')
            js.append(f'tl.set("#rh{n}",{{autoAlpha:1}},{t:.3f});tl.fromTo("#rh{n} b",{{y:40,opacity:0}},{{y:0,opacity:1,duration:.35,ease:{motion.ease("enter")}}},{t:.3f});'
                      f'tl.set("#rh{n}",{{autoAlpha:0}},{t + d:.3f});')
            ev += [(round(t, 3), 'rehook'), (round(t + d, 3), 'rehook')]
        elif kind == 'progress':
            d = float(b.get('d') or 1.6)
            html += f'<div class="pg" id="pg{n}">{int(b.get("n") or 1)} / {int(b.get("of") or 1)}</div>'
            js.append(f'tl.set("#pg{n}",{{autoAlpha:1}},{t:.3f});tl.fromTo("#pg{n}",{{x:40,opacity:0}},{{x:0,opacity:1,duration:.3,ease:{motion.ease("enter")}}},{t:.3f});'
                      f'tl.to("#pg{n}",{{opacity:0,duration:.25}},{t + d - .25:.3f});tl.set("#pg{n}",{{autoAlpha:0}},{t + d:.3f});')
            ev.append((round(t, 3), 'progress'))
    return html, sorted(ev)


def camera_fill(js, i: int, t: float, accent) -> None:
    """The visual change that fills a stretch without one: the camera's lens accent (`camera.accent`, #185) when the
    camera is on and its lens is free, else the scene's accent (`scenes.accent`)."""
    from . import camera
    rig = getattr(js, 'rig', None)
    if rig is not None and rig.on and camera.accent(js, rig, t):
        return
    accent(js, i, t)


def meaning(scenes: list[dict], aligned: list[dict], lex: dict | None = None) -> dict:
    """How many of the scenes' actions land on a number, a name, a verb of change or a negation (scene report). The
    type shots (stamp, figure: newsreel/scenes_diagram.py) are left out: their words arrive as they are said."""
    lex = lex or lexicon()
    spoken = []
    for c in aligned or []:
        ws = c.get('words') or []
        for i, w in enumerate(ws):
            spoken.append((float(w['start']), w['text'], ws[i - 1]['text'] if i else None))
    spoken.sort()
    kinds: dict = {}
    n = hits = 0
    for s in scenes:
        if s.get('type') in TYPE_SHOTS:  # a stamp's or a figure's words arrive as they are said: no action was chosen
            continue
        for m in s.get('marks') or []:
            w = min(spoken, key=lambda x: abs(x[0] - m)) if spoken else None
            if not w or abs(w[0] - m) > .06:
                continue
            k = kind_of(w[1], w[2], lex)
            kinds[k] = kinds.get(k, 0) + 1
            n += 1; hits += k in MEANING
    return {'actions': n, 'on_meaning': hits, 'share': round(hits / n, 3) if n else None, 'kinds': kinds}


# ------------------------------------------------------------------ nr check-rhythm
def merged(times: list[float], within: float) -> list[float]:
    out: list[float] = []
    for t in sorted(times):
        if not out or t - out[-1] >= within:
            out.append(t)
    return out


def density(secs: list[dict], changes: list[float], S: dict) -> list[dict]:
    rows = []
    for s in secs:
        n = sum(1 for t in changes if s['start'] - 1e-6 <= t < s['end'])
        span = s['end'] - s['start']
        every = round(span / n, 2) if n else None
        lo, hi = s['change_seconds']
        short = span < max(4.0, 2 * lo)
        ok = short or (every is not None and lo * (1 - S['tolerance']) <= every <= hi * (1 + S['tolerance']))
        rows.append({'name': s['name'], 'start': s['start'], 'end': s['end'], 'density': s['density'], 'changes': n,
                     'every': every, 'target': [lo, hi], 'ok': ok, **({'skipped': 'too short to measure'} if short else {})})
    return rows


def evaluate(plan: dict, events: list[tuple[float, str]], speech: float, S: dict) -> dict:
    """The four failures of nr check-rhythm, from the plan's sections and the visual changes the build made."""
    changes = merged([t for t, _ in events if 0 <= t <= speech], float(S['merge_seconds']))
    steady = merged([t for t, k in events if 0 <= t <= speech and k not in CONTRAST], float(S['merge_seconds']))
    rows = density(plan.get('sections') or [], steady, S)  # a burst or a card breaks the steady passage: not its density
    problems = []
    for r in rows:
        if not r['ok']:
            lo, hi = r['target']
            how = 'no visual change' if r['every'] is None else f'one visual change every {r["every"]:.1f} s'
            fix = 'add actions or shots' if r['every'] is None or r['every'] > hi else 'let it breathe: fewer actions'
            problems.append({'code': 'density', 'at': r['start'],
                             'message': f'{r["start"]:.1f}–{r["end"]:.1f} s ({r["name"]}): {how}, target {lo:g}–{hi:g} s '
                                        f'(±{S["tolerance"]:.0%}); {fix}.'})
    built = {(k, round(t, 1)) for t, k in events}
    beats = [b for b in plan.get('beats') or [] if (b['type'], round(float(b['t']), 1)) in built or b['type'] not in ('interrupt', 'rehook')]
    lo, hi = (float(v) for v in S['interrupt_window'])
    if speech >= lo + 5 and not any(b['type'] == 'interrupt' and lo <= float(b['t']) <= hi for b in beats):
        problems.append({'code': 'interrupt', 'at': lo, 'message': f'No pattern interrupt between {lo:g} and {hi:g} s; '
                                                                   'add an interrupt beat to video/edit-plan.json (nr edit-plan).'})
    marks = sorted([0.0] + [float(b['t']) for b in beats if b['type'] in ('interrupt', 'rehook')] + [speech])
    for a, b in zip(marks, marks[1:]):
        if b - a > float(S['reset_seconds']):
            problems.append({'code': 'reset', 'at': a, 'message': f'{a:.1f}–{b:.1f} s: {b - a:.0f} s without an interrupt or a '
                                                                  f're-hook (at most {S["reset_seconds"]:g} s).'})
    gaps = [b - a for a, b in zip(changes, changes[1:])]
    if len(gaps) >= 6 and max(gaps) - min(gaps) < float(S['monotony_band']):
        problems.append({'code': 'monotony', 'at': None, 'message': f'Every gap between visual changes is {min(gaps):.1f}–'
                                                                    f'{max(gaps):.1f} s: the rhythm is flat; add a burst or a hold.'})
    return {'ok': not problems, 'problems': problems, 'sections': rows, 'changes': len(changes), 'arc': arc(rows),
            'beats': [{k: b[k] for k in ('type', 't')} for b in beats]}


def arc(rows: list[dict]) -> dict:
    """Changes per second in the hook against the body (the setup counts with the body when the body is under 8 s):
    the opening should be at least 1.5 times as dense."""
    def rate(rs):
        span = sum(r['end'] - r['start'] for r in rs)
        return (sum(r['changes'] for r in rs) / span) if span > 0 else None
    hook = [r for r in rows if r['density'] == 'hook']
    body = [r for r in rows if r['density'] == 'body']
    if sum(r['end'] - r['start'] for r in body) < 8:
        body += [r for r in rows if r['density'] == 'setup']
    h, b = rate(hook), rate(body)
    return {'hook_per_second': round(h, 3) if h is not None else None, 'body_per_second': round(b, 3) if b is not None else None,
            'ratio': round(h / b, 2) if h and b else None}


LETTER = {'burst': 'B', 'hold': 'H', 'reveal': 'V', 'interrupt': 'I', 'rehook': 'R', 'progress': 'P'}


def timeline(plan: dict, events: list[tuple[float, str]], rows: list[dict], width: int = 60) -> str:
    """The edit as text, one character a second: '.' nothing changes, ':' one change, '|' two or more; a beat's letter
    (B burst, H hold, V reveal, I interrupt, R re-hook, P progress) where it starts."""
    out = ['  section        time          one char = 1 s   (. none  : one change  | more;  B burst H hold V reveal I interrupt R re-hook P progress)']
    beats = {}
    for b in plan.get('beats') or []:
        beats.setdefault(int(float(b['t'])), LETTER.get(b['type'], '?'))
    ts = [t for t, _ in events]
    for r in rows:
        a, b = int(math.floor(r['start'])), int(math.ceil(r['end']))
        chars = ''
        for s in range(a, b):
            n = sum(1 for t in ts if s <= t < s + 1)
            chars += beats.get(s) or ('.' if not n else ':' if n == 1 else '|')
        lines = [chars[i:i + width] for i in range(0, len(chars), width)] or ['']
        every = '—' if r['every'] is None else f'{r["every"]:.1f} s'
        verdict = 'ok' if r['ok'] else 'MISS'
        tail = f'  every {every} (target {r["target"][0]:g}–{r["target"][1]:g})  {verdict}' + (f' ({r["skipped"]})' if r.get('skipped') else '')
        for i, ln in enumerate(lines):
            head = f'  {r["name"]:<12} {r["start"]:6.1f}–{r["end"]:6.1f}  ' if i == 0 else ' ' * 31
            out.append(head + ln + (tail if i == len(lines) - 1 else ''))
    return '\n'.join(out)


def check(unit: Path) -> dict:
    """nr check-rhythm: the edit plan against what the build made (video/scene-report.json). Writes
    video/rhythm-report.json and returns {ok, problems, sections, timeline}."""
    unit = Path(unit).resolve()
    d = read(unit)
    fmt = 'short' if d.get('format') == 'short' else 'episode'
    S = settings(fmt)
    rp = unit.parent / 'video' / 'scene-report.json'
    rep = read(rp) if rp.exists() else {}
    rh = rep.get('rhythm') or {}
    if not rh.get('events'):
        return {'ok': False, 'problems': [{'code': 'build', 'at': None, 'message': 'No visual changes in video/scene-report.json: run "newsreel build" first.'}],
                'sections': [], 'timeline': ''}
    plan = load(unit, d) or {'sections': rh.get('sections') or [], 'beats': []}
    events = [(float(t), k) for t, k in rh['events']]
    speech = float(rh.get('speech') or plan.get('speech') or rep.get('duration') or 0)
    got = evaluate(plan, events, speech, S)
    got['timeline'] = timeline(plan, events, got['sections'])
    got['meaning'] = rh.get('meaning')
    got['mode'] = S['check']
    if not path_of(unit).exists():
        got['problems'].insert(0, {'code': 'plan', 'at': None, 'message': 'No video/edit-plan.json: run "newsreel edit-plan" before the build.'})
        got['ok'] = False
    write(unit.parent / 'video' / 'rhythm-report.json', {k: v for k, v in got.items()})
    return got
