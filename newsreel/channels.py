"""Several channels in one app (#8) and channel templates to import and export (#14 of the 16/12 plan).

A channel other than the default lives in channels/<name>/ (its channel.json, brand/, episodes/, data/), see
util.use_channel. The app remembers which channel is open; every job it starts inherits NEWSREEL_CHANNEL.

A template is one .zip: template.json (the channel's settings without its accounts) plus its logo, its own music and,
only when asked, its voice reference. Importing makes a new channel from it, or replaces the open channel's settings
(with a backup first).
"""
from __future__ import annotations

import copy
import io
import json
import re
import zipfile
from pathlib import Path

from . import util
from .util import ROOT

KEEP_OUT = ('platforms', 'accounts', 'distribution')  # tied to the owner's accounts, never in a template
FORMAT = 1


def slug(name: str) -> str:
    import unicodedata
    plain = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode()
    s = re.sub(r'[^a-z0-9]+', '-', plain.lower()).strip('-')[:40]
    return s or 'channel'


def label(name) -> str:
    """A channel's display name: channel.name in its settings, or its folder name."""
    path = util.channels_dir() / name / 'channel.json' if name else ROOT / 'config' / 'channel.json'
    try:
        return util.read(path).get('channel', {}).get('name') or (name or 'default')
    except (OSError, ValueError):
        return name or 'default'


def all_channels() -> list[dict]:
    return [{**c, 'label': label(c['name'])} for c in util.list_channels() if c['exists']]


def use(name):
    """Opens channel `name` (None = the default one) in this process and in every job it starts."""
    import os
    util.use_channel(name)
    if util.CHANNEL:
        os.environ['NEWSREEL_CHANNEL'] = util.CHANNEL
    else:
        os.environ.pop('NEWSREEL_CHANNEL', None)
    return util.CHANNEL


def create(display_name: str, settings: dict | None = None) -> str:
    """A new channel folder with its settings (validated), named after `display_name`."""
    from . import config_model as cm
    name = slug(display_name); base = name; n = 2
    while (util.channels_dir() / name).exists():
        name = f'{base}-{n}'; n += 1
    data = util._merge(copy.deepcopy(settings or {}), {'channel': {'name': display_name.strip()}})
    problems = cm.validate(cm.merged(data))
    if problems:
        raise SystemExit('The settings of the new channel do not hold: ' + '; '.join(problems[:5]))
    folder = util.channels_dir() / name; folder.mkdir(parents=True)
    util.write(folder / 'channel.json', cm.user_delta(cm.merged(data)))
    return name


def _brand_files(cfg: dict, voice: bool) -> dict[str, Path]:
    """The files a template carries: {name in the zip: file}."""
    out = {}
    logo = (cfg.get('brand') or {}).get('logo')
    if logo and util.project_path(logo).exists():
        out['brand/logo' + util.project_path(logo).suffix] = util.project_path(logo)
    music = (cfg.get('brand') or {}).get('music')
    if music and util.project_path(music).exists() and not re.fullmatch(r'brand/music/[a-z]+\.wav', music):
        out['brand/music/' + util.project_path(music).name] = util.project_path(music)  # newsreel's own beds are made again
    ref = (cfg.get('voice') or {}).get('reference_wav')
    if voice and ref and util.project_path(ref).exists():
        out['brand/voice/reference.wav'] = util.project_path(ref)
    return out


def export(path: Path, voice: bool = False) -> dict:
    """Writes the open channel as a template .zip."""
    from . import config_model as cm
    user = copy.deepcopy(cm.user())
    for k in KEEP_OUT:
        user.pop(k, None)
    files = _brand_files(cm.merged(), voice)
    for key, (sect, field) in {'brand/logo': ('brand', 'logo'), 'brand/music/': ('brand', 'music'),
                               'brand/voice/reference.wav': ('voice', 'reference_wav')}.items():
        hit = next((z for z in files if z.startswith(key)), None)
        if hit:
            user.setdefault(sect, {})[field] = hit  # relative to the channel's folder: fixed on import
        elif sect == 'voice' and field in (user.get(sect) or {}):
            user[sect].pop(field)
    meta = {'newsreel_template': FORMAT, 'name': util.config().get('channel', {}).get('name') or '', 'settings': user,
            'files': sorted(files)}
    path = Path(path)
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('template.json', json.dumps(meta, ensure_ascii=False, indent=2))
        for name, src in files.items():
            z.write(src, name)
    return {'file': str(path), 'files': len(files) + 1}


def read_template(path: Path) -> dict:
    with zipfile.ZipFile(path) as z:
        try:
            meta = json.loads(z.read('template.json').decode('utf-8'))
        except KeyError:
            raise SystemExit('This file is not a newsreel template (no template.json).') from None
        if meta.get('newsreel_template') != FORMAT:
            raise SystemExit('This template was made by another version of newsreel.')
        meta['blobs'] = {n: z.read(n) for n in meta.get('files') or [] if n in z.namelist() and not n.startswith(('/', '..'))
                         and '..' not in Path(n).parts}
    return meta


def _place(meta: dict, brand: Path) -> dict:
    """Writes the template's files into `brand` and points its settings at them."""
    settings = copy.deepcopy(meta['settings'])
    for name, blob in meta['blobs'].items():
        dest = brand / Path(name).relative_to('brand'); dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(blob)
        rel = dest.relative_to(ROOT).as_posix()
        for sect, field in (('brand', 'logo'), ('brand', 'music'), ('voice', 'reference_wav')):
            if (settings.get(sect) or {}).get(field) == name:
                settings[sect][field] = rel
    return settings


def import_new(path: Path, display_name: str | None = None) -> str:
    """A new channel from a template; returns its folder name (it is not opened)."""
    meta = read_template(path)
    name = create(display_name or meta.get('name') or Path(path).stem, {k: v for k, v in meta['settings'].items()})
    settings = _place(meta, util.channels_dir() / name / 'brand')
    from . import config_model as cm
    util.write(util.channels_dir() / name / 'channel.json',
               cm.user_delta(cm.merged(util._merge(settings, {'channel': {'name': display_name or meta.get('name') or name}}))))
    return name


def import_here(path: Path) -> dict:
    """Replaces the open channel's settings with the template's (a backup is kept; accounts stay)."""
    from . import config_model as cm
    meta = read_template(path)
    settings = _place(meta, util.brand_dir())
    keep = {k: v for k, v in cm.user().items() if k in KEEP_OUT}
    return cm.save({**settings, **keep}, replace=tuple(k for k in settings if k not in KEEP_OUT))


def to_bytes(meta: dict) -> bytes:  # for tests
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('template.json', json.dumps({k: v for k, v in meta.items() if k != 'blobs'}))
        for n, b in (meta.get('blobs') or {}).items():
            z.writestr(n, b)
    return buf.getvalue()
