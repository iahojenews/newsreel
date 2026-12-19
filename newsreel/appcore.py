"""What the app's screens do, without any screen: the newsreel UI logic shared by the native app (newsreel.gui,
Qt) and the local web UI (newsreel.serve). Reading and saving the configuration, the forms' starting values and
patches, the parts to install, the background jobs and the production state. Nothing here imports a UI toolkit.
"""
from __future__ import annotations

import contextvars
import functools
import json
import os
import re
import secrets
import signal
import subprocess
import sys
import threading
import time
import urllib.parse
from pathlib import Path

from .util import ENGINE, ROOT, cfg, data_dir, engine_current, episodes_dir, read
from .util import brand_dir, brand_rel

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


def inside(root, relpath: str, bases) -> Path | None:
    """root/relpath resolved, only when it stays inside one of bases (realpath + prefix check, links followed)."""
    full = os.path.realpath(os.path.join(str(root), relpath))
    for base in bases:
        b = os.path.realpath(str(base))
        if full.startswith(b.rstrip(os.sep) + os.sep):  # strictly inside: a folder itself is never a file to serve
            return Path(full)
    return None


def media_path(relpath: str):
    """A file the UI may show: under episodes/, data/ or examples/, of a known type. Never config/ or tokens."""
    if not relpath:
        return None
    allowed = [episodes_dir(), data_dir(), ROOT / 'examples',
               ROOT / 'brand' / 'voice', brand_dir() / 'voice']  # the owner's own voice recordings, to play them back
    p = inside(ROOT, urllib.parse.unquote(relpath), allowed)
    if p is None or not p.is_file() or p.suffix.lower() not in MEDIA_EXT:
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
    ep = d if kind == 'episode' else (read(ep_folder / 'episode.json') if (ep_folder / 'episode.json').exists() else {})
    news = d.get('coverage_date') or ep.get('coverage_date')
    made = d.get('run_date') or ep.get('run_date')
    goes = d.get('publication_date') or ep.get('publication_date')
    return {'news_date': news, 'made_date': made, 'publish_date': goes,
            'kind': kind, 'unit': rel(f), 'title': d.get('title'), 'status': d.get('status'), 'date': news,
            'outputs': outs, 'youtube': (d.get('youtube') or {}).get('video_id'), 'tiktok': (d.get('tiktok') or {}).get('publish_id'),
            'pending': len(d.get('distribution_pending') or []), 'thumb': thumb, 'video': outs.get('video'),
            'audio': rel(audio) if audio.exists() else None, 'has_script': bool(d.get('script_turns')),
            'stories': len([x for x in d.get('stories') or [] if x.get('included', True)]), 'published': bool(published),
            'example': ep_folder.name.startswith('demo-') or READY in ep_folder.parents, 'summary': d.get('summary') or ''}


def delete_unit(unit: str) -> dict:
    """Removes an episode (its whole folder) or a Short that was never published, after the owner confirmed it.
    The folder moves to data/deleted/ rather than vanishing, so a slip can be undone by hand. Refused for a published
    unit, a ready example or the edition a production is working on now."""
    import shutil
    from datetime import datetime
    f = media_path(unit or '')
    if f is None or f.name not in ('episode.json', 'short.json') or episodes_dir().resolve() not in f.resolve().parents:
        raise ValueError(t('This is not an episode of this channel.'))
    kind = 'episode' if f.name == 'episode.json' else 'short'
    u = _unit(f, kind)
    if u.get('example'):
        raise ValueError(t('The ready-made examples cannot be deleted.'))
    if u.get('published'):
        raise ValueError(t('This one was published: it is kept, so its numbers and links keep working.'))
    if kind == 'episode' and any(s.get('published') for s in (_unit(x, 'short') for x in f.parent.glob('shorts/*/short.json'))):
        raise ValueError(t('A Short of this episode was published: the episode is kept.'))
    prod = production_state()
    if prod and prod['job']['state'] == 'running' and prod.get('unit') and (ROOT / prod['unit']).resolve().parent in (f.parent, *f.parent.parents):
        raise ValueError(t('This episode is in production now. Cancel the production first.'))
    folder = f.parent
    from . import pubqueue
    if any(str(j.get('unit', '')).replace('\\', '/').startswith(rel(folder)) and j.get('state') in ('PENDING', 'RETRY', 'RUNNING')
           for j in pubqueue.load().get('jobs', [])):
        raise ValueError(t('This one is in the publishing queue. Cancel it there first.'))
    dest = data_dir() / 'deleted' / f"{folder.name}-{datetime.now():%Y%m%d-%H%M%S}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(folder), str(dest))
    return {'ok': True, 'moved_to': str(dest), 'kind': kind}


def unit_state(u: dict, prod: dict | None) -> str:
    """The plain-language state of a unit: in production, stopped, published, waiting for approval, ready or draft."""
    if prod and prod.get('unit') == u['unit']:
        if prod.get('waiting'):
            return 'Waiting for your review'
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


READY = ROOT / 'examples' / 'ready'  # examples already made, shipped with the app: opened, never generated on the spot


def units():
    root = episodes_dir(); rows = []
    folders = sorted((p for p in root.iterdir() if p.is_dir()), reverse=True) if root.exists() else []
    made = {p.name for p in folders}
    folders += [p for p in sorted(READY.iterdir()) if p.is_dir() and p.name not in made] if READY.exists() else []
    for ep in folders:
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
    for raw in _ANSI.sub('', text or '').replace('\r\n', '\n').split('\n'):  # Windows line ends are not redraws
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


_LOADED_AT = [0.0]


def _jobs():
    if time.time() - _LOADED_AT[0] > 5:  # a run started elsewhere (the scheduled task, the CLI) shows up too
        _LOADED_AT[0] = time.time()
        try:
            load_jobs()
        except OSError:
            pass
    return [{**j, 'output': clean_output(j['output'])}
            for j in all_jobs()]


def _secrets():
    from . import vault
    return vault.status()


def _writer_patch(writer: str):
    """The llm section for a writer choice of the welcome screen: (patch, error). claude, local and hybrid as
    before; codex or cloud:<name> make every stage run on Codex or on that cloud model (llm.stages)."""
    from . import llm
    every = lambda value: stages_patch({k: (value, '') for k, _l in llm.STAGES})  # noqa: E731
    if writer == 'codex':
        return {'llm': {'provider': 'claude-code', 'mode': 'claude', 'stages': every('codex-cli')}}, None
    if writer.startswith('cloud:') and writer[6:] in llm.CLOUDS:
        return {'llm': {'provider': 'claude-code', 'mode': 'claude', 'stages': every(writer)}}, None
    if writer not in ('claude', 'local', 'hybrid') or writer == 'claude':
        return {'llm': {'provider': 'claude-code', 'mode': 'claude', 'stages': every('')}}, None
    from . import hardware
    rec = hardware.recommend()
    local = pick_installed_model(rec) or (cfg('llm.local.model') or '')
    if not local:  # nothing downloaded yet: write the recommendation, the done screen offers the download
        best = (rec['tasks'].get('script') or {}).get('best')
        if not best:
            return None, t('This computer is too small for the local models in the catalog.')
        return {'llm': {'provider': 'openai-compatible' if writer == 'local' else 'claude-code', 'mode': writer,
                        'local': {'model': best['tag']}, 'stages': every('')}}, None
    c = llm.check(llm.Spec('openai-compatible', model=local, base_url=cfg('llm.local.base_url')))
    if not c['ok']:
        return None, str(c.get('error') or c.get('note'))
    return {'llm': {'provider': 'openai-compatible' if writer == 'local' else 'claude-code', 'mode': writer,
                    'local': {'model': local, 'digest': (c.get('digest') or '')[:64] or None}, 'stages': every('')}}, None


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
          'approve': (bool(draft.get('approve')) if 'days_shown' in draft else cfg('schedule.approve_before_publishing') is not False),
          'auto_produce': (bool(draft.get('auto_produce')) if 'days_shown' in draft else bool(cfg('schedule.auto_produce')) if have_config else True)}
    if any(k.startswith('short_') for k in draft) or 'shorts_none' in draft:
        hv['shorts'] = [f'{k[6:8]}:{k[8:10]}' for k in draft if re.fullmatch(r'short_\d{4}', k)]
    else:
        hv['shorts'] = cfg('schedule.publish_shorts_at') or []
    tones = (['amigável', 'claro', 'direto', 'leve', 'animado', 'sério', 'sem piadas', 'curioso'] if pt else
             ['friendly', 'clear', 'direct', 'light', 'upbeat', 'serious', 'no jokes', 'curious'])
    from . import voice_samples
    return {'hv': hv, 'tones': tones, 'weekdays': WEEKDAY_LABELS, 'has_ref': (brand_dir() / 'voice' / 'reference.wav').exists(),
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
    logo = brand_dir() / 'logo.svg'
    return {'palettes': onboard.PALETTES, 'palette': palette, 'custom_colors': custom, 'font_pairs': onboard.FONT_PAIRS,
            'fonts': fonts, 'logo': int(logo.stat().st_mtime) if logo.exists() else None}


def _host_voice_schedule_patch(f: dict) -> dict:
    """host, voice and schedule from the welcome answers (blank answers keep the defaults)."""
    host = {k: (f.get(f'host_{k}') or '').strip() for k in ('name', 'role', 'tone')}
    try:
        speed = min(1.5, max(0.7, float(f.get('voice_speed') or 1.0)))
    except ValueError:
        speed = 1.0
    ref = brand_dir() / 'voice' / 'reference.wav'
    mine = f.get('voice_mode') == 'mine' and ref.exists()
    out = {'host': {k: v for k, v in host.items() if v},
           'voice': {'speed': round(speed, 2), 'reference_wav': brand_rel('voice', 'reference.wav') if mine else ''}}
    sched = {k: (f.get(k) or '').strip() for k in ('produce_at', 'publish_episode_at', 'weekly_edition_day', 'produce_mode')}
    for k in ('hours_before', 'batch_ahead'):
        if (f.get(k) or '').strip().isdigit():
            sched[k] = int(f[k])
    if 'days_shown' in f:
        sched['days'] = [d for d, _l in WEEKDAY_LABELS if f.get(f'day_{d}')]
        sched['approve_before_publishing'] = bool(f.get('approve'))
    if 'auto_shown' in f:
        sched['auto_produce'] = bool(f.get('auto_produce'))
    shorts = sorted(f'{k[6:8]}:{k[8:10]}' for k in f if re.fullmatch(r'short_\d{4}', k) and f.get(k))
    sched = {k: v for k, v in sched.items() if v or v is False}  # unticking approval is an answer too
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
    if (brand_dir() / 'logo.svg').exists():
        out['logo'] = brand_rel('logo.svg')
    return out


def _channel_ctx() -> dict:
    """What the channel form (Channel page and Setup wizard) starts from: readable languages and time zones."""
    c = cfg('channel') or {}
    codes = list(dict.fromkeys([*_delivery_languages(), *([c['language']] if c.get('language') else [])]))
    return {'c': c, 'minutes': _minutes_now(), 'host': cfg('host') or {}, 'languages': language_options(codes),
            'timezones': timezone_options(timezones(c.get('timezone')))}


def channel_form_patch(f: dict) -> dict:
    return {'channel': {k: f.get(k, '').strip() for k in CHANNEL_FIELDS if k in f},  # a field the form leaves out stays as it is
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
    if (cfg('schedule.produce_mode') or 'before') == 'before':
        return t('{days}: made {n} hours before, published at {pub}{approval}.', days=when, n=cfg('schedule.hours_before') or 4,
                 pub=pub, approval=approval)
    return t('{days}: made at {make}, published at {pub}{approval}.', days=when, make=cfg('schedule.produce_at') or '--:--',
             pub=pub, approval=approval)


def next_publish(now=None):
    """When the next episode goes out, by the schedule, in the channel's time zone (None with no episode day)."""
    from datetime import datetime, timedelta
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo(cfg('channel.timezone') or 'UTC')
    except Exception:  # noqa: BLE001 - an unknown zone falls back to the computer's
        tz = None
    days = cfg('schedule.days') or [d for d, _l in WEEKDAY_LABELS]
    order = [d for d, _l in WEEKDAY_LABELS]
    hh, mm = (int(x) for x in (cfg('schedule.publish_episode_at') or '06:00').split(':')[:2])
    now = now or datetime.now(tz)
    for add in range(8):
        day = (now + timedelta(days=add)).replace(hour=hh, minute=mm, second=0, microsecond=0)
        if order[day.weekday()] in days and day > now:
            return day
    return None


def sync_autorun() -> dict:
    """The tasks of the operating system made to match schedule.auto_produce (newsreel/autorun.py); never raises."""
    try:
        from . import autorun
        return autorun.sync()
    except Exception as e:  # noqa: BLE001 - saving the schedule must not fail because of the task
        return {'ok': False, 'error': str(e)}


def autorun_line() -> str:
    """One sentence for Home and Schedule: when the next episode is made on its own, or that it is not."""
    try:
        from . import autorun
        st = autorun.status()
    except Exception:  # noqa: BLE001
        return ''
    if not st['enabled']:
        return t('Automatic production is off: episodes are made when you press Start production.')
    if not st['installed']:
        return t('Automatic production is on, but its task is not on this computer yet. Save the schedule again.')
    if not st['next']:
        return t('Automatic production is on; no episode is due in the next days.')
    from datetime import datetime
    at = datetime.fromisoformat(st['next'])
    day = t(dict(WEEKDAY_LABELS)[[d for d, _l in WEEKDAY_LABELS][at.weekday()]])
    return t('Next automatic production: {day} at {time}.', day=day, time=at.strftime('%H:%M'))


def is_news_channel() -> bool:
    return (cfg('content.type') or 'news-episode') == 'news-episode'


def resume_cmd(unit, approve=False, preview=False, accept=False):
    """Goes on with an edition from the step where it stopped (after the review, a failure or for a preview).
    `accept`: a person accepts the edit checks' problems of this edition (make.accept_checks)."""
    return [console_python(), '-W', 'ignore', '-m', 'newsreel', 'make', '--resume', str(unit),
            *(['--approve'] if approve else []), *(['--preview'] if preview else []), *(['--accept-checks'] if accept else [])]


def dub_production(unit, language):
    """The same episode in another language (#12), as a job."""
    return start_job('dub', cmd=[console_python(), '-W', 'ignore', '-m', 'newsreel', 'dub', str(unit), language])


def resume_production(unit, approve=False, preview=False, accept=False):
    return start_job('first-episode', cmd=resume_cmd(unit, approve, preview, accept))


def first_episode_cmd(writer: str, topic: str | None = None, today: str | None = None):
    """What "Start production" runs, never publishing: with an agent writing the script (Claude Code or Codex, see
    llm.stages), the agent researches and writes, then the same `make --resume` as every writer; otherwise
    `newsreel make` (research, script, voice, scenes and render with the model of each stage)."""
    from . import llm
    if llm.agent_for('script') or (writer == 'claude' and not llm.stage_choice('script')):
        return [console_python(), '-m', 'newsreel.claude_run', *(['--topic', topic] if topic else [])]
    # --topic=<text>: a topic that starts with "-" stays the topic, never another option of make
    return [console_python(), '-W', 'ignore', '-m', 'newsreel', 'make', *([f'--topic={topic}'] if topic else []),
            *(['--today', today] if today else [])]  # no library warnings in the log


PRODUCTION_STAGES = (('research', 'Research'), ('script', 'Script'), ('review', 'Review'), ('voice', 'Voice'), ('render', 'Render'))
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
    if job['state'] == 'failed' and p.get('done') and p.get('ok') and p.get('updated', 0) > (job.get('ended') or job['started']):
        job = {**job, 'state': 'done'}  # stopped, then finished by a later run (Try again from where it stopped)
    done = job['state'] == 'done' and not p.get('waiting')
    return {'job': job, 'waiting': bool(p.get('waiting')), 'stage': stage, 'step': step, 'detail': detail, 'unit': rel(Path(p['unit'])) if p.get('unit') else None,
            'stop': p.get('stop') if job['state'] == 'failed' else None, 'pending': list(p.get('pending') or []) if p.get('done') else [],
            'stages': [{'key': k, 'label': lbl, 'state': 'done' if done or i < at else ('now' if i == at else 'todo')}
                       for i, (k, lbl) in enumerate(PRODUCTION_STAGES)],
            'elapsed': int((job.get('ended') or time.time()) - job['started']), 'paused': bool(job.get('paused')),
            'typical': typical_production_minutes(),
            **({'count': p['count'], 'total': p['total'], 'eta': p.get('eta')} if p.get('total') and p.get('stage') == stage else {})}


def stage_options():
    """(value, label) of who can do a production stage, for the Model page."""
    from . import llm
    return [('', 'Same as the writer'), ('claude-code', 'Claude Code on this computer'), ('codex-cli', 'Codex on this computer'),
            ('local', 'The model on this computer'), ('anthropic-api', 'Claude API (your key)'),
            *[(f'cloud:{k}', f'{v[0]} (your key)') for k, v in llm.CLOUDS.items()]]


def stage_value(choice: dict) -> str:
    """The Model page value of a stage's saved choice."""
    if not choice:
        return ''
    if choice.get('cloud'):
        return f"cloud:{choice['cloud']}"
    if choice.get('provider') == 'openai-compatible':
        return 'local'
    return choice.get('provider') or ''


def stages_patch(rows: dict) -> dict:
    """llm.stages from the Model page: {stage: (value, model)}. Every key is written (None clears it), because a save
    merges into the saved configuration: "Same as the writer" must undo an earlier choice."""
    out = {}
    for stage, (value, model) in rows.items():
        model = (model or '').strip() or None
        c = {'provider': None, 'cloud': None, 'model': None, 'base_url': None}
        if value.startswith('cloud:'):
            c.update(cloud=value[6:], model=model)
        elif value == 'local':
            c.update(provider='openai-compatible', model=model)
        elif value:
            c.update(provider=value, model=model)
        out[stage] = c
    return out


def local_model_needed():
    """The local model this channel's production uses (the writer, or a stage set to the local model), or None."""
    if cfg('llm.mode') in ('local', 'hybrid'):
        return cfg('llm.local.model')
    for c in (cfg('llm.stages') or {}).values():
        c = c or {}
        if c.get('provider') == 'openai-compatible' and not c.get('cloud') and not c.get('base_url'):
            return c.get('model') or cfg('llm.local.model')
    return None


def _voice_ok() -> bool:
    from . import setup_checks
    return setup_checks.voice_ok()


def _home_checklist():
    """What is done and what is left, in the order a new channel needs it."""
    from . import vault
    parts = _parts(local_model_needed())
    try:
        found = {s['name'] for s in vault.status().get('secrets', []) if s.get('found')}
    except Exception:  # noqa: BLE001 - the checklist must not take the page down
        found = set()
    return [
        {'ok': True, 'label': 'Channel created', 'href': '/channel'},
        {'ok': all(p['ok'] for p in parts), 'label': 'Parts installed on this computer', 'href': '/welcome/finish'},
        {'ok': bool(cfg('brand.logo')), 'label': 'Visual identity with a logo', 'href': '/brand'},
        {'ok': bool((cfg('host.name') or '') not in ('', 'Narrator')) and _voice_ok(), 'label': 'Host and voice', 'href': '/voice'},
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
    here = {'engine': ENGINE_BIN.exists() and engine_current(), 'fonts': all(onboard.font_installed(cfg(f'brand.fonts.{k}') or d) for k, d in (('display', 'Sora'), ('body', 'Manrope'))),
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
        return [console_python(), '-m', 'unittest', 'discover', '-s', 'tests', '-t', '.']
    if needs_unit:
        p = media_path(unit or '')
        if p is None or p.name not in ('episode.json', 'short.json'):
            raise ValueError('unit must be an episode.json or short.json of this project')
        argv = [str(p) if a == '{unit}' else a for a in argv]
    return [console_python(), '-m', 'newsreel', *argv]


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
        p = subprocess.Popen([console_python(), '-m', 'newsreel.jobrun', str(status), '--', *cmd], cwd=ROOT, env=env,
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
    job['paused'] = meta.get('paused') if job.get('state') == 'running' else None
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


def _tree(pid: int) -> list[int]:
    """A process and everything it started, on Windows (a snapshot of the process list)."""
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [('dwSize', wintypes.DWORD), ('cntUsage', wintypes.DWORD), ('th32ProcessID', wintypes.DWORD),
                    ('th32DefaultHeapID', ctypes.c_void_p), ('th32ModuleID', wintypes.DWORD), ('cntThreads', wintypes.DWORD),
                    ('th32ParentProcessID', wintypes.DWORD), ('pcPriClassBase', ctypes.c_long), ('dwFlags', wintypes.DWORD),
                    ('szExeFile', ctypes.c_wchar * 260)]
    k32 = ctypes.windll.kernel32
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)
    children: dict[int, list[int]] = {}
    e = Entry(); e.dwSize = ctypes.sizeof(Entry)
    ok = k32.Process32FirstW(snap, ctypes.byref(e))
    while ok:
        children.setdefault(e.th32ParentProcessID, []).append(e.th32ProcessID)
        ok = k32.Process32NextW(snap, ctypes.byref(e))
    k32.CloseHandle(snap)
    out, todo = [], [int(pid)]
    while todo:
        p = todo.pop()
        if p not in out:
            out.append(p); todo += children.get(p, [])
    return out


def pause_job(job, pause: bool = True) -> bool:
    """Pauses a running job and everything it started, or lets it go on. The time paused is not lost work: it
    continues from where it stopped."""
    _refresh(job)
    if job.get('state') != 'running' or not job.get('status'):
        return False
    status = Path(job['status'])
    try:
        meta = json.loads(status.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return False
    pid = meta.get('runner_pid') or job.get('runner_pid')
    try:
        if os.name == 'nt':
            import ctypes
            ntdll, k32 = ctypes.windll.ntdll, ctypes.windll.kernel32
            for p in _tree(pid):
                h = k32.OpenProcess(0x0800, False, p)  # PROCESS_SUSPEND_RESUME
                if h:
                    (ntdll.NtSuspendProcess if pause else ntdll.NtResumeProcess)(h); k32.CloseHandle(h)
        else:
            os.killpg(os.getpgid(pid), signal.SIGSTOP if pause else signal.SIGCONT)
    except (OSError, TypeError, ProcessLookupError, AttributeError):
        return False
    if pause:
        meta['paused'] = time.time()
    else:
        meta['paused_total'] = meta.get('paused_total', 0) + time.time() - (meta.pop('paused', None) or time.time())
    tmp = status.with_suffix('.tmp'); tmp.write_text(json.dumps(meta), encoding='utf-8'); os.replace(tmp, status)
    job['paused'] = meta.get('paused')
    return True


def typical_production_minutes() -> int | None:
    """How long the last finished productions took (their median), to say about how long the next one takes."""
    took = sorted((j['ended'] - j['started']) / 60 for j in _jobs()
                  if j['action'] == 'first-episode' and j['state'] == 'done' and j.get('ended'))
    return round(took[len(took) // 2]) if took else None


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


def console_python() -> str:
    """python.exe beside pythonw.exe. A job started from pythonw (the installed app) has no console, so every
    console program under it (npm, git, ffmpeg) would open a window of its own; under python.exe with
    CREATE_NO_WINDOW they all share one hidden console."""
    exe = Path(sys.executable)
    if exe.name.lower() == 'pythonw.exe' and (exe.parent / 'python.exe').exists():
        return str(exe.parent / 'python.exe')
    return sys.executable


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


def _next_queued():
    try:
        from . import topics as tq
        return (tq.next_topic() or {}).get('topic')
    except (SystemExit, OSError, ValueError):
        return None


def edition_days(now=None) -> list[dict]:
    """The days whose news "Start production" can cover now: today's (what came out so far) and yesterday's (the whole
    day), each with the run date `make --today` takes, and whether that edition was already made."""
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    from . import manifest
    now = now or datetime.now(ZoneInfo(cfg('channel.timezone') or 'UTC'))
    out = []
    for back, label in ((0, "Today's news ({d}), what came out so far"), (1, "Yesterday's news ({d}), the whole day")):
        news = now.date() - timedelta(days=back)
        done = (episodes_dir() / news.isoformat() / 'episode.json').exists()
        out.append({'news': news.isoformat(), 'today': (news + timedelta(days=1)).isoformat(), 'done': done,
                    'label': t(label, d=news.strftime('%d/%m')) + (' · ' + t('already made') if done else ''),
                    'default': (news + timedelta(days=1)).isoformat() == manifest.resolve_today(now)})
    return out


def start_production(topic: str | None = None, today: str | None = None):
    """What "Start production" does in every interface: (job, None), or (None, the reason in plain words). Checks
    that the topic is there for a channel that is not news, that the parts are installed and that the writer exists;
    an edition already running is shown, not started twice. Never publishes."""
    from . import util
    topic = (topic or '').strip()[:200] or None
    writer = cfg('llm.mode') or 'claude'
    if not is_news_channel() and not topic and not _next_queued():
        return None, t('Write the topic of the episode first, or add one to Topics.')
    missing = [t(p['label']) for p in _parts(local_model_needed()) if not p['ok']]
    if missing:
        return None, t('Install these first: {parts}', parts=', '.join(missing))
    from . import llm
    agent = llm.agent_for('script')
    if agent == 'claude-code':
        ready = util.claude_ready()
        if not ready['ok']:
            return None, t(ready['error'])
    elif agent == 'codex-cli' and not llm.codex_exe():
        return None, t('Codex is not installed on this computer.')
    for stage, label in llm.STAGES:  # a cloud model chosen for a stage needs its key before hours of work
        c = llm.stage_choice(stage)
        if c.get('cloud') and not llm.api_key(c['cloud']):
            return None, t('Add the key of {cloud} in Model, for the stage {stage}.', cloud=llm.CLOUDS[c['cloud']][0], stage=t(label))
    try:
        return start_job('first-episode', cmd=first_episode_cmd(writer, topic, today)), None
    except ValueError:  # already running
        return next((j for j in JOBS.values() if j['action'] == 'first-episode' and j['state'] == 'running'), None), None
