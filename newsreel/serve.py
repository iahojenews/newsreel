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

import hashlib
import hmac
import html
import ipaddress
import json
import secrets
import subprocess
import os
import sys
import time
import urllib.parse
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from markupsafe import escape
from fastapi.templating import Jinja2Templates

from . import config_model as cm
from . import desktop, util
from . import appcore
from .util import ROOT, cfg, data_dir, episodes_dir, read
from .appcore import (  # noqa: F401 - the web UI and its tests use these names
    UI, LOOPBACK, COOKIE, ENGINE_BIN, MEDIA_EXT, TEXT_EXT, ACTIONS, SECRET_FIELDS, LANGS, LANG_COOKIE, _LANG,
    messages, t, pick_lang, JOBS, _LOCK, CHANNEL_FIELDS, FONT_FIELDS, VOICE_FIELDS, rel, media_path, environment,
    _unit, unit_state, units, section, learning, _ANSI, clean_output, pick_installed_model, _jobs, _secrets,
    _writer_patch, HANDLE_NETWORKS, LANGUAGE_NAMES, CITY_NAMES, language_options, timezone_options, logo_svg,
    WEEKDAY_LABELS, _hv_ctx, _brand_ctx, _host_voice_schedule_patch, _minutes_patch, _minutes_now, _brand_patch,
    _channel_ctx, channel_form_patch, _schedule_ctx, schedule_form_patch, sync_autorun, brand_form_patch, schedule_summary,
    is_news_channel, first_episode_cmd, PRODUCTION_STAGES, _STAGE_HINTS, _voice_build_job, production_state,
    _home_checklist, _parts, _delivery_languages, COMMON_TIMEZONES, timezones, util_config_exists, command, jobs_dir,
    _alive, _spawn, _refresh, cancel_job, load_jobs, all_jobs, start_job, local_model_needed,
)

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


def known_message(e: Exception, known, fallback: str) -> str:
    """The text of a validation error, only when it is one the UI expects: never an arbitrary exception's text."""
    return {m: m for m in known}.get(str(e), fallback)


def create_app(token: str, host: str = '127.0.0.1', port: int = 8766) -> FastAPI:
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
            model = local_model_needed()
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
            found = {r['name']: r for r in (section(_secrets).get('data') or {}).get('secrets', [])}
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
            if r.get('ok'):
                sync_autorun()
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
        model = local_model_needed()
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
        family = {k: k for k in onboard.FONT_CATALOG}.get(family)  # the catalog's own name, never the request's text
        if family is None:
            return PlainTextResponse('Unknown font', 404)
        have = sorted((ROOT / 'brand' / 'fonts').glob(f'{family}*.ttf'))
        f = have[0] if have else (onboard.bundled_font(family) or data_dir() / 'font-cache' / f'{family}.ttf')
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
            return PlainTextResponse(known_message(e, (t('The logo must be under 2 MB.'), t('Choose an SVG or PNG file.')),
                                                   t('Choose an SVG or PNG file.')), 400)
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
        _job, err = appcore.start_production(f.get('topic'))
        if err:
            return HTMLResponse(f'<p class="bad" role="alert">{html.escape(err)}</p>')
        return start_episode_view(request)

    @app.get('/start-episode', response_class=HTMLResponse)
    def start_episode_view(request: Request):
        return tpl.TemplateResponse(request, '_production.html', {'prod': production_state(), 'writer': cfg('llm.mode') or 'claude'})

    @app.get('/welcome/finish', response_class=HTMLResponse)
    def welcome_finish(request: Request):
        """The last welcome screen again: what is left to install and the button that starts production."""
        writer = cfg('llm.mode') or 'claude'
        model = cfg('llm.local.model') if writer in ('local', 'hybrid') else None
        return page(request, 'finish.html', channel_name=cfg('channel.name') or 'Newsreel', parts=_parts(model), actions=ACTIONS, writer=writer,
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
        from .appcore import inside
        p = inside(ROOT, unit, [episodes_dir()])
        if not unit.endswith('.json') or p is None or not p.is_file():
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
            msg = known_message(e, ('Record or choose an audio file.', 'No such sentence.', 'The recording must be under 25 MB.',
                                    'This file could not be read as audio.'), 'This file could not be read as audio.')
            return PlainTextResponse(t(msg), 400)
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
        r = cm.save(schedule_form_patch(await form(request)))
        if r.get('ok'):
            sync_autorun()
        return saved(request, r, 'Saved. The scheduled task reads these times on its next run.')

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
                return HTMLResponse(f'<p class="bad">{escape(t("This action cannot run here."))}</p>', 400)
            # Pressed again (say, after a reload): show the run that is going instead of doing nothing.
        return jobs_view(request)

    return app


def serve(host='127.0.0.1', port=8766, open_browser=False):  # 8765 is the sign-in answers' port (oauth.PORT)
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
