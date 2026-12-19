"""Thumbnail archetype taxonomy (#80) and the archetypes tested in #76-#79.

A thumbnail variant may carry an ``archetype`` spec in the episode manifest::

    {"archetype": "big_number_hero", "layout": "number_hero",
     "colour": "high_contrast_dark", "composition": "big_number",
     "number": "10x"}

``layout``, ``colour`` and ``composition`` are parameters with a closed
vocabulary, so episodes stay comparable and aggregable (#86) instead of each
thumbnail being a free-form one-off. Omitting them takes the archetype's
defaults. ``newsreel/art.py`` renders from the normalized spec and records it
in ``video/thumbnail-variants.json``; ``newsreel/thumbnails.py`` copies it
into ``thumbnail_published`` so metrics can be grouped by archetype.

Trademark risk (#76): a third party's logo is their trademark. Showing the
official logo of a company an episode cites can imply endorsement, break the
owner's brand rules, and draw a takedown or a misleading-thumbnail strike,
even in editorial use. It is therefore **off by default**: the
``cited_company_logo`` archetype only validates when the channel owner has
explicitly opted in (``experiments.third_party_logo_opt_in: true`` in
``config/channel.json``) *and* the spec names the cited company and an
official logo file. Without either, generation refuses to run. The lower-risk
alternative is #79, ``brand_name_text``: the company name typeset as plain
text in the channel's own font, which identifies the subject without using
the mark itself. This module encodes the gate; it is not legal advice.
"""
from __future__ import annotations

import re
from pathlib import Path

LAYOUTS = ('text_left_object_right', 'text_right_object_left', 'centered_text',
           'split_face_text', 'number_hero', 'logo_badge', 'brand_text_badge', 'versus_split', 'evidence_frame')
COMPOSITIONS = ('single_object', 'no_face_object', 'face_closeup', 'big_number',
                'logo_small', 'brand_name_text', 'generic_text', 'official_photo', 'question', 'versus', 'evidence')
# Named palettes, not free hex, so colour is an aggregable parameter. A spec may
# still override the accent through the existing `accent` field.
COLOURS = {
    'channel_dark': {'background': '#11184e', 'accent': '#55ceed', 'text': '#f7f8fc', 'highlight': '#f2c66d'},
    'high_contrast_dark': {'background': '#05070f', 'accent': '#ffd60a', 'text': '#ffffff', 'highlight': '#ffd60a'},
    'light': {'background': '#f4f6fb', 'accent': '#1d4ed8', 'text': '#0b1026', 'highlight': '#b45309'},
    'warm_alert': {'background': '#2a0a0a', 'accent': '#ff7847', 'text': '#fff7ed', 'highlight': '#ffd60a'},
    # Bright, saturated backgrounds (CTR v2): they stand out from YouTube's white/dark feed instead of
    # blending into it. `background2` closes the gradient; `box`/`box_text` are the highlighted word.
    'punch_yellow': {'background': '#ffd60a', 'background2': '#ff9f0a', 'accent': '#0b0b0f', 'text': '#0b0b0f',
                     'highlight': '#0b0b0f', 'box': '#0b0b0f', 'box_text': '#ffd60a', 'stroke': '#ffffff'},
    'electric_blue': {'background': '#0a2fd8', 'background2': '#0a84ff', 'accent': '#ffd60a', 'text': '#ffffff',
                      'highlight': '#ffd60a', 'box': '#ffd60a', 'box_text': '#0b0b0f', 'stroke': '#020617'},
    'alert_red': {'background': '#c8102e', 'background2': '#f2541b', 'accent': '#ffffff', 'text': '#ffffff',
                  'highlight': '#ffe14d', 'box': '#ffffff', 'box_text': '#c8102e', 'stroke': '#2a0006'},
    'neon_dark': {'background': '#07070c', 'background2': '#1b1037', 'accent': '#39ff88', 'text': '#ffffff',
                  'highlight': '#39ff88', 'box': '#39ff88', 'box_text': '#07070c', 'stroke': '#000000'},
}
# Palettes the packaging rotates through, one per variant, so A, B and C differ in colour as well as in
# words (an A/B test of three look-alike images measures almost nothing).
# The default rotation comes from the channel's own colours (brand.colors in config/channel.json), so the
# thumbnails stay in the channel's identity: its dark background, its main colour and its accent, each as the
# background of one variant. The fixed palettes above remain for a spec that names one.
BRAND_PALETTES = ('brand_dark', 'brand_primary', 'brand_accent')
VARIANT_PALETTES = BRAND_PALETTES
DEFAULT_BRAND = {'background': '#070B24', 'surface': '#1B2A86', 'primary': '#55CEED', 'accent': '#FF7AD9',
                 'highlight': '#F2C66D', 'ink': '#F7F8FC', 'soft': '#AEBBE0'}
# The visual concept of a variant (what the writer picks) -> its archetype and the bandit arm it feeds.
CONCEPTS = {'subject': ('subject_hero', 'object'), 'number': ('big_number_hero', 'big-number'),
            'versus': ('versus_split', 'contrast'), 'question': ('question_hook', 'question'),
            'paradox': ('paradox_hero', 'paradox'), 'evidence': ('evidence_frame', 'evidence')}
# The thumbnail set made from the cold open (#205): paradox words + the hero object, a big number + the object, and
# the evidence frame with its highlighted region. `packaging.HOOK_SET` puts them in this order.
HOOK_CONCEPTS = ('paradox', 'number', 'evidence')
EMOTIONS = ('surprise', 'concern', 'joy', 'curiosity', 'neutral')
LOGO_EXTENSIONS = ('.png', '.svg', '.jpg', '.jpeg', '.webp')
FACE_EXTENSIONS = LOGO_EXTENSIONS
HEX = re.compile(r'^#[0-9a-fA-F]{6}$')

ARCHETYPES = {
    # Control shared by #77/#78: today's thumbnail (big words + one object).
    'control_generic': {'layout': 'text_left_object_right', 'colour': 'channel_dark',
                        'composition': 'generic_text', 'required': (), 'issue': 80},
    'no_face_control': {'layout': 'text_left_object_right', 'colour': 'channel_dark',
                        'composition': 'no_face_object', 'required': (), 'issue': 77},
    # #76 treatment. `logo_file` must be the company's official logo, kept
    # small; see the trademark note in the module docstring.
    'cited_company_logo': {'layout': 'logo_badge', 'colour': 'channel_dark',
                           'composition': 'logo_small',
                           'required': ('cited_company', 'logo_file'), 'issue': 76,
                           'uses_third_party_logo': True},
    # #77 treatment: a face with a readable emotion. The image must be of a
    # person who consented to appear (or a licensed/owned asset).
    'face_emotion': {'layout': 'split_face_text', 'colour': 'channel_dark',
                     'composition': 'face_closeup',
                     'required': ('face_file', 'emotion'), 'issue': 77},
    # #78 treatment: one big number carries the promise.
    'big_number_hero': {'layout': 'number_hero', 'colour': 'high_contrast_dark',
                        'composition': 'big_number', 'required': ('number',), 'issue': 78},
    # #79: brand name as plain text (lower trademark risk than the logo).
    'brand_name_text': {'layout': 'brand_text_badge', 'colour': 'channel_dark',
                        'composition': 'brand_name_text',
                        'required': ('brand_name',), 'issue': 79},
    # CTR v2: the recognizable subject, big. The official photo of the story when the episode has one
    # (from the company's own newsroom, with its credit), otherwise the object as a large icon.
    'subject_hero': {'layout': 'text_left_object_right', 'colour': 'brand_dark',
                     'composition': 'single_object', 'required': (), 'issue': 80},
    'official_photo_hero': {'layout': 'text_left_object_right', 'colour': 'brand_dark',
                            'composition': 'official_photo', 'required': ('photo_file', 'credit'), 'issue': 80},
    # Two sides in conflict ("A vs B"), split diagonally. `versus` is "LEFT|RIGHT".
    'versus_split': {'layout': 'versus_split', 'colour': 'brand_accent', 'composition': 'versus',
                     'required': ('versus',), 'issue': 80},
    # The viewer's own question, with a big question mark on the object.
    'question_hook': {'layout': 'text_left_object_right', 'colour': 'brand_primary',
                      'composition': 'question', 'required': (), 'issue': 80},
    # #205: two words in tension ("PROVADA / ILEGÍVEL") beside the one hero object (the official photo when there is
    # one). `paradox` is "WORD|WORD", both words from the cold open.
    'paradox_hero': {'layout': 'text_left_object_right', 'colour': 'brand_dark', 'composition': 'single_object',
                     'required': ('paradox',), 'issue': 205},
    # #205: the evidence the cold open shows (an official photo or screenshot, with its credit), big, with the region
    # that proves the promise ringed (`region` "x,y,w,h" as fractions of the image; none: the frame alone).
    'evidence_frame': {'layout': 'evidence_frame', 'colour': 'brand_dark', 'composition': 'evidence',
                       'required': ('photo_file', 'credit'), 'issue': 205},
}

# Parameters a spec may carry besides the taxonomy itself.
PARAMS = ('cited_company', 'logo_file', 'face_file', 'emotion', 'number', 'brand_name',
          'photo_file', 'credit', 'versus', 'concept', 'paradox', 'region')


def region(value) -> list[float] | None:
    """A highlighted region as [x, y, w, h] fractions of the image, from "x,y,w,h" or a list; None when invalid."""
    try:
        v = [float(x) for x in (value.split(',') if isinstance(value, str) else value)]
    except (TypeError, ValueError, AttributeError):
        return None
    if len(v) != 4 or not all(0 <= x <= 1 for x in v) or v[2] <= 0 or v[3] <= 0 or v[0] + v[2] > 1.0001 or v[1] + v[3] > 1.0001:
        return None
    return v


def logo_opted_in(config: dict | None) -> bool:
    """Explicit opt-in only: anything but boolean True is off (#76)."""
    if not isinstance(config, dict):
        return False
    section = config.get('experiments') if isinstance(config.get('experiments'), dict) else config
    return isinstance(section, dict) and section.get('third_party_logo_opt_in') is True


def problems(spec, config: dict | None = None, root: Path | None = None) -> list[str]:
    """Why this archetype spec cannot run (empty list = it can).

    `spec` is a dict or a bare archetype name. `config` is the channel config
    (or its `experiments` section); when omitted, the live config is read, so
    the logo gate cannot be bypassed by forgetting to pass it. `root`, when
    given, is where `logo_file`/`face_file` must exist.
    """
    if isinstance(spec, str):
        spec = {'archetype': spec}
    if not isinstance(spec, dict):
        return ['archetype spec must be a name or an object']
    name = spec.get('archetype') or 'control_generic'
    if name not in ARCHETYPES:
        return [f'unknown thumbnail archetype {name!r} (known: {sorted(ARCHETYPES)})']
    base = ARCHETYPES[name]
    out = []
    if spec.get('layout', base['layout']) not in LAYOUTS:
        out.append(f'layout must be one of {LAYOUTS}')
    if spec.get('composition', base['composition']) not in COMPOSITIONS:
        out.append(f'composition must be one of {COMPOSITIONS}')
    colour = spec.get('colour', base['colour'])
    if colour not in COLOURS and colour not in BRAND_PALETTES:
        out.append(f'colour must be one of {sorted(COLOURS) + list(BRAND_PALETTES)}')
    if spec.get('accent') and not HEX.match(str(spec['accent'])):
        out.append('accent must be #RRGGBB')
    for key in base['required']:
        if not str(spec.get(key) or '').strip():
            out.append(f'{name} needs {key}')
    if name == 'face_emotion' and spec.get('emotion') not in EMOTIONS:
        out.append(f'emotion must be one of {EMOTIONS}')
    if name == 'big_number_hero' and spec.get('number') and not re.search(r'\d', str(spec['number'])):
        out.append('big_number_hero number must contain a digit')
    if name == 'versus_split' and spec.get('versus'):
        sides = [x.strip() for x in str(spec['versus']).split('|')]
        if len(sides) != 2 or not all(sides):
            out.append('versus_split versus must be "LEFT|RIGHT"')
    if name == 'paradox_hero' and spec.get('paradox'):
        sides = [x.strip() for x in str(spec['paradox']).split('|')]
        if len(sides) != 2 or not all(sides):
            out.append('paradox_hero paradox must be "WORD|WORD"')
    if spec.get('region') not in (None, '') and region(spec['region']) is None:
        out.append('region must be "x,y,w,h", fractions of the image between 0 and 1')
    for key, exts in (('logo_file', LOGO_EXTENSIONS), ('face_file', FACE_EXTENSIONS), ('photo_file', FACE_EXTENSIONS)):
        value = spec.get(key)
        if value:
            if Path(str(value)).suffix.lower() not in exts:
                out.append(f'{key} must be one of {exts}')
            elif root is not None and not (Path(root) / str(value)).exists() and not Path(str(value)).exists():
                out.append(f'{key} {value!r} does not exist: without the file the archetype does not run')
    if base.get('uses_third_party_logo'):
        if config is None:
            from .util import config as live_config
            config = live_config()
        if not logo_opted_in(config):
            out.append('cited_company_logo is off: set experiments.third_party_logo_opt_in to true '
                       'in config/channel.json only after accepting the trademark risk (#76); '
                       'brand_name_text (#79) is the lower-risk alternative')
    return out


def normalize(spec, config: dict | None = None, root: Path | None = None) -> dict:
    """The validated spec with taxonomy defaults filled in (raises SystemExit)."""
    if isinstance(spec, str):
        spec = {'archetype': spec}
    spec = dict(spec or {})
    bad = problems(spec, config, root)
    if bad:
        raise SystemExit('Thumbnail archetype: ' + '; '.join(bad))
    name = spec.get('archetype') or 'control_generic'
    base = ARCHETYPES[name]
    out = {'archetype': name, 'layout': spec.get('layout', base['layout']),
           'colour': spec.get('colour', base['colour']),
           'composition': spec.get('composition', base['composition']),
           'issue': base['issue']}
    for key in PARAMS:
        if spec.get(key) not in (None, ''):
            out[key] = str(spec[key])
    if spec.get('accent'):
        out['accent'] = str(spec['accent'])
    return out


def _best(on: str, *choices: str) -> str:
    """The choice that reads best on `on`."""
    return max(choices, key=lambda c: contrast(c, on))


def brand_palette(name: str, brand: dict | None = None) -> dict:
    """A thumbnail palette made from the channel's colours: `brand_dark` (its background), `brand_primary`
    (its main colour) or `brand_accent` (its accent) as the background; words in whichever of its ink or
    background reads best there; the boxed word in its highlight (or the colour that contrasts most)."""
    if brand is None:
        from .util import cfg
        brand = cfg('brand.colors') or {}
    c = {**DEFAULT_BRAND, **{k: v for k, v in (brand or {}).items() if isinstance(v, str) and HEX.match(v)}}
    dark, ink = c['background'], c['ink']
    bg, bg2 = {'brand_dark': (dark, c['surface']), 'brand_primary': (c['primary'], c['surface']),
               'brand_accent': (c['accent'], c['primary'])}[name]
    text = _best(bg, ink, dark)
    box = _best(bg, c['highlight'], dark, ink) if name != 'brand_dark' else c['highlight']
    if contrast(box, bg) < 1.6:
        box = _best(bg, dark, ink)
    return {'background': bg, 'background2': bg2, 'accent': c['primary'] if name != 'brand_primary' else c['highlight'],
            'text': text, 'highlight': c['highlight'], 'box': box, 'box_text': _best(box, dark, ink),
            'stroke': dark if text == ink else ink, 'brand': True}


def palette(spec: dict, brand: dict | None = None) -> dict:
    """Resolved colours for a normalized spec (accent override wins)."""
    name = spec.get('colour', 'channel_dark')
    colours = brand_palette(name, brand) if name in BRAND_PALETTES else dict(COLOURS[name])
    if spec.get('accent'):
        colours['accent'] = spec['accent']
    colours.setdefault('background2', colours['background'])
    colours.setdefault('box', colours['highlight'])
    colours.setdefault('box_text', colours['background'])
    colours.setdefault('stroke', '#020617' if luminance(colours['text']) > .5 else '#ffffff')
    return colours


def luminance(hex_colour: str) -> float:
    """WCAG relative luminance of #RRGGBB."""
    rgb = [int(hex_colour.lstrip('#')[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    r, g, b = [c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4 for c in rgb]
    return .2126 * r + .7152 * g + .0722 * b


def contrast(a: str, b: str) -> float:
    """WCAG contrast ratio between two colours (1 to 21)."""
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + .05) / (lb + .05)
