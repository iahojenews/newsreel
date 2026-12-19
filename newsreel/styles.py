"""The visual style library (#11 of the 16/12 plan): a style is a whole look in one choice (the nine brand colors,
the title and text fonts and the music bed), so a channel can try another look or keep a few and switch.

Built-in styles come with newsreel; the owner's own are saved in brand/styles/<id>.json ("Save the current look").
"""
from __future__ import annotations

import json

from . import onboard
from .util import ROOT, cfg

BUILTIN = {  # id -> (label, palette, font pair, music mood[, look])
    'newsroom': ('Newsroom', 'night', 'modern', 'focus'),
    'neon': ('Neon', 'ocean', 'technical', 'tech'),
    'warm-talk': ('Warm talk', 'ember', 'friendly', 'warm'),
    'nature': ('Nature', 'forest', 'editorial', 'calm'),
    'magazine': ('Magazine', 'paper', 'editorial', 'calm'),
    'bold': ('Bold', 'ember', 'bold', 'bright'),
    # a faceless explainer: near-black field, hairlines, two accents, a small label at the top, no card and no disc;
    # the full-frame diagrams (scenes_diagram.py) are the subject
    'minimal': ('Minimal', 'graphite', 'technical', 'focus', 'minimal'),
}
BRAND_LOOKS = ('standard', 'minimal')  # brand.look: how the stage is dressed (scenes.MINIMAL_CSS)
# the world each style shoots in (#188, newsreel/look.py): background sets in order of preference, the cards'
# material and the strength of the grain. Switching style changes these too, not only the colours and fonts.
LOOKS = {
    'newsroom': {'sets': ['soft-studio', 'grid-floor', 'data-field', 'night-city'], 'material': 'solid', 'grain': .025},
    'neon': {'sets': ['grid-floor', 'night-city', 'data-field'], 'material': 'glass', 'grain': .02},
    'warm-talk': {'sets': ['night-city', 'soft-studio', 'paper'], 'material': 'solid', 'grain': .03},
    'nature': {'sets': ['data-field', 'soft-studio', 'paper'], 'material': 'glass', 'grain': .03},
    'magazine': {'sets': ['paper', 'plain', 'soft-studio'], 'material': 'paper', 'grain': .035},
    'bold': {'sets': ['plain', 'grid-floor', 'night-city'], 'material': 'solid', 'grain': .025},
}


def folder():
    return ROOT / 'brand' / 'styles'


def _builtin(sid):
    label, pal, fonts, mood, *rest = BUILTIN[sid]
    pair = next(p for p in onboard.FONT_PAIRS if p[0] == fonts)
    cols = dict(onboard.PALETTES[pal][1]); cols['brand'] = cols['primary']
    return {'id': sid, 'label': label, 'own': False, 'colors': cols, 'fonts': {'display': pair[2], 'body': pair[3]},
            'music': f'brand/music/{mood}.wav', 'mood': mood, 'look': rest[0] if rest else 'standard',
            'video_look': dict(LOOKS.get(sid) or {})}


def all_styles() -> list[dict]:
    out = [_builtin(k) for k in BUILTIN]
    if folder().exists():
        for f in sorted(folder().glob('*.json')):
            try:
                out.append({**json.loads(f.read_text(encoding='utf-8')), 'id': f.stem, 'own': True})
            except (OSError, ValueError):
                continue
    return out


def get(sid: str) -> dict:
    s = next((x for x in all_styles() if x['id'] == sid), None)
    if not s:
        raise SystemExit(f'No style {sid}.')
    return s


def current(name: str) -> dict:
    b = cfg('brand') or {}
    return {'label': name.strip()[:40], 'colors': dict(b.get('colors') or {}), 'fonts': dict(b.get('fonts') or {}),
            'music': b.get('music') or '', 'look': b.get('look') or 'standard', 'music_gain': b.get('music_gain'), 'sfx_gain': b.get('sfx_gain'),
            **({'video_look': cfg('video.look')} if isinstance(cfg('video.look'), dict) else {})}


def active() -> str | None:
    """The id of the style the channel's look is now: every color, font and the music of the style match the config.
    None after a change by hand. The owner's own styles win over a built-in one with the same look."""
    b = cfg('brand') or {}
    colors, fonts, music = b.get('colors') or {}, b.get('fonts') or {}, b.get('music') or ''
    look = b.get('look') or 'standard'

    def same(want: dict, have: dict) -> bool:
        return all(str(have.get(k) or '').lower() == str(v or '').lower() for k, v in want.items())

    for x in sorted(all_styles(), key=lambda x: not x['own']):
        if x.get('colors') and same(x['colors'], colors) and same(x.get('fonts') or {}, fonts) \
                and (x.get('music') or '') == music and (x.get('look') or 'standard') == look:
            return x['id']
    return None


def save_current(name: str) -> dict:
    if not name.strip():
        raise SystemExit('Give the style a name.')
    from .channels import slug
    sid = slug(name)
    folder().mkdir(parents=True, exist_ok=True)
    (folder() / f'{sid}.json').write_text(json.dumps(current(name), ensure_ascii=False, indent=2), encoding='utf-8')
    return {'id': sid}


def remove(sid: str):
    f = folder() / f'{sid}.json'
    if f.exists():
        f.unlink()


def patch(s: dict) -> dict:
    """The config patch that applies style `s` (the music bed is generated if it is one of newsreel's)."""
    if s.get('mood'):
        from . import sound
        sound.write_bed(s['mood'], ROOT / 'brand' / 'music')
    p = {'colors': s['colors'], 'fonts': s['fonts'], 'music': s.get('music') or '', 'look': s.get('look') or 'standard'}
    for k in ('music_gain', 'sfx_gain'):
        if s.get(k) is not None:
            p[k] = s[k]
    out = {'brand': p}
    if isinstance(s.get('video_look'), dict) and s['video_look']:  # the style's sets, material and grain (newsreel/look.py)
        out['video'] = {'look': dict(s['video_look'])}
    return out


def apply(sid: str) -> dict:
    from . import config_model as cm
    return cm.save(patch(get(sid)))
