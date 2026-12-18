"""Thumbnails (A/B/C), the Short cover and the square podcast cover, drawn in HTML and captured by HyperFrames.

Thumbnail (CTR v2): up to `editorial.thumbnail_max_words` huge outlined words (a `*word*` in a coloured box),
one recognizable subject, big (the official photo or the object), a saturated background and a free
bottom-right corner (YouTube puts the duration there). No channel logo. Variants B/C override fields of A
(`lines`, `support`, `icon`, `accent`, `archetype`) and each has its own `hypothesis`. `legibility()` refuses
words a phone cannot read.

Each variant also carries a thumbnail archetype (#80, `newsreel/archetypes.py`): layout, colour and
composition as named parameters (control, cited-company logo #76, face+emotion #77, big-number hero
#78, brand-name text #79). The normalized spec is recorded in `video/thumbnail-variants.json` so
metrics aggregate by archetype (#86). A third-party logo only renders with the explicit config
opt-in and an existing official logo file; without either, generation refuses.
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
from html import escape
from pathlib import Path

from . import archetypes, i18n
from . import scenes as sc
from .util import ROOT, cfg, config, read, tool, write


# The words never leave their box: the estimate in sc.size() is only a start, the browser measures the real width
# and shrinks a line that would overflow (an uppercase, outlined word is wider than the estimate).
FIT_JS = ('<script>function nrFit(){document.querySelectorAll(".tl,.fit").forEach(function(e){var w=e.parentElement.clientWidth,'
          'f=parseFloat(getComputedStyle(e).fontSize);while(f>30&&e.scrollWidth>w){f-=4;e.style.fontSize=f+"px"}})}'
          'nrFit();document.fonts.ready.then(nrFit);</script>')


def _page(W, H, inner, extra_css=''):
    css = sc.page_css('episode', W, H) + sc.fontify(extra_css)
    return (f'<!doctype html><html><head><meta charset="utf-8"><script src="assets/gsap.min.js"></script><style>{css}</style></head><body>'
            f'<div id="root" data-composition-id="main" data-start="0" data-duration="1" data-width="{W}" data-height="{H}" data-fps="30">'
            f'<div class="glow" id="ga"></div><div class="glow" id="gb"></div>{inner}</div>'
            + FIT_JS +
            '<script>const tl=gsap.timeline({paused:true});tl.to({},{duration:1},0);window.__timelines={main:tl};</script></body></html>')


def _shoot(folder: Path, name: str, html: str, out: Path, assets: dict | None = None):
    proj = folder / 'video' / f'art-{name}'
    if not (proj / 'hyperframes.json').exists():
        proj.parent.mkdir(parents=True, exist_ok=True); sc.hf(proj.parent, ['init', proj.name, '--skip-skills'], f'init-{name}.log')
    a = proj / 'assets'; (a / 'fonts').mkdir(parents=True, exist_ok=True)
    shutil.copy2(sc.font_file(cfg('brand.fonts.display')), a / 'fonts' / 'display.ttf'); shutil.copy2(sc.font_file(cfg('brand.fonts.body')), a / 'fonts' / 'body.ttf')
    for dest, src in (assets or {}).items():
        if not Path(src).exists():
            raise SystemExit(f'Thumbnail asset {src} does not exist; the archetype does not run without it.')
        shutil.copy2(src, a / dest)
    shutil.copy2(sc.ENGINE / 'node_modules' / 'gsap' / 'dist' / 'gsap.min.js', a / 'gsap.min.js'); (a / 'logo.svg').write_text(sc.logo_svg(), encoding='utf-8')
    (proj / 'index.html').write_text(sc.recolor(html), encoding='utf-8')
    out.parent.mkdir(parents=True, exist_ok=True)
    return sc.snapshot(proj, .5, out)


def _lines_html(lines, width, base, low=60, text='#F7F8FC', highlight='#F2C66D'):
    out = ''
    for i, l in enumerate(lines):
        fs = sc.size(l.replace('*', ''), width, base, low)
        out += f'<div class="tl" style="font-size:{fs}px;color:{highlight if i == len(lines) - 1 and len(lines) > 1 else text}">{escape(l.replace("*", ""))}</div>'
    return out


def _archetype_spec(base: dict, variant: dict) -> dict:
    merged = {}
    for src in (base.get('archetype'), variant.get('archetype')):
        if isinstance(src, str):
            merged = {'archetype': src}
        elif isinstance(src, dict):  # another archetype starts afresh: A's photo or number is not B's
            same = src.get('archetype') in (None, merged.get('archetype'))
            merged = {**merged, **src} if same else dict(src)
    if variant.get('accent') and 'accent' not in merged:
        merged['accent'] = variant['accent']
    return merged


# Text zone of the thumbnail by layout: (left, width). The object takes the other side; the bottom-right
# corner (x>1500, y>900) stays free in every layout, because YouTube puts the duration there.
TEXT_ZONE = {'text_right_object_left': (900, 940), 'centered_text': (160, 1600)}
MIN_FONT = 110      # px at 1080 high: about 10 px on the 168x94 phone preview, the smallest still read at a glance
MIN_CONTRAST = 4.5  # WCAG AA between the words and the background (the outline adds to it)


def _words_html(lines, width, pal, base=230, low=MIN_FONT):
    """Big words, at most 2 lines; a word between *asterisks* sits in the highlighted box."""
    out, sizes = '', []
    for line in lines:
        plain = line.replace('*', '')
        fs = sc.size(plain, width / 1.2, base, low); sizes.append(fs)
        parts = line.split('*'); html = ''
        for k, part in enumerate(parts):
            if not part:
                continue
            html += (f'<span class="hl" style="background:{pal["box"]};color:{pal["box_text"]}">{escape(part)}</span>'
                     if k % 2 else escape(part))
        out += f'<div class="tl" style="font-size:{fs}px;color:{pal["text"]};--st:{pal["stroke"]}">{html}</div>'
    return out, sizes


def legibility(lines, arch: dict) -> dict:
    """Readable on a phone? Smallest font, contrast and lines, from the spec alone (no render needed)."""
    pal = archetypes.palette(arch)
    width = TEXT_ZONE.get(arch.get('layout'), (80, 900))[1]
    if arch.get('layout') == 'versus_split':  # the two sides carry it; the words are a smaller line under them
        sides = [x.strip() for x in str(arch.get('versus', '')).split('|')]
        sizes = [sc.size(x, 760 / 1.2, 230, 1) for x in sides]
        sizes += [max(MIN_FONT, sc.size(line.replace('*', ''), 1500 / 1.2, 110, 1)) for line in lines]
    else:
        sizes = [sc.size(line.replace('*', ''), width / 1.2, 230, 1) for line in lines] or [0]
    ratio = archetypes.contrast(pal['text'], pal['background'])
    problems = []
    if len(lines) > 2:
        problems.append(f'{len(lines)} lines (at most 2 read on a phone)')
    if min(sizes) < MIN_FONT:
        problems.append(f'words too long for a phone: {min(sizes)}px (at least {MIN_FONT}px); use shorter words')
    if ratio < MIN_CONTRAST:
        problems.append(f'contrast {ratio:.1f} (at least {MIN_CONTRAST})')
    return {'min_font_px': min(sizes), 'preview_px': round(min(sizes) * 94 / 1080, 1), 'contrast': round(ratio, 1),
            'lines': len(lines), 'ok': not problems, 'problems': problems}


def _subject(arch: dict, pal: dict, assets: dict, icon_html: str) -> str:
    comp = arch['composition']
    if comp == 'big_number':
        fs = sc.size(str(arch.get('number', '')), 760 / 1.2, 340, 100)
        return (f'<div class="num fit" style="font-size:{fs}px;color:{pal["box_text"]};background:{pal["box"]}">'
                f'{escape(arch.get("number", ""))}</div>')
    if comp == 'logo_small':
        return (f'<div class="disc" style="background:#fff"><img src="assets/{escape(assets.get("logo_file", ""))}" '
                f'style="max-width:520px;max-height:420px;object-fit:contain"></div>')
    if comp == 'brand_name_text':
        return (f'<div class="brand" style="background:{pal["box"]};color:{pal["box_text"]}">'
                f'{escape(arch.get("brand_name", ""))}</div>')
    if comp == 'face_closeup':
        return f'<div class="photo"><img src="assets/{escape(assets.get("face_file", ""))}"></div>'
    if comp == 'official_photo':
        return f'<div class="photo"><img src="assets/{escape(assets.get("photo_file", ""))}"></div>'
    disc = (f'<div class="disc" style="background:{pal["background2"]};border:12px solid {pal["accent"]};'
            f'box-shadow:0 0 140px {pal["accent"]}88,0 40px 80px rgba(0,0,0,.45)">{icon_html}</div>'
            if arch.get('colour') == 'brand_dark' else
            f'<div class="disc" style="background:{pal["stroke"]}33;box-shadow:0 0 0 22px {pal["stroke"]}22">{icon_html}</div>')
    if comp == 'question':
        disc += f'<div class="qm" style="background:{pal["box"]};color:{pal["box_text"]}">?</div>'
    return disc


def _background(arch: dict, pal: dict) -> str:
    """The channel's dark background keeps its look (a radial light and two soft glows in its own colours);
    a coloured background gets a gradient and faint rays for energy."""
    if arch.get('colour') == 'brand_dark' or (not pal.get('brand') and archetypes.luminance(pal['background']) < .05):
        return (f'<div class="bgx" style="background:radial-gradient(80% 90% at 72% 45%,{pal["background2"]} 0%,{pal["background"]} 75%)"></div>'
                f'<div class="blob" style="left:1100px;top:-260px;background:radial-gradient(closest-side,{pal["accent"]}66,transparent)"></div>'
                f'<div class="blob" style="left:-300px;top:500px;background:radial-gradient(closest-side,{pal["highlight"]}33,transparent)"></div>')
    return (f'<div class="bgx" style="background:linear-gradient(115deg,{pal["background"]} 0%,{pal["background"]} 45%,'
            f'{pal["background2"]} 100%)"></div><div class="rays"></div>')


def thumb_inner(spec: dict, arch: dict, assets: dict | None = None, icon_html: str = '') -> str:
    """Thumbnail body HTML for one variant, from its archetype spec (#80), in the CTR v2 style.

    Pure (no I/O) so the taxonomy rendering is unit-testable; `assets` maps logo_file/face_file/photo_file
    to the file name copied into the render project. What it follows, from the market's practice for
    click-through: one recognizable subject, big (the official photo when there is one); 2 to 4 huge words
    with a dark outline, one of them in a highlighted box; a saturated background that stands out in the
    feed; nothing in the bottom-right corner (x>1500, y>900).
    """
    assets = assets or {}
    pal = archetypes.palette(arch)
    lines = spec.get('lines') or []
    sup = spec.get('support') or ''
    layout = arch['layout']
    bg = _background(arch, pal)
    credit = (f'<div class="cr" style="color:{pal["text"]}">{escape(i18n.label("image_credit", label=arch["credit"]))}</div>'
              if arch.get('composition') == 'official_photo' and arch.get('credit') else '')
    if layout == 'versus_split':
        left, right = [x.strip() for x in str(arch.get('versus', '|')).split('|', 1)]
        other = archetypes.palette({'colour': 'brand_dark' if arch.get('colour') != 'brand_dark' else 'brand_primary'})
        fs = min(sc.size(left, 760 / 1.2, 230, 1), sc.size(right, 760 / 1.2, 230, 1))  # both sides the same size
        side = lambda txt, x, p: (f'<div class="vs-side" style="left:{x}px"><div class="tl" style="font-size:{fs}px;'
                                  f'color:{p["text"]};--st:{p["stroke"]}">{escape(txt)}</div></div>')
        sub = ''
        if lines:
            sub = (f'<div class="vs-sub"><div class="tl" style="font-size:{min(150, sc.size(" ".join(lines).replace("*", ""), 1300 / 1.2, 150, 1))}px;'
                   f'color:{pal["box_text"]};-webkit-text-stroke:0;background:{pal["box"]};padding:6px 40px;border-radius:24px;transform:rotate(-2deg)">'
                   f'{escape(" ".join(lines).replace("*", ""))}</div></div>')
        return (bg + f'<div class="vs-right" style="background:linear-gradient(115deg,{other["background"]},{other["background2"]})"></div>'
                + side(left, 0, pal) + side(right, 1080, other)
                + f'<div class="vs" style="background:{pal["box"]};color:{pal["box_text"]}">VS</div>' + sub)
    left, width = TEXT_ZONE.get(layout, (80, 900))
    words, _ = _words_html(lines, width, pal)
    sup_html = (f'<div class="sup" style="background:{pal["stroke"]};color:{pal["text"] if pal["stroke"] != pal["text"] else pal["background"]}">'
                f'{escape(sup)}</div>') if sup else ''
    obj_left = {'text_right_object_left': 40, 'centered_text': 560}.get(layout, 980)
    obj = (f'<div class="obj2" style="left:{obj_left}px{";top:560px;height:330px;width:800px" if layout == "centered_text" else ""}">'
           f'{_subject(arch, pal, assets, icon_html)}</div>')
    align = 'center' if layout == 'centered_text' else 'left'
    return (bg + obj + f'<div class="tw2" style="left:{left}px;width:{width}px;text-align:{align}">{words}{sup_html}</div>' + credit)


THUMB_CSS = """.bgx,.rays{position:absolute;inset:0}.rays{background:repeating-conic-gradient(from 0deg at 78% 45%,rgba(255,255,255,.07) 0 6deg,transparent 6deg 18deg)}
.glow{display:none}.blob{position:absolute;width:1100px;height:1100px;border-radius:50%}
.tw2{position:absolute;top:70px;height:820px;display:flex;flex-direction:column;justify-content:center;gap:6px}
.tl{font:900 200px/1.06 DISP;letter-spacing:-.035em;text-transform:uppercase;white-space:nowrap;
-webkit-text-stroke:14px var(--st);paint-order:stroke fill;filter:drop-shadow(0 14px 0 rgba(0,0,0,.35))}
.hl{display:inline-block;padding:0 .14em;margin:0 -.02em;border-radius:.08em;-webkit-text-stroke:0;transform:rotate(-2deg)}
.sup{align-self:flex-start;margin-top:26px;padding:12px 28px;border-radius:16px;font:800 54px/1.1 BODY;text-transform:uppercase}
.obj2{position:absolute;top:30px;width:900px;height:860px;display:flex;align-items:center;justify-content:center}
.disc{width:760px;height:760px;border-radius:50%;display:flex;align-items:center;justify-content:center;filter:drop-shadow(0 30px 40px rgba(0,0,0,.35))}
.disc svg{width:520px;height:520px}.disc.sm svg{width:280px;height:280px}
.qm{position:absolute;right:40px;top:10px;width:260px;height:260px;border-radius:50%;display:flex;align-items:center;justify-content:center;
font:900 220px/1 DISP;transform:rotate(10deg);box-shadow:0 20px 40px rgba(0,0,0,.35)}
.photo{width:880px;height:800px;border-radius:40px;overflow:hidden;border:14px solid #fff;transform:rotate(3deg);box-shadow:0 40px 80px rgba(0,0,0,.45)}
.photo img{width:100%;height:100%;object-fit:cover}
.num{font-family:DISP;font-weight:900;line-height:1;white-space:nowrap;text-transform:uppercase;letter-spacing:-.04em;padding:20px 60px;border-radius:40px;transform:rotate(-3deg);box-shadow:0 30px 60px rgba(0,0,0,.35)}
.brand{font:900 130px/1.02 DISP;text-transform:uppercase;text-align:center;padding:50px 60px;border-radius:40px;max-width:860px;transform:rotate(-3deg)}
.cr{position:absolute;left:80px;bottom:34px;font:700 30px/1 BODY;opacity:.85}
.vs-right{position:absolute;inset:0;clip-path:polygon(56% 0,100% 0,100% 100%,44% 100%)}
.vs-side{position:absolute;top:120px;height:520px;width:820px;display:flex;align-items:center;justify-content:center}
.vs{position:absolute;left:820px;top:240px;width:280px;height:280px;border-radius:50%;display:flex;align-items:center;justify-content:center;
font:900 130px/1 DISP;border:12px solid #fff;box-shadow:0 20px 50px rgba(0,0,0,.45)}
.vs-sub{position:absolute;left:80px;top:700px;width:1400px;display:flex;justify-content:center}
/* the Short cover */
.cv .tl{line-height:1.16}.cv{position:absolute;left:70px;width:940px;display:flex;flex-direction:column;align-items:center;text-align:center;gap:4px}"""


PODCAST_CSS = """.tl{font:800 100px/1.02 DISP;letter-spacing:-.04em;text-transform:uppercase;white-space:nowrap;text-shadow:0 10px 40px rgba(2,4,24,.8)}
.obj{position:absolute;border-radius:60px;display:flex;align-items:center;justify-content:center;
background:linear-gradient(150deg,rgba(48,66,158,.97),rgba(17,24,78,.98));border:6px solid #55CEED;box-shadow:0 0 120px rgba(85,206,237,.45),0 60px 120px rgba(2,4,24,.7);transform:rotate(-4deg)}"""


def official_photo(d: dict, story_id: str | None = None):
    """(image, credit) of the episode's official photo for the story (the first story by default), or None.

    Only photos the script already uses, which the research took from the company's own newsroom, press
    release or page, with its credit: never a news outlet's picture."""
    stories = [s.get('id') for s in d.get('stories') or [] if s.get('included', True)]
    want = story_id or (stories[0] if stories else None)
    found = []
    for t in d.get('script_turns') or []:
        sid = t.get('story_id') or next(iter(t.get('story_ids') or []), None)
        for s in t.get('scenes') or []:
            if s.get('type') == 'photo' and s.get('image') and s.get('credit'):
                found.append((sid, s['image'], s['credit']))
    pick = next((f for f in found if f[0] == want), None) or (found[0] if found and not want else None)
    return (pick[1], pick[2]) if pick else None


def thumbs(episode: Path):
    """Writes deliverables/<stem>-thumb-A/B/C.png, 168x94 previews and video/thumbnail-variants.json."""
    episode = episode.resolve(); d = read(episode); folder = episode.parent; i18n.use(d)
    base = d.get('thumbnail') or {}; variants = d.get('thumbnail_variants') or [dict(id='A', hypothesis='control')]
    stem = Path(d['outputs']['video']).stem; maxw = cfg('editorial.thumbnail_max_words'); rows = []
    for k, v in enumerate(variants):
        vid = v.get('id') or 'ABC'[k]; spec = {**base, **{x: y for x, y in v.items() if x not in ('id', 'hypothesis')}}
        lines = spec.get('lines') or []
        words = sum(len(l.split()) for l in lines)
        arch = archetypes.normalize(_archetype_spec(base, v), config(), root=folder)
        most = maxw + (1 if spec.get('named') else 0)  # the subject's name, added to A, does not count
        if (not lines and arch['layout'] != 'versus_split') or words > most:  # a versus carries its two sides
            raise SystemExit(f'Thumbnail {vid}: {words} words (1 to {most}).')
        assets, asset_names = {}, {}
        for key in ('logo_file', 'face_file', 'photo_file'):
            if arch.get(key):
                src = next((c for c in (folder / arch[key], ROOT / arch[key], Path(arch[key])) if c.exists()), None)
                if src is None:
                    raise SystemExit(f'Thumbnail {vid}: {key} {arch[key]!r} does not exist; the archetype does not run without it.')
                asset_names[key] = f'{key}{src.suffix.lower()}'; assets[asset_names[key]] = src
        legible = legibility(lines, arch)
        if not legible['ok']:
            raise SystemExit(f'Thumbnail {vid}: ' + '; '.join(legible['problems']))
        pal = archetypes.palette(arch)
        inner = thumb_inner(spec, arch, asset_names, sc.icon(spec.get('icon', 'lucide:sparkles'), 520, pal['text']))
        out = folder / 'deliverables' / f'{stem}-thumb-{vid}.png'
        _shoot(folder, f'thumb-{vid}', _page(1920, 1080, inner, THUMB_CSS), out, assets)
        prev = out.with_name(out.stem + '-mobile.png')
        subprocess.run([tool('ffmpeg'), '-y', '-v', 'error', '-i', str(out), '-vf', 'scale=168:94', str(prev)], check=True)
        rows.append(dict(id=vid, file=str(out.relative_to(folder)).replace('\\', '/'), preview=str(prev.relative_to(folder)).replace('\\', '/'),
                         sha256=hashlib.sha256(out.read_bytes()).hexdigest(), words=words, hypothesis=v.get('hypothesis', ''),
                         archetype=arch, legibility=legible, corner_free=True))  # the layout never draws in the bottom-right corner (x>1500, y>900)
    write(folder / 'video' / 'thumbnail-variants.json', dict(variants=rows))
    d['outputs']['thumbnail'] = rows[0]['file']; write(episode, d)
    return rows


def icon_ok(name) -> bool:
    """An Iconify name that exists in the installed sets (a made-up one would fall back to a generic star)."""
    if not isinstance(name, str) or name.count(':') != 1:
        return False
    prefix, key = name.split(':')
    try:
        s = sc._iconset(prefix)
    except (SystemExit, OSError, ValueError):
        return False
    return key in s.get('icons', {}) or key in s.get('aliases', {})


def scene_icon(d: dict):
    """The first existing icon of the unit's scenes, at any depth (a scene's items carry icons too)."""
    def icons(x):
        if isinstance(x, dict):
            if isinstance(x.get('icon'), str):
                yield x['icon']
            for v in x.values():
                yield from icons(v)
        elif isinstance(x, list):
            for v in x:
                yield from icons(v)
    return next((i for i in icons([t.get('scenes') for t in d.get('script_turns') or []]) if icon_ok(i)), None)


def cover_lines(lines, most=4, width=11):
    """A cover's words in at most `most` balanced lines of about `width` characters, never cut inside a word
    (a title cut at 24 characters left "DOBE PERMITE DESATIVA" on the cover)."""
    words = ' '.join(lines).split()
    if len(lines) > 1 and all(len(x.replace('*', '')) <= width + 3 for x in lines) and len(lines) <= most:
        return list(lines)
    out = []
    for w in words:
        if out and len((out[-1] + ' ' + w).replace('*', '')) <= width:
            out[-1] += ' ' + w
        else:
            out.append(w)
    if len(out) > most:  # too many words: keep the first ones (the cover is a hook), never ending on "de" or "para"
        from .make import DANGLING
        out = out[:most]
        while len(out[-1].split()) > 1 and out[-1].split()[-1].lower() in DANGLING:
            out[-1] = out[-1].rsplit(' ', 1)[0]
    return out


COVER_SAFE = (300, 1440)  # y range of a 9:16 cover that survives the 3:4 grid crop and the TikTok/Reels buttons


def short_cover(short: Path):
    """The Short/Reels/TikTok cover (1080x1920), CTR v2 style: the words and the object stay between y=300 and
    y=1440, inside the profile grid's 3:4 crop and away from the platforms' buttons, captions and top bar."""
    short = short.resolve(); d = read(short); c = d.get('cover') or {}
    lines = cover_lines(c.get('lines') or [d.get('title', '')])
    icon = next((x for x in (c.get('icon'), scene_icon(d)) if icon_ok(x)), 'lucide:sparkles')
    arch = archetypes.normalize({'archetype': 'subject_hero', 'colour': c.get('colour') or 'brand_primary'}, config())
    pal = archetypes.palette(arch)
    words, _ = _words_html(lines, 900, pal, 170 if len(lines) <= 3 else 140, 70)
    inner = (f'<div class="bgx" style="background:linear-gradient(180deg,{pal["background"]} 0%,{pal["background"]} 55%,{pal["background2"]} 100%)"></div>'
             '<div class="rays" style="background:repeating-conic-gradient(from 0deg at 50% 62%,rgba(255,255,255,.08) 0 6deg,transparent 6deg 18deg)"></div>'
             f'<img src="assets/logo.svg" style="position:absolute;left:50%;transform:translateX(-50%);top:{COVER_SAFE[0]}px;height:64px">'
             f'<div class="cv" style="top:400px;height:{COVER_SAFE[1] - 400}px;justify-content:center;gap:56px"><div style="width:940px">{words}</div>'
             f'<div class="disc sm" style="width:440px;height:440px;flex:none;background:{pal["stroke"]}33">'
             f'{sc.icon(icon, 280, pal["text"])}</div></div>')
    out = short.parent / d['outputs']['cover']
    return _shoot(short.parent, 'cover', _page(1080, 1920, inner, THUMB_CSS), out)


def podcast_cover(episode: Path):
    episode = episode.resolve(); d = read(episode); i18n.use(d); th = d.get('podcast_cover') or d.get('thumbnail') or {}
    from datetime import date
    pub = date.fromisoformat(d['publication_date']); tag = i18n.label('season_tag', year=pub.year, day=pub.timetuple().tm_yday)
    inner = (f'<img src="assets/logo.svg" style="position:absolute;left:100px;top:100px;height:90px">'
             f'<div style="position:absolute;left:100px;top:300px;width:1300px">{_lines_html(th.get("lines") or [i18n.label("episode")], 1300, 170, 70)}</div>'
             f'<div class="obj" style="left:560px;top:760px;width:820px;height:600px">{sc.icon(th.get("icon", "lucide:sparkles"), 380, "#55CEED")}</div>'
             f'<div style="position:absolute;left:100px;top:1370px;font:800 48px BODY;color:#AEBBE0">{tag}</div>')
    out = episode.parent / 'deliverables' / (Path(d['outputs']['video']).stem + '-podcast-cover.png')
    return _shoot(episode.parent, 'podcast', _page(1500, 1500, inner, PODCAST_CSS), out)
