"""Thumbnails (A/B/C), the Short cover and the square podcast cover, drawn in HTML and captured by HyperFrames.

Thumbnail: up to `editorial.thumbnail_max_words` big words, one object (icon) and a free bottom-right
corner (YouTube puts the duration there). No logo. Variants B/C override fields of A (`lines`,
`support`, `icon`, `accent`) and each has its own `hypothesis`.
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
from html import escape
from pathlib import Path

from . import i18n
from . import scenes as sc
from .util import cfg, read, tool, write


def _page(W, H, inner, extra_css=''):
    css = sc.page_css('episode', W, H) + sc.fontify(extra_css)
    return (f'<!doctype html><html><head><meta charset="utf-8"><script src="assets/gsap.min.js"></script><style>{css}</style></head><body>'
            f'<div id="root" data-composition-id="main" data-start="0" data-duration="1" data-width="{W}" data-height="{H}" data-fps="30">'
            f'<div class="glow" id="ga"></div><div class="glow" id="gb"></div>{inner}</div>'
            '<script>const tl=gsap.timeline({paused:true});tl.to({},{duration:1},0);window.__timelines={main:tl};</script></body></html>')


def _shoot(folder: Path, name: str, html: str, out: Path):
    proj = folder / 'video' / f'art-{name}'
    if not (proj / 'hyperframes.json').exists():
        proj.parent.mkdir(parents=True, exist_ok=True); sc.hf(proj.parent, ['init', proj.name, '--skip-skills'], f'init-{name}.log')
    a = proj / 'assets'; (a / 'fonts').mkdir(parents=True, exist_ok=True)
    shutil.copy2(sc.font_file(cfg('brand.fonts.display')), a / 'fonts' / 'display.ttf'); shutil.copy2(sc.font_file(cfg('brand.fonts.body')), a / 'fonts' / 'body.ttf')
    shutil.copy2(sc.ENGINE / 'node_modules' / 'gsap' / 'dist' / 'gsap.min.js', a / 'gsap.min.js'); (a / 'logo.svg').write_text(sc.logo_svg(), encoding='utf-8')
    (proj / 'index.html').write_text(sc.recolor(html), encoding='utf-8')
    out.parent.mkdir(parents=True, exist_ok=True)
    return sc.snapshot(proj, .5, out)


def _lines_html(lines, width, base, low=60):
    out = ''
    for i, l in enumerate(lines):
        fs = sc.size(l.replace('*', ''), width, base, low)
        out += f'<div class="tl" style="font-size:{fs}px;color:{"#F2C66D" if i == len(lines) - 1 and len(lines) > 1 else "#F7F8FC"}">{escape(l.replace("*", ""))}</div>'
    return out


THUMB_CSS = """.tl{font:800 100px/1.02 DISP;letter-spacing:-.04em;text-transform:uppercase;white-space:nowrap;text-shadow:0 10px 40px rgba(2,4,24,.8)}
.tw{position:absolute;left:90px;top:150px;width:980px}.sup{margin-top:30px;font:700 44px/1.2 BODY;color:#AEBBE0}
.obj{position:absolute;left:1080px;top:110px;width:720px;height:640px;border-radius:60px;display:flex;align-items:center;justify-content:center;
background:linear-gradient(150deg,rgba(48,66,158,.97),rgba(17,24,78,.98));border:6px solid #55CEED;box-shadow:0 0 120px rgba(85,206,237,.45),0 60px 120px rgba(2,4,24,.7);transform:rotate(-4deg)}"""


def thumbs(episode: Path):
    """Writes deliverables/<stem>-thumb-A/B/C.png, 168x94 previews and video/thumbnail-variants.json."""
    episode = episode.resolve(); d = read(episode); folder = episode.parent
    base = d.get('thumbnail') or {}; variants = d.get('thumbnail_variants') or [dict(id='A', hypothesis='control')]
    stem = Path(d['outputs']['video']).stem; maxw = cfg('editorial.thumbnail_max_words'); rows = []
    for k, v in enumerate(variants):
        vid = v.get('id') or 'ABC'[k]; spec = {**base, **{x: y for x, y in v.items() if x not in ('id', 'hypothesis')}}
        lines = spec.get('lines') or []
        words = sum(len(l.split()) for l in lines)
        if not lines or words > maxw: raise SystemExit(f'Thumbnail {vid}: {words} words (1 to {maxw}).')
        sup = spec.get('support') or ''
        sup_html = f'<div class=sup>{escape(sup)}</div>' if sup else ''
        inner = (f'<div class="tw">{_lines_html(lines, 960, 150)}{sup_html}</div>'
                 f'<div class="obj">{sc.icon(spec.get("icon", "lucide:sparkles"), 420, spec.get("accent", "#55CEED"))}</div>')
        out = folder / 'deliverables' / f'{stem}-thumb-{vid}.png'
        _shoot(folder, f'thumb-{vid}', _page(1920, 1080, inner, THUMB_CSS), out)
        prev = out.with_name(out.stem + '-mobile.png')
        subprocess.run([tool('ffmpeg'), '-y', '-v', 'error', '-i', str(out), '-vf', 'scale=168:94', str(prev)], check=True)
        rows.append(dict(id=vid, file=str(out.relative_to(folder)).replace('\\', '/'), preview=str(prev.relative_to(folder)).replace('\\', '/'),
                         sha256=hashlib.sha256(out.read_bytes()).hexdigest(), words=words, hypothesis=v.get('hypothesis', ''),
                         corner_free=True))  # the layout never draws in the bottom-right corner (x>1500, y>900)
    write(folder / 'video' / 'thumbnail-variants.json', dict(variants=rows))
    d['outputs']['thumbnail'] = rows[0]['file']; write(episode, d)
    return rows


def short_cover(short: Path):
    short = short.resolve(); d = read(short); c = d.get('cover') or {}
    lines = c.get('lines') or [d.get('title', '')[:24]]
    inner = (f'<img src="assets/logo.svg" style="position:absolute;left:80px;top:110px;height:70px">'
             f'<div style="position:absolute;left:80px;top:300px;width:920px">{_lines_html(lines, 920, 130, 56)}</div>'
             f'<div class="obj" style="left:190px;top:900px;width:700px;height:640px">{sc.icon(c.get("icon", "lucide:sparkles"), 400, "#55CEED")}</div>')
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
    return _shoot(episode.parent, 'podcast', _page(1500, 1500, inner, THUMB_CSS), out)
