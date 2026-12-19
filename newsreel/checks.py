"""Script checks that run before the voice is synthesized.

1. Natural speech: the script is heard, not read. Flags long sentences, written-style connectives,
   passive voice, chains of prepositions, too many numbers in one sentence and symbols the voice
   does not say.
2. Voice text: `voice_text` (how it is said) says the same as `text` (the caption), with a valid
   `emotion` and `pause_after_ms`.
3. Depth: each story answers the dossier (`script/dossier.json`), has enough words and does not
   repeat sentences from previous episodes; the repository segment shows its address on screen.

4. Hook: the first seconds show the title's promise in a content scene that moves at once; the logo card
   comes back only as a short sting at the identification turn (checks.hook, run by `nr validate`). Every title
   candidate is proven in the first PROOF_SECONDS, and a Short's cover states the title's hook (#205).

Language-specific word lists come from the delivery language (newsreel/locales, see i18n.py).
Reports store a hash of the script: if the script changes afterwards, validation asks for a re-run.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
from pathlib import Path

from . import i18n
from .util import cfg, norm_words, read, write

# ---------------------------------------------------------------- 1. natural speech
LONG_HARD, LONG_SOFT, SOFT_SHARE, SOFT_MIN = 24, 18, .08, 3


def sentences(text):
    return [s.strip() for s in re.split(r'(?<=[.!?…])\s+', text.strip()) if s.strip()]


SPLIT_BEFORE = {'pt': ('e', 'mas', 'porque', 'pois', 'enquanto', 'quando', 'que', 'com', 'para'),
                'en': ('and', 'but', 'because', 'while', 'when', 'which', 'so', 'with', 'to')}


def split_long(text: str, lang: str = 'pt', most: int = LONG_HARD) -> str:
    """`text` with every sentence over `most` words cut in two, nearest the middle: at a comma, else before a joining
    word, else at the middle word. A Short written by a local model no longer fails the speech check for one long
    sentence (the words stay the same, so the scenes still find them)."""
    joins = SPLIT_BEFORE.get((lang or 'pt')[:2].lower(), SPLIT_BEFORE['en'])
    out = []
    todo = sentences(text)
    while todo:
        sent = todo.pop(0)
        toks = sent.split()
        if len(words(sent)) <= most or len(toks) < 8:
            out.append(sent); continue
        mid, best = len(toks) / 2, None
        for i in range(4, len(toks) - 3):  # cut before toks[i]; both halves keep 4 words or more
            rank = 0 if toks[i - 1].endswith((',', ';', ':')) else 1 if toks[i].lower() in joins else 2
            key = (rank, abs(i - mid))
            if best is None or key < best[0]:
                best = (key, i)
        i = best[1]
        a = ' '.join(toks[:i]).rstrip(',;:') + '.'
        b = toks[i:]; b[0] = b[0][:1].upper() + b[0][1:]
        todo[:0] = [a, ' '.join(b)]
    return ' '.join(out)


def words(s):
    return re.findall(r"[\wÀ-ÿ%$]+(?:[-'][\wÀ-ÿ]+)*", s)


def count_numbers(s):
    sp = i18n.L()['speech']; numw = set(sp['number_words']); glue = set(sp['number_glue'])
    toks = [w.lower() for w in words(s)]; n, inside = 0, False
    for w in toks:
        isnum = bool(re.fullmatch(r'\d[\d.,]*%?', w)) or w in numw or (w in glue and inside)
        if isnum and not inside and w not in glue: n += 1
        inside = isnum
    return n


def check_sentence(s):
    sp = i18n.L()['speech']; hard, soft = [], []; low = s.lower(); n = len(words(s))
    if n > LONG_HARD: hard.append(f'{n} words in one sentence (max {LONG_HARD}); split it in two')
    elif n > LONG_SOFT: soft.append(f'{n} words; sentences of up to {LONG_SOFT} sound more natural')
    if re.search(r'[()\[\];]|\b\w+/\w+\b|\betc\b|\bvs\.?\b', low): hard.append('symbol the voice does not say (parentheses, semicolon, slash, etc., vs.)')
    for pat in sp['written_markers']:
        m = re.search(r'(?<![\wÀ-ÿ])' + pat + r'(?![\wÀ-ÿ])', low)
        if m: hard.append(f'"{m.group(0)}" belongs to written text; say it as in a conversation')
    first = low.split(',')[0]
    if ',' in low and len(words(first)) >= 6 and first.startswith(tuple(sp['openers'])): soft.append('long lead-in before the subject; say who did what first')
    if count_numbers(s) > 2: soft.append(f'{count_numbers(s)} numbers in one sentence; keep at most 2 and round them')
    if sp.get('passive') and re.search(sp['passive'], low): soft.append('passive voice with an agent; say who acted first')
    ch = sp.get('chain')
    if ch and len(re.findall(ch['pattern'], low)) > ch['max']: soft.append(f'chain of "{ch["words"]}"; split it or use a verb')
    if sp.get('adverb_suffix') and len(re.findall(r'\w+' + sp['adverb_suffix'] + r'\b', low)) >= 2: soft.append(f'two -{sp["adverb_suffix"]} adverbs; cut one')
    if sp.get('enclitic') and re.search(sp['enclitic'], low): soft.append('pronoun attached after the verb; spoken language puts it before')
    return hard, soft


def digest(turns):
    return hashlib.sha256('\n'.join(t['text'] for t in turns).encode('utf-8')).hexdigest()


def natural_speech(d):
    i18n.use(d); items, hard_n, soft_n, total, prev = [], 0, 0, 0, []
    legal = str(d.get('legal_notice', '')).strip()
    for t in d['script_turns']:
        if legal and t['text'].strip() == legal: continue
        for s in sentences(t['text']):
            total += 1; h, so = check_sentence(s)
            if h or so: items.append(dict(id=t['id'], sentence=s, fail=h, review=so))
            hard_n += len(h); soft_n += len(so)
        w0 = (words(t['text']) or [''])[0].lower(); prev = (prev + [w0])[-3:]
        if len(prev) == 3 and len(set(prev)) == 1:
            items.append(dict(id=t['id'], sentence=t['text'][:80], fail=[], review=[f'3 turns in a row start with "{w0}"'])); soft_n += 1
    limit = max(SOFT_MIN, round(SOFT_SHARE * total))
    return dict(kind='natural-speech', language=i18n.L()['code'], sentences=total, fail=hard_n, review=soft_n, review_limit=limit,
                ok=hard_n == 0 and soft_n <= limit, items=items, hash=digest(d['script_turns']))


# ---------------------------------------------------------------- 2. voice text
EMOTIONS = {  # VoxCPM2 style instruction (in parentheses, not spoken); in English, as the model was trained
    'neutral': '', 'curious': 'curious, intriguing', 'confident': 'confident, informative',
    'surprised': 'surprised, emphasizing', 'suspense': 'suspenseful, slower, thoughtful and low',
    'calm': 'calm, explaining, conclusive', 'light': 'friendly, light, smiling, conversational'}
PAUSE_MAX, FILLERS_PER_MIN, WPM = 700, 3, 150


def number_words():
    v = i18n.L()['voice']; sp = i18n.L()['speech']
    return set(norm_words(' '.join(sp['number_words']))) | set(v['number_words_extra'])


def toks(s):
    v = i18n.L()['voice']; s = str(s).lower()
    for pat, rep in v.get('expand_raw') or []:
        s = re.sub(pat, rep, s)
    out = []
    for w in norm_words(s):
        out += v['contractions'].get(w, w).split()
    return out


def keys(text):
    ws = re.findall(r"[\wÀ-ÿ%$]+", text); out = set(); numw = number_words(); amb = set(i18n.L()['voice']['ambiguous_number_words'])
    for k, w in enumerate(ws):
        t = toks(w)
        if t and (any(c.isdigit() for c in w) or (k and w[:1].isupper())): out.add(t[0])
        out |= {x for x in t if x in numw and x not in amb}
    return out


def style_prefix(turn):
    desc = EMOTIONS.get(turn.get('emotion') or 'neutral', '')
    return f'({desc})' if desc else ''


def check_voice_turn(t, legal=''):
    errs = []; cap = t.get('text', ''); voice = t.get('voice_text')
    fillers = set(i18n.L()['voice']['fillers']); numw = number_words()
    if legal and cap.strip() == legal.strip():
        if voice and toks(voice) != toks(cap): errs.append('legal notice: the voice text must match the script')
        return errs, 0
    if not voice: return ['missing voice_text'], 0
    if t.get('emotion') not in EMOTIONS: errs.append(f'emotion "{t.get("emotion")}" not in the list: {", ".join(EMOTIONS)}')
    p = t.get('pause_after_ms')
    if not isinstance(p, int) or not 0 <= p <= PAUSE_MAX: errs.append(f'pause_after_ms must be an integer from 0 to {PAUSE_MAX}')
    if '(' in voice or ')' in voice: errs.append('no parentheses in the voice text (the emotion goes in "emotion")')
    exp, got = toks(cap), toks(voice)
    m = difflib.SequenceMatcher(None, exp, got, autojunk=False)
    cov = sum(b.size for b in m.get_matching_blocks()) / max(1, len(exp)); fill = 0
    for op, i, j, a, b in m.get_opcodes():
        if op == 'insert':
            extra = got[a:b]
            if len(extra) > 2: errs.append(f'more than 2 extra words in a row: "{" ".join(extra)}"')
            bad = [w for w in extra if w not in fillers]
            if bad: errs.append(f'word not in the caption: "{" ".join(bad)}"')
            fill += len(extra)
        elif op == 'replace' and ({w for w in exp[i:j] + got[a:b] if w in numw} or j - i > 2 or b - a > 2):
            errs.append(f'rewritten passage: "{" ".join(exp[i:j])}" -> "{" ".join(got[a:b])}"')
    if cov < .9: errs.append(f'the voice text covers only {cov:.0%} of the caption (min 90%)')
    miss = keys(cap) - set(got)
    if miss: errs.append(f'number or name from the caption missing in the voice text: {", ".join(sorted(miss))}')
    return errs, fill


def voice_text(d):
    i18n.use(d); legal = str(d.get('legal_notice', '')); rows, fill, total = [], 0, 0
    for t in d['script_turns']:
        e, f = check_voice_turn(t, legal); fill += f; total += len(toks(t.get('text', '')))
        if e: rows.append(dict(id=t['id'], errors=e))
    limit = max(2, round(total / WPM * FILLERS_PER_MIN))
    general = [] if fill <= limit else [f'{fill} filler words; max {limit}']
    return dict(kind='voice-text', ok=not rows and not general, turns=rows, fillers=fill, fillers_max=limit, general=general)


# ---------------------------------------------------------------- 3. depth
NEWS_DIMS = {
    'what_it_is': 'what it is, in one sentence, using a category the viewer already knows',
    'context': 'who is behind it and the history that matters (earlier promises, controversies, similar cases)',
    'how_it_works': 'one concrete case told from start to finish, not a feature list',
    'edge': 'what is different compared to a named alternative',
    'cost': 'what it costs, what is free and where paid starts',
    'availability': 'where it is available, in which language, on which device, for whom',
    'risks': 'privacy, security, money or accuracy, with a real case when there is one',
    'open_questions': 'what is still unknown and when it should be known',
    'what_to_do': 'what the viewer can do today, step by step'}
NEWS_REQUIRED, NEWS_MAX_MISSING = {'what_it_is', 'how_it_works', 'risks', 'what_to_do'}, 2
REPO_DIMS = {
    'problem': 'the everyday problem it solves',
    'what_it_is': 'what it is, compared to something known',
    'usage_example': 'one real task done with it, from request to result',
    'who_for': 'who it is for and who it is not for',
    'getting_started': 'how to start, in up to 3 steps',
    'requirements_cost': 'what you need (machine, account, key) and what it costs',
    'caveats': 'the caveats that change the decision',
    'address': 'the address on screen and a line saying the link is in the description'}
REPO_REQUIRED, REPO_MAX_MISSING = {'problem', 'what_it_is', 'usage_example', 'getting_started', 'address'}, 1
REPEAT_N, REPEAT_MAX, HISTORY = 6, 3, 7
NO_SOURCE_DIMS = ('what_to_do', 'getting_started', 'address', 'open_questions')


def boiler():
    parts = [re.escape(x.lower()) for x in (cfg('channel.name'), cfg('host.name')) if x]
    return re.compile('|'.join(parts + list(i18n.L()['boilerplate'])), re.I)


def grams(text, n=REPEAT_N):
    w = [x.lower() for x in words(text)]
    return {tuple(w[k:k + n]) for k in range(len(w) - n + 1)}


def history_grams(ep_dir: Path, legal):
    seen = {}; B = boiler()
    days = sorted(p for p in ep_dir.parent.iterdir() if p.is_dir() and re.fullmatch(r'\d{4}-\d{2}-\d{2}', p.name) and p.name < ep_dir.name)
    for p in days[-HISTORY:]:
        f = p / 'episode.json'
        if not f.exists(): continue
        for t in read(f).get('script_turns', []):
            if t['text'].strip() == legal.strip() or B.search(t['text']): continue
            for g in grams(t['text']): seen.setdefault(g, p.name)
    return seen


def repo_slug(story):
    m = re.match(r'github:([^:/\s]+/[^:/\s]+)', story.get('event_key', ''))
    return (story.get('repo') or (m.group(1) if m else '')).strip()


def depth(ep_dir: Path, d):
    i18n.use(d); hard, info = [], {}; mins = cfg('editorial.min_words')
    turns = {t['id']: t for t in d['script_turns']}; order = list(turns)
    sources = {s['id'] for s in d.get('sources', [])}
    stories = {s['id']: s for s in d.get('stories', []) if s.get('included')}
    special = d.get('edition_kind') == 'special'
    core = {k: s for k, s in stories.items() if s.get('kind') in ('news', 'repo') or (special and s.get('kind') == 'explainer')}
    anchored = {k: {k} | {c for c, s in stories.items() if s.get('kind') == 'context' and k in s.get('anchor_story_ids', [])} for k in core}
    owner = {k: {t for t, x in turns.items() if set(x.get('story_ids', [])) & anchored[k]} for k in core}
    count = {k: sum(len(words(turns[t]['text'])) for t in owner[k]) for k in core}
    news = sorted((k for k, s in core.items() if s['kind'] == 'news'), key=lambda k: -count[k])
    said_re = i18n.L()['link_in_description']
    for k, s in core.items():
        role = 'repo' if s['kind'] == 'repo' else 'special' if s['kind'] == 'explainer' else ('lead' if news and k == news[0] else 'news')
        info[k] = dict(role=role, words=count[k], minimum=mins[role])
        if count[k] < mins[role]: hard.append(f'{k}: {count[k]} words ({role}); minimum {mins[role]}. Answer more dossier questions, without padding')
        if s['kind'] == 'repo':
            slug = repo_slug(s); url = f'github.com/{slug}'.lower()
            shown = [t for t in owner[k] if slug and url in json.dumps(turns[t].get('scenes', []), ensure_ascii=False).lower()]
            said = [t for t in owner[k] if re.search(said_re, turns[t]['text'], re.I)]
            if not slug: hard.append(f'{k}: no repository owner/name (event_key github:<owner>/<name>:... or a "repo" field)')
            elif not shown: hard.append(f'{k}: the address {url} is not shown in any scene (use a terminal scene)')
            if not said: hard.append(f'{k}: no turn says the link is in the description')
            elif shown and not any(abs(order.index(a) - order.index(b)) <= 1 for a in shown for b in said):
                hard.append(f'{k}: the on-screen address and "link in the description" must be in the same or adjacent turns')
    f = ep_dir / 'script' / 'dossier.json'
    dos = read(f).get('stories', {}) if f.exists() else {}
    if not f.exists(): hard.append('missing script/dossier.json')
    for k, s in core.items():
        dims, req, cap = (REPO_DIMS, REPO_REQUIRED, REPO_MAX_MISSING) if s['kind'] == 'repo' else (NEWS_DIMS, NEWS_REQUIRED, NEWS_MAX_MISSING)
        entry = dos.get(k)
        if entry is None:
            f.exists() and hard.append(f'{k}: story without a dossier'); continue
        missing = []
        for dim, why in dims.items():
            v = entry.get(dim)
            if not v: hard.append(f'{k}.{dim}: missing ({why})'); continue
            if v.get('not_found'):
                missing.append(dim)
                if dim in req: hard.append(f'{k}.{dim}: "not_found" is not accepted here ({why})')
                elif len(v['not_found'].split()) < 8: hard.append(f'{k}.{dim}: say what was searched and where')
                continue
            for t in v.get('turns') or [None]:
                if t is None: hard.append(f'{k}.{dim}: no turns')
                elif t not in turns: hard.append(f'{k}.{dim}: turn {t} does not exist')
                elif t not in owner[k]: hard.append(f'{k}.{dim}: turn {t} belongs to another story')
            if dim not in NO_SOURCE_DIMS and not v.get('source_ids'): hard.append(f'{k}.{dim}: no source_ids')
            for x in v.get('source_ids', []):
                if x not in sources: hard.append(f'{k}.{dim}: source {x} does not exist')
        if len(missing) > cap: hard.append(f'{k}: {len(missing)} dimensions not found ({", ".join(missing)}); max {cap}')
        info[k]['not_found'] = missing
    legal = str(d.get('legal_notice', '')); seen = history_grams(ep_dir, legal); reps = []; B = boiler()
    for t in d['script_turns']:
        if t['text'].strip() == legal.strip() or B.search(t['text']): continue
        for s in sentences(t['text']):
            hit = [g for g in grams(s) if g in seen]
            if hit: reps.append(dict(id=t['id'], sentence=s, same_as=seen[hit[0]]))
    info['_repeats'] = reps
    if len(reps) > REPEAT_MAX: hard.append(f'{len(reps)} sentences repeat previous episodes (max {REPEAT_MAX}); the analysis has to be new')
    return dict(kind='depth', ok=not hard, fail=hard, measures=info, hash=digest(d['script_turns']))


def run(kind, path: Path):
    d = read(path); folder = path.parent
    rep = {'speech': natural_speech, 'voice-text': voice_text}.get(kind)
    rep = rep(d) if rep else depth(folder, d)
    name = {'speech': 'natural-speech.json', 'voice-text': 'voice-text.json', 'depth': 'depth.json'}[kind]
    write(folder / 'script' / name, rep)
    return rep


# ---------------------------------------------------------------- 4. hook (the first seconds)
# The opening proves the title's promise on screen: a content scene from the first frame, moving within FIRST_MOTION
# seconds, its text sharing a word with the title. The channel's logo card (`brand`) never opens the video: it comes
# back as a short sting (STING seconds) at the identification turn, after the first payoff and not before HOOK_SECONDS.
# The loop turn ("what the episode will answer") shows a teaser strip of TEASER_SHOTS quick shots of TEASER_SHOT
# seconds each. Industry starting values; the channel's own retention data should replace them.
HOOK_SECONDS, FIRST_MOTION, STING, TEASER_SHOT, TEASER_SHOTS = 30.0, 0.3, (1.2, 1.8), (0.6, 0.9), (2, 3)
LOOP_WINDOW = (10.0, 40.0)  # where the script guide puts the loop (15–30 s), with room for a slower or faster voice
PARTS = ('hook', 'stakes', 'loop', 'identification', 'rehook', 'payoff')  # a turn's optional `part` (the opening's parts; rehook, payoff: rhythm.py)
_HIDDEN = {'type', 'at', 'on', 'beats', 'icon', 'image', 'images', 'video', 'credit', 'tone', 'layout', 'mark', 'ui',
           'sting', 'cut', 'reveal', 'shots', 'img'}


def _fold_words(s: str) -> list[str]:
    import unicodedata
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().lower()
    return re.findall(r'[a-z0-9]+', s)


def keywords(text: str) -> set[str]:
    """The words that can carry a promise: numbers (separators dropped, so 1.300 = 1,300 = 1300) and words of 4 letters
    or more, without accents."""
    nums = {re.sub(r'[.,\s]', '', m) for m in re.findall(r'\d[\d.,]*\d|\d', str(text or ''))}
    return nums | {w for w in _fold_words(text) if len(w) > 3}


def on_screen(sc: dict) -> str:
    """Every text a scene draws (headline, cards, values), as one string; icons, files and timing words left out."""
    out = []

    def walk(v, key=''):
        if key in _HIDDEN:
            return
        if isinstance(v, str):
            out.append(v.replace('*', ''))
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(x, k)
        elif isinstance(v, list):
            for x in v:
                walk(x, key)
    walk(sc)
    return ' '.join(x for x in out if x.strip())


def _has_object(sc: dict) -> bool:
    """A scene that draws something besides its headline: a card, a value, a photo."""
    if sc.get('image') or sc.get('video') or sc.get('images'):
        return True
    return bool(on_screen({k: v for k, v in sc.items() if k != 'title'}).strip())


def est_starts(turns: list[dict], wpm: float = WPM) -> list[float]:
    """When each turn starts: the measured `start` after the voice, else an estimate from the words at `wpm` plus the
    pauses (before the voice exists)."""
    out, at = [], 0.0
    for t in turns:
        if isinstance(t.get('start'), (int, float)):
            at = float(t['start'])
        out.append(at)
        dur = t.get('duration') if isinstance(t.get('duration'), (int, float)) else len(words(t.get('text') or '')) / wpm * 60
        at += float(dur) + (t.get('pause_after_ms') or 0) / 1000
    return out


def ident_turn(turns: list[dict], names=None) -> int | None:
    """The identification turn (channel, narrator and day): the one marked `part: identification`, else the first turn
    after the opening one that says the channel's or the narrator's name."""
    for k, t in enumerate(turns):
        if t.get('part') == 'identification':
            return k
    names = [n for n in (names if names is not None else (cfg('channel.name'), cfg('host.name'))) if n]
    keys = [' '.join(_fold_words(n)) for n in names]
    for k, t in enumerate(turns[1:-1], 1):
        said = ' ' + ' '.join(_fold_words(t.get('text'))) + ' '
        if any(x and f' {x} ' in said for x in keys):
            return k
    return None


def loop_turn(turns: list[dict], starts: list[float] | None = None) -> int | None:
    """The turn that states what the episode will answer: the one marked `part: loop`, else the first turn inside
    LOOP_WINDOW that asks a question or says one of the locale's loop cues ("you will see", "today we answer")."""
    for k, t in enumerate(turns):
        if t.get('part') == 'loop':
            return k
    starts = starts or est_starts(turns)
    cues = [' '.join(_fold_words(c)) for c in (i18n.L().get('hook') or {}).get('loop_cues') or []]
    for k, t in enumerate(turns[1:-1], 1):
        if not LOOP_WINDOW[0] <= starts[k] <= LOOP_WINDOW[1]:
            continue
        said = ' ' + ' '.join(_fold_words(t.get('text'))) + ' '
        if (t.get('text') or '').rstrip().endswith('?') or any(c and f' {c} ' in said for c in cues):
            return k
    return None


PROOF_SECONDS = 5.0  # the title is proven in the first seconds of the video (#205): a title word is said or shown there
TITLE_PROOF = ('auto', 'warn', 'block')  # editorial.title_proof: how the title and cover proofs (#205) count in nr validate and nr package


def human_approves() -> bool:
    """A person approves each episode before it is published (`schedule.approve_before_publishing`, default true)."""
    return cfg('schedule.approve_before_publishing') is not False


def accepted(unit) -> bool:
    """A person looked at this edition's check problems and let it go on (`review.accepted_checks` on the unit or on
    its episode: `nr make --resume <episode.json> --accept-checks`, or "Accept and go on" in the app)."""
    if not unit:
        return False
    try:
        from .manifest import load_unit
        d, ep, _ = load_unit(Path(unit))
    except (OSError, KeyError, ValueError, SystemExit):
        return False
    return any((x.get('review') or {}).get('accepted_checks') for x in (d, ep))


def gate(setting: str, value, modes: tuple, unit=None, stop: str = 'block') -> str:
    """The mode a check of the new edit runs in (`video.check.release`, `video.rhythm.check`, `editorial.title_proof`).
    `auto` (the default) follows who approves: when the channel publishes without a person (approve_before_publishing
    false) a problem only warns and the edition goes on; otherwise it stops (`stop`) and waits for a person, who fixes it
    or accepts it for this edition (`accepted`). The other values (`warn`, `stop`, `off`) are taken as they are."""
    v = value or 'auto'
    if v not in modes:
        raise SystemExit(f'{setting} must be one of {", ".join(modes)}, not "{v}".')
    if v != 'auto':
        return v
    return 'warn' if not human_approves() or accepted(unit) else stop


def title_proof(unit=None) -> str:
    """`editorial.title_proof`, as `warn` or `block` (`checks.gate`): an unproven title, a cover that misses the title's
    hook and a title that is not a question, a duel or a number are listed under `warnings` (warn) or are errors (block)."""
    return gate('editorial.title_proof', cfg('editorial.title_proof'), TITLE_PROOF, unit)


def opening(d: dict, seconds: float = PROOF_SECONDS) -> dict:
    """What the viewer hears and sees in the first `seconds`: the turns that start before then (the first turn at
    least), their spoken text and the on-screen text of their content scenes (the logo card left out)."""
    turns = d.get('script_turns') or []
    starts = est_starts(turns)
    picked = [k for k, at in enumerate(starts) if at < seconds] or ([0] if turns else [])
    scenes = [s for k in picked for s in turns[k].get('scenes') or [] if s.get('type') != 'brand']
    return {'turns': [turns[k].get('id') for k in picked], 'spoken': ' '.join(turns[k].get('text') or '' for k in picked),
            'screen': ' '.join(on_screen(s) for s in scenes), 'scenes': scenes}


def proves(title: str, op: dict) -> bool:
    """The opening (opening()) says or shows a word of the title: the click is paid off at once."""
    return bool(keywords(title) & keywords(op['spoken'] + ' ' + op['screen']))


def promise_problems(d: dict) -> list[str]:
    """Each title candidate (title_options, the A/B/C pairs) is proven in the first PROOF_SECONDS: a title the
    cold open does not pay off is bait, and the test would measure the bait."""
    if not d.get('script_turns'):
        return []
    op = opening(d); out = []
    for o in d.get('title_options') or []:
        t = str(o.get('title') or '').strip()
        if t and not proves(t, op):
            out.append(f'Title option {o.get("id")} ("{t}") shares no word with the first {PROOF_SECONDS:g} s '
                       f'("{(op["screen"] or op["spoken"])[:60]}"); the cold open must pay off every title: '
                       'reword the title with what the first seconds say or show, or drop it.')
    return out


def cover_problems(d: dict) -> list[str]:
    """A Short's cover is its first frame in the feed and is read without sound: its words state the hook of the
    title (share a word with it)."""
    lines = (d.get('cover') or {}).get('lines') or []
    title = (d.get('youtube') or {}).get('title') or d.get('title') or ''
    if d.get('format') != 'short' or not lines or not title:
        return []
    words = ' '.join(lines).replace('*', '')
    if not keywords(words) & keywords(title):
        return [f'The cover ("{words}") shares no word with the title ("{title}"); muted, the first frame must state the hook.']
    return []


def hook(d: dict, report: dict | None = None) -> list[str]:
    """The opening's problems, in plain words (empty: the first seconds work). `report`: video/scene-report.json when
    the scenes were built (it measures the time to the first motion)."""
    i18n.use(d)
    turns = d.get('script_turns') or []
    if not turns:
        return []
    out = [f'{t.get("id")}: part "{t["part"]}" is not one of {", ".join(PARTS)}' for t in turns if t.get('part') not in (None, *PARTS)]
    short = d.get('format') == 'short'
    starts = est_starts(turns)
    first = (turns[0].get('scenes') or [None])[0]
    seq = [(k, s) for k, t in enumerate(turns) for s in t.get('scenes') or []]
    payoff = next((i for i, (_, s) in enumerate(seq) if s.get('type') != 'brand'), len(seq))
    if first and first.get('type') == 'brand':
        out.append('The video opens on the logo card (brand scene). Open on the strongest fact: a content scene in '
                   'the first turn, and the logo as a short sting at the identification turn.')
    for i, (k, s) in enumerate(seq):
        if s.get('type') != 'brand' or k == len(turns) - 1 or s is first:  # the sign-off may close on the logo
            continue
        tid = turns[k].get('id')
        if i < payoff:
            out.append(f'{tid}: the logo card comes before the first payoff; move it after the first content scene.')
        elif starts[k] < HOOK_SECONDS and not short:
            out.append(f'{tid}: the logo card shows at {starts[k]:.0f}s; keep it out of the first {HOOK_SECONDS:.0f}s.')
    title = (d.get('youtube') or {}).get('title') or d.get('title') or ''
    if first and first.get('type') != 'brand' and title:
        if not keywords(on_screen(first)) & keywords(title):
            out.append(f'The first on-screen text ("{on_screen(first)[:60]}") shares no word with the title ("{title}"); '
                       'show the promise of the title in the first scene.')
    if short and first:
        if not str(first.get('title') or '').strip():
            out.append('The first frame of the Short has no headline: it is the feed preview, give it on-screen text.')
        if not _has_object(first):
            out.append('The first frame of the Short shows no object (no card, value or photo): give the first scene its object.')
    out += promise_problems(d) if not short else cover_problems(d)
    if report is not None:
        fm = report.get('first_motion')
        if fm is None:
            out.append('The scene report does not measure the first motion; build the scenes again (newsreel build).')
        elif fm > FIRST_MOTION:
            out.append(f'Nothing moves on screen until {fm:.2f}s; the first {FIRST_MOTION}s must already move.')
    return out


def short_variety(folder) -> list[str]:
    """The day's Shorts open differently (issue #181): the first shot's composition and the sounds of its first second
    (`opening_shot` in each Short's video/scene-report.json) are not those of another Short of the same edition."""
    folder = Path(folder); me = folder / 'video' / 'scene-report.json'
    if not me.is_file():
        return []
    mine = read(me).get('opening_shot')
    if not mine:
        return []
    out = []
    for other in sorted(folder.parent.glob('*/video/scene-report.json')):
        if other.parent.parent.resolve() == folder.resolve():
            continue
        theirs = read(other).get('opening_shot') or {}
        name = other.parent.parent.name
        if theirs.get('composition') == mine.get('composition'):
            out.append(f'The first shot ({mine["composition"]}) is the same as the Short "{name}"\'s; open the day\'s Shorts differently.')
        elif mine.get('sound') and theirs.get('sound') == mine.get('sound'):
            out.append(f'The first second sounds the same as the Short "{name}"\'s ({", ".join(mine["sound"])}); vary the opening sound.')
    return out
