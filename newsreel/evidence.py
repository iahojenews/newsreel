"""Evidence shots (issue #189): the real official page on screen, with the quoted words highlighted.

The capture uses the headless Chrome the renderer already has (`hyperframes browser path`) through the puppeteer-core
that HyperFrames installs (newsreel/templates/evidence/capture.mjs): no second browser is downloaded and no paid
service is involved. What the capture keeps is a still of one passage of the page (a viewport tall, not the whole
article) in <episode>/evidence/ and the boxes of the quoted words measured in the page's DOM, so the highlight covers
exactly those words.

The policy is code, the same rule as the official photos (photos.py):
- Official pages only: the company's, institution's or project's own page (photos.owner: a domain listed in
  official_domains.json or video.official_domains), or a repository's own GitHub page. A news outlet's page is never
  captured; a story from an outlet uses the official announcement it points to (the photo's page).
- robots.txt is respected; a page that answers an error, asks for a login or sits behind a paywall is not captured.
- The page is data: its scripts are off, only its document, styles, images and fonts load, no link is followed.
- Personal data is not shown: e-mail addresses and the names in `video.evidence_blur` are blurred in the still, and a
  quote that holds any of them is not highlighted (no shot).
- The credit ("Source: <publisher>") stays on screen for the whole shot.
- When the text is not found on the page, there is no shot (never a stand-in). Each refusal prints one plain line.

`evidence_scene()` builds one scene from one source and quote (the director picks it per shot); `plan()` places at
most `video.evidence_per_story` (default 1) per story, on the turn that states the key fact.
"""
from __future__ import annotations

import json
import re
import subprocess
import urllib.parse
from pathlib import Path

from .util import ENGINE, cfg, read, tool, write

SCRIPT = Path(__file__).with_name('templates') / 'evidence' / 'capture.mjs'
FOLDER = 'evidence'
VIEW = (1280, 900)  # the capture's viewport: a passage, never the whole article
MAX_QUOTE_WORDS = 20  # longer than this is not a passage the viewer can follow while it is said
MIN_SHARED = 3  # words (or numbers) a page's sentence shares with the turn before it counts as that turn's fact
REPO_SELECTORS = ['article.markdown-body h1', '.markdown-heading h1', '#readme h1', '#readme h2', '.BorderGrid p.f4', 'p.f4.my-3']
MAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
UA = 'newsreel'  # the name robots.txt is read for (with "*")


def say(msg: str) -> None:
    print(f'  {msg}', flush=True)


# ------------------------------------------------------------------ the browser
def browser() -> str | None:
    """The renderer's own Chrome: NEWSREEL_BROWSER, else what HyperFrames renders with (never a new download)."""
    import os
    env = os.environ.get('NEWSREEL_BROWSER')
    if env and Path(env).exists():
        return env
    cli = ENGINE / 'node_modules' / 'hyperframes' / 'bin' / 'hyperframes.mjs'
    if not cli.exists():
        return None
    try:
        r = subprocess.run([tool('node'), str(cli), 'browser', 'path'], capture_output=True, text=True, timeout=60,
                           env=dict(os.environ, HYPERFRAMES_NO_TELEMETRY='1'))
    except (OSError, subprocess.SubprocessError):
        return None
    for line in reversed((r.stdout or '').splitlines()):
        if line.strip() and Path(line.strip()).exists():
            return line.strip()
    return None


def _node(job: dict) -> dict:
    exe = job.get('browser') or browser()
    if not exe:
        return {'ok': False, 'reason': 'the renderer\'s browser is not installed (run the engine installer)'}
    if not (ENGINE / 'node_modules' / 'puppeteer-core').exists():
        return {'ok': False, 'reason': 'the engine is not installed (puppeteer-core missing in engine/)'}
    job = {**job, 'browser': exe, 'engine': str(ENGINE)}
    try:
        r = subprocess.run([tool('node'), str(SCRIPT)], input=json.dumps(job), capture_output=True, text=True, timeout=120,
                           encoding='utf-8', errors='replace')
    except (OSError, subprocess.SubprocessError) as e:
        return {'ok': False, 'reason': f'the capture did not run ({e})'}
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        lines = [x.strip() for x in r.stderr.strip().splitlines() if x.strip()]
        err = [x for x in lines if 'Error' in x or 'sandbox' in x.lower()][:2]  # the error itself, not node's stack tail
        tail = ' | '.join(err or lines[-3:])
        return {'ok': False, 'reason': f'the capture failed ({tail or r.returncode})'}


# ------------------------------------------------------------------ the policy
def official(url: str, story: dict) -> str | None:
    """The publisher to credit when `url` is the story's official page, else None. A repository story's own GitHub
    page is official; any other page needs a domain the company is listed with (photos.owner)."""
    from . import photos
    from .checks import repo_slug
    parts = urllib.parse.urlsplit(url)
    slug = repo_slug(story) if story.get('kind') == 'repo' else ''
    if slug and parts.scheme == 'https' and parts.netloc.lower() in ('github.com', 'www.github.com') \
            and parts.path.strip('/').lower() == slug.lower():
        return 'GitHub'
    return photos.owner(url, photos.companies(story), set())


def robots_allowed(url: str, get) -> tuple[bool, str]:
    """robots.txt of the page's site allows the page (for "newsreel" and "*"). No robots.txt (404): allowed;
    one that cannot be read: not captured."""
    import urllib.error
    import urllib.robotparser
    parts = urllib.parse.urlsplit(url)
    try:
        body = get(f'{parts.scheme}://{parts.netloc}/robots.txt')
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            return True, ''
        return False, f'robots.txt answered HTTP {e.code}'
    except Exception as e:  # noqa: BLE001 - unreadable: the page is left alone
        return False, f'robots.txt could not be read ({e})'
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(body.decode('utf-8', 'replace').splitlines())
    if not (rp.can_fetch(UA, url) and rp.can_fetch('*', url)):
        return False, 'robots.txt does not allow it'
    return True, ''


def blur_list() -> list[str]:
    """Names of private people (and any text) never shown in a capture: video.evidence_blur."""
    return [str(x) for x in (cfg('video.evidence_blur') or []) if str(x).strip()]


def personal(quote: str, names=None) -> str | None:
    """What makes a quote personal data (an e-mail address, a name of the blur list), else None."""
    if MAIL.search(quote or ''):
        return 'an e-mail address'
    low = (quote or '').lower()
    for n in names if names is not None else blur_list():
        if n.lower() in low:
            return f'a name on the blur list ({n})'
    return None


def _overlap(a, b) -> bool:
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def blur_boxes(png: Path, boxes: list) -> None:
    """Blurs `boxes` ([x, y, w, h]) of the still in place: the personal data on the page does not show."""
    if not boxes:
        return
    from . import vision
    a = vision.load_rgb(png)
    if a is None:
        raise SystemExit(f'The capture {png} could not be read to blur its personal data.')
    h, w = a.shape[:2]
    for x, y, bw, bh in boxes:
        x0, y0 = max(0, int(x) - 4), max(0, int(y) - 4); x1, y1 = min(w, int(x + bw) + 4), min(h, int(y + bh) + 4)
        if x1 > x0 and y1 > y0:
            a[y0:y1, x0:x1] = vision.blur(a[y0:y1, x0:x1], max(6, (y1 - y0) // 2)).clip(0, 255).astype('uint8')
    vision.save_png(png, a)


# ------------------------------------------------------------------ one scene
def evidence_scene(url: str, folder: Path, name: str, story: dict, quote: str | None = None, selectors=None,
                   material: str = 'browser', get=None, run=None, local: bool = False) -> tuple[dict | None, str]:
    """One evidence scene of the official page `url` with `quote` highlighted (or, without a quote, the first element
    of `selectors` that shows: a repository's README heading). Returns (scene, '') or (None, why not). The scene still
    needs `title`, `at` and `on` (2 words: the highlight starts on the first and has covered the quote by the second).

    `get` reads robots.txt (make._get); `run(job) -> dict` replaces the browser (tests); `local` lets a test capture
    a file:// fixture (never used by the pipeline)."""
    if get is None:
        from .make import _get as get
    folder = Path(folder)
    if local:
        credit = story.get('credit') or 'test'
    else:
        if not url.startswith('https://'):
            return None, 'not an https page'
        credit = official(url, story)
        if not credit:
            return None, f'{urllib.parse.urlsplit(url).netloc} is not the official site of the story (an outlet\'s page is never captured)'
        try:
            from .make import _public_host
            _public_host(url)
        except OSError as e:
            return None, str(e)
        ok, why = robots_allowed(url, get)
        if not ok:
            return None, why
    if quote:
        quote = ' '.join(quote.split())
        if len(quote.split()) > MAX_QUOTE_WORDS:
            return None, f'the quote has more than {MAX_QUOTE_WORDS} words (a passage, not the article)'
        why = personal(quote)
        if why:
            return None, f'the quote holds personal data ({why}) and is never highlighted'
    out = folder / FOLDER / f'{name}.png'; out.parent.mkdir(parents=True, exist_ok=True)
    job = {'url': url, 'quote': quote or '', 'selectors': list(selectors or []), 'out': str(out), 'blur': blur_list(),
           'width': VIEW[0], 'height': VIEW[1], 'ua': None}
    got = (run or _node)(job)
    if not got.get('ok'):
        out.unlink(missing_ok=True)
        return None, got.get('reason') or 'the capture failed'
    if not local and got.get('final_url') and not official(got['final_url'], story):
        out.unlink(missing_ok=True)
        return None, f'the page moved to {urllib.parse.urlsplit(got["final_url"]).netloc}, which is not official'
    boxes = got['words']; hide = got.get('blur') or []
    if any(_overlap(r, b) for w in boxes for r in w for b in hide):
        out.unlink(missing_ok=True)
        return None, 'the quoted passage holds personal data and is never highlighted'
    blur_boxes(out, hide)
    scene = {'type': 'evidence', 'image': f'{FOLDER}/{out.name}', 'page_size': got['wh'], 'boxes': boxes,
             'quote': got.get('text') or quote or '', 'credit': credit, 'page': got.get('final_url') or url,
             'material': material if material in ('browser', 'paper') else 'browser', 'beat': 'interrupt'}
    return scene, ''


# ------------------------------------------------------------------ which sentence, which turn
def sentences(text: str) -> list[str]:
    """The page's sentences short enough to be quoted, cut at most to MAX_QUOTE_WORDS consecutive words."""
    out = []
    for s in re.split(r'(?<=[.!?])\s+|\n+', text or ''):
        s = ' '.join(s.split()).rstrip('.')
        if len(s.split()) >= 6:
            out.append(s)
    return out


def key_sentence(text: str, turns: list[dict]) -> tuple[str, str, int] | None:
    """(quote, turn id, score): the page's passage that states what a turn of the story says (shared words, numbers
    count twice); the best window of at most MAX_QUOTE_WORDS words. None when no passage shares MIN_SHARED."""
    from .checks import keywords
    best = None
    for s in sentences(text):
        ws = s.split()
        for k in range(max(1, len(ws) - MAX_QUOTE_WORDS + 1)):
            win = ' '.join(ws[k:k + MAX_QUOTE_WORDS]); kw = keywords(win)
            for t in turns:
                shared = kw & keywords(t.get('text') or '')
                score = len(shared) + sum(1 for x in shared if x.isdigit())
                if score >= MIN_SHARED and (best is None or score > best[2]):
                    best = (win, t['id'], score)
            if len(ws) <= MAX_QUOTE_WORDS:
                break
    return best


def _page_text(url: str, d: dict, folder: Path, get) -> str:
    for s in d.get('sources') or []:  # a source already read: its text from the research
        f = folder / 'research' / f'{s["id"]}.txt'
        if s.get('url') == url and f.exists():
            return f.read_text(encoding='utf-8').split('\n', 2)[-1]
    try:
        import trafilatura
        return trafilatura.extract(get(url).decode('utf-8', 'replace'), include_comments=False, include_tables=False) or ''
    except Exception:  # noqa: BLE001 - unreadable: no passage from it
        return ''


def story_turns(d: dict, sid: str) -> list[dict]:
    return [t for t in d.get('script_turns') or [] if sid in (t.get('story_ids') or []) or t.get('story_id') == sid]


def plan(unit: Path, get=None, run=None) -> int:
    """Captures the evidence of each story that has none yet (at most video.evidence_per_story, default 1; 0 turns
    it off) and keeps it in the story (`evidence`, with the turn it belongs to). Returns how many stories have one."""
    from .checks import repo_slug
    if get is None:
        from .make import _get as get
    if int(cfg('video.evidence_per_story', 1) or 0) <= 0:
        return 0
    d = read(unit); folder = unit.parent; srcs = {s['id']: s for s in d.get('sources') or []}; changed = False
    for st in d.get('stories') or []:
        if st.get('evidence') or st.get('evidence_checked') or st.get('included') is False:
            continue
        st['evidence_checked'] = True; changed = True
        turns = story_turns(d, st['id']); title = st.get('title') or st['id']
        if not turns:
            continue
        if st.get('kind') == 'repo':
            slug = repo_slug(st)
            if not slug:
                continue
            sc, why = evidence_scene(f'https://github.com/{slug}', folder, st['id'], st, selectors=REPO_SELECTORS, get=get, run=run)
            if sc:
                st['evidence'] = {**sc, 'after_address': f'github.com/{slug}'.lower()}
                say(f'evidence shot for {title}: the repository page')
            else:
                say(f'no evidence shot for {title}: {why}')
            continue
        pages = [srcs[x]['url'] for x in st.get('source_ids') or [] if x in srcs and srcs[x].get('url') and official(srcs[x]['url'], st)]
        if (st.get('photo') or {}).get('page'):
            pages.append(st['photo']['page'])
        if not pages:
            say(f'no evidence shot for {title}: no official page among its sources (an outlet\'s page is never captured)')
            continue
        cands = []
        for url in dict.fromkeys(pages):
            hit = key_sentence(_page_text(url, d, folder, get), turns)
            if hit:
                cands.append((hit[2], url, hit[0], hit[1]))
        if not cands:
            say(f'no evidence shot for {title}: the official page has no passage that states what the script says')
            continue
        why = ''
        for _score, url, quote, turn in sorted(cands, reverse=True)[:2]:
            sc, why = evidence_scene(url, folder, st['id'], st, quote=quote, material='paper', get=get, run=run)
            if sc:
                st['evidence'] = {**sc, 'turn': turn}
                say(f'evidence shot for {title}: {urllib.parse.urlsplit(url).netloc}')
                break
        else:
            say(f'no evidence shot for {title}: {why}')
    if changed:
        write(unit, d)
    return sum(1 for st in d.get('stories') or [] if st.get('evidence'))


# ------------------------------------------------------------------ where it goes in the script
def place(turns: list[dict], evidence: dict) -> list[dict]:
    """Puts each story's evidence shot in the script (auto_scenes calls it): a news story's on the turn that states
    the key fact, a repository's on the turn after the one that shows its address (the terminal shot). Never on the
    cold open, the sign-off, a sting or teaser, nor next to another evidence shot. Its `beat` is `interrupt`."""
    if not evidence:
        return turns
    def kind(t):
        return (t.get('scenes') or [{}])[-1].get('type')
    for sid, ev in evidence.items():
        k = None
        if ev.get('turn'):
            k = next((i for i, t in enumerate(turns) if t.get('id') == ev['turn']), None)
        elif ev.get('after_address'):
            shown = next((i for i, t in enumerate(turns) if ev['after_address'] in json.dumps(t.get('scenes') or [], ensure_ascii=False).lower()), None)
            if shown is not None:
                k = shown + 1
                nxt = turns[k] if k < len(turns) else None
                if nxt is None or sid not in (nxt.get('story_ids') or [nxt.get('story_id')]):
                    k = None
        if k is None or k == 0 or k >= len(turns) - 1 or not turns[k].get('scenes'):
            continue
        sc = turns[k]['scenes'][-1]
        if sc['type'] in ('brand', 'teaser') or 'evidence' in (kind(turns[k - 1]), kind(turns[k + 1])):
            continue
        ws = re.findall(r"[^\W_][\w'’-]*", turns[k].get('text') or '')
        on = [w for w in (sc.get('on') or []) if w][:2]
        if len(on) < 2:
            later = [w for w in ws[1:] if len(w) > 2]
            on = [later[0], later[-1]] if len(later) >= 2 else []
        if len(on) < 2:
            continue
        fields = {x: ev[x] for x in ('image', 'page_size', 'boxes', 'quote', 'credit', 'page', 'material', 'beat') if x in ev}
        turns[k]['scenes'][-1] = {'type': 'evidence', **fields, 'title': sc.get('title') or '', 'at': sc.get('at'), 'on': on}
    return turns
