"""`newsreel serve`: the local web UI (FastAPI + Jinja2 + HTMX, ADR-001), in the optional `ui` extra.

Security model (docs/ui-security.md):
- binds to 127.0.0.1 unless `--host` names another address on purpose (then it warns);
- a new random token on every start; the printed URL carries it once, after which it lives in an
  HttpOnly, SameSite=Strict cookie; every request without it gets 401;
- the Host header must be one of the addresses the server was started for (stops DNS rebinding);
- every request that changes something is a POST whose Origin (or Referer) must be this server;
- GET never changes anything; secrets are never read into a page or a response;
- nothing here publishes: actions come from an allowlist of local commands (doctor, validate, demo...).

Pages: Overview, Episodes, Channel, Brand (+ preview), Voice (+ preview), Schedule, Sources, Model,
Publishing (read-only), Learning (read-only), Tools, Backups.
"""
from __future__ import annotations

import contextvars
import hashlib
import functools
import hmac
import html
import ipaddress
import json
import re
import secrets
import shutil
import signal
import subprocess
import os
import sys
import threading
import time
import urllib.parse
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import config_model as cm
from . import desktop, util
from .util import ENGINE, ROOT, cfg, data_dir, episodes_dir, read

UI = Path(__file__).resolve().parent / 'ui'
LOOPBACK = ('127.0.0.1', 'localhost', '::1')
COOKIE = 'nr_ui'
ENGINE_BIN = ENGINE / 'node_modules/hyperframes/bin/hyperframes.mjs'
MEDIA_EXT = {'.mp4', '.webm', '.mp3', '.m4a', '.wav', '.png', '.jpg', '.jpeg', '.webp', '.srt', '.vtt', '.txt', '.md', '.csv', '.json'}
TEXT_EXT = {'.srt', '.vtt', '.txt', '.md', '.csv', '.json'}

# name -> (argv after "python -m newsreel" | None for tests, needs a unit, label). Nothing here publishes.
ACTIONS = {
    'doctor': (['doctor'], False, 'Check installation and configuration'),
    'env': (['env'], False, 'Show the environment'),
    'config-check': (['config-check'], False, 'Validate the configuration'),
    'demo': (['demo', '--draft'], False, 'Render the demo Short (draft)'),
    'demo-full': (['demo'], False, 'Render the demo Short (final quality)'),
    'preview-brand': (['preview-brand'], False, 'Brand preview on the demo episode'),
    'preview-voice': (['preview-voice'], False, 'One-sentence voice sample'),
    'validate': (['validate', '{unit}', '--release'], True, 'validate --release'),
    'master-check': (['master-check', '{unit}'], True, 'master-check'),
    'references': (['references', '{unit}'], True, 'check sources'),
    'queue-dry-run': (['queue-run', '--dry-run'], False, 'Publishing queue: dry run (publishes nothing)'),
    'metrics-due': (['metrics-due'], False, 'Metric readings due'),
    'thumbs-pending': (['thumbs-pending'], False, 'Published thumbnails not recorded'),
    'secrets-status': (['secrets-status'], False, 'Token expiry (values never shown)'),
    'experiment-check': (['experiment-check'], False, 'Check experiments'),
    'golden-check': (['golden-check'], False, 'Is the golden set complete?'),
    'cost-report': (['cost-report'], False, 'Cost per episode'),
    'llm-check': (['llm-check'], False, 'Is the local model installed and pinned?'),
    'tests': (None, False, 'Run the test suite'),
    'install-engine': (['setup-install', 'engine'], False, 'Install the video engine (Node, HyperFrames, Chrome)'),
    'install-fonts': (['setup-install', 'fonts'], False, 'Download the free fonts'),
    'install-voice': (['setup-install', 'voice'], False, 'Install the voice (VoxCPM2, ~8 GB)'),
    'install-voice-cuda': (['setup-install', 'voice', '--cuda'], False, 'Install the voice with NVIDIA CUDA'),
    'install-captions': (['setup-install', 'captions'], False, 'Install captions and the voice check (Whisper)'),
    'ollama-pull': (['setup-install', 'ollama-model', '--model', '{model}'], False, 'Download a local LLM (Ollama)'),
    'install-ollama': (['setup-install', 'ollama'], False, 'Install Ollama (runs local models)'),
    'local-ai': (['setup-install', 'local', '--model', '{model}'], False, 'Install Ollama and download the model'),
}
SECRET_FIELDS = ('access_token', 'page_token', 'app_password', 'refresh_token')
LANGS = {'en': 'English', 'pt-BR': 'Português (Brasil)'}
LANG_COOKIE = 'nr_lang'
_LANG: contextvars.ContextVar[str] = contextvars.ContextVar('lang', default='en')


@functools.lru_cache(maxsize=None)
def messages(lang: str) -> dict:
    """English text -> translation. English is the source, so a missing entry shows the English text."""
    f = UI / 'i18n' / f'{lang}.json'
    return json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}


def t(text: str, **kw) -> str:
    out = messages(_LANG.get()).get(text, text) if _LANG.get() != 'en' else text
    for k, v in kw.items():
        out = out.replace('{' + k + '}', str(v))
    return out


def pick_lang(cookie: str | None, accept: str | None) -> str:
    if cookie in LANGS:
        return cookie
    for part in (accept or '').split(','):
        code = part.split(';')[0].strip()
        if code.lower().startswith('pt'):
            return 'pt-BR'
        if code.lower().startswith('en'):
            return 'en'
    return 'en'


JOBS: dict[str, dict] = {}
_LOCK = threading.Lock()

CHANNEL_FIELDS = ('name', 'handle', 'promise', 'language', 'timezone', 'audience')
FONT_FIELDS = ('display', 'body')
VOICE_FIELDS = (('speed', float), ('cfg', float), ('steps', int), ('pause_ms', int))


# ------------------------------------------------------------------ data
def rel(p: Path):
    try:
        return Path(p).resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return None


def media_path(relpath: str):
    """A file the UI may show: under episodes/, data/ or examples/, of a known type. Never config/ or tokens."""
    if not relpath:
        return None
    p = (ROOT / urllib.parse.unquote(relpath)).resolve()
    allowed = [episodes_dir().resolve(), data_dir().resolve(), (ROOT / 'examples').resolve(),
               (ROOT / 'brand' / 'voice').resolve()]  # the owner's own voice recordings, to play them back
    if not any(p == a or a in p.parents for a in allowed) or not p.is_file() or p.suffix.lower() not in MEDIA_EXT:
        return None
    return p


def environment():
    try:
        from . import env
        return env.describe()
    except ImportError:  # pragma: no cover - older checkouts
        return {'environment': str(cfg('environment') or 'production')}


def _unit(f: Path, kind: str):
    d = read(f); folder = f.parent
    outs = {k: rel(folder / v) for k, v in (d.get('outputs') or {}).items() if isinstance(v, str) and (folder / v).exists()}
    deliv = folder / 'deliverables' if kind == 'episode' else folder
    thumb = outs.get('thumbnail') or outs.get('cover') or next((rel(x) for x in sorted(deliv.glob('*-thumb-A.png'))), None)
    audio = folder / 'audio' / 'final.wav'
    published = (d.get('youtube') or {}).get('video_id') or (d.get('tiktok') or {}).get('publish_id') or (d.get('tiktok') or {}).get('url')
    ep_folder = folder if kind == 'episode' else folder.parent.parent
    return {'kind': kind, 'unit': rel(f), 'title': d.get('title'), 'status': d.get('status'), 'date': d.get('coverage_date'),
            'outputs': outs, 'youtube': (d.get('youtube') or {}).get('video_id'), 'tiktok': (d.get('tiktok') or {}).get('publish_id'),
            'pending': len(d.get('distribution_pending') or []), 'thumb': thumb, 'video': outs.get('video'),
            'audio': rel(audio) if audio.exists() else None, 'has_script': bool(d.get('script_turns')),
            'stories': len([x for x in d.get('stories') or [] if x.get('included', True)]), 'published': bool(published),
            'example': ep_folder.name.startswith('demo-'), 'summary': d.get('summary') or ''}


def unit_state(u: dict, prod: dict | None) -> str:
    """The plain-language state of a unit: in production, stopped, published, waiting for approval, ready or draft."""
    if prod and prod.get('unit') == u['unit']:
        if prod['job']['state'] == 'running':
            return 'In production'
        if prod['job']['state'] == 'failed':
            return 'Stopped'
        if prod['job']['state'] == 'cancelled':
            return 'Cancelled'
    if u.get('published'):
        return 'Published'
    if u.get('video'):
        return 'Waiting for approval' if cfg('schedule.approve_before_publishing') is not False else 'Ready'
    return 'Draft'


def units():
    root = episodes_dir(); rows = []
    for ep in sorted((p for p in root.iterdir() if p.is_dir()), reverse=True) if root.exists() else []:
        try:
            if (ep / 'episode.json').exists():
                rows.append(_unit(ep / 'episode.json', 'episode'))
            rows += [_unit(s, 'short') for s in sorted(ep.glob('shorts/*/short.json'))]
        except (OSError, ValueError, KeyError) as e:
            rows.append({'kind': 'error', 'unit': rel(ep), 'title': str(e), 'outputs': {}})
    return rows


def section(fn):
    try:
        return {'ok': True, 'data': fn()}
    except ImportError:
        return {'ok': False, 'error': 'not in this version'}
    except SystemExit as e:
        return {'ok': False, 'error': str(e)}
    except Exception as e:  # noqa: BLE001 - one broken section must not take the page down
        return {'ok': False, 'error': f'{type(e).__name__}: {e}'}


def learning():
    def q():
        from . import pubqueue; return pubqueue.status()

    def m():
        from . import metrics; return metrics.plan()

    def s():
        from . import vault; return vault.status()  # expiry and where, never values

    def g():
        from . import golden; return golden.report()

    def t():
        from . import thumbnails; return thumbnails.pending()

    def x():
        from . import experiments as ex
        reg = ex.registry()
        return [{k: e.get(k) for k in ('id', 'status', 'hypothesis', 'metric', 'window', 'decision')}
                for e in (ex.load(f.parent.name) for f in sorted(reg.glob('*/prereg.yaml')))] if reg.exists() else []
    return {'queue': section(q), 'metrics_due': section(m), 'secrets': section(s), 'golden': section(g),
            'thumbnails_pending': section(t), 'experiments': section(x)}


_ANSI = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|\x1b.')

def clean_output(text: str) -> str:
    """Terminal output as readable text: drop ANSI escapes, keep only the last
    carriage-return segment of each line (progress bars redraw in place), and
    show the last 40 lines newest first, so progress is visible without scrolling."""
    lines = []
    for raw in _ANSI.sub('', text or '').split('\n'):
        line = raw.split('\r')[-1].rstrip()
        if line.strip():
            lines.append(line)
    return '\n'.join(reversed(lines[-40:]))  # newest first: no scrolling to see progress


def pick_installed_model(rec):
    """The local model to use when the owner just downloaded one: the script
    recommendation if installed, else its installed alternatives, else the
    largest installed catalog model. None when nothing is installed."""
    installed = {m['tag'] for m in rec['models'] if m.get('installed')}
    if not installed:
        return None
    script = rec['tasks'].get('script') or {}
    for row in [script.get('best'), *(script.get('alternatives') or [])]:
        if row and row['tag'] in installed:
            return row['tag']
    return max((m for m in rec['models'] if m['tag'] in installed), key=lambda m: m['size_gb'])['tag']


def _jobs():
    return [{**j, 'output': clean_output(j['output'])}
            for j in all_jobs()]


def _secrets():
    from . import vault
    return vault.status()


def _writer_patch(writer: str):
    """The llm section for a writer choice of the welcome screen: (patch, error)."""
    if writer not in ('claude', 'local', 'hybrid') or writer == 'claude':
        return {'llm': {'provider': 'claude-code', 'mode': 'claude'}}, None
    from . import hardware, llm
    rec = hardware.recommend()
    local = pick_installed_model(rec) or (cfg('llm.local.model') or '')
    if not local:  # nothing downloaded yet: write the recommendation, the done screen offers the download
        best = (rec['tasks'].get('script') or {}).get('best')
        if not best:
            return None, t('This computer is too small for the local models in the catalog.')
        return {'llm': {'provider': 'openai-compatible' if writer == 'local' else 'claude-code', 'mode': writer,
                        'local': {'model': best['tag']}}}, None
    c = llm.check(llm.Spec('openai-compatible', model=local, base_url=cfg('llm.local.base_url')))
    if not c['ok']:
        return None, str(c.get('error') or c.get('note'))
    return {'llm': {'provider': 'openai-compatible' if writer == 'local' else 'claude-code', 'mode': writer,
                    'local': {'model': local, 'digest': (c.get('digest') or '')[:64] or None}}}, None


# Networks whose public handle is an @name; the welcome screen asks for each one (they often differ).
HANDLE_NETWORKS = (('youtube', 'YouTube'), ('tiktok', 'TikTok'), ('instagram', 'Instagram'), ('x', 'X'), ('threads', 'Threads'))
LANGUAGE_NAMES = {'en': 'English', 'en-US': 'English (US)', 'en-GB': 'English (UK)', 'pt-BR': 'Português (Brasil)',
                  'pt-PT': 'Português (Portugal)', 'es': 'Español', 'es-ES': 'Español (España)', 'fr': 'Français',
                  'de': 'Deutsch', 'it': 'Italiano', 'ja': '日本語'}
# IANA city names lose their accents; put them back for the ones people look for.
CITY_NAMES = {'Sao_Paulo': 'São Paulo', 'Belem': 'Belém', 'Maceio': 'Maceió', 'Cuiaba': 'Cuiabá', 'Araguaina': 'Araguaína',
              'Bogota': 'Bogotá', 'Asuncion': 'Asunción', 'Mexico_City': 'Ciudad de México', 'Montreal': 'Montréal'}


def language_options(codes):
    """(code, readable name) for the delivery-language select: names, not codes."""
    return [(c, LANGUAGE_NAMES.get(c, c)) for c in codes]


def timezone_options(zones, now=None):
    """(IANA id, 'City · Region (UTC−03:00)') for the time-zone select, in the order given."""
    from datetime import datetime, timezone as dt_tz
    from zoneinfo import ZoneInfo
    now = now or datetime.now(dt_tz.utc)
    out = []
    for z in zones:
        try:
            off = now.astimezone(ZoneInfo(z)).utcoffset()
        except Exception:  # noqa: BLE001
            out.append((z, z)); continue
        mins = int(off.total_seconds() // 60)
        sign = '+' if mins >= 0 else '−'
        utc = f'UTC{sign}{abs(mins) // 60:02d}:{abs(mins) % 60:02d}'
        if '/' not in z:
            out.append((z, f'{z} ({utc})')); continue
        region, city = z.split('/', 1)
        city = ' / '.join(CITY_NAMES.get(p, p.replace('_', ' ')) for p in city.split('/'))
        out.append((z, f'{city} · {region} ({utc})'))
    return out


def logo_svg(data: bytes) -> bytes:
    """An uploaded logo as SVG bytes: SVG as it is, PNG wrapped in an SVG of the same size. Max 2 MB."""
    import base64
    import struct
    if len(data) > 2 * 1024 * 1024:
        raise ValueError(t('The logo must be under 2 MB.'))
    head = data[:512].lstrip()
    if head.startswith(b'<?xml') or head.startswith(b'<svg') or b'<svg' in data[:2048]:
        return data
    if data[:8] == b'\x89PNG\r\n\x1a\n' and data[12:16] == b'IHDR':
        w, h = struct.unpack('>II', data[16:24])
        b64 = base64.b64encode(data).decode('ascii')
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
                f'<image width="{w}" height="{h}" href="data:image/png;base64,{b64}"/></svg>').encode('ascii')
    raise ValueError(t('Choose an SVG or PNG file.'))


WEEKDAY_LABELS = (('monday', 'Monday'), ('tuesday', 'Tuesday'), ('wednesday', 'Wednesday'), ('thursday', 'Thursday'),
                  ('friday', 'Friday'), ('saturday', 'Saturday'), ('sunday', 'Sunday'))


def _hv_ctx(draft: dict, have_config: bool) -> dict:
    """Host, voice and schedule answers to start from: the draft, else the saved config, else suggestions."""
    from . import previews
    pt = _LANG.get() == 'pt-BR'
    saved = (lambda k: cfg(k)) if have_config else (lambda k: None)
    example_host = {'role': 'narrator (never an expert)', 'tone': 'friendly, clear, light, no jokes'}
    role = saved('host.role'); tone = saved('host.tone')
    hv = {'host_name': draft.get('host_name', (saved('host.name') or '') if saved('host.name') != 'Narrator' else ''),
          'host_role': draft.get('host_role') or (role if role and role != example_host['role'] else
                                                   ('narrador(a), nunca especialista' if pt else example_host['role'])),
          'host_tone': draft.get('host_tone') or (tone if tone and tone != example_host['tone'] else
                                                   ('amigável, claro, leve, sem piadas' if pt else example_host['tone'])),
          'voice_mode': draft.get('voice_mode') or ('mine' if have_config and saved('voice.reference_wav') else 'model'),
          'voice_speed': draft.get('voice_speed') or str(saved('voice.speed') or 1.0),
          'produce_at': draft.get('produce_at') or cfg('schedule.produce_at') or '23:00',
          'minutes': int(draft.get('minutes') or _minutes_now()),
          'publish_episode_at': draft.get('publish_episode_at') or cfg('schedule.publish_episode_at') or '06:00',
          'weekly_edition_day': draft.get('weekly_edition_day') or cfg('schedule.weekly_edition_day') or 'sunday',
          'produce_mode': draft.get('produce_mode') or (cfg('schedule.produce_mode') if have_config else 'before') or 'before',
          'hours_before': draft.get('hours_before') or cfg('schedule.hours_before') or 4,
          'batch_ahead': draft.get('batch_ahead') or cfg('schedule.batch_ahead') or 3,
          'days': ([d for d, _l in WEEKDAY_LABELS if draft.get(f'day_{d}')] if 'days_shown' in draft else cfg('schedule.days') or [d for d, _l in WEEKDAY_LABELS]),
          'approve': (bool(draft.get('approve')) if 'days_shown' in draft else cfg('schedule.approve_before_publishing') is not False)}
    if any(k.startswith('short_') for k in draft) or 'shorts_none' in draft:
        hv['shorts'] = [f'{k[6:8]}:{k[8:10]}' for k in draft if re.fullmatch(r'short_\d{4}', k)]
    else:
        hv['shorts'] = cfg('schedule.publish_shorts_at') or []
    tones = (['amigável', 'claro', 'direto', 'leve', 'animado', 'sério', 'sem piadas', 'curioso'] if pt else
             ['friendly', 'clear', 'direct', 'light', 'upbeat', 'serious', 'no jokes', 'curious'])
    from . import voice_samples
    return {'hv': hv, 'tones': tones, 'weekdays': WEEKDAY_LABELS, 'has_ref': (ROOT / 'brand' / 'voice' / 'reference.wav').exists(),
            'takes': voice_samples.state(), 'vjob': _voice_build_job(),
            'voice_ready': bool(previews.voice_model().get('available'))}


def _brand_ctx(draft: dict, have_config: bool) -> dict:
    """What the visual-identity step starts from: the draft, else the saved brand, else the defaults."""
    from . import onboard
    saved = (cfg('brand.colors') or {}) if have_config else {}
    palette = draft.get('palette') or next((k for k, (_l, cols) in onboard.PALETTES.items()
                                             if saved and all(saved.get(c, '').upper() == v.upper() for c, v in cols.items())), 'night')
    custom = {k: draft[f'color_{k}'] for k in ('primary', 'accent', 'background') if draft.get(f'color_{k}')}
    fam = (cfg('brand.fonts.display'), cfg('brand.fonts.body')) if have_config else (None, None)
    fonts = draft.get('fonts') or next((p[0] for p in onboard.FONT_PAIRS if (p[2], p[3]) == fam), 'modern')
    logo = ROOT / 'brand' / 'logo.svg'
    return {'palettes': onboard.PALETTES, 'palette': palette, 'custom_colors': custom, 'font_pairs': onboard.FONT_PAIRS,
            'fonts': fonts, 'logo': int(logo.stat().st_mtime) if logo.exists() else None}


def _host_voice_schedule_patch(f: dict) -> dict:
    """host, voice and schedule from the welcome answers (blank answers keep the defaults)."""
    host = {k: (f.get(f'host_{k}') or '').strip() for k in ('name', 'role', 'tone')}
    try:
        speed = min(1.5, max(0.7, float(f.get('voice_speed') or 1.0)))
    except ValueError:
        speed = 1.0
    ref = ROOT / 'brand' / 'voice' / 'reference.wav'
    mine = f.get('voice_mode') == 'mine' and ref.exists()
    out = {'host': {k: v for k, v in host.items() if v},
           'voice': {'speed': round(speed, 2), 'reference_wav': 'brand/voice/reference.wav' if mine else ''}}
    sched = {k: (f.get(k) or '').strip() for k in ('produce_at', 'publish_episode_at', 'weekly_edition_day', 'produce_mode')}
    for k in ('hours_before', 'batch_ahead'):
        if (f.get(k) or '').strip().isdigit():
            sched[k] = int(f[k])
    if 'days_shown' in f:
        sched['days'] = [d for d, _l in WEEKDAY_LABELS if f.get(f'day_{d}')]
        sched['approve_before_publishing'] = bool(f.get('approve'))
    shorts = sorted(f'{k[6:8]}:{k[8:10]}' for k in f if re.fullmatch(r'short_\d{4}', k) and f.get(k))
    sched = {k: v for k, v in sched.items() if v}
    if any(k.startswith('short_') for k in f) or 'shorts_none' in f:
        sched['publish_shorts_at'] = shorts
    if sched:
        out['schedule'] = sched
    out.update(_minutes_patch(f))
    return out


def _minutes_patch(f: dict) -> dict:
    """The episode length the owner chose: content.pipeline.minutes, the script's target (content.target_words)."""
    m = (f.get('minutes') or '').strip()
    return {'content': {'pipeline': {'minutes': [int(m), int(m)]}}} if m.isdigit() and 1 <= int(m) <= 60 else {}


def _minutes_now() -> int:
    from .content import target_minutes
    return round(target_minutes())


def _brand_patch(f: dict) -> dict:
    """brand.colors, brand.fonts and brand.logo from the visual-identity answers."""
    from . import onboard
    label_colors = onboard.PALETTES.get(f.get('palette') or '') or onboard.PALETTES['night']
    colors = dict(label_colors[1])
    for k in ('primary', 'accent', 'background'):
        v = (f.get(f'color_{k}') or '').strip()
        if re.fullmatch(r'#[0-9a-fA-F]{6}', v):
            colors[k] = v.upper()
    pair = next((p for p in onboard.FONT_PAIRS if p[0] == f.get('fonts')), onboard.FONT_PAIRS[0])
    out = {'colors': colors, 'fonts': {'display': pair[2], 'body': pair[3]}}
    if (ROOT / 'brand' / 'logo.svg').exists():
        out['logo'] = 'brand/logo.svg'
    return out


def _channel_ctx() -> dict:
    """What the channel form (Channel page and Setup wizard) starts from: readable languages and time zones."""
    c = cfg('channel') or {}
    codes = list(dict.fromkeys([*_delivery_languages(), *([c['language']] if c.get('language') else [])]))
    return {'c': c, 'minutes': _minutes_now(), 'host': cfg('host') or {}, 'languages': language_options(codes),
            'timezones': timezone_options(timezones(c.get('timezone')))}


def channel_form_patch(f: dict) -> dict:
    return {'channel': {k: f.get(k, '').strip() for k in CHANNEL_FIELDS},
            'host': {k: f.get(f'host_{k}', '').strip() for k in ('name', 'role', 'tone')}, **_minutes_patch(f)}


def _schedule_ctx() -> dict:
    tz = cfg('channel.timezone')
    return {**_hv_ctx({}, True), 'summary': schedule_summary(), 'tz': timezone_options([tz])[0][1] if tz else None}


def schedule_form_patch(f: dict) -> dict:
    """schedule from the Schedule page and the Setup wizard: the same fields and rules as the welcome screen."""
    return {'schedule': _host_voice_schedule_patch(f).get('schedule', {})}


def brand_form_patch(f: dict) -> dict:
    """brand from the Brand page (and the Setup wizard): a palette or font pair picked there wins; otherwise the
    colors and font families typed one by one are kept."""
    from . import onboard
    colors = {k[6:]: v.strip() for k, v in f.items() if k.startswith('color_') and re.fullmatch(r'#[0-9a-fA-F]{6}', v.strip())}
    if f.get('palette') in onboard.PALETTES and f.get('palette') != f.get('palette_was'):
        colors = dict(onboard.PALETTES[f['palette']][1])
    fonts = {k: f.get(f'font_{k}', '').strip() for k in FONT_FIELDS}
    pair = next((p for p in onboard.FONT_PAIRS if p[0] == f.get('fonts')), None)
    if pair and f.get('fonts') != f.get('fonts_was'):
        fonts = {'display': pair[2], 'body': pair[3]}
    return {'colors': colors, 'fonts': {k: v for k, v in fonts.items() if v}}


def schedule_summary() -> str:
    """The saved schedule in one plain sentence, like the welcome screen shows it."""
    days = cfg('schedule.days') or [d for d, _l in WEEKDAY_LABELS]
    short = [t(label)[:3] for d, label in WEEKDAY_LABELS if d in days]
    when = (t('Every day') if len(days) == 7 else t('Mon to Fri') if set(days) == set(d for d, _l in WEEKDAY_LABELS[:5])
            else ', '.join(short) or t('No episode day chosen yet.'))
    pub = cfg('schedule.publish_episode_at') or '06:00'
    approval = t(', after your approval') if cfg('schedule.approve_before_publishing') is not False else ''
    if cfg('schedule.produce_mode') == 'batch':
        return t('{days}: published at {pub}, with {n} episodes made ahead{approval}.', days=when, pub=pub,
                 n=cfg('schedule.batch_ahead') or 3, approval=approval)
    return t('{days}: made at {make}, published at {pub}{approval}.', days=when, make=cfg('schedule.produce_at') or '--:--',
             pub=pub, approval=approval)


def is_news_channel() -> bool:
    return (cfg('content.type') or 'news-episode') == 'news-episode'


def first_episode_cmd(writer: str, topic: str | None = None):
    """What "Start production" runs, never publishing: with Claude as the writer, Claude Code producing the next
    edition; otherwise `newsreel make` (local research, local script, voice, scenes and render)."""
    if writer == 'claude':
        return [sys.executable, '-m', 'newsreel.claude_run', *(['--topic', topic] if topic else [])]
    return [sys.executable, '-W', 'ignore', '-m', 'newsreel', 'make', *(['--topic', topic] if topic else [])]  # no library warnings in the log


PRODUCTION_STAGES = (('research', 'Research'), ('script', 'Script'), ('voice', 'Voice'), ('render', 'Render'))
_STAGE_HINTS = (('render', re.compile(r'\b(render|build|snapshot|thumbs)\b', re.I)),
                ('voice', re.compile(r'\b(tts|voice-check|captions|produce)\b', re.I)),
                ('script', re.compile(r'\b(script_turns|check-speech|check-voice-text|check-depth|draft|dossier)\b', re.I)))


def _voice_build_job():
    return next((j for j in _jobs() if j['action'] == 'voice-build'), None)


def production_state():
    """The newest production run: its job, the stage it is in (from data/production.json, or guessed from the log
    when Claude Code runs it), the step and the edition it works on."""
    job = next((j for j in _jobs() if j['action'] == 'first-episode'), None)
    if not job:
        return None
    f = data_dir() / 'production.json'
    p = read(f) if f.exists() else {}
    if p and p.get('started', 0) + 5 < job['started']:
        p = {}  # left by an older run
    stage, step, detail = p.get('stage'), p.get('step'), p.get('detail')
    if not stage:
        stage = 'research'
        for name, rx in _STAGE_HINTS:
            if rx.search(job['output'] or ''):
                stage = name; break
        step = (job['output'] or '').strip().split('\n', 1)[0][:160]
    keys = [k for k, _l in PRODUCTION_STAGES]
    at = keys.index(stage) if stage in keys else 0
    done = job['state'] == 'done'
    return {'job': job, 'stage': stage, 'step': step, 'detail': detail, 'unit': rel(Path(p['unit'])) if p.get('unit') else None,
            'stages': [{'key': k, 'label': lbl, 'state': 'done' if done or i < at else ('now' if i == at else 'todo')}
                       for i, (k, lbl) in enumerate(PRODUCTION_STAGES)],
            'elapsed': int((job.get('ended') or time.time()) - job['started'])}


def _home_checklist():
    """What is done and what is left, in the order a new channel needs it."""
    from . import vault
    parts = _parts(cfg('llm.local.model') if cfg('llm.mode') in ('local', 'hybrid') else None)
    try:
        found = {s['secret'] for s in vault.status().get('secrets', []) if s.get('found')}
    except Exception:  # noqa: BLE001 - the checklist must not take the page down
        found = set()
    return [
        {'ok': True, 'label': 'Channel created', 'href': '/channel'},
        {'ok': all(p['ok'] for p in parts), 'label': 'Parts installed on this computer', 'href': '/welcome/finish'},
        {'ok': bool(cfg('brand.logo')), 'label': 'Visual identity with a logo', 'href': '/brand'},
        {'ok': bool((cfg('host.name') or '') not in ('', 'Narrator')), 'label': 'Host and voice', 'href': '/voice'},
        {'ok': bool(cfg('schedule.days')), 'label': 'Schedule', 'href': '/schedule'},
        {'ok': bool(found & {'youtube', 'tiktok'}), 'label': 'Connect YouTube or TikTok to publish', 'href': '/publishing'},
    ]


def _parts(model=None):
    """What the welcome screen offers to install, each with whether it is already here. With a local
    writer, the model comes first."""
    import importlib.util
    from . import hardware, onboard, previews
    first = []
    if model:
        have = model in (hardware.installed_models() or [])
        first = [{'key': 'model', 'action': 'local-ai', 'model': model, 'cli': f'setup-install local --model {model}',
                  'label': 'Language model', 'about': 'Writes the scripts on this computer (Ollama).', 'ok': have}]
    here = {'engine': ENGINE_BIN.exists(), 'fonts': all(onboard.font_installed(cfg(f'brand.fonts.{k}') or d) for k, d in (('display', 'Sora'), ('body', 'Manrope'))),
            'voice': bool(previews.voice_model().get('available')), 'captions': importlib.util.find_spec('whisper') is not None}
    return first + [{'key': k, 'action': a, 'cli': cli, 'label': label, 'about': about, 'ok': here[k]} for k, a, cli, label, about in onboard.PARTS]


def _delivery_languages():
    try:
        from . import i18n as loc
        return loc.available()
    except Exception:  # noqa: BLE001
        return ['en-US', 'pt-BR', 'es-ES']


COMMON_TIMEZONES = ('America/Sao_Paulo', 'America/Fortaleza', 'America/Manaus', 'America/Rio_Branco',
                    'America/New_York', 'America/Chicago', 'America/Denver', 'America/Los_Angeles',
                    'America/Mexico_City', 'America/Bogota', 'America/Lima', 'America/Santiago',
                    'America/Argentina/Buenos_Aires', 'Europe/London', 'Europe/Lisbon', 'Europe/Madrid',
                    'Europe/Paris', 'Europe/Berlin', 'Africa/Luanda', 'Asia/Dubai', 'Asia/Kolkata',
                    'Asia/Singapore', 'Asia/Tokyo', 'Australia/Sydney', 'Pacific/Auckland', 'UTC')


def timezones(current=None):
    """Every IANA zone for a select, common ones first, the configured one always present."""
    try:
        from zoneinfo import available_timezones
        zones = sorted(z for z in available_timezones() if '/' in z and not z.startswith(('Etc/', 'posix/', 'right/')))
    except Exception:  # noqa: BLE001 - no tz database: the common list still works
        zones = []
    head = list(COMMON_TIMEZONES)
    out = head + [z for z in zones if z not in head]
    if current and current not in out:
        out.insert(0, current)
    return out




def util_config_exists():
    from . import util
    return util.CONFIG.exists()


# ------------------------------------------------------------------ jobs
def command(action: str, unit: str | None = None, model: str | None = None):
    if action not in ACTIONS:
        raise ValueError(f'unknown action {action!r}')
    argv, needs_unit, _ = ACTIONS[action]
    if argv and '{model}' in argv:
        from . import hardware
        if model not in {m['tag'] for m in hardware.catalog()['models']}:
            raise ValueError('model must be one of the catalog (newsreel/catalog/llm.json)')
        argv = [model if a == '{model}' else a for a in argv]
    if argv is None:
        return [sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-t', '.']
    if needs_unit:
        p = media_path(unit or '')
        if p is None or p.name not in ('episode.json', 'short.json'):
            raise ValueError('unit must be an episode.json or short.json of this project')
        argv = [str(p) if a == '{unit}' else a for a in argv]
    return [sys.executable, '-m', 'newsreel', *argv]


def jobs_dir():
    return data_dir() / 'jobs'


def _alive(pid) -> bool:
    if not pid:
        return False
    try:
        if os.name == 'nt':
            out = subprocess.run(['tasklist', '/FI', f'PID eq {int(pid)}', '/NH'], capture_output=True, text=True).stdout
            return str(int(pid)) in out
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError):
        return False


def _spawn(cmd, job, extra_env=None):
    """Starts the command through newsreel.jobrun as its own process: output to data/jobs/<id>.log, state in
    data/jobs/<id>.json. Nothing ties it to this server, so reloads and restarts do not stop it."""
    d = jobs_dir(); d.mkdir(parents=True, exist_ok=True)
    status, log = d / f"{job['id']}.json", d / f"{job['id']}.log"
    status.write_text(json.dumps({k: job[k] for k in ('id', 'action', 'unit', 'state', 'started')}), encoding='utf-8')
    env = {**os.environ, 'PYTHONUNBUFFERED': '1', 'NO_COLOR': '1', 'TERM': 'dumb', **(extra_env or {})}
    kw = {'creationflags': getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0) | getattr(subprocess, 'CREATE_NO_WINDOW', 0)} \
        if os.name == 'nt' else {'start_new_session': True}
    with open(log, 'ab') as out:
        p = subprocess.Popen([sys.executable, '-m', 'newsreel.jobrun', str(status), '--', *cmd], cwd=ROOT, env=env,
                             stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, **kw)
    job.update(status=str(status), log=str(log), runner_pid=p.pid)


def _refresh(job):
    """Reads a spawned job's state and log tail from disk."""
    if not job.get('status'):
        return job
    try:
        meta = json.loads(Path(job['status']).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        meta = {}
    job.update({k: meta[k] for k in ('state', 'code', 'ended') if k in meta})
    if job['state'] == 'running' and not _alive(meta.get('runner_pid') or job.get('runner_pid')) and time.time() - job['started'] > 5:
        # the runner died without writing its exit code (machine restart, kill, or a cancel on Windows)
        job.update(state='cancelled' if meta.get('cancel') else 'failed', code=None)
    elif meta.get('cancel') and job['state'] == 'failed':
        job['state'] = 'cancelled'
    try:
        with open(job['log'], 'rb') as f:
            f.seek(0, 2); f.seek(max(0, f.tell() - 60_000))
            job['output'] = f.read().decode('utf-8', 'replace')
    except OSError:
        pass
    return job


def cancel_job(job) -> bool:
    """Stops a running job and everything it started (its process group), and records that it was cancelled."""
    _refresh(job)
    if job.get('state') != 'running' or not job.get('status'):
        return False
    status = Path(job['status'])
    try:
        meta = json.loads(status.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        meta = {}
    meta['cancel'] = time.time()
    tmp = status.with_suffix('.tmp'); tmp.write_text(json.dumps(meta), encoding='utf-8'); os.replace(tmp, status)
    pid = meta.get('runner_pid') or job.get('runner_pid')
    try:
        if os.name == 'nt':
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(pid)], capture_output=True)
        else:
            os.killpg(os.getpgid(pid), signal.SIGTERM)
    except (OSError, TypeError, ProcessLookupError):
        return False
    return True


def load_jobs():
    """Runs started by an earlier server (or still going) show up again after a restart."""
    d = jobs_dir()
    for status in sorted(d.glob('*.json'), key=lambda f: f.stat().st_mtime)[-30:] if d.exists() else []:
        try:
            meta = json.loads(status.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        jid = meta.get('id') or status.stem
        if jid not in JOBS:
            JOBS[jid] = {'id': jid, 'action': meta.get('action', '?'), 'unit': meta.get('unit'), 'state': meta.get('state', 'failed'),
                         'started': meta.get('started', status.stat().st_mtime), 'output': '', 'code': meta.get('code'),
                         'status': str(status), 'log': str(status.with_suffix('.log')), 'runner_pid': meta.get('runner_pid')}


def all_jobs():
    with _LOCK:
        return [_refresh(j) for j in sorted(JOBS.values(), key=lambda j: -j['started'])[:30]]


def start_job(action: str, unit: str | None = None, runner=None, model: str | None = None, cmd=None, env=None):
    """Starts an allowlisted action (or, from server code only, a prepared `cmd` under that action name)."""
    cmd = cmd or command(action, unit, model)
    with _LOCK:
        for j in JOBS.values():
            _refresh(j)
        if any(j['state'] == 'running' and j['action'] == action for j in JOBS.values()):
            raise ValueError(f'{action} is already running')
        jid = f'{int(time.time() * 1000):x}{secrets.token_hex(2)}'
        job = JOBS[jid] = {'id': jid, 'action': action, 'unit': unit, 'state': 'running', 'started': time.time(), 'output': '', 'code': None}
        if runner is None:
            _spawn(cmd, job, env)
            return job

    def go():  # tests: an injected runner, in a thread
        try:
            r = runner(cmd, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=4 * 3600)
            job['output'] = ((r.stdout or '') + (r.stderr or ''))[-60_000:]
            job.update(code=r.returncode, state='done' if r.returncode == 0 else 'failed')
        except Exception as e:  # noqa: BLE001
            job.update(output=str(e), state='failed')
        job['ended'] = time.time()
    threading.Thread(target=go, daemon=True).start()
    return job


def serve_token(host: str) -> str:
    """The access token. On this computer only (loopback), it is kept in <home>/serve-token (mode 600) so a restart
    does not lock out an open page; delete that file to get a new one. On any other address, a new one every start."""
    if host not in LOOPBACK:
        return secrets.token_urlsafe(24)
    from . import env
    f = env.home() / 'serve-token'
    try:
        saved = f.read_text(encoding='utf-8').strip()
        if len(saved) >= 32:
            return saved
    except OSError:
        pass
    token = secrets.token_urlsafe(24)
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(token, encoding='utf-8')
        os.chmod(f, 0o600)
    except OSError:
        pass
    return token


def job_result(action: str):
    """The JSON printed by the newest finished run of an action, if it printed one."""
    done = [j for j in all_jobs() if j['action'] == action and j['state'] != 'running']
    if not done:
        return None
    try:
        return json.loads(done[0]['output'][done[0]['output'].index('{'):])
    except ValueError:
        return None


# ------------------------------------------------------------------ app
WILDCARD = ('0.0.0.0', '::')


def _hosts(host: str, port: int):
    """Host headers the server answers to. A wildcard bind (inside a container) answers only to loopback
    names, so it is reachable only through a port published on the host's 127.0.0.1."""
    if host in WILDCARD:
        host = '127.0.0.1'
    names = {host} | (set(LOOPBACK) if host in LOOPBACK else set())
    out = set()
    for n in names:
        h = f'[{n}]' if ':' in n else n
        out |= {f'{h}:{port}', h}
    return out


def create_app(token: str, host: str = '127.0.0.1', port: int = 8765) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    load_jobs()
    tpl = Jinja2Templates(directory=UI / 'templates')
    tpl.env.filters['tojson_pretty'] = lambda v: json.dumps(v, ensure_ascii=False, indent=2, default=str)
    tpl.env.filters['gb'] = lambda b: f'{b / 1024 ** 3:.1f} GB' if b else '?'
    # Version static assets by content so a browser never keeps yesterday's
    # CSS/JS after an update (the redesign once rendered with the old sheet).
    asset_v = hashlib.sha256(b''.join(
        (UI / 'static' / name).read_bytes() for name in ('app.css', 'app.js', 'htmx.min.js'))).hexdigest()[:12]
    tpl.env.globals.update(t=t, LANGS=LANGS, lang=lambda: _LANG.get(), asset_v=asset_v, app_version=desktop.version())
    allowed_hosts = _hosts(host, port)
    origins = {f'http://{h}' for h in allowed_hosts if ':' in h.rsplit(']', 1)[-1]}
    app.mount('/static', StaticFiles(directory=UI / 'static'), name='static')

    @app.middleware('http')
    async def guard(request: Request, call_next):
        if request.headers.get('host', '') not in allowed_hosts:
            return PlainTextResponse('Unknown host', 421)
        if request.url.path.startswith('/static/'):
            return await call_next(request)
        _LANG.set(pick_lang(request.cookies.get(LANG_COOKIE), request.headers.get('accept-language')))
        sent = request.query_params.get('token')
        if sent and hmac.compare_digest(sent, token):
            r = RedirectResponse(request.url.path or '/', 303)
            r.set_cookie(COOKIE, token, httponly=True, samesite='strict', path='/', max_age=30 * 86400)
            return r
        if not hmac.compare_digest(request.cookies.get(COOKIE, ''), token):
            return PlainTextResponse(t('This page needs its access link. Open the address that "newsreel serve" printed '
                                       '(it carries the access token).'), 401)
        if request.method not in ('GET', 'HEAD'):
            origin = request.headers.get('origin') or ''
            if not origin:
                ref = request.headers.get('referer') or ''
                origin = '{0.scheme}://{0.netloc}'.format(urllib.parse.urlsplit(ref)) if ref else ''
            if origin not in origins:
                return PlainTextResponse('Cross-origin request refused', 403)
        resp = await call_next(request)
        resp.headers['X-Content-Type-Options'] = 'nosniff'
        resp.headers['X-Frame-Options'] = 'DENY'
        resp.headers['Referrer-Policy'] = 'same-origin'
        resp.headers['Content-Security-Policy'] = ("default-src 'self'; img-src 'self' data:; media-src 'self'; "
                                                   "style-src 'self' 'unsafe-inline'; script-src 'self'; frame-ancestors 'none'")
        resp.headers['Cache-Control'] = 'no-store'
        return resp

    def page(request, name, **ctx):
        env = environment()
        return tpl.TemplateResponse(request, name, {'env': env, 'path': request.url.path, 'actions': ACTIONS, 'channel_id': util.CHANNEL, **ctx})

    async def form(request):
        return {k: v for k, v in (await request.form()).items()}

    def saved(request, r, ok_msg='Saved'):
        return tpl.TemplateResponse(request, '_result.html', {'r': r, 'ok_msg': ok_msg})

    # ---------- pages (GET: read only)
    @app.post('/lang')
    async def set_lang(request: Request):
        f = await form(request)
        lang = f.get('lang') if f.get('lang') in LANGS else 'en'
        back = f.get('back') or '/'
        r = RedirectResponse(back if back.startswith('/') and not back.startswith('//') else '/', 303)
        r.set_cookie(LANG_COOKIE, lang, samesite='strict', path='/', max_age=365 * 24 * 3600)
        return r

    @app.get('/setup', response_class=HTMLResponse)
    def setup(request: Request, step: str = ''):
        from . import hardware, onboard
        st = onboard.state()
        step = step if step in onboard.STEPS else (onboard.next_step(st) or 'machine')
        ctx = {'step': step, 'steps': onboard.STEPS, 'done': st['done'], 'complete': onboard.complete(st)}
        if step == 'machine':
            from .cli import doctor
            model = cfg('llm.local.model') if cfg('llm.mode') in ('local', 'hybrid') else None
            ctx.update(doctor=doctor(), hw=hardware.detect(), parts=_parts(model), jobs=_jobs())
        elif step == 'template':
            ctx.update(templates=onboard.TEMPLATES, current=cfg('content.template'))
        elif step == 'channel':
            ctx.update(_channel_ctx())
        elif step == 'llm':
            rec = hardware.recommend(); llm = cfg('llm') or {}
            installed_model = pick_installed_model(rec)
            writer = llm.get('mode') if llm.get('mode') in ('hybrid', 'local') else ('local' if installed_model and not (llm.get('local') or {}).get('model') else 'claude')
            ctx.update(rec=rec, llm=llm, jobs=_jobs(), installed_model=installed_model, writer=writer)
        elif step == 'voice':
            from . import previews
            ctx.update(model=previews.voice_model(), hw=hardware.detect(), jobs=_jobs())
        elif step == 'brand':
            ctx.update(b=cfg('brand') or {}, engine=(ENGINE_BIN.exists()), jobs=_jobs(), **_brand_ctx({}, True))
        elif step == 'accounts':
            from . import social, vault
            found = {r['secret']: r for r in (section(_secrets).get('data') or {}).get('secrets', [])}
            ctx.update(secrets=section(_secrets), social=[{'name': n, 'label': social.LABELS[n], 'fields': vault.FIELDS[n],
                                                           'found': (found.get(n) or {}).get('found'), 'enabled': bool(cfg(f'platforms.{n}.enabled'))}
                                                          for n in social.PLATFORMS], secret_fields=SECRET_FIELDS)
        elif step == 'schedule':
            ctx.update(_schedule_ctx())
        elif step == 'test':
            ctx.update(jobs=_jobs(), units=section(units))
        return page(request, 'setup.html', **ctx)

    @app.post('/setup/accounts/{platform}', response_class=HTMLResponse)
    async def connect_account(request: Request, platform: str):
        """Saves a platform's token to the vault (never into the repository or the page), checks who it
        belongs to and turns the platform on for this channel. Publishes nothing."""
        from . import social, vault
        if platform not in social.PLATFORMS:
            return PlainTextResponse('Unknown platform', 404)
        f = await form(request)
        try:
            vault.connect(platform, f)
        except SystemExit as e:
            return saved(request, {'ok': False, 'errors': [str(e)]})
        c = social.connect(platform)
        if not c['ok']:
            err = c['error'] if isinstance(c['error'], str) else f'{c["error"]["code"]}: {c["error"]["hint"]}'
            from markupsafe import escape
            return HTMLResponse(f'<div class="result"><span class="bad">{escape(t("The token was saved, but the check failed:"))}</span> {escape(err)}</div>')
        if platform == 'linkedin' and not f.get('person_urn') and (c['account'] or {}).get('id'):
            vault.connect('linkedin', {'person_urn': c['account']['id']})
        r = cm.save({'platforms': {platform: {'enabled': True}}})
        name = (c['account'] or {}).get('name') or (c['account'] or {}).get('id') or ''
        return saved(request, r, t('Connected as {name}. Turned on for this channel.', name=name))

    @app.post('/setup/{step}', response_class=HTMLResponse)
    async def setup_save(request: Request, step: str):
        from . import onboard
        if step not in onboard.STEPS:
            return PlainTextResponse('Unknown step', 404)
        f = await form(request); r = {'ok': True}
        if step == 'template':
            tpl_name = f.get('template', '')
            if tpl_name not in onboard.TEMPLATES:
                return saved(request, {'ok': False, 'errors': ['template: choose one']})
            r = cm.save({**onboard.TEMPLATES[tpl_name]['config'], 'content': {**onboard.TEMPLATES[tpl_name]['config'].get('content', {}), 'template': tpl_name}})
        elif step == 'channel':
            r = cm.save(channel_form_patch(f))
        elif step == 'llm':
            from . import hardware, llm
            writer = f.get('writer') or ''
            if writer in ('claude', 'local', 'hybrid'):
                # One clear choice: Claude, or the model already downloaded
                # here (picked automatically), or hybrid. No model to select.
                if writer == 'claude':
                    r = cm.save({'llm': {'provider': 'claude-code', 'mode': 'claude'}})
                    if not r.get('ok'):
                        return saved(request, r)
                    onboard.mark(step)
                    nxt = onboard.next_step()
                    resp = HTMLResponse('')
                    resp.headers['HX-Redirect'] = f'/setup?step={nxt}' if nxt else '/'
                    return resp
                local = pick_installed_model(hardware.recommend()) or (cfg('llm.local.model') or '')
                if not local:
                    return saved(request, {'ok': False, 'errors': ['Download a local model above first, or choose Claude.']})
                mode = writer
                patch = {'llm': {'provider': 'openai-compatible' if writer == 'local' else 'claude-code', 'mode': mode}}
            else:  # older form fields
                mode = f.get('mode') or 'claude'
                patch = {'llm': {'provider': f.get('provider') or 'claude-code', 'mode': mode}}
                local = (f.get('local_model') or '').strip()
            if local:
                c = llm.check(llm.Spec('openai-compatible', model=local, base_url=cfg('llm.local.base_url')))
                if not c['ok']:
                    return saved(request, {'ok': False, 'errors': [c.get('error') or c.get('note')]})
                patch['llm']['local'] = {'model': local, 'digest': (c.get('digest') or '')[:64] or None}
            r = cm.save(patch)
        elif step == 'schedule':
            r = cm.save(schedule_form_patch(f))
        if not r.get('ok'):
            return saved(request, r)
        onboard.mark(step)
        nxt = onboard.next_step()
        resp = HTMLResponse('')
        resp.headers['HX-Redirect'] = f'/setup?step={nxt}' if nxt else '/'
        return resp

    # ---------- first run: three questions on a clean screen, or skip to the dashboard
    DEV_COOKIE = 'nr_dev'

    @app.get('/welcome', response_class=HTMLResponse)
    def welcome(request: Request):
        from . import hardware, onboard
        have = util_config_exists()
        c = dict(cfg('channel') or {}) if have else {}
        draft = onboard.draft()  # answers typed before a reload win over the saved configuration
        for k in ('name', 'language', 'timezone', 'promise', 'audience'):
            if k in draft:
                c[k] = draft[k]
        handles = {**(c.get('handles') or {}), **{k[7:]: v for k, v in draft.items() if k.startswith('handle_')}}
        languages = _delivery_languages()
        want = 'pt-BR' if _LANG.get() == 'pt-BR' else 'en-US'
        default_language = c.get('language') or (want if want in languages else (languages or ['en-US'])[0])
        rec = hardware.recommend()
        installed_model = pick_installed_model(rec)
        mode = cfg('llm.mode') if have else None
        writer = draft.get('writer') or (mode if mode in ('local', 'hybrid') else 'claude')
        import shutil as _sh
        return page(request, 'welcome.html', dev=request.cookies.get(DEV_COOKIE) == '1', templates=onboard.TEMPLATES,
                    current_template=draft.get('template') or (cfg('content.template') if have else None),
                    c=c, handles=handles, languages=language_options(languages), default_language=default_language,
                    timezones=timezone_options(timezones(c.get('timezone'))), networks=HANDLE_NETWORKS, installed_model=installed_model, writer=writer,
                    best=(rec['tasks'].get('script') or {}).get('best'), ollama=rec['hardware'].get('ollama'), claude_cli=bool(util.claude_exe()),
                    actions=ACTIONS, jobs=_jobs(), start_step=int(draft.get('step') or 0), **_brand_ctx(draft, have), **_hv_ctx(draft, have))

    @app.post('/welcome/draft')
    async def welcome_draft(request: Request):
        """Keeps the answers as they are typed (data/welcome-draft.json), so a reload loses nothing."""
        from . import onboard
        onboard.save_draft(await form(request))
        return PlainTextResponse('', 204)

    @app.post('/welcome', response_class=HTMLResponse)
    async def welcome_save(request: Request):
        """Saves the three answers in one validated write and shows what is left to install."""
        from . import onboard
        f = await form(request)
        tpl_name = f.get('template', '')
        if tpl_name not in onboard.TEMPLATES:
            tpl_name = 'daily-news'
        base = onboard.TEMPLATES[tpl_name]['config']
        patch = {**base, 'content': {**base.get('content', {}), 'template': tpl_name},
                 'channel': {k: f.get(k, '').strip() for k in ('name', 'promise', 'language', 'timezone', 'audience') if f.get(k, '').strip()}}
        handles = {}
        for net, _label in HANDLE_NETWORKS:
            h = f.get(f'handle_{net}', '').strip().replace(' ', '')
            if h:
                handles[net] = h if h.startswith('@') else '@' + h
        if handles:  # the one drawn on screen: YouTube's, else the first one given
            patch['channel'].update(handles=handles, handle=handles.get('youtube') or next(iter(handles.values())))
        if not patch['channel'].get('name'):
            return _welcome_error((t('Give the channel a name to continue.')))
        patch['brand'] = _brand_patch(f)
        patch.update(_host_voice_schedule_patch(f))
        llm_patch, err = _writer_patch(f.get('writer') or 'claude')
        if err:
            return _welcome_error((err))
        r = cm.save({**patch, **llm_patch})
        if not r.get('ok'):
            return _welcome_error(('; '.join(str(e) for e in r.get('errors') or [])))
        for step in ('template', 'channel', 'llm'):
            onboard.mark(step)
        onboard.note('welcome'); onboard.clear_draft()
        writer = llm_patch['llm']['mode']
        model = (llm_patch['llm'].get('local') or {}).get('model') if writer != 'claude' else None
        resp = tpl.TemplateResponse(request, '_welcome_done.html', {'name': patch['channel']['name'], 'parts': _parts(model), 'actions': ACTIONS,
                                                                    'writer': writer, 'news': is_news_channel(),
                                                                    'file': r.get('file') or str(util.CONFIG), 'backup': r.get('backup')})
        return resp

    @app.get('/welcome/parts', response_class=HTMLResponse)
    def welcome_parts(request: Request):
        model = cfg('llm.local.model') if cfg('llm.mode') in ('local', 'hybrid') else None
        return tpl.TemplateResponse(request, '_welcome_parts.html', {'parts': _parts(model), 'actions': ACTIONS})

    @app.post('/welcome/voice-ref', response_class=HTMLResponse)
    async def welcome_voice_ref(request: Request):
        """Saves a recorded or uploaded reference voice as brand/voice/reference.wav (mono, 24 kHz) via FFmpeg."""
        import shutil as _sh
        import tempfile
        f = await request.form()
        up = f.get('voice')
        if up is None or not hasattr(up, 'read'):
            return PlainTextResponse(t('Record or choose an audio file.'), 400)
        data = await up.read()
        if len(data) > 25 * 1024 * 1024:
            return PlainTextResponse(t('The recording must be under 25 MB.'), 400)
        ffmpeg = _sh.which('ffmpeg')
        if not ffmpeg:
            return PlainTextResponse(t('FFmpeg is missing on this computer.'), 400)
        out = ROOT / 'brand' / 'voice' / 'reference.wav'; out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'in'
            src.write_bytes(data)
            r = subprocess.run([ffmpeg, '-y', '-loglevel', 'error', '-i', str(src), '-ac', '1', '-ar', '24000', '-t', '60', str(out)],
                               capture_output=True, text=True)
        if r.returncode:
            return PlainTextResponse(t('This file could not be read as audio.'), 400)
        return PlainTextResponse('ok')

    @app.post('/welcome/voice-sample', response_class=HTMLResponse)
    async def welcome_voice_sample(request: Request):
        """One sentence in the chosen voice, with the answers not saved yet (NEWSREEL_CONFIG_OVERRIDE)."""
        f = await form(request)
        over = _host_voice_schedule_patch(f)
        lang = f.get('language') or cfg('channel.language') or 'en-US'
        over = {'voice': over['voice'], 'channel': {'language': lang}}
        name, host = (f.get('name') or '').strip(), (f.get('host_name') or '').strip()
        if lang.startswith('pt'):
            text = f"Olá, eu sou {host or 'a sua apresentadora'}{', e este é o ' + name if name else ''}. As notícias de hoje, explicadas sem complicação."
        else:
            text = f"Hi, I'm {host or 'your host'}{', and this is ' + name if name else ''}. Today's news, explained without the jargon."
        try:
            start_job('preview-voice', cmd=[sys.executable, '-m', 'newsreel', 'preview-voice', '--text', text],
                      env={'NEWSREEL_CONFIG_OVERRIDE': json.dumps(over)})
        except ValueError:
            pass  # one is already being made: the panel shows it
        return voice_sample_view(request)

    def voice_sample_view(request):
        last = next((j for j in all_jobs() if j['action'] == 'preview-voice'), None)
        res = job_result('preview-voice') if last and last['state'] != 'running' else None
        if last:
            last = {**last, 'output': clean_output(last.get('output') or '')}
        elapsed = int(time.time() - last['started']) if last else 0
        r = tpl.TemplateResponse(request, '_voice_sample.html', {'job': last, 'res': res, 'elapsed': elapsed})
        return r

    @app.get('/welcome/voice-sample', response_class=HTMLResponse)
    def welcome_voice_sample_get(request: Request):
        return voice_sample_view(request)

    @app.get('/welcome/font/{family}')
    def welcome_font(family: str):
        """A catalog font for the live preview: the installed file, else a cached download (data/font-cache)."""
        from . import onboard
        if family not in onboard.FONT_CATALOG:
            return PlainTextResponse('Unknown font', 404)
        have = sorted((ROOT / 'brand' / 'fonts').glob(f'{family}*.ttf'))
        f = have[0] if have else data_dir() / 'font-cache' / f'{family}.ttf'
        if not f.exists():
            import urllib.request
            f.parent.mkdir(parents=True, exist_ok=True)
            try:
                with urllib.request.urlopen(onboard.font_url(family), timeout=60) as r:
                    f.write_bytes(r.read())
            except OSError:
                return PlainTextResponse('Font not available offline', 503)
        return Response(f.read_bytes(), media_type='font/ttf', headers={'Cache-Control': 'max-age=86400'})

    @app.get('/welcome/logo')
    def welcome_logo_file():
        f = ROOT / 'brand' / 'logo.svg'
        if not f.exists():
            return PlainTextResponse('No logo', 404)
        # Served as an image only: no scripts run even if the SVG carries some.
        return Response(f.read_bytes(), media_type='image/svg+xml',
                        headers={'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; img-src data:", 'Cache-Control': 'no-store'})

    @app.post('/welcome/logo', response_class=HTMLResponse)
    async def welcome_logo(request: Request):
        """Saves the uploaded logo as brand/logo.svg (a PNG is wrapped in an SVG), right away."""
        f = await request.form()
        up = f.get('logo')
        if up is None or not hasattr(up, 'read'):
            return PlainTextResponse(t('Choose an SVG or PNG file.'), 400)
        data = await up.read()
        try:
            svg = logo_svg(data)
        except ValueError as e:
            return PlainTextResponse(str(e), 400)
        d = ROOT / 'brand'; d.mkdir(parents=True, exist_ok=True)
        (d / 'logo.svg').write_bytes(svg)
        return PlainTextResponse('ok')

    @app.post('/welcome/skip')
    def welcome_skip():
        from . import onboard
        onboard.note('skipped')
        return RedirectResponse('/', 303)

    def _welcome_error(msg):
        from markupsafe import escape
        # Errors land in the last step instead of replacing the whole screen.
        r = HTMLResponse(f'<div id="wl-res" hx-swap-oob="true" class="wl-error" role="alert">{escape(msg)}</div>')
        r.headers['HX-Reswap'] = 'none'
        return r

    @app.get('/', response_class=HTMLResponse)
    def overview(request: Request):
        from . import onboard
        if not util_config_exists() and onboard.first_run():
            return RedirectResponse('/welcome', 303)  # first run: the welcome screen
        prod = production_state()
        running = prod if prod and prod['job']['state'] == 'running' else None
        return page(request, 'overview.html', units=section(units), conf=cm.check(), learn=learning(),
                    checklist=_home_checklist(), summary=schedule_summary(), producing=running, writer=cfg('llm.mode') or 'claude', news=is_news_channel(), channel_name=cfg('channel.name'))

    @app.post('/start-episode', response_class=HTMLResponse)
    async def start_episode(request: Request):
        f = await form(request)
        topic = (f.get('topic') or '').strip()[:200] or None
        writer = cfg('llm.mode') or 'claude'
        if not is_news_channel() and not topic:
            return HTMLResponse(f'<p class="bad" role="alert">{html.escape(t("Write the topic of the episode first."))}</p>')
        missing = [t(p['label']) for p in _parts(cfg('llm.local.model') if writer in ('local', 'hybrid') else None) if not p['ok']]
        if missing:
            return HTMLResponse(f'<p class="bad" role="alert">{html.escape(t("Install these first: {parts}", parts=", ".join(missing)))}</p>')
        if writer == 'claude' and not util.claude_exe():
            return HTMLResponse(f'<p class="bad" role="alert">{html.escape(t("Claude Code is not installed on this computer."))}</p>')
        try:
            start_job('first-episode', cmd=first_episode_cmd(writer, topic))
        except ValueError:
            pass  # already running: show it
        return start_episode_view(request)

    @app.get('/start-episode', response_class=HTMLResponse)
    def start_episode_view(request: Request):
        return tpl.TemplateResponse(request, '_production.html', {'prod': production_state(), 'writer': cfg('llm.mode') or 'claude'})

    @app.get('/welcome/finish', response_class=HTMLResponse)
    def welcome_finish(request: Request):
        """The last welcome screen again: what is left to install and the button that starts production."""
        writer = cfg('llm.mode') or 'claude'
        model = cfg('llm.local.model') if writer in ('local', 'hybrid') else None
        return page(request, 'finish.html', channel_name=cfg('channel.name') or 'newsreel', parts=_parts(model), actions=ACTIONS, writer=writer,
                    news=is_news_channel())

    @app.get('/episodes', response_class=HTMLResponse)
    def episodes(request: Request):
        prod = production_state()
        us = section(units)
        for u in us.get('data') or []:
            if u.get('kind') in ('episode', 'short'):
                u['state'] = unit_state(u, prod)
        return page(request, 'episodes.html', units=us, prod=prod, writer=cfg('llm.mode') or 'claude', news=is_news_channel())

    @app.post('/start-episode/cancel', response_class=HTMLResponse)
    def cancel_episode(request: Request):
        prod = production_state()
        if prod and prod['job']['state'] == 'running':
            with _LOCK:
                job = JOBS.get(prod['job']['id'])
            if job:
                cancel_job(job); time.sleep(1.5)
        return page(request, '_production.html', prod=production_state())

    @app.get('/episodes/library', response_class=HTMLResponse)
    def episodes_library(request: Request):
        prod = production_state()
        us = section(units)
        for u in us.get('data') or []:
            if u.get('kind') in ('episode', 'short'):
                u['state'] = unit_state(u, prod)
        return page(request, '_library.html', units=us, prod=prod)

    @app.get('/episodes/script', response_class=HTMLResponse)
    def episode_script(request: Request, unit: str = ''):
        p = (ROOT / unit).resolve()
        root = episodes_dir().resolve()
        if not unit.endswith('.json') or root not in p.parents or not p.is_file():
            return PlainTextResponse('Not found', 404)
        d = read(p)
        return page(request, 'script.html', d=d, unit=unit, srcs={x['id']: x for x in d.get('sources') or []})

    @app.get('/channel', response_class=HTMLResponse)
    def channel(request: Request):
        return page(request, 'channel.html', **_channel_ctx())

    @app.get('/brand', response_class=HTMLResponse)
    def brand(request: Request):
        return page(request, 'brand.html', b=cfg('brand') or {}, preview=job_result('preview-brand'), **_brand_ctx({}, True))

    @app.get('/voice', response_class=HTMLResponse)
    def voice(request: Request):
        from . import previews
        from . import voice_samples
        return page(request, 'voice.html', v=cfg('voice') or {}, fields=[f for f, _ in VOICE_FIELDS], model=previews.voice_model(),
                    preview=job_result('preview-voice'), takes=voice_samples.state(), vjob=_voice_build_job())

    @app.post('/voice/take', response_class=HTMLResponse)
    async def voice_take(request: Request):
        """Saves one guided recording (recorded in the page or uploaded) and returns the refreshed list."""
        from . import voice_samples
        f = await request.form(); up = f.get('voice')
        try:
            n = int(f.get('n', ''))
            if up is None or not hasattr(up, 'read'):
                raise ValueError('Record or choose an audio file.')
            voice_samples.save(n, await up.read())
        except ValueError as e:
            return PlainTextResponse(t(str(e)), 400)
        return tpl.TemplateResponse(request, '_voice_takes.html', {'takes': voice_samples.state(), 'vjob': None})

    @app.post('/voice/take/remove', response_class=HTMLResponse)
    async def voice_take_remove(request: Request):
        from . import voice_samples
        f = await form(request)
        try:
            voice_samples.remove(int(f.get('n', '')))
        except ValueError:
            return PlainTextResponse('bad request', 400)
        return tpl.TemplateResponse(request, '_voice_takes.html', {'takes': voice_samples.state(), 'vjob': None})

    @app.post('/voice/build', response_class=HTMLResponse)
    def voice_build(request: Request):
        job = _voice_build_job()
        if not (job and job['state'] == 'running'):
            start_job('voice-build', cmd=[sys.executable, '-W', 'ignore', '-m', 'newsreel.voice_samples', 'build'])
        return tpl.TemplateResponse(request, '_voice_build.html', {'vjob': _voice_build_job()})

    @app.get('/voice/build', response_class=HTMLResponse)
    def voice_build_view(request: Request):
        job = _voice_build_job()  # polled while it runs: the first view after it ends starts a sample by itself
        fresh = bool(job and job['state'] == 'done' and time.time() - (job.get('ended') or 0) < 20)
        return tpl.TemplateResponse(request, '_voice_build.html', {'vjob': job, 'fresh': fresh})

    def voice_hear_view(request):
        last = next((j for j in all_jobs() if j['action'] == 'preview-voice'), None)
        res = job_result('preview-voice') if last and last['state'] != 'running' else None
        if last:
            last = {**last, 'output': clean_output(last.get('output') or '')}
        return tpl.TemplateResponse(request, '_voice_hear.html', {'job': last, 'res': res,
                                                                  'elapsed': int(time.time() - last['started']) if last else 0})

    @app.post('/voice/hear', response_class=HTMLResponse)
    def voice_hear(request: Request):
        """One sentence in the saved voice (the one just built from the recordings)."""
        try:  # the channel's own sample sentence (name and promise), not one of the recorded ones
            start_job('preview-voice', cmd=[sys.executable, '-m', 'newsreel', 'preview-voice'])
        except ValueError:
            pass  # one is already being made: the block shows it
        return voice_hear_view(request)

    @app.get('/voice/hear', response_class=HTMLResponse)
    def voice_hear_get(request: Request):
        return voice_hear_view(request)

    @app.get('/schedule', response_class=HTMLResponse)
    def schedule(request: Request):
        return page(request, 'schedule.html', **_schedule_ctx())

    @app.get('/sources', response_class=HTMLResponse)
    def sources(request: Request):
        return page(request, 'sources.html', sources=cfg('sources') or [], beats=cfg('editorial.beats') or [])

    @app.get('/model', response_class=HTMLResponse)
    def model(request: Request):
        from . import hardware
        rec = hardware.recommend()
        return page(request, 'model.html', llm=cfg('llm') or {}, rec=rec, jobs=_jobs(),
                    installed_model=pick_installed_model(rec))

    @app.get('/publishing', response_class=HTMLResponse)
    def publishing(request: Request):
        return page(request, 'publishing.html', learn=learning())

    @app.get('/learning', response_class=HTMLResponse)
    def learning_page(request: Request):
        return page(request, 'learning.html', learn=learning())

    @app.get('/tools', response_class=HTMLResponse)
    def tools(request: Request):
        return page(request, 'tools.html', jobs=_jobs())

    def jobs_view(request):
        r = tpl.TemplateResponse(request, '_jobs.html', {'jobs': _jobs(), 'actions': ACTIONS})
        r.headers['HX-Trigger'] = 'jobsChanged'  # lets status lists (the welcome parts) refresh with the log
        return r

    @app.get('/jobs', response_class=HTMLResponse)
    def jobs(request: Request):
        return jobs_view(request)

    def _about_update(request, r):
        return tpl.TemplateResponse(request, '_about_update.html', {'u': r, 'releases': desktop.RELEASES})

    @app.get('/about', response_class=HTMLResponse)
    def about(request: Request):
        import platform
        info = {'version': desktop.version(), 'os': f'{platform.system()} {platform.release()}',
                'app_dir': str(ROOT), 'data_dir': str(util.data_dir())}
        return page(request, 'about.html', info=info, u=desktop.check_update(), releases=desktop.RELEASES,
                    repo=f'https://github.com/{desktop.REPO}')

    @app.post('/about/check', response_class=HTMLResponse)
    def about_check(request: Request):
        return _about_update(request, desktop.check_update(force=True))

    @app.get('/backups', response_class=HTMLResponse)
    def backups(request: Request):
        return page(request, 'backups.html', backups=cm.backups())

    @app.get('/file')
    def file(path: str = ''):
        p = media_path(path)
        if not p:
            return JSONResponse({'error': 'not found'}, 404)
        return FileResponse(p, media_type='text/plain; charset=utf-8' if p.suffix.lower() in TEXT_EXT else None)

    # ---------- changes (POST only, validated, saved through config_model)
    @app.post('/channel', response_class=HTMLResponse)
    async def save_channel(request: Request):
        return saved(request, cm.save(channel_form_patch(await form(request))))

    @app.post('/brand', response_class=HTMLResponse)
    async def save_brand(request: Request):
        f = await form(request)
        res = cm.save({'brand': brand_form_patch(f)})
        r = saved(request, res)
        if res.get('ok') and (f.get('palette') != f.get('palette_was') or f.get('fonts') != f.get('fonts_was')):
            r.headers['HX-Refresh'] = 'true'  # redraw the colors and fonts the palette or pair just set
        return r

    @app.post('/voice', response_class=HTMLResponse)
    async def save_voice(request: Request):
        f = await form(request); v = {}
        for k, typ in VOICE_FIELDS:
            try:
                v[k] = typ(f.get(k, ''))
            except ValueError:
                return saved(request, {'ok': False, 'saved': False, 'errors': [f'voice.{k}: not a number']})
        return saved(request, cm.save({'voice': v}))

    @app.post('/schedule', response_class=HTMLResponse)
    async def save_schedule(request: Request):
        return saved(request, cm.save(schedule_form_patch(await form(request))), 'Saved. The scheduled task reads these times on its next run.')

    @app.get('/topics', response_class=HTMLResponse)
    def topics_page(request: Request):
        from . import topics as tq
        return page(request, 'topics.html', q=section(lambda: tq.listing(True)), nxt=section(tq.next_topic))

    @app.post('/topics/{op}', response_class=HTMLResponse)
    async def topics_change(request: Request, op: str):
        """Topic queue changes (#93). Each answers with a redirect back to the page, so the list redraws."""
        from . import topics as tq
        f = await form(request); tid = f.get('id', '')
        ops = {'add': lambda: tq.add(f.get('subject', ''), f.get('notes', ''), f.get('on') or None, int(f['at']) if f.get('at', '').isdigit() else None),
               'move': lambda: tq.move(tid, int(f.get('position') or 1)), 'schedule': lambda: tq.schedule(tid, f.get('on') or None),
               'done': lambda: tq.done(tid), 'skip': lambda: tq.done(tid, skipped=True), 'remove': lambda: tq.remove(tid)}
        if op not in ops:
            return PlainTextResponse('Unknown operation', 404)
        try:
            ops[op]()
        except (SystemExit, ValueError) as e:
            return saved(request, {'ok': False, 'errors': [str(e)]})
        resp = HTMLResponse(''); resp.headers['HX-Redirect'] = '/topics'; return resp

    @app.post('/sources', response_class=HTMLResponse)
    async def save_sources(request: Request):
        f = await form(request)
        try:
            rows = json.loads(f.get('sources') or '[]')
            assert isinstance(rows, list)
        except (ValueError, AssertionError):
            return saved(request, {'ok': False, 'saved': False, 'errors': ['sources: not a JSON list']})
        return saved(request, cm.save({'sources': rows}, replace=('sources',)))

    @app.post('/model', response_class=HTMLResponse)
    async def save_model(request: Request):
        f = await form(request)
        local = {k: f.get(f'local_{k}', '').strip() or None for k in ('base_url', 'model', 'digest')}
        return saved(request, cm.save({'llm': {'provider': f.get('provider', ''), 'model': f.get('model', '').strip() or None,
                                               'effort': f.get('effort', '') or None, 'mode': f.get('mode') or 'claude', 'local': local}}))

    @app.post('/backups/restore', response_class=HTMLResponse)
    async def restore(request: Request):
        f = await form(request)
        try:
            r = cm.restore(f.get('name') or None)
        except SystemExit as e:
            r = {'ok': False, 'errors': [str(e)]}
        return saved(request, r, 'Restored')

    @app.post('/run', response_class=HTMLResponse)
    async def run(request: Request):
        f = await form(request)
        try:
            start_job(f.get('action', ''), f.get('unit') or None, model=f.get('model') or None)
        except ValueError as e:
            if 'already running' not in str(e):
                return HTMLResponse(f'<p class="bad">{e}</p>', 400)
            # Pressed again (say, after a reload): show the run that is going instead of doing nothing.
        return jobs_view(request)

    return app


def serve(host='127.0.0.1', port=8765, open_browser=False):
    import uvicorn
    if host in WILDCARD:
        print('WARNING: listening on every interface, answering only to 127.0.0.1/localhost. Use this inside a container '
              'whose port is published as 127.0.0.1:PORT:PORT (docs/ui-security.md).', file=sys.stderr, flush=True)
    elif host not in LOOPBACK:
        try:
            ip = ipaddress.ip_address(host)
            if not (ip.is_private or ip.is_loopback or ip in ipaddress.ip_network('100.64.0.0/10')):
                raise SystemExit(f'{host} is a public address: newsreel serve only binds to loopback or a private network.')
        except ValueError:
            raise SystemExit('--host must be an IP address (e.g. 127.0.0.1 or a VPN address).') from None
        print(f'WARNING: serving on {host}, not only this computer. Anyone on that network who gets the URL with the token can change the configuration.',
              file=sys.stderr, flush=True)
    token = serve_token(host)
    shown = '127.0.0.1' if host in WILDCARD else host
    url = f'http://{"[" + shown + "]" if ":" in shown else shown}:{port}/?token={token}'
    print(json.dumps({'url': url, 'environment': environment().get('environment'), 'stop': 'Ctrl+C'}), flush=True)
    if open_browser:
        import webbrowser; webbrowser.open(url)
    uvicorn.run(create_app(token, host, port), host=host, port=port, log_level='warning', proxy_headers=False, server_header=False)
