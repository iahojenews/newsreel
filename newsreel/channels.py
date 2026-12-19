"""Several channels in one app (#8) and channel templates to import and export (#14 of the 16/12 plan).

A channel other than the default lives in channels/<name>/ (its channel.json, brand/, episodes/, data/), see
util.use_channel. The app remembers which channel is open; every job it starts inherits NEWSREEL_CHANNEL.

A template is one .zip: template.json (the channel's look, voice and editorial settings, see SHARED) plus its logo, its own music and,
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

KEEP_OUT = ('platforms', 'accounts', 'distribution')  # tied to the owner's accounts: a new channel copied from this one starts without them
FORMAT = 1
# What a template carries, both ways: how the channel looks, sounds and writes, never where it sends things, which
# model or server it uses, its paths, its keys or how much it reviews before publishing. A section not listed here
# stays with the person who has it (a new section is private until it is listed).
SHARED = {
    'channel': ('name', 'handle', 'promise', 'language', 'timezone', 'audience'),
    'host': None, 'brand': None, 'editorial': None, 'sources': None, 'shorts': None, 'video': None, 'series': None,
    'presentation': None, 'suggest': None,
    'content': ('type', 'template', 'pipeline', 'longform'),
    'voice': ('engine', 'model', 'reference_wav', 'speed', 'cfg', 'steps', 'pause_ms', 'pronunciations'),
    'schedule': ('produce_at', 'publish_episode_at', 'publish_shorts_at', 'weekly_edition_day', 'days',
                 'produce_mode', 'hours_before', 'batch_ahead'),
}
FILE_FIELDS = (('brand', 'logo'), ('brand', 'music'), ('voice', 'reference_wav'))
OWN_MUSIC = re.compile(r'brand/music/[a-z]+\.wav')  # newsreel's own beds, made again on the other computer


def shareable(settings: dict) -> dict:
    """Only the sections and fields in SHARED, whatever else the settings or the template hold."""
    out = {}
    for sect, fields in SHARED.items():
        if sect not in (settings or {}):
            continue
        v = settings[sect]
        if fields is None or not isinstance(v, dict):
            out[sect] = copy.deepcopy(v) if fields is None else None
        else:
            out[sect] = {k: copy.deepcopy(v[k]) for k in fields if k in v}
    return {k: v for k, v in out.items() if v is not None}


def summary(meta: dict) -> list[str]:
    """What importing this template changes, one line per section, for the confirmation question."""
    settings = shareable(meta.get('settings') or {})
    lines = [f"{sect}: {', '.join(sorted(v)) if isinstance(v, dict) else 'replaced'}" for sect, v in sorted(settings.items())]
    if meta.get('files'):
        lines.append('files: ' + ', '.join(n for n in meta['blobs']))
    return lines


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
    user = shareable(cm.user())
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
    """Writes the template's files into `brand` and points its settings at them. A file field may only name a file
    the template carries (or one of newsreel's own beds): never a path on this computer."""
    settings = shareable(meta['settings'])
    placed = {}
    for name, blob in meta['blobs'].items():
        if not name.startswith('brand/'):
            continue
        dest = brand / Path(name).relative_to('brand'); dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(blob)
        placed[name] = dest.relative_to(ROOT).as_posix()
    for sect, field in FILE_FIELDS:
        value = (settings.get(sect) or {}).get(field)
        if not value:
            continue
        if value in placed:
            settings[sect][field] = placed[value]
        elif not (sect, field) == ('brand', 'music') or not OWN_MUSIC.fullmatch(str(value)):
            settings[sect][field] = ''
    return settings


def _place_nothing(meta: dict) -> dict:
    """The template's settings before its files are written: file fields empty, so validation never reads a path."""
    settings = shareable(meta['settings'])
    for sect, field in FILE_FIELDS:
        if (settings.get(sect) or {}).get(field):
            settings[sect][field] = ''
    return settings


def import_new(path: Path, display_name: str | None = None) -> str:
    """A new channel from a template; returns its folder name (it is not opened)."""
    meta = read_template(path)
    name = create(display_name or meta.get('name') or Path(path).stem, _place_nothing(meta))
    settings = _place(meta, util.channels_dir() / name / 'brand')
    from . import config_model as cm
    util.write(util.channels_dir() / name / 'channel.json',
               cm.user_delta(cm.merged(util._merge(settings, {'channel': {'name': display_name or meta.get('name') or name}}))))
    return name


def import_here(path: Path) -> dict:
    """Replaces the open channel's look, voice and editorial settings with the template's (a backup is kept). Its
    accounts, notices, models, paths, keys and review settings stay as they are (see SHARED)."""
    from . import config_model as cm
    meta = read_template(path)
    settings = _place(meta, util.brand_dir())
    current = cm.user()
    for sect, fields in SHARED.items():  # a shared section keeps this channel's own fields that are not shared
        if fields and isinstance(current.get(sect), dict) and sect in settings:
            settings[sect] = {**{k: v for k, v in current[sect].items() if k not in fields}, **settings[sect]}
    return cm.save(settings, replace=tuple(settings))


def to_bytes(meta: dict) -> bytes:  # for tests
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('template.json', json.dumps({k: v for k, v in meta.items() if k != 'blobs'}))
        for n, b in (meta.get('blobs') or {}).items():
            z.writestr(n, b)
    return buf.getvalue()
