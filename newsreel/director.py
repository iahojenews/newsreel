"""The director: a shot list per story (video/shots.json), written before the build and followed by it.

The unit of the edit is the shot, not the script turn. Each story gets a subject (its hero: the product's official
media, the repository, the company mark, the key number), built once from the story, its official media and the
turns that tell it, and the shots are views of that subject: wide to establish, close for the detail, back to the
subject for the conclusion. A turn longer than a shot gets 2 or 3 shots: the subject leads in, the turn's own scene
shows what the sentence says, and the subject (or a closer framing of the scene) closes it.

    plan(turns, subjects, words, fmt)   -> the shots, a plain function of the script and the measured speech
    write_plan(unit)                     -> video/shots.json (kept when a person edited it and the script did not change)
    apply(turns, shotlist)               -> the turns' scenes as the shot list says (what scenes.build draws)
    variety(rows) / coherence(...)       -> the rules the build and `nr validate` check

A shot (video/shots.json `shots[]`, see references/file-formats.md):
  id, turn, from_word, to_word   where it starts and ends (spoken words of `turn`; from_word null = the turn's start)
  story, subject                 the story it belongs to; the subject's id when the shot shows it (else null)
  size                           wide | medium | close | insert | full-type | evidence | media
  kind, mode                     the scene kind used as the view; its visual mode (object, type, media, chart, hero)
  camera, transition, beat       how the camera holds (static, push-in), how it comes in (cut, wipe, inset, reframe),
                                 what it does for the story (establish, show, detail, conclude, reveal)
  scene                          the scene's own fields (title, items, on...), absent on a reframe
  reframe                        true: the same scene goes on, cut to another size (no new object)
Everything is a function of the words and their times: the same script and voice give the same shot list.
"""
from __future__ import annotations

import hashlib
import json
import re
import statistics
from collections import Counter
from pathlib import Path

from . import i18n
from .util import read, write

SIZES = ('wide', 'medium', 'close', 'insert', 'full-type', 'evidence', 'media')
MODES = ('object', 'type', 'media', 'chart', 'hero')
# shot lengths the planner aims at (seconds): quicker in the opening (OPENING seconds), then the body
OPENING, OPENING_SHOT, BODY_SHOT, MIN_SHOT = 15.0, 2.2, 3.2, 1.0
READ = .26  # seconds a word on screen needs (the edit check's seconds_per_word is 0.25): a shot is never shorter
MAX_SHOTS_PER_TURN = 3
MEDIA = {'photo', 'clip', 'gallery', 'spotlight', 'compare'}
EVIDENCE = {'evidence', 'quote', 'browser', 'code', 'terminal', 'chat', 'receipt', 'envelope', 'idcard', 'search'}
CHART = {'counter', 'towers', 'price', 'strike', 'bars', 'gauge', 'calendar', 'clock', 'pie', 'linechart', 'thermometer',
         'battery', 'progress', 'scoreboard', 'coin', 'rating'}
TYPE = {'brand', 'stamp', 'figure'}  # the full-type shots (scenes_diagram.py)
DIAGRAMS = {'plot', 'graph', 'cells', 'pipeline', 'scale', 'table'}  # full-frame diagrams that build across shots (scenes_diagram.py)
CHART = CHART | DIAGRAMS
PLATES = DIAGRAMS | {'stamp', 'figure'}  # they fill the frame themselves: no framing scale
OPENERS = {'brand', 'teaser'}  # the opening's fixed shots (#180): one shot each, never split nor led in
# unrelated metaphors: shown only when the sentence itself compares or speaks in images (else the subject is shown)
METAPHORS = {'weigh', 'stairs', 'funnel', 'puzzle', 'orbit', 'podium', 'conveyor', 'gears', 'route', 'target', 'trophy',
             'thermometer', 'battery', 'sliders'}
# how each size frames a scene drawn for the medium size (scale, transform origin); hero draws its own sizes
FRAMING = {'wide': (.76, '18% 55%'), 'close': (1.3, '50% 40%'), 'insert': (.46, '100% 0%')}  # wide: off-centre, on a third
HERO_LEAD = ('close', 'full-type', 'insert')  # a story's later lead-ins take turns (its first one establishes: wide)


# ---------------------------------------------------------------- words and times
def _norm(s: str) -> list[str]:
    from .scenes import norm
    return norm(s)


def turn_words(turns: list[dict], aligned: list[dict] | None) -> dict[str, list[tuple[str, float]]]:
    """Each turn's spoken words with their start (seconds): the aligned captions after the voice, else the turn's text
    spread over its estimated length (checks.est_starts, 150 words a minute)."""
    from .checks import WPM, est_starts
    out: dict = {}
    starts = est_starts(turns)
    for k, t in enumerate(turns):
        ws = [(w['text'], float(w['start'])) for c in aligned or [] if c.get('turn_id') == t['id'] for w in c['words']]
        if not ws:
            toks = [x for x in (t.get('text') or '').split() if _norm(x)]
            dur = t.get('duration') if isinstance(t.get('duration'), (int, float)) else len(toks) / WPM * 60
            step = float(dur) / max(len(toks), 1)
            ws = [(x, round(starts[k] + i * step, 3)) for i, x in enumerate(toks)]
        out[t['id']] = ws
    return out


def turn_ends(turns: list[dict], words: dict) -> dict[str, float]:
    """When each turn's picture ends: the next turn's start (its pause included), the last turn at its last word + 1 s."""
    from .checks import est_starts
    starts = est_starts(turns)
    out = {}
    for k, t in enumerate(turns):
        if k + 1 < len(turns):
            out[t['id']] = starts[k + 1]
        else:
            dur = t.get('duration') if isinstance(t.get('duration'), (int, float)) else None
            ws = words.get(t['id']) or []
            out[t['id']] = starts[k] + dur if dur else ((ws[-1][1] + 1.0) if ws else starts[k] + 1.0)
    return out


def _tokens(ws: list[tuple[str, float]]) -> list[tuple[str, float, int]]:
    return [(n, at, i) for i, (w, at) in enumerate(ws) for n in _norm(w)]


def locate(ws: list[tuple[str, float]], phrase: str, after: float) -> tuple[int, float] | None:
    """(word index, time) where `phrase` is first said at or after `after`, as scenes.find reads it (None: not said)."""
    target = _norm(phrase or '')
    toks = _tokens(ws)
    if not target:
        return None
    for i in range(len(toks) - len(target) + 1):
        if toks[i][1] >= after - .01 and [x[0] for x in toks[i:i + len(target)]] == target:
            return toks[i][2], toks[i][1]
    return None


def phrase_at(ws: list[tuple[str, float]], i: int, after: float) -> str:
    """The shortest run of words from word `i` that scenes.find, looking from `after`, finds at word `i` (a word said
    earlier in the turn takes two or three words to point at the right place)."""
    for n in range(1, 5):
        ph = ' '.join(re.sub(r'^[^\w$€£]+|[^\w%]+$', '', w) for w, _ in ws[i:i + n]).strip()
        hit = locate(ws, ph, after)
        if hit and hit[0] == i:
            return ph
    return ' '.join(w for w, _ in ws[i:i + 4])


def _clean(w: str) -> str:
    return re.sub(r'^[^\w$€£]+|[^\w%]+$', '', w)


# ---------------------------------------------------------------- the story's subject (hero)
def _counts(texts: list[str]) -> Counter:
    from .make import entities
    c: Counter = Counter()
    for tx in texts:
        for e in entities(tx):
            c[e] += 1
    return c


def subject(story: dict, texts: list[str], dossier: dict | None = None) -> dict:
    """The subject of a story, chosen once and kept across its shots: the official media when the story has it (the
    product UI, the device), the repository for a repository, else the name said most (a brand's own logo when the icon
    set has it), and the key number (the number the story repeats, else its first). A plain function of the story."""
    from .checks import keywords, repo_slug
    from .make import headline, topic_icon
    title = story.get('title') or ''
    said = _counts([title, *texts])
    names = [(n, c) for n, c in said.items() if not re.match(r'^\d', n)]
    nums = Counter(m for tx in [title, *texts] for m in re.findall(r'(?<![\w.,])\d[\d.,]*\d%?|(?<![\w.,])\d%?', tx)).most_common()  # the number said most, else the first
    repo = repo_slug(story) if story.get('kind') == 'repo' else ''
    if not repo and dossier:
        addr = str((dossier.get('address') or {}).get('value') if isinstance(dossier.get('address'), dict) else dossier.get('address') or '')
        m = re.search(r'github\.com/([\w.-]+/[\w.-]+)', addr)
        repo = m.group(1) if m else ''
    repo_name = repo.split('/')[-1] if repo else ''

    def score(item):
        n, c = item
        k = keywords(n)
        return (c + 2 * bool(k & keywords(title)) + 3 * bool(repo_name and k & keywords(repo_name.replace('-', ' '))), len(n) <= 24, -len(n))
    name = max(names, key=score)[0] if names else (repo_name or headline(title, 24))
    if repo_name and not keywords(name) & keywords(repo_name.replace('-', ' ')) and not names:
        name = repo_name
    value = nums[0][0] if nums else ''
    photo = story.get('photo') or {}
    icon = 'simple-icons:github' if repo and not topic_icon(name, {name}).startswith('simple-icons:') else topic_icon(name, {name})
    kind = 'media' if photo.get('file') else 'repo' if repo else 'company' if icon.startswith('simple-icons:') else 'product'
    if kind == 'product' and value and not names:
        kind = 'number'
    label = next((headline(x, 40) for x in (title, story.get('summary') or '') if x and keywords(headline(x, 40)) - keywords(name)), '')
    out = {'id': story.get('id') or 'story', 'story': story.get('id'), 'kind': kind, 'name': headline(name, 24), 'icon': icon, 'label': label}
    if value:
        out['value'] = value
    if repo:
        out['repo'] = repo
    for key in ('file', 'video', 'credit'):
        if photo.get(key):
            out['image' if key == 'file' else key] = photo[key]
    out['keywords'] = sorted(keywords(name) | (keywords(value) if value else set()) | (keywords(repo.replace('/', ' ').replace('-', ' ')) if repo else set()))
    return out


def subjects(d: dict, ep: dict, unit_dir: Path | None = None) -> dict[str, dict]:
    """The subject of each story the unit tells (a Short takes its stories from the episode)."""
    turns = d.get('script_turns') or []
    dossier = {}
    for folder in {unit_dir, *((unit_dir / '..' / '..',) if unit_dir and d.get('format') == 'short' else ())} - {None}:
        f = Path(folder) / 'script' / 'dossier.json'
        if f.exists():
            try:
                got = read(f)
                dossier = got if isinstance(got, dict) else {}
            except (OSError, ValueError):
                pass
    out = {}
    for st in ep.get('stories') or d.get('stories') or []:
        sid = st.get('id')
        texts = [t.get('text') or '' for t in turns if sid in (t.get('story_ids') or [t.get('story_id')])]
        if not texts:
            continue
        entry = dossier.get(sid) if isinstance(dossier.get(sid), dict) else (dossier.get('stories') or {}).get(sid) if isinstance(dossier.get('stories'), dict) else None
        out[sid] = subject(st, texts, entry)
    return out


def hero_scene(sub: dict, size: str, title: str, items: list[str] | None = None, said: str | None = None) -> dict:
    """The subject drawn as a scene (scenes_hero.hero) at `size`. Its key number shows only on a turn that says it
    (`said`: the turn's text), so a number never stands under a sentence about something else."""
    sc = {'type': 'hero', 'subject': sub['id'], 'name': sub['name'], 'icon': sub['icon'], 'title': title, 'size': size}
    for k in ('value', 'label', 'image', 'video', 'credit'):
        if sub.get(k) and not (k == 'value' and said is not None and not set(_norm(sub[k])) <= set(_norm(said))):
            sc[k] = sub[k]
    if items:
        sc['items'] = [{'label': x} for x in items[:3]]
    return sc


def drawn_words(sc: dict) -> int:
    """The words a scene puts on screen (check_edit.screen_words); a hero counts only what it draws at its size."""
    from .check_edit import screen_words
    if sc.get('type') != 'hero':
        return screen_words(sc)
    size = sc.get('size') or 'medium'
    keys = {'full-type': ('value', 'name') if sc.get('value') else ('name', 'label'), 'insert': ('name', 'value'),
            'close': () if sc.get('image') or sc.get('video') or sc.get('src') else ('name',)}.get(size, ('name', 'value') if sc.get('value') else ('name', 'label'))
    return (screen_words({'title': sc.get('title')}) + sum(screen_words({'x': sc[k]}) for k in keys if sc.get(k))
            + sum(screen_words({'x': x.get('label')}) for x in sc.get('items') or []))


def shows(sc: dict, sub: dict | None) -> bool:
    """Does the scene show the story's subject: its hero, its official media, or text that names it."""
    from .checks import keywords, on_screen
    if not sub:
        return False
    if sc.get('type') == 'hero':
        return True
    files = {sub.get('image'), sub.get('video')} - {None}
    if files and ({sc.get('image'), sc.get('video'), *(sc.get('images') or [])} & files or sc.get('type') in MEDIA):
        return True
    return bool(keywords(on_screen(sc)) & set(sub.get('keywords') or []))


# ---------------------------------------------------------------- the plan
def mode_of(kind: str, size: str = 'medium') -> str:
    if size == 'full-type' or kind in TYPE:
        return 'type'
    if kind == 'hero':
        return 'hero'
    if kind in MEDIA or kind in EVIDENCE or size in ('media', 'evidence'):
        return 'media'
    if kind in CHART:
        return 'chart'
    return 'object'


def size_of(kind: str) -> str:
    """The size a scene kind stands at when nobody asked for one."""
    if kind in MEDIA:
        return 'media'
    if kind in EVIDENCE:
        return 'evidence'
    if kind in TYPE:
        return 'full-type'
    if kind == 'teaser' or kind in DIAGRAMS:
        return 'wide'
    return 'medium'


def compares(text: str) -> bool:
    """The sentence speaks in a comparison or an image (the locale's director.comparison_cues)."""
    cues = (i18n.L().get('director') or {}).get('comparison_cues') or []
    said = ' ' + ' '.join(_norm(text)) + ' '
    return any(f' {" ".join(_norm(c))} ' in said for c in cues if _norm(c))


def _marks(ws, sc: dict, start: float) -> list[float]:
    """The times of the scene's `on` words, read as scenes.resolve reads them."""
    out, cur = [], start
    for ph in sc.get('on') or []:
        hit = locate(ws, ph, cur)
        if hit:
            out.append(hit[1]); cur = hit[1] + .01
    return out


def _between(ws, lo: float, hi: float, aim: float) -> int | None:
    """The word said between `lo` and `hi` nearest `aim` (None: no word there)."""
    cand = [i for i, (_, at) in enumerate(ws) if lo <= at <= hi and _norm(ws[i][0])]
    return min(cand, key=lambda i: abs(ws[i][1] - aim)) if cand else None


def plan(turns: list[dict], subs: dict[str, dict], words: dict, ends: dict | None = None, fmt: str = 'episode') -> list[dict]:
    """The shot list of a script: each turn's scenes become one or more shots (see the module's doc). `words`: turn id
    -> [(word, start)], `ends`: turn id -> when its picture ends. A scene the writer gave a `size` stays one shot."""
    ends = ends or turn_ends(turns, words)
    shots: list[dict] = []
    leads: Counter = Counter()  # lead-ins per story so far
    first_scene = True
    for k, t in enumerate(turns):
        ws = words.get(t['id']) or []
        sid = next(iter(t.get('story_ids') or []), None) or t.get('story_id')
        sub = subs.get(sid) if sid else None
        start = ws[0][1] if ws else 0.0
        scs = list(t.get('scenes') or [])
        if not scs:
            continue
        times, cur = [], start
        for sc in scs:
            hit = locate(ws, sc['at'], cur) if sc.get('at') else None
            at = hit[1] if hit else cur
            times.append(at); cur = at + .01
        for j, sc in enumerate(scs):
            ts = 0.0 if first_scene else times[j]
            te = times[j + 1] if j + 1 < len(scs) else ends.get(t['id'], ts + 2)
            ia = next((i for i, (_, at) in enumerate(ws) if at >= times[j] - .01), 0)
            kind = sc['type']
            base = {'turn': t['id'], 'story': sid}
            scene = {x: v for x, v in sc.items() if x not in ('type', 'at', 'size')}
            if kind == 'hero' and sub:  # the writer asked for the subject: its fields come from the story's subject
                scene = {**{x: v for x, v in hero_scene(sub, sc.get('size') or 'medium', sc.get('title') or '', said=t.get('text') or '').items()
                            if x not in ('type', 'size')}, **scene}
                sc = {**scene, 'type': 'hero', **({'size': sc['size']} if sc.get('size') else {})}
            if kind in OPENERS or sc.get('size') or kind == 'hero':
                shots.append({**base, 'from_word': sc.get('at'), 'kind': kind, 'size': sc.get('size') or size_of(kind),
                              'subject': sub['id'] if sub and shows(sc, sub) else None, 'scene': scene, '_t': ts, '_end': te,
                              'beat': 'show'})
                first_scene = False
                continue
            if kind in METAPHORS and sub and not compares(t.get('text') or ''):  # a metaphor the sentence does not make: the subject instead
                labels = [i.get('label') for i in sc.get('items') or [] if i.get('label')] or \
                         [x.get('label') for x in (sc.get('left'), sc.get('right')) if isinstance(x, dict) and x.get('label')]
                ms = _marks(ws, sc, times[j])
                labels = labels[:len(ms)]
                kind, scene = 'hero', {**{x: v for x, v in hero_scene(sub, 'medium', sc.get('title') or '', labels, t.get('text') or '').items() if x not in ('type', 'size')},
                                        'on': (sc.get('on') or [])[:len(labels)], **({'beats': sc['beats']} if sc.get('beats') else {})}
                sc = {**scene, 'type': 'hero'}
            target = OPENING_SHOT if ts < OPENING else BODY_SHOT
            want = max(1, min(MAX_SHOTS_PER_TURN, round((te - ts) / target)))
            ms = _marks(ws, sc, times[j])
            content = {**base, 'from_word': sc.get('at'), 'kind': kind, 'size': size_of(kind) if kind != 'hero' else 'medium',
                       'subject': sub['id'] if sub and shows(sc, sub) else None, 'scene': scene, '_t': ts, '_end': te, 'beat': 'show'}
            out = [content]
            prev_hero = bool(shots) and shots[-1]['kind'] == 'hero'
            own_read = READ * drawn_words({**scene, 'type': kind})
            # 1. the subject leads in (never at frame 0, never right after the subject itself, never over its own media)
            if want >= 2 and sub and not first_scene and kind != 'hero' and kind not in MEDIA and kind not in PLATES and not prev_hero:  # a diagram's steps stay back to back
                lead_size = 'wide' if not leads[sid] else HERO_LEAD[(leads[sid] - 1) % len(HERO_LEAD)]
                lead_read = READ * drawn_words(hero_scene(sub, lead_size, sc.get('title') or '', said=t.get('text') or ''))
                own_read = READ * max(0, drawn_words({**scene, 'type': kind}) - drawn_words({'type': 'x', 'title': sc.get('title')}))
                hi = min((ms[0] - .3) if ms else te - MIN_SHOT - own_read, ts + max(target, lead_read))
                b = _between(ws, ts + max(MIN_SHOT, lead_read), hi, min(ts + max(target, lead_read), hi))
                if b is not None and b > ia:
                    leads[sid] += 1
                    content['from_word'] = phrase_at(ws, b, ws[ia][1] if ws else 0)
                    content['_t'] = ws[b][1]
                    if scene.get('beats'):  # a camera accent said before the scene now enters stays with the lead-in
                        scene['beats'] = [x for x in scene['beats'] if locate(ws, x, ws[b][1])]
                        if not scene['beats']:
                            scene.pop('beats')
                    hero = {**base, 'from_word': sc.get('at'), 'kind': 'hero', 'size': lead_size, 'subject': sub['id'],
                            'scene': {x: v for x, v in hero_scene(sub, lead_size, sc.get('title') or '', said=t.get('text') or '').items() if x not in ('type', 'size')},
                            '_t': ts, '_end': ws[b][1], 'beat': 'establish' if lead_size == 'wide' else 'detail',
                            'transition': 'inset' if lead_size == 'insert' else None}
                    if ts == 0.0 and k == 0:
                        hero['from_word'] = None
                    out = [hero, content]
            # 2. back to the subject (or closer on the result) after the last action
            if len(out) < want:
                c0 = out[-1]['_t']
                lo = max((ms[-1] + .8) if ms else c0 + MIN_SHOT, c0 + max(MIN_SHOT, own_read))
                own = sub and kind != 'hero' and kind not in MEDIA and kind not in PLATES  # a diagram goes on: a closer framing of it
                if te - lo >= MIN_SHOT and (own or sum(x['kind'] == kind for x in out) < 2):  # a scene shows in at most 2 shots
                    b = _between(ws, lo, te - MIN_SHOT, max(lo, te - target))
                    if b is not None:
                        ph = phrase_at(ws, b, c0)
                        if own:
                            tail = {**base, 'from_word': ph, 'kind': 'hero', 'size': 'close', 'subject': sub['id'],
                                    'scene': {x: v for x, v in hero_scene(sub, 'close', sc.get('title') or '', said=t.get('text') or '').items() if x not in ('type', 'size')},
                                    'beat': 'conclude'}
                        else:
                            tail = {**base, 'from_word': ph, 'kind': kind, 'size': 'close', 'reframe': True,
                                    'subject': content['subject'], 'beat': 'detail'}
                        tail['_t'] = ws[b][1]; tail['_end'] = te; out[-1]['_end'] = ws[b][1]
                        out.append(tail)
            # 3. a closer (or wider) framing of the same scene between its actions
            while len(out) < want:
                spans = [(x['_end'] - x['_t'], n) for n, x in enumerate(out) if not x['kind'] == 'hero' or x is content]
                if not spans:
                    break
                length, n = max(spans)
                x = out[n]
                if sum(y['kind'] == x['kind'] for y in out) >= 2:  # three shots of one scene in a row read as one composition
                    break
                need = max(MIN_SHOT, own_read if x is content else 0)
                b = _between(ws, x['_t'] + need, x['_end'] - MIN_SHOT, max(x['_t'] + length / 2, x['_t'] + need))
                if b is None or length < need + MIN_SHOT:
                    break
                after_last = not ms or ws[b][1] > ms[-1]
                rf = {**base, 'from_word': phrase_at(ws, b, x['_t']), 'kind': x['kind'], 'size': 'close' if after_last else 'wide',
                      'reframe': True, 'subject': x['subject'], 'beat': 'detail', '_t': ws[b][1], '_end': x['_end']}
                x['_end'] = ws[b][1]
                out.insert(n + 1, rf)
            for n, x in enumerate(out):
                if n + 1 < len(out):
                    x['_end'] = out[n + 1]['_t']
            shots.extend(out)
            first_scene = False
    _fix_sizes(shots)
    _fix_modes(shots)
    named = {(x.get('story'), (x.get('scene') or {}).get('id')) for x in shots if x['kind'] in PLATES and x.get('subject')}
    for n, x in enumerate(shots):  # a diagram that names the subject keeps showing it in its later steps and framings
        sid_ = (x.get('scene') or {}).get('id') or ((shots[n - 1].get('scene') or {}).get('id') if x.get('reframe') and n else None)
        key = (x.get('story'), sid_)
        if x['kind'] in PLATES and key[1] and key in named and sub_of(x, subs):
            x['subject'] = sub_of(x, subs)
    for n, s in enumerate(shots):
        prev = shots[n - 1] if n else None
        new_story = prev is not None and s.get('story') and prev.get('story') and s['story'] != prev['story']
        s['transition'] = s.get('transition') or ('reframe' if s.get('reframe') else 'wipe' if new_story and fmt == 'episode'
                                                   else 'inset' if s['size'] == 'insert' else 'cut')
        s['camera'] = 'push-in' if s['size'] in ('close', 'media') else 'static'
        s['mode'] = mode_of(s['kind'], s['size'])
        nxt = shots[n + 1] if n + 1 < len(shots) else None
        s['to_word'] = _last_word(words.get(s['turn']) or [], s['_end']) if not nxt or nxt['turn'] == s['turn'] else None
        if s['kind'] == 'hero' and not s.get('reframe'):
            s['scene']['size'] = s['size']
    for n, s in enumerate(shots):
        s['id'] = f'{s["turn"]}.{sum(1 for x in shots[:n] if x["turn"] == s["turn"]) + 1}'
    return [{k: s.get(k) for k in ('id', 'turn', 'from_word', 'to_word', 'story', 'subject', 'size', 'kind', 'mode', 'camera',
                                     'transition', 'beat')} | ({'reframe': True} if s.get('reframe') else {'scene': s['scene']})
            | {'start': round(s['_t'], 2), 'end': round(s['_end'], 2)} for s in shots]


def sub_of(shot: dict, subs: dict) -> str | None:
    sub = subs.get(shot.get('story')) if shot.get('story') else None
    return sub['id'] if sub else None


def _last_word(ws, end: float) -> str | None:
    before = [w for w, at in ws if at < end - .05]
    return _clean(before[-1]) if before else None


def _fix_sizes(shots: list[dict]) -> None:
    """Shot size changes at least every 2 shots: the third shot of a run takes another size (a hero another view of the
    subject, a scene a wider or closer framing)."""
    for n in range(2, len(shots)):
        a, b, c = shots[n - 2]['size'], shots[n - 1]['size'], shots[n]['size']
        if a == b == c:
            s = shots[n]
            nxt = shots[n + 1]['size'] if n + 1 < len(shots) else None
            pool = ('close', 'wide', 'full-type') if s['kind'] == 'hero' else ('wide', 'close')
            s['size'] = next(x for x in pool if x not in (c, nxt)) if any(x not in (c, nxt) for x in pool) else pool[0]


def _fix_modes(shots: list[dict]) -> None:
    """At least 3 visual modes per story (object, type, media, chart, hero) when it has 3 shots or more: a view of the
    subject turns into its name or number in full type."""
    for sid in dict.fromkeys(s.get('story') for s in shots if s.get('story')):
        mine = [s for s in shots if s.get('story') == sid]
        if len(mine) < 3 or len({mode_of(s['kind'], s['size']) for s in mine}) >= 3:
            continue
        for s in mine:
            if s['kind'] == 'hero' and s['size'] not in ('full-type', 'insert'):
                s['size'] = 'full-type'
                break


# ---------------------------------------------------------------- the file
def digest(turns: list[dict]) -> str:
    from .checks import digest as _d
    return _d(turns)


def _shots_hash(shots: list[dict]) -> str:
    return hashlib.sha256(json.dumps(shots, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()[:16]


def path_of(unit: Path) -> Path:
    return Path(unit).resolve().parent / 'video' / 'shots.json'


def build_plan(unit: Path) -> dict:
    """The shot list of a unit (episode or Short), from its script, its stories and the measured speech when there is
    one. Nothing is written."""
    from .manifest import load_unit
    unit = Path(unit).resolve()
    d, ep, _ = load_unit(unit)
    i18n.use(d)
    turns = d.get('script_turns') or []
    fmt = 'short' if d.get('format') == 'short' else 'episode'
    af = unit.parent / 'audio' / 'captions-aligned.json'
    aligned = read(af) if af.exists() else None
    words = turn_words(turns, aligned)
    subs = subjects(d, ep, unit.parent)
    shots = plan(turns, subs, words, turn_ends(turns, words), fmt)
    return {'version': 1, 'format': fmt, 'script': digest(turns), 'timed': bool(aligned), 'subjects': subs,
            'shots': shots, 'planned': _shots_hash(shots)}


def write_plan(unit: Path, force: bool = False) -> dict:
    """make.direct(): writes video/shots.json. A list a person edited (it no longer matches what was planned) is kept
    while the script's words stay the same."""
    f = path_of(unit)
    d = read(Path(unit).resolve())
    if f.exists() and not force:
        try:
            old = read(f)
        except (OSError, ValueError):
            old = {}
        if old.get('script') == digest(d.get('script_turns') or []) and old.get('planned') != _shots_hash(old.get('shots') or []):
            return old
    out = build_plan(unit)
    write(f, out)
    return out


def load(unit: Path, d: dict | None = None) -> dict | None:
    """The unit's shot list when it has one that belongs to its script (None: build the turns' own scenes)."""
    f = path_of(unit)
    if not f.exists():
        return None
    d = d if d is not None else read(Path(unit).resolve())
    got = read(f)
    if got.get('script') != digest(d.get('script_turns') or []):
        raise SystemExit('The script changed after the shot list (video/shots.json); run "newsreel direct" again.')
    return got


def apply(turns: list[dict], shotlist: dict | None) -> list[dict]:
    """The turns with the scenes the shot list asks for: a shot that starts a scene becomes one of its turn's scenes (its
    `at` the shot's from_word, its `size` the shot's size), a reframe becomes an entry of the turn's `reframes`. A turn
    the list does not name keeps its own scenes."""
    if not shotlist:
        return turns
    by: dict[str, list[dict]] = {}
    for s in shotlist.get('shots') or []:
        by.setdefault(s['turn'], []).append(s)
    out = []
    for t in turns:
        t = dict(t)
        mine = by.get(t.get('id'))
        if mine:
            scenes, refr = [], []
            for s in mine:
                if s.get('reframe'):
                    refr.append({'at': s.get('from_word'), 'size': s['size'], 'shot': s.get('id'), 'beat': s.get('beat')})
                    continue
                sc = {**(s.get('scene') or {}), 'type': s['kind'], 'size': s['size'], 'shot': s.get('id'), 'beat': s.get('beat')}
                sc.pop('at', None)
                if s.get('from_word'):
                    sc['at'] = s['from_word']
                if s.get('subject'):
                    sc['subject_shown'] = True
                scenes.append(sc)
            if scenes:
                t['scenes'] = scenes
            else:
                t.pop('scenes', None)
            if refr:
                t['reframes'] = refr
        out.append(t)
    return out


# ---------------------------------------------------------------- the rules (build: variety; validate: coherence)
def rows(scenes: list[dict], fmt: str = 'episode') -> list[dict]:
    """The realized shots of the built scenes: one per scene, one per reframe inside it, in time order."""
    out = []
    for s in scenes:
        lay = s.get('layout') or 'center'
        out.append({'t': s['t'], 'kind': s['type'], 'size': s.get('size') or size_of(s['type']), 'layout': lay,
                    'story': s.get('_story'), 'shot': s.get('shot'), 'step': bool(s.get('_continues'))})
        for at, size in s.get('reframes') or []:
            out.append({'t': at, 'kind': s['type'], 'size': size, 'layout': lay, 'story': s.get('_story'), 'shot': s.get('shot')})
    out.sort(key=lambda r: r['t'])
    return out


def variety(rs: list[dict]) -> list[str]:
    """The variety rules of a directed edit: the shot size changes at least every 2 shots; no more than 2 shots in a row
    share a composition (the same kind standing the same way); each story shows at least 3 visual modes (object, type,
    media or evidence, chart, hero) when it has 3 shots or more."""
    bad = []
    for a, b, c in zip(rs, rs[1:], rs[2:]):
        if b.get('step') or c.get('step') or a['kind'] == b['kind'] == c['kind'] in PLATES:
            continue  # a diagram changing state across its steps and framings is the point, not sameness
        if a['size'] == b['size'] == c['size']:
            bad.append(f'{a["t"]:.1f}–{c["t"]:.1f} s: three shots in a row at size {a["size"]}; change the size of one (wide, close, insert...)')
        if (a['kind'], a['layout']) == (b['kind'], b['layout']) == (c['kind'], c['layout']):
            bad.append(f'{a["t"]:.1f}–{c["t"]:.1f} s: three shots in a row of the same composition ({a["kind"]}); show another view')
    for sid in dict.fromkeys(r['story'] for r in rs if r.get('story')):
        mine = [r for r in rs if r.get('story') == sid and r['kind'] not in OPENERS]
        modes = {mode_of(r['kind'], r['size']) for r in mine}
        if len(mine) >= 3 and len(modes) < 3:
            bad.append(f'story {sid}: {len(modes)} visual mode(s) ({", ".join(sorted(modes))}); show at least 3 of object, type, media, chart, hero')
    return bad


def icon_problems(sc: dict) -> list[str]:
    """Cards whose icon does not match their label: a brand's logo on a card that does not name the brand, or a subject
    icon on a card about another subject."""
    from .make import _TOPIC, _fold, topic_icon
    out = []
    cards = [x for x in (sc.get('items') or []) if isinstance(x, dict)] + [x for x in (sc.get('left'), sc.get('right')) if isinstance(x, dict)]
    if sc.get('icon') and (sc.get('name') or '').strip() and sc.get('type') not in ('hero',):
        cards.append({'icon': sc['icon'], 'label': sc['name']})
    topics = {f'lucide:{ic}' for ic, _ in _TOPIC}
    for c in cards:
        icon, label = str(c.get('icon') or ''), str(c.get('label') or '')
        if not icon or not label:
            continue
        flat = re.sub(r'[^a-z0-9]', '', _fold(label))
        if icon.startswith('simple-icons:'):
            brand = icon.split(':', 1)[1]
            if brand not in flat:
                out.append(f'the "{label}" card shows the {brand} logo; a logo goes only on a card that names it')
        elif icon in topics:
            want = topic_icon(label, set())
            if want in topics and want != icon:
                out.append(f'the "{label}" card shows {icon}, which is about something else ({want} fits)')
    return out


def coherence(shotlist: dict, share: float = .5) -> list[str]:
    """Each story shows its subject (its hero or real media of it, or names it on screen) in at least `share` of its
    shots, and every card's icon matches its label."""
    out = []
    shots = shotlist.get('shots') or []
    subs = shotlist.get('subjects') or {}
    for sid in dict.fromkeys(s.get('story') for s in shots if s.get('story')):
        mine = [s for s in shots if s.get('story') == sid and s['kind'] not in OPENERS]
        if not mine or sid not in subs:
            continue
        hit = sum(1 for s in mine if s.get('subject'))
        if hit < share * len(mine):
            out.append(f'story {sid}: {hit} of {len(mine)} shots show its subject ({subs[sid].get("name")}); show it, or its real '
                       f'media, in at least {share:.0%} of them')
    for s in shots:
        for p in icon_problems({**(s.get('scene') or {}), 'type': s['kind']}):
            out.append(f'{s.get("id")}: {p}')
    return out


def stats(rs: list[dict], speech: float, opening: float = OPENING) -> dict:
    """Shot lengths: the median in the first `opening` seconds and in the body, shots per turn."""
    lens = [(r['t'], (rs[n + 1]['t'] if n + 1 < len(rs) else speech) - r['t']) for n, r in enumerate(rs)]
    head = [x for t, x in lens if t < opening]
    body = [x for t, x in lens if t >= opening]
    med = lambda v: round(statistics.median(v), 2) if v else None  # noqa: E731
    return {'shots': len(rs), 'median': med([x for _, x in lens]), 'median_opening': med(head), 'median_body': med(body)}


# ---------------------------------------------------------------- the stage (scenes.stage calls it for each scene)
def frame(js, s: dict, sid: str, first: bool = False) -> None:
    """The shot's size on the scene's section (a scene kind draws itself at the medium size; the hero draws its own
    sizes), then each reframe inside it: a cut to another size at its word, the same object going on."""
    size = s.get('size')
    if s.get('_own_frame'):  # a 3D scene moves its own camera to the size and to each reframe (scenes3d.py)
        return
    if size in FRAMING and s['type'] != 'hero' and s['type'] not in PLATES and not first:
        k, o = FRAMING[size]
        js.append(f'tl.set("#{sid}",{{scale:{k},transformOrigin:"{o}"}},{max(s["t"] - .03, 0):.3f});')
    for at, size in s.get('reframes') or []:
        k, o = FRAMING.get(size, (1, '50% 50%'))
        js.append(f'tl.set("#{sid}",{{scale:{k},transformOrigin:"{o}"}},{at:.3f});')


def timeline(tl: list[dict], scenes: list[dict]) -> list[dict]:
    """check_edit.scene_timeline's per-shot list with what the shot list knows: each entry gets its `size`, `mode`,
    `beat`, `story`, `subject` (the scene shows the story's subject) and `shot`; a reframe inside a scene becomes an
    entry of its own (transition "reframe"), so the edit check and the retention report (#192) read real shots.
    A scene the shot list did not direct gets its kind's size, and no beat."""
    from .check_edit import screen_words
    out = []
    for i, e in enumerate(tl):
        s = scenes[i] if i < len(scenes) and e.get('type') == scenes[i]['type'] else None
        if s is None:
            out.append(e)
            continue
        size = s.get('size') or size_of(s['type'])
        words = e.get('words')
        if s['type'] == 'hero':  # what the hero draws at its size, not every field it carries
            words = drawn_words({**s, 'size': size})
        if i and scenes[i - 1].get('title') == s.get('title') and isinstance(words, int):  # the headline stays: not read again
            words = max(0, words - screen_words({'title': s.get('title')}))
        base = {**e, 'words': words, 'size': size, 'mode': mode_of(s['type'], size), 'beat': s.get('beat'), 'story': s.get('_story'),
                'subject': bool(s.get('subject_shown') or s['type'] == 'hero'), 'shot': s.get('shot'), 'hero_3d': False}
        cuts = sorted(r for r in (s.get('reframes') or []) if e['t'] < r[0] < e['end'])
        if not cuts:
            out.append(base)
            continue
        base['end'] = cuts[0][0]
        out.append(base)
        for k, (at, sz) in enumerate(cuts):
            end = cuts[k + 1][0] if k + 1 < len(cuts) else e['end']
            out.append({**base, 't': at, 'end': end, 'size': sz, 'mode': mode_of(s['type'], sz), 'transition': 'reframe',
                        'entrance': 'reframe', 'beat': 'detail', 'marks': 0, 'words': 0})  # the same text, closer: nothing new to read
    return out
