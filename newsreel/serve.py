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
import ipaddress
import json
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.parse
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import config_model as cm
from . import util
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
    allowed = [episodes_dir().resolve(), data_dir().resolve(), (ROOT / 'examples').resolve()]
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
    return {'kind': kind, 'unit': rel(f), 'title': d.get('title'), 'status': d.get('status'), 'date': d.get('coverage_date'),
            'outputs': outs, 'youtube': (d.get('youtube') or {}).get('video_id'), 'tiktok': (d.get('tiktok') or {}).get('publish_id'),
            'pending': len(d.get('distribution_pending') or [])}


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
            for j in sorted(JOBS.values(), key=lambda j: -j['started'])[:30]]


def _secrets():
    from . import vault
    return vault.status()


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


def _stream(cmd, job):
    """Runs a command and appends its output to the job as it comes (installs take minutes)."""
    env = {**__import__('os').environ, 'PYTHONUNBUFFERED': '1', 'NO_COLOR': '1', 'TERM': 'dumb'}
    p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8',
                         errors='replace', env=env)
    for line in p.stdout:
        job['output'] = (job['output'] + line)[-60_000:]
    return subprocess.CompletedProcess(cmd, p.wait(), '', '')


def start_job(action: str, unit: str | None = None, runner=None, model: str | None = None):
    cmd = command(action, unit, model)
    with _LOCK:
        if any(j['state'] == 'running' and j['action'] == action for j in JOBS.values()):
            raise ValueError(f'{action} is already running')
        jid = f'{int(time.time() * 1000):x}{secrets.token_hex(2)}'
        job = JOBS[jid] = {'id': jid, 'action': action, 'unit': unit, 'state': 'running', 'started': time.time(), 'output': '', 'code': None}

    def go():
        try:
            if runner is None:
                r = _stream(cmd, job)
            else:
                r = runner(cmd, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=4 * 3600)
                job['output'] = ((r.stdout or '') + (r.stderr or ''))[-60_000:]
            job.update(code=r.returncode, state='done' if r.returncode == 0 else 'failed')
        except Exception as e:  # noqa: BLE001
            job.update(output=str(e), state='failed')
        job['ended'] = time.time()
    threading.Thread(target=go, daemon=True).start()
    return job


def job_result(action: str):
    """The JSON printed by the newest finished run of an action, if it printed one."""
    done = sorted((j for j in JOBS.values() if j['action'] == action and j['state'] != 'running'), key=lambda j: -j['started'])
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
    tpl = Jinja2Templates(directory=UI / 'templates')
    tpl.env.filters['tojson_pretty'] = lambda v: json.dumps(v, ensure_ascii=False, indent=2, default=str)
    tpl.env.filters['gb'] = lambda b: f'{b / 1024 ** 3:.1f} GB' if b else '?'
    # Version static assets by content so a browser never keeps yesterday's
    # CSS/JS after an update (the redesign once rendered with the old sheet).
    asset_v = hashlib.sha256(b''.join(
        (UI / 'static' / name).read_bytes() for name in ('app.css', 'app.js', 'htmx.min.js'))).hexdigest()[:12]
    tpl.env.globals.update(t=t, LANGS=LANGS, lang=lambda: _LANG.get(), asset_v=asset_v)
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
            r.set_cookie(COOKIE, token, httponly=True, samesite='strict', path='/')
            return r
        if not hmac.compare_digest(request.cookies.get(COOKIE, ''), token):
            return PlainTextResponse('Open the address printed by "newsreel serve" (it carries this run\'s token).', 401)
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
            ctx.update(doctor=doctor(), hw=hardware.detect())
        elif step == 'template':
            ctx.update(templates=onboard.TEMPLATES, current=cfg('content.template'))
        elif step == 'channel':
            c = cfg('channel') or {}
            ctx.update(c=c, languages=_delivery_languages(), timezones=timezones(c.get('timezone')))
        elif step == 'llm':
            rec = hardware.recommend(); llm = cfg('llm') or {}
            installed_model = pick_installed_model(rec)
            writer = llm.get('mode') if llm.get('mode') in ('hybrid', 'local') else ('local' if installed_model and not (llm.get('local') or {}).get('model') else 'claude')
            ctx.update(rec=rec, llm=llm, jobs=_jobs(), installed_model=installed_model, writer=writer)
        elif step == 'voice':
            from . import previews
            ctx.update(model=previews.voice_model(), hw=hardware.detect(), jobs=_jobs())
        elif step == 'brand':
            ctx.update(b=cfg('brand') or {}, engine=(ENGINE_BIN.exists()), jobs=_jobs())
        elif step == 'accounts':
            from . import social, vault
            found = {r['secret']: r for r in (section(_secrets).get('data') or {}).get('secrets', [])}
            ctx.update(secrets=section(_secrets), social=[{'name': n, 'label': social.LABELS[n], 'fields': vault.FIELDS[n],
                                                           'found': (found.get(n) or {}).get('found'), 'enabled': bool(cfg(f'platforms.{n}.enabled'))}
                                                          for n in social.PLATFORMS], secret_fields=SECRET_FIELDS)
        elif step == 'schedule':
            ctx.update(s=cfg('schedule') or {}, tz=cfg('channel.timezone'))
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
            r = cm.save({'channel': {k: f.get(k, '').strip() for k in ('name', 'handle', 'promise', 'language', 'timezone', 'audience')}})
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
            shorts = [x.strip() for x in f.get('publish_shorts_at', '').replace(';', ',').split(',') if x.strip()]
            r = cm.save({'schedule': {'produce_at': f.get('produce_at', '').strip(), 'publish_episode_at': f.get('publish_episode_at', '').strip(),
                                      'publish_shorts_at': shorts}})
        if not r.get('ok'):
            return saved(request, r)
        onboard.mark(step)
        nxt = onboard.next_step()
        resp = HTMLResponse('')
        resp.headers['HX-Redirect'] = f'/setup?step={nxt}' if nxt else '/'
        return resp

    @app.get('/', response_class=HTMLResponse)
    def overview(request: Request):
        from . import onboard
        if not util_config_exists() and not onboard.state()['done']:
            return RedirectResponse('/setup', 303)  # first run: the setup wizard
        return page(request, 'overview.html', units=section(units), conf=cm.check(), learn=learning())

    @app.get('/episodes', response_class=HTMLResponse)
    def episodes(request: Request):
        return page(request, 'episodes.html', units=section(units))

    @app.get('/channel', response_class=HTMLResponse)
    def channel(request: Request):
        c = cfg('channel') or {}
        return page(request, 'channel.html', c=c, fields=[f for f in CHANNEL_FIELDS if f not in ('language', 'timezone')],
                    host=cfg('host') or {}, languages=_delivery_languages(), timezones=timezones(c.get('timezone')))

    @app.get('/brand', response_class=HTMLResponse)
    def brand(request: Request):
        return page(request, 'brand.html', b=cfg('brand') or {}, preview=job_result('preview-brand'))

    @app.get('/voice', response_class=HTMLResponse)
    def voice(request: Request):
        from . import previews
        return page(request, 'voice.html', v=cfg('voice') or {}, fields=[f for f, _ in VOICE_FIELDS], model=previews.voice_model(),
                    preview=job_result('preview-voice'))

    @app.get('/schedule', response_class=HTMLResponse)
    def schedule(request: Request):
        return page(request, 'schedule.html', s=cfg('schedule') or {}, tz=cfg('channel.timezone'))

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
        return page(request, 'tools.html', jobs=sorted(JOBS.values(), key=lambda j: -j['started'])[:30])

    @app.get('/jobs', response_class=HTMLResponse)
    def jobs(request: Request):
        return tpl.TemplateResponse(request, '_jobs.html', {'jobs': sorted(JOBS.values(), key=lambda j: -j['started'])[:30]})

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
        f = await form(request)
        patch = {'channel': {k: f.get(k, '').strip() for k in CHANNEL_FIELDS},
                 'host': {k: f.get(f'host_{k}', '').strip() for k in ('name', 'role', 'tone')}}
        return saved(request, cm.save(patch))

    @app.post('/brand', response_class=HTMLResponse)
    async def save_brand(request: Request):
        f = await form(request)
        colors = {k[6:]: v.strip() for k, v in f.items() if k.startswith('color_')}
        return saved(request, cm.save({'brand': {'colors': colors, 'fonts': {k: f.get(f'font_{k}', '').strip() for k in FONT_FIELDS}}}))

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
        f = await form(request)
        shorts = [t.strip() for t in f.get('publish_shorts_at', '').replace(';', ',').split(',') if t.strip()]
        patch = {'schedule': {'produce_at': f.get('produce_at', '').strip(), 'publish_episode_at': f.get('publish_episode_at', '').strip(),
                              'publish_shorts_at': shorts, 'weekly_edition_day': f.get('weekly_edition_day', '').strip()}}
        return saved(request, cm.save(patch, replace=()), 'Saved. The scheduled task reads these times on its next run.')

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
            return HTMLResponse(f'<p class="bad">{e}</p>', 400)
        return tpl.TemplateResponse(request, '_jobs.html', {'jobs': sorted(JOBS.values(), key=lambda j: -j['started'])[:30]})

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
    token = secrets.token_urlsafe(24)
    shown = '127.0.0.1' if host in WILDCARD else host
    url = f'http://{"[" + shown + "]" if ":" in shown else shown}:{port}/?token={token}'
    print(json.dumps({'url': url, 'environment': environment().get('environment'), 'stop': 'Ctrl+C'}), flush=True)
    if open_browser:
        import webbrowser; webbrowser.open(url)
    uvicorn.run(create_app(token, host, port), host=host, port=port, log_level='warning', proxy_headers=False, server_header=False)
