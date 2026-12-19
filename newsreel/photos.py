"""Official photos of what a story is about (a new watch, a phone, a chip), shown full screen with a credit.

Only official sources: the company's own announcement (newsroom, press release, product page), never the photo of
the outlet that told the story. When the story came from an outlet (TechCrunch, Canaltech), the official page is
found among the links of the article that point to the company's own site, else through a web search kept to the
company's domain. The photo is the page's share image (og:image / twitter:image), which the company publishes to be
shown with its announcement. No official page or no usable image: the story has no photo, never a stand-in.

Each story with a photo gets `photo`: {file (relative to the episode folder), credit (the company), page (where it
came from)}; the files live in <episode>/images/. The same official page also gives `images` (up to 4 more large photos
it shows) and `video` (its own video file, cut to 15 s and without sound: the episode never plays a company's audio).
A video on YouTube or a social network is never downloaded: only a file the company's page itself serves.

Media are downloaded whole or not at all (#201): a photo up to MAX_IMAGE bytes, a video up to MAX_VIDEO streamed to
disk, and a download that hits its limit or ends short of its Content-Length is refused. A photo is kept only when
it is complete (its end marker is there and, with Pillow installed, it decodes in full), never half an image.

With the optional visual pack (vision.py) the build blurs the faces of bystanders (anyone who is not the subject of
the story) in the copy the video shows; a cutout or a depth move is still the company's photo, never generated.
"""
from __future__ import annotations

import re
import struct
import urllib.parse
from html import unescape
from pathlib import Path

from .util import read, write

NOT_OFFICIAL = ('twitter.', 'x.com', 'facebook.', 'instagram.', 'linkedin.', 'youtube.', 'youtu.be', 'tiktok.', 'reddit.',
                'wikipedia.', 'threads.net', 'bsky.', 'medium.com', 'substack.com', 'google.com/url', 'news.google.', 'bing.com',
                'archive.org', 'doubleclick', 'amzn.to', 'bit.ly')
OFFICIAL_PATH = ('newsroom', 'press', 'news', 'blog', 'announc', 'launch', 'introduc', 'product', 'release')
MIN_BYTES, MIN_WIDTH = 25_000, 640
MAX_IMAGE = 25_000_000   # press-kit photos can be large; past this a photo is refused, never cut


def _host(url: str) -> str:
    return urllib.parse.urlsplit(url).netloc.lower().removeprefix('www.')


def _fold(s: str) -> str:
    import unicodedata
    return ''.join(c for c in unicodedata.normalize('NFD', s.lower()) if unicodedata.category(c) != 'Mn')


def companies(story: dict, text: str = '') -> list[str]:
    """Names the story is about (its title and summary first), as candidates for the company behind it. A title
    often opens on the company ("Amazon lança..."), so a capitalized first word counts too."""
    out = []
    for part in (story.get('title') or '', story.get('summary') or '', text[:1500]):
        for m in re.finditer(r"\b([A-ZÁÉÍÓÚÂÊÔÃÕÇ][\w-]+(?:\s+[A-ZÁÉÍÓÚÂÊÔÃÕÇ][\w-]+)*)", part):
            e = m.group(1)
            if not re.search(r'\d', e) and len(e) >= 3 and e not in out:
                out.append(e)
    return out


def _key(name: str) -> str:
    return re.sub(r'[^a-z0-9]', '', _fold(name.split()[0]))


# Suffixes under which a name is registered one level deeper (amazon.com.br, bbc.co.uk): the registrable domain
# takes three labels there. Kept short on purpose: a host under a suffix not listed reads as two labels, which can only
# make a domain look less like an official one.
SECOND_LEVEL = {'com', 'co', 'net', 'org', 'gov', 'edu', 'ac', 'or', 'ne', 'go', 'gob', 'gouv'}
DOMAINS_FILE = Path(__file__).with_name('official_domains.json')


def registrable(host: str) -> str:
    """The domain a company registers: news.samsung.com -> samsung.com, aboutamazon.com.br -> aboutamazon.com.br."""
    labels = [x for x in host.lower().strip('.').split('.') if x]
    if len(labels) >= 3 and labels[-2] in SECOND_LEVEL and len(labels[-1]) == 2:
        return '.'.join(labels[-3:])
    return '.'.join(labels[-2:])


def official_domains() -> dict[str, set[str]]:
    """{company key: its own domains}: the list kept in the repository plus video.official_domains of the channel."""
    import json
    try:
        base = json.loads(DOMAINS_FILE.read_text(encoding='utf-8')).get('domains') or {}
    except (OSError, ValueError):
        base = {}
    try:
        from .util import cfg
        extra = cfg('video.official_domains') or {}
    except Exception:  # noqa: BLE001 - no settings: the repository's list
        extra = {}
    out: dict[str, set[str]] = {}
    for src in (base, extra if isinstance(extra, dict) else {}):
        for name, doms in src.items():
            out.setdefault(_key(str(name)), set()).update(str(d).lower().strip('.') for d in (doms or []) if d)
    return out


def _listed(host: str, domains: set[str]) -> bool:
    """The host is one of the company's domains or below one (news.samsung.com under samsung.com)."""
    return any(host == d or host.endswith('.' + d) for d in domains)


def owner(url: str, names: list[str], outlets: set[str]) -> str | None:
    """The company whose own site `url` is, else None. Only a domain the company is listed with in
    official_domains.json (or the channel's video.official_domains) counts: a host that only looks like the
    company's (apple.example.io, apple-news.com, apple.com.example.io) never does. An outlet of the story, a social
    network or a link shortener is never official."""
    host = _host(url).split(':')[0]; low = url.lower()
    if not url.startswith('https://') or any(x in low for x in NOT_OFFICIAL) or any(host == o or host.endswith('.' + o) for o in outlets):
        return None
    known = official_domains()
    for n in names:
        k = _key(n)
        if len(k) >= 2 and k in known and _listed(host, known[k]):
            return n
    return None


AFFIX = ('about', 'news', 'press', 'newsroom', 'blog', 'media', 'corp', 'inc', 'group', 'global', 'hq')
GENERIC = re.compile(r'logo|social[-_]?preview|default|placeholder|favicon|fallback|og[-_]?image\.|share[-_]?image\.', re.I)
STOP = set('para pelo pela com sem sobre mais como quando onde agora novo nova novos novas from with that this have will into about '
           'their your more than what when after before para los las una unos'.split())


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r'[a-z0-9]+', _fold(text)) if len(w) >= 4 and w not in STOP}


def about_story(html: str, page: str, story: dict, names: list[str], need: int) -> bool:
    """The page speaks of this story: its title and address share `need` words with the story (the company's own
    name does not count). A product page found by a loose search ("Acrobat PDF reader" for a story about Photoshop)
    shares none."""
    head = ' '.join(re.findall(r'<title[^>]*>([^<]*)', html, re.I)[:1] + re.findall(
        r'<meta\s[^>]*(?:og:title|og:description|name=["\']description)[^>]*content=["\']([^"\']*)', html, re.I)[:3])
    page_words = _words(unescape(head) + ' ' + urllib.parse.unquote(urllib.parse.urlsplit(page).path).replace('-', ' ').replace('/', ' '))
    story_words = _words((story.get('title') or '') + ' ' + (story.get('summary') or '')) - {_key(n) for n in names} - _words(' '.join(names))
    return len(page_words & story_words) >= need


def links(html: str, base: str) -> list[str]:
    out = []
    for m in re.finditer(r'<a\s[^>]*href=["\']([^"\'#]+)', html, re.I):
        u = urllib.parse.urljoin(base, unescape(m.group(1)).strip())
        if u.startswith('http') and u not in out:
            out.append(u)
    return out


def share_image(html: str, base: str) -> str | None:
    """The page's own share image (og:image, then twitter:image)."""
    for prop in ('og:image:secure_url', 'og:image', 'twitter:image', 'twitter:image:src'):
        for m in re.finditer(r'<meta\s[^>]*>', html, re.I):
            tag = m.group(0)
            if re.search(r'(?:property|name)=["\']' + re.escape(prop) + r'["\']', tag, re.I):
                c = re.search(r'content=["\']([^"\']+)', tag, re.I)
                if c and c.group(1).strip():
                    return urllib.parse.urljoin(base, unescape(c.group(1).strip()))
    return None


VIDEO_EXT = re.compile(r'\.(mp4|webm|mov|m4v)(\?|$)', re.I)
SKIP_IMG = re.compile(r'\.(svg|gif|ico)(\?|$)|sprite|icon|avatar|badge|pixel|tracking|1x1|spacer', re.I)


def page_media(html: str, base: str) -> tuple[list[str], str | None]:
    """The large photos an official page shows (its share image first) and its own video file, if any."""
    imgs = []
    first = share_image(html, base)
    if first:
        imgs.append(first)
    for m in re.finditer(r'<img\s[^>]*>', html, re.I):
        tag = m.group(0)
        src = None
        sset = re.search(r'srcset=["\']([^"\']+)', tag, re.I)
        if sset:  # the widest of a srcset
            best = max((p.strip().split() for p in sset.group(1).split(',') if p.strip()),
                       key=lambda x: int(re.sub(r'\D', '', x[1]) or 0) if len(x) > 1 else 0, default=None)
            src = best[0] if best else None
        src = src or (re.search(r'\ssrc=["\']([^"\']+)', tag, re.I) or [None, None])[1]
        w = re.search(r'width=["\']?(\d+)', tag, re.I)
        if not src or SKIP_IMG.search(src) or GENERIC.search(src) or (w and int(w.group(1)) < MIN_WIDTH):
            continue
        u = urllib.parse.urljoin(base, unescape(src.strip()))
        if u.startswith('https://') and u not in imgs:
            imgs.append(u)
    video = None
    for prop in ('og:video:secure_url', 'og:video:url', 'og:video', 'twitter:player:stream'):
        for m in re.finditer(r'<meta\s[^>]*>', html, re.I):
            tag = m.group(0)
            if re.search(r'(?:property|name)=["\']' + re.escape(prop) + r'["\']', tag, re.I):
                c = re.search(r'content=["\']([^"\']+)', tag, re.I)
                if c and VIDEO_EXT.search(c.group(1)):
                    video = video or urllib.parse.urljoin(base, unescape(c.group(1).strip()))
    if not video:
        for m in re.finditer(r'<(?:video|source)\s[^>]*\ssrc=["\']([^"\']+)', html, re.I):
            if VIDEO_EXT.search(m.group(1)):
                video = urllib.parse.urljoin(base, unescape(m.group(1).strip())); break
    if video and (not video.startswith('https://') or any(x in video.lower() for x in NOT_OFFICIAL)):
        video = None
    return imgs[:8], video


def video_format(data: bytes) -> str | None:
    """ffmpeg's input format for an MP4/MOV or WebM file, read from its first bytes; None for anything else."""
    if data[4:8] == b'ftyp':
        return 'mov'
    if data[:4] == b'\x1a\x45\xdf\xa3':
        return 'matroska'
    return None


def silent_clip(data: bytes | Path, out: Path, seconds: float = 15) -> bool:
    """The company's video (bytes or a downloaded file) as a short clip without sound (H.264, 1280 wide);
    False when ffmpeg cannot read it."""
    import subprocess
    import tempfile

    from .util import tool
    if isinstance(data, Path):
        with data.open('rb') as f:
            head = f.read(16)
    else:
        head = data[:16]
    fmt = video_format(head)
    if not fmt:
        return False  # only the containers a page serves its video in, never whatever ffmpeg could guess
    with tempfile.TemporaryDirectory() as tmp:
        if isinstance(data, Path):
            src = data
        else:
            src = Path(tmp) / 'in'
            src.write_bytes(data)
        r = subprocess.run([tool('ffmpeg'), '-y', '-v', 'error', '-protocol_whitelist', 'file', '-f', fmt, '-i', str(src), '-t', str(seconds), '-an', '-vf', 'scale=1280:-2,fps=30',
                            '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(out)],
                           capture_output=True)
    return r.returncode == 0 and out.is_file() and out.stat().st_size > 20_000


def size(data: bytes) -> tuple[int, int] | None:
    """Width and height of a PNG, JPEG or WebP, read from its header."""
    if data[:8] == b'\x89PNG\r\n\x1a\n' and len(data) > 24:
        return struct.unpack('>II', data[16:24])
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        if data[12:16] == b'VP8 ' and len(data) > 30:
            w, h = struct.unpack('<HH', data[26:30]); return w & 0x3FFF, h & 0x3FFF
        if data[12:16] == b'VP8L' and len(data) > 25:
            b = data[21:25]; return 1 + (((b[1] & 0x3F) << 8) | b[0]), 1 + (((b[3] & 0xF) << 10) | (b[2] << 2) | ((b[1] & 0xC0) >> 6))
        if data[12:16] == b'VP8X' and len(data) > 30:
            return 1 + int.from_bytes(data[24:27], 'little'), 1 + int.from_bytes(data[27:30], 'little')
    if data[:2] == b'\xff\xd8':
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1; continue
            mark = data[i + 1]; seg = struct.unpack('>H', data[i + 2:i + 4])[0]
            if mark in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack('>HH', data[i + 5:i + 9]); return w, h
            i += 2 + seg
    return None


EXT = {b'\x89P': '.png', b'\xff\xd8': '.jpg', b'RI': '.webp'}


def complete(data: bytes) -> bool:
    """True when a PNG, JPEG or WebP arrived whole: its end marker is there and, if Pillow is installed, it decodes."""
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        whole = b'IEND' in data[-16:]
    elif data[:2] == b'\xff\xd8':
        whole = data.rstrip(b'\x00\r\n ').endswith(b'\xff\xd9')
    elif data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        whole = int.from_bytes(data[4:8], 'little') + 8 <= len(data)
    else:
        return False
    if not whole:
        return False
    try:
        from PIL import Image
    except ImportError:
        return True
    import io
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.verify()
        with Image.open(io.BytesIO(data)) as im:
            im.load()
    except Exception:  # noqa: BLE001 - anything Pillow cannot decode is not shown
        return False
    return True


def usable(data: bytes) -> tuple[int, int] | None:
    """Width and height of a photo that is complete and large enough, else None."""
    wh = size(data)
    if len(data) < MIN_BYTES or not wh or wh[0] < MIN_WIDTH or not complete(data):
        return None
    return wh


def _search(name: str, story: dict, get) -> list[str]:
    """Web results for the company's announcement (Bing's RSS answer), only those on the company's own site."""
    import feedparser
    words = ' '.join(x for x in (story.get('title') or '').split() if len(x) > 3)[:90]
    url = 'https://www.bing.com/search?' + urllib.parse.urlencode({'q': f'{name} {words}', 'format': 'rss'})
    try:
        return [e.get('link') or '' for e in feedparser.parse(get(url)).entries][:10]
    except Exception:  # noqa: BLE001 - no search: no photo
        return []


def official(story: dict, sources: list[dict], get) -> dict | None:
    """{'page', 'image', 'credit'} for the story's official announcement, or None."""
    outlets = {_host(s['url']) for s in sources if s.get('url')}
    names = companies(story, ' '.join(s.get('excerpt') or '' for s in sources))
    if not names:
        return None
    cands: list[tuple[str, str, int]] = []  # page, company, words it must share with the story
    for s in sources:  # a source that is the company's own announcement (the GitHub blog on Copilot) is the page itself
        who = owner(s.get('url') or '', companies(story), set())  # named in the story's own title or summary, not an outlet
        if who:
            cands.append((s['url'], who, 0))
    for s in sources:  # the links of the article that point to the company's own site
        try:
            html = get(s['url']).decode('utf-8', 'replace')
        except Exception:  # noqa: BLE001
            continue
        for u in links(html, s['url']):
            who = owner(u, names, outlets)
            if who:
                cands.append((u, who, 1))  # the outlet linked it: one shared word is enough
    if not cands:
        for n in names[:2]:
            cands += [(u, n, 2) for u in _search(n, story, get) if owner(u, [n], outlets)]  # a search: two
    cands.sort(key=lambda c: (c[2] != 0, not any(p in urllib.parse.urlsplit(c[0]).path.lower() for p in OFFICIAL_PATH),
                              urllib.parse.urlsplit(c[0]).path in ('', '/')))
    seen = set()
    for page, who, need in cands[:8]:
        if page in seen:
            continue
        seen.add(page)
        try:
            html = get(page).decode('utf-8', 'replace')
        except Exception:  # noqa: BLE001
            continue
        if not about_story(html, page, story, [who], need):
            continue
        img = share_image(html, page)
        if not img or not img.startswith('https://') or GENERIC.search(img):
            continue
        try:  # the site's own share image on every page (its logo card) says nothing about the story
            home = share_image(get(f'https://{urllib.parse.urlsplit(page).netloc}/').decode('utf-8', 'replace'), page)
        except Exception:  # noqa: BLE001
            home = None
        if home and home == img:
            continue
        more, video = page_media(html, page)
        return {'page': page, 'image': img, 'credit': who, 'images': [u for u in more if u != img and u != home], 'video': video}
    return None


MAX_VIDEO = 150_000_000


def extra(st: dict, hit: dict, folder: Path, first: bytes, get, fetch=None, download=None) -> None:
    """More photos of the same official page and its video, kept in st['photo'] (images, video)."""
    import hashlib
    seen = {hashlib.sha1(first).hexdigest()}; files = []
    for k, u in enumerate(hit.get('images') or []):
        if len(files) >= 4:
            break
        try:
            data = (fetch or (lambda x, _limit: get(x)))(u, MAX_IMAGE)
        except Exception:  # noqa: BLE001 - too large, cut or unreachable: left out
            continue
        wh = usable(data); h = hashlib.sha1(data).hexdigest()
        if not wh or h in seen or wh[0] < wh[1] * .6:  # small, cut, the same, or a tall strip
            continue
        seen.add(h); name = f'{st["id"]}-{k + 1}{EXT.get(data[:2], ".jpg")}'
        (folder / name).write_bytes(data); files.append(f'images/{name}')
    if files:
        st['photo']['images'] = files
    if hit.get('video'):
        import tempfile
        out = folder / f'{st["id"]}-clip.mp4'
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'video'
            try:
                if download:
                    download(hit['video'], src, MAX_VIDEO)
                else:
                    data = get(hit['video'])
                    if len(data) > MAX_VIDEO:
                        raise OSError('video over the limit')
                    src.write_bytes(data)
                ok = src.stat().st_size > 0 and silent_clip(src, out)
            except Exception:  # noqa: BLE001 - too large, cut or unreachable: no clip
                ok = False
        if ok:
            st['photo']['video'] = f'images/{out.name}'; st['photo']['video_page'] = hit['video']
            print(f'  official video for {st.get("title")}: {hit["video"]}', flush=True)


def find(unit: Path, get=None, fetch=None, download=None) -> int:
    """Looks for the official photo of each story of the episode that has none yet; returns how many it has now.

    `get` reads pages; `fetch(url, limit)` and `download(url, dest, limit)` take the photos and the video whole."""
    if get is None:
        from .make import _get as get
        from .make import download as _download
        from .make import fetch as _fetch
        fetch, download = fetch or _fetch, download or _download
    d = read(unit); folder = unit.parent / 'images'; srcs = {s['id']: s for s in d.get('sources') or []}
    changed = False
    for st in d.get('stories') or []:
        if st.get('photo') or st.get('photo_checked'):
            continue
        st['photo_checked'] = True; changed = True
        try:
            hit = official(st, [srcs[x] for x in st.get('source_ids') or [] if x in srcs], get)
        except Exception as e:  # noqa: BLE001 - a photo is never worth stopping the edition
            print(f'  photo search failed for {st.get("title")}: {e}', flush=True); hit = None
        if not hit:
            continue
        try:
            data = (fetch or (lambda x, _limit: get(x)))(hit['image'], MAX_IMAGE)
        except Exception as e:  # noqa: BLE001 - too large, cut or unreachable
            print(f'  photo of {hit["credit"]} not downloaded whole, left out: {e}', flush=True); continue
        if not usable(data):
            print(f'  photo of {hit["credit"]} too small or incomplete, left out: {hit["image"]}', flush=True); continue
        folder.mkdir(exist_ok=True)
        name = f'{st["id"]}{EXT.get(data[:2], ".jpg")}'
        (folder / name).write_bytes(data)
        st['photo'] = {'file': f'images/{name}', 'credit': hit['credit'], 'page': hit['page'], 'image': hit['image']}
        print(f'  official photo for {st.get("title")}: {hit["page"]}', flush=True)
        extra(st, hit, folder, data, get, fetch, download)
    if changed:
        write(unit, d)
    return sum(1 for st in d.get('stories') or [] if st.get('photo'))
