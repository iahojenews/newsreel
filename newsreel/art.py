"""Thumbnails (A/B/C), the Short cover and the square podcast cover, drawn in HTML and captured by HyperFrames.

Thumbnail: up to `editorial.thumbnail_max_words` big words, one object (icon) and a free bottom-right
corner (YouTube puts the duration there). No channel logo. Variants B/C override fields of A (`lines`,
`support`, `icon`, `accent`) and each has its own `hypothesis`.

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


def _page(W, H, inner, extra_css=''):
    css = sc.page_css('episode', W, H) + sc.fontify(extra_css)
    return (f'<!doctype html><html><head><meta charset="utf-8"><script src="assets/gsap.min.js"></script><style>{css}</style></head><body>'
            f'<div id="root" data-composition-id="main" data-start="0" data-duration="1" data-width="{W}" data-height="{H}" data-fps="30">'
            f'<div class="glow" id="ga"></div><div class="glow" id="gb"></div>{inner}</div>'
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
        elif isinstance(src, dict):
            merged = {**merged, **src}
    if variant.get('accent') and 'accent' not in merged:
        merged['accent'] = variant['accent']
    return merged


def thumb_inner(spec: dict, arch: dict, assets: dict | None = None, icon_html: str = '') -> str:
    """Thumbnail body HTML for one variant, from its archetype spec (#80).

    Pure (no I/O) so the taxonomy rendering is unit-testable; `assets` maps
    logo_file/face_file to the file name copied into the render project.
    The bottom-right corner (x>1500, y>900) stays free in every layout.
    """
    assets = assets or {}
    pal = archetypes.palette(arch)
    lines = spec.get('lines') or []
    sup = spec.get('support') or ''
    sup_html = f'<div class=sup>{escape(sup)}</div>' if sup else ''
    layout = arch['layout']
    text_pos = {'text_right_object_left': 'left:870px', 'centered_text': 'left:480px;text-align:center'}.get(layout, 'left:90px')
    obj_pos = 'left:90px' if layout == 'text_right_object_left' else 'left:1080px'
    if layout == 'centered_text':
        obj_pos = 'left:600px;top:640px;width:720px;height:240px'
    obj_style = (f'{obj_pos};background:{pal["background"]};border-color:{pal["accent"]};'
                 f'box-shadow:0 0 120px {pal["accent"]}73,0 60px 120px rgba(2,4,24,.7)')
    comp = arch['composition']
    if comp == 'big_number':
        content = (f'<div style="font:800 340px/1 DISP;color:{pal["accent"]};letter-spacing:-.04em">'
                   f'{escape(arch.get("number", ""))}</div>')
    elif comp == 'logo_small':
        content = (f'<div style="background:#fff;border-radius:36px;padding:48px 64px">'
                   f'<img src="assets/{escape(assets.get("logo_file", ""))}" '
                   f'style="max-width:480px;max-height:240px;object-fit:contain"></div>')
    elif comp == 'brand_name_text':
        content = (f'<div style="font:800 110px/1.05 DISP;color:{pal["text"]};text-align:center;'
                   f'padding:0 40px">{escape(arch.get("brand_name", ""))}</div>')
    elif comp == 'face_closeup':
        content = (f'<img src="assets/{escape(assets.get("face_file", ""))}" '
                   f'style="width:100%;height:100%;object-fit:cover;border-radius:54px">')
    else:
        content = icon_html
    return (f'<div class="tw" style="{text_pos}">{_lines_html(lines, 960, 150, text=pal["text"], highlight=pal["highlight"])}{sup_html}</div>'
            f'<div class="obj" style="{obj_style}">{content}</div>')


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
        arch = archetypes.normalize(_archetype_spec(base, v), config(), root=folder)
        assets, asset_names = {}, {}
        for key in ('logo_file', 'face_file'):
            if arch.get(key):
                src = next((c for c in (folder / arch[key], ROOT / arch[key], Path(arch[key])) if c.exists()), None)
                if src is None:
                    raise SystemExit(f'Thumbnail {vid}: {key} {arch[key]!r} does not exist; the archetype does not run without it.')
                asset_names[key] = f'{key}{src.suffix.lower()}'; assets[asset_names[key]] = src
        inner = thumb_inner(spec, arch, asset_names,
                            sc.icon(spec.get('icon', 'lucide:sparkles'), 420, archetypes.palette(arch)['accent']))
        out = folder / 'deliverables' / f'{stem}-thumb-{vid}.png'
        _shoot(folder, f'thumb-{vid}', _page(1920, 1080, inner, THUMB_CSS), out, assets)
        prev = out.with_name(out.stem + '-mobile.png')
        subprocess.run([tool('ffmpeg'), '-y', '-v', 'error', '-i', str(out), '-vf', 'scale=168:94', str(prev)], check=True)
        rows.append(dict(id=vid, file=str(out.relative_to(folder)).replace('\\', '/'), preview=str(prev.relative_to(folder)).replace('\\', '/'),
                         sha256=hashlib.sha256(out.read_bytes()).hexdigest(), words=words, hypothesis=v.get('hypothesis', ''),
                         archetype=arch, corner_free=True))  # the layout never draws in the bottom-right corner (x>1500, y>900)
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
