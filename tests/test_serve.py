"""Smoke and security tests of the local UI (#46, #53). Skipped when the ui extra is not installed."""
import json
import os
import shutil
import signal
import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    from fastapi.testclient import TestClient

    from newsreel import config_model as cm
    from newsreel import previews, serve
except (ImportError, RuntimeError):  # the ui extra (or httpx, which TestClient needs) is not installed
    serve = None
from newsreel import appcore, util, voice_samples

EXAMPLE = Path(__file__).resolve().parents[1] / 'config' / 'channel.example.json'
BASE = 'http://127.0.0.1:8765'
PAGES = ('/', '/episodes', '/channel', '/brand', '/voice', '/schedule', '/sources', '/model', '/publishing', '/learning', '/tools', '/backups')


@unittest.skipIf(serve is None, 'needs the ui extra (fastapi, jinja2, pydantic)')
class Serve(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        root = self.root = Path(self.t.name)
        (root / 'config').mkdir(); (root / 'episodes').mkdir(); (root / 'data').mkdir()
        example = root / 'config' / 'channel.example.json'
        example.write_text(EXAMPLE.read_text(encoding='utf-8'), encoding='utf-8')
        self.conf = root / 'config' / 'channel.json'
        self.conf.write_text(json.dumps({'channel': {'name': 'Test'}, 'voice': {'model': 'org/none'}}), encoding='utf-8')
        patches = [mock.patch.object(util, 'EXAMPLE', example), mock.patch.object(util, 'CONFIG', self.conf),
                   mock.patch.object(serve, 'ROOT', root), mock.patch.object(serve, 'episodes_dir', lambda: root / 'episodes'),
                   mock.patch.object(appcore, 'ROOT', root), mock.patch.object(appcore, 'episodes_dir', lambda: root / 'episodes'),
                   mock.patch.object(appcore, 'data_dir', lambda: root / 'data'),
                   mock.patch.object(serve, 'data_dir', lambda: root / 'data'), mock.patch.object(previews, 'data_dir', lambda: root / 'data'),
                   mock.patch.object(previews, 'MODELS', root / 'models'), mock.patch.object(previews, 'remote_size', lambda *a, **k: None),
                   mock.patch.object(voice_samples, 'ROOT', root), mock.patch.object(voice_samples, 'DIR', root / 'brand' / 'voice' / 'samples')]
        for p in patches:
            p.start(); self.addCleanup(p.stop)
        util.reload_config(); self.addCleanup(util.reload_config)
        self.token = 't0ken'
        self.c = TestClient(serve.create_app(self.token, '127.0.0.1', 8765), base_url=BASE, follow_redirects=False)

    def login(self):
        r = self.c.get('/?token=' + self.token)
        self.assertEqual(r.status_code, 303); self.assertIn('httponly', r.headers['set-cookie'].lower())
        self.assertIn('samesite=strict', r.headers['set-cookie'].lower())
        self.c.cookies.set(serve.COOKIE, self.token)

    def post(self, path, data, origin=BASE):
        return self.c.post(path, data=data, headers={'Origin': origin} if origin else {})

    def test_token_is_required(self):
        self.assertEqual(self.c.get('/').status_code, 401)
        self.assertEqual(self.c.get('/?token=wrong').status_code, 401)
        self.c.cookies.set(serve.COOKIE, 'wrong'); self.assertEqual(self.c.get('/channel').status_code, 401)

    def test_unknown_host_is_refused(self):
        self.login()
        self.assertEqual(self.c.get('/', headers={'Host': 'evil.example:8765'}).status_code, 421)

    def test_cross_origin_post_is_refused(self):
        self.login()
        self.assertEqual(self.post('/channel', {'name': 'X'}, origin='http://evil.example').status_code, 403)
        self.assertEqual(self.post('/channel', {'name': 'X'}, origin=None).status_code, 403)
        self.assertNotIn('"X"', self.conf.read_text())

    def test_pages_render_with_security_headers(self):
        self.login()
        for p in PAGES:
            r = self.c.get(p)
            self.assertEqual(r.status_code, 200, p)
            self.assertIn("script-src 'self'", r.headers['content-security-policy'])
            self.assertEqual(r.headers['x-frame-options'], 'DENY')
            self.assertNotIn('<script>', r.text, p)  # no inline scripts

    def test_sidebar_groups_navigation(self):
        self.login()
        r = self.c.get('/model')
        for group in ('Configuration', 'Channel', 'Production'):
            self.assertIn(f'<h4>{group}</h4>', r.text)
        self.assertIn('class="on" aria-current="page"><span class="ico"', r.text)
        setup = self.c.get('/setup?step=llm')
        self.assertIn('<span class="n">4</span>', setup.text)  # numbered wizard steps
        self.assertRegex(r.text, r'/static/app\.css\?v=[0-9a-f]{12}')  # cache-busted assets

    def test_save_validates_and_keeps_a_backup(self):
        self.login()
        r = self.post('/schedule', {'produce_at': '25:00', 'publish_episode_at': '06:00', 'shorts_none': '1', 'short_0900': '1', 'weekly_edition_day': 'sunday'})
        self.assertIn('Not saved', r.text); self.assertEqual(cm.backups(), [])
        r = self.post('/schedule', {'produce_at': '22:30', 'publish_episode_at': '06:00', 'shorts_none': '1', 'short_0900': '1', 'short_1800': '1', 'weekly_edition_day': 'sunday'})
        self.assertIn('Saved', r.text)
        saved = json.loads(self.conf.read_text())
        self.assertEqual(saved['schedule'], {'produce_at': '22:30', 'publish_shorts_at': ['09:00', '18:00']})  # only the delta
        self.assertEqual(saved['channel'], {'name': 'Test'}); self.assertEqual(len(cm.backups()), 1)

    def test_sources_and_restore(self):
        self.login()
        r = self.post('/sources', {'sources': json.dumps([{'name': 'A', 'url': 'https://a.example/news', 'kind': 'site'}])})
        self.assertIn('Saved', r.text)
        self.assertEqual(json.loads(self.conf.read_text())['sources'][0]['name'], 'A')
        self.assertIn('Not saved', self.post('/sources', {'sources': '{not json'}).text)
        name = cm.backups()[0]
        self.assertIn('Restored', self.post('/backups/restore', {'name': name}).text)
        self.assertNotIn('sources', json.loads(self.conf.read_text()))
        self.assertIn(name, self.c.get('/backups').text)

    def test_file_serves_only_media_of_the_project(self):
        self.login()
        (self.root / 'episodes' / 'e1').mkdir(); (self.root / 'episodes' / 'e1' / 'notes.txt').write_text('hello')
        self.assertEqual(self.c.get('/file', params={'path': 'episodes/e1/notes.txt'}).text, 'hello')
        for bad in ('config/channel.json', 'episodes/../config/channel.json', '../etc/passwd', str(self.conf)):
            self.assertEqual(self.c.get('/file', params={'path': bad}).status_code, 404, bad)

    def test_run_accepts_only_allowlisted_actions(self):
        self.login()
        self.assertEqual(self.post('/run', {'action': 'publish-all'}).status_code, 400)
        self.assertEqual(self.post('/run', {'action': 'validate', 'unit': 'config/channel.json'}).status_code, 400)
        for name, (argv, _, _) in serve.ACTIONS.items():
            self.assertFalse(argv and any(a in ('publish', 'upload', 'tiktok-upload', 'queue-run') and '--dry-run' not in argv for a in argv), name)

    def test_get_never_changes_the_configuration(self):
        self.login(); before = self.conf.read_bytes()
        for p in PAGES:
            self.c.get(p, params={'name': 'Changed', 'produce_at': '01:00'})
        self.assertEqual(self.conf.read_bytes(), before)


@unittest.skipIf(serve is None, 'needs the ui extra')
class CleanOutput(unittest.TestCase):
    def test_ansi_and_progress_redraws_collapse(self):
        raw = "\x1b[?25l\x1b[1Gpulling abc: 41%\r\x1b[1Gpulling abc: 42%\n\x1b[?25hverifying\n"
        self.assertEqual(serve.clean_output(raw), "verifying\npulling abc: 42%")  # newest first

    def test_windows_line_ends_keep_every_line(self):
        raw = "[research] Writing the dossier\r\n[script] Making the script longer\r\n"
        self.assertEqual(serve.clean_output(raw), "[script] Making the script longer\n[research] Writing the dossier")

    def test_tail_only(self):
        raw = "\n".join(f"line {i}" for i in range(100))
        out = serve.clean_output(raw).splitlines()
        self.assertEqual((len(out), out[0], out[-1]), (40, "line 99", "line 60"))  # newest first


class PickInstalledModel(unittest.TestCase):
    def rec(self, installed):
        models = [{'tag': t, 'size_gb': z, 'installed': t in installed}
                  for t, z in (('small:2b', 2), ('script:9b', 6), ('big:14b', 9))]
        return {'models': models, 'tasks': {'script': {'best': {'tag': 'script:9b'},
                'alternatives': [{'tag': 'small:2b'}]}}}

    def test_script_recommendation_wins_when_installed(self):
        self.assertEqual(serve.pick_installed_model(self.rec({'small:2b', 'script:9b'})), 'script:9b')

    def test_falls_back_to_installed_alternative_then_largest(self):
        self.assertEqual(serve.pick_installed_model(self.rec({'small:2b'})), 'small:2b')
        self.assertEqual(serve.pick_installed_model(self.rec({'big:14b'})), 'big:14b')
        self.assertIsNone(serve.pick_installed_model(self.rec(set())))


class Hosts(unittest.TestCase):
    def test_public_address_is_refused(self):
        with self.assertRaises(SystemExit):
            serve.serve('8.8.8.8', 8765)

    def test_hosts(self):
        self.assertIn('localhost:8765', serve._hosts('127.0.0.1', 8765))
        self.assertEqual(serve._hosts('100.99.33.204', 8765), {'100.99.33.204:8765', '100.99.33.204'})
        self.assertNotIn('172.17.0.2:8765', serve._hosts('0.0.0.0', 8765)); self.assertIn('127.0.0.1:8765', serve._hosts('0.0.0.0', 8765))


class Previews(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        from newsreel import previews as pv
        self.pv = pv
        for p in (mock.patch.object(pv, 'data_dir', lambda: Path(self.t.name)), mock.patch.object(pv, 'MODELS', Path(self.t.name) / 'models'),
                  mock.patch.object(pv, 'remote_size', lambda *a, **k: 8_000_000_000)):
            p.start(); self.addCleanup(p.stop)

    def test_voice_preview_never_downloads(self):
        run = mock.Mock()
        r = self.pv.voice('Hello', runner=run)
        self.assertFalse(r['ok']); self.assertEqual(r['reason'], 'model not downloaded'); self.assertEqual(r['size'], '8.0 GB')
        run.assert_not_called()

    def test_stale_lock_never_signals_on_windows(self):
        # os.kill(pid, 0) is CTRL_C_EVENT on Windows: probing a pid that way interrupts the whole console group
        f = Path(self.t.name) / 'lock'; f.write_text('4242')
        done = mock.Mock(stdout='INFO: No tasks are running')
        with mock.patch.object(self.pv.os, 'name', 'nt'), mock.patch.object(self.pv.os, 'kill') as kill, \
                mock.patch.object(self.pv.subprocess, 'run', return_value=done):
            self.assertTrue(self.pv._stale(f))
        kill.assert_not_called()

    def test_voice_lock_is_exclusive(self):
        with self.pv.voice_lock():
            with self.assertRaises(SystemExit):
                with self.pv.voice_lock(wait=0):
                    pass
        with self.pv.voice_lock():  # released
            pass


if __name__ == '__main__':
    unittest.main()


@unittest.skipIf(serve is None, 'needs the ui extra')
class SetupWizard(Serve):
    def test_first_run_opens_the_wizard(self):
        self.conf.unlink(); self.login()
        with mock.patch('newsreel.onboard.data_dir', lambda: self.root / 'data'):
            r = self.c.get('/')
            self.assertEqual((r.status_code, r.headers['location']), (303, '/welcome'))
            self.assertEqual(self.c.get('/welcome').status_code, 200)
            for step in ('machine', 'template', 'channel', 'llm', 'voice', 'brand', 'accounts', 'schedule', 'test'):
                self.assertEqual(self.c.get('/setup', params={'step': step}).status_code, 200, step)

    def test_welcome_saves_in_one_write_and_skip_opens_the_dashboard(self):
        self.conf.unlink(); self.login()
        with mock.patch('newsreel.onboard.data_dir', lambda: self.root / 'data'):
            r = self.post('/welcome', {'writer': 'claude', 'template': 'podcast', 'name': '', 'language': 'pt-BR', 'timezone': 'America/Sao_Paulo'})
            self.assertEqual(r.headers.get('hx-reswap'), 'none'); self.assertFalse(self.conf.exists())
            r = self.post('/welcome', {'writer': 'claude', 'template': 'podcast', 'name': 'Tech Today', 'language': 'pt-BR',
                                       'timezone': 'America/Sao_Paulo', 'promise': 'IA sem jargão. Todo dia.',
                                       'handle_youtube': 'iahoje', 'handle_tiktok': '@tech.today'})
            self.assertEqual(r.status_code, 200); self.assertIn('Tech Today', r.text)
            saved = json.loads(self.conf.read_text())
            self.assertEqual(saved['channel']['handle'], '@iahoje')
            self.assertEqual(saved['channel']['handles'], {'youtube': '@iahoje', 'tiktok': '@tech.today'})
            self.assertEqual((saved['content']['type'], saved.get('llm', {}).get('mode', 'claude')), ('podcast', 'claude'))
            self.conf.unlink()
            self.assertEqual(self.post('/welcome/skip', {}).headers['location'], '/')
            self.assertNotEqual(self.c.get('/').headers.get('location'), '/welcome')

    def test_welcome_draft_survives_a_reload_and_is_cleared_on_save(self):
        self.conf.unlink(); self.login()
        with mock.patch('newsreel.onboard.data_dir', lambda: self.root / 'data'):
            self.assertEqual(self.post('/welcome/draft', {'step': '3', 'name': 'Tech Today', 'writer': 'claude', 'handle_tiktok': '@tech.today',
                                                          'secret': 'dropped'}).status_code, 204)
            page = self.c.get('/welcome').text
            self.assertIn('data-start="3"', page); self.assertIn('value="Tech Today"', page); self.assertIn('@tech.today', page)
            self.post('/welcome', {'writer': 'claude', 'template': 'daily-news', 'name': 'Tech Today', 'language': 'pt-BR', 'timezone': 'America/Sao_Paulo'})
            self.assertFalse((self.root / 'data' / 'welcome-draft.json').exists())

    def test_jobs_run_on_their_own_and_survive_a_server_restart(self):
        import time
        serve.JOBS.clear(); self.addCleanup(serve.JOBS.clear)
        job = serve.start_job('env')
        self.assertTrue(Path(job['log']).parent == self.root / 'data' / 'jobs')
        for _ in range(100):
            if serve._refresh(job)['state'] != 'running':
                break
            time.sleep(0.1)
        self.assertEqual((job['state'], job['code']), ('done', 0))
        self.assertIn('environment', job['output'])
        for _ in range(100):  # the runner writes "done" just before it exits: on Windows its log stays locked until then
            if not appcore._alive(job.get('runner_pid')):
                break
            time.sleep(0.1)
        serve.JOBS.clear(); serve.load_jobs()  # a new server finds the run and its log
        again = serve.all_jobs()[0]
        self.assertEqual((again['id'], again['state']), (job['id'], 'done')); self.assertIn('environment', again['output'])

    def test_readable_language_and_time_zone_names(self):
        from datetime import datetime, timezone
        self.assertEqual(serve.language_options(['pt-BR', 'xx']), [('pt-BR', 'Português (Brasil)'), ('xx', 'xx')])
        opts = dict(serve.timezone_options(['America/Sao_Paulo', 'UTC'], now=datetime(2026, 12, 16, tzinfo=timezone.utc)))
        self.assertEqual(opts['America/Sao_Paulo'], 'São Paulo · America (UTC−03:00)')
        self.assertEqual(opts['UTC'], 'UTC (UTC+00:00)')

    def test_steps_save_through_validation_and_advance(self):
        self.login()
        with mock.patch('newsreel.onboard.data_dir', lambda: self.root / 'data'):
            r = self.post('/setup/template', {'template': 'podcast'})
            self.assertEqual(r.headers.get('hx-redirect'), '/setup?step=machine')
            self.assertEqual(json.loads(self.conf.read_text())['content'], {'type': 'podcast', 'template': 'podcast'})
            r = self.post('/setup/channel', {'name': 'Canal', 'handle': 'bad handle', 'language': 'pt-BR', 'timezone': 'America/Sao_Paulo'})
            self.assertIn('Not saved', r.text); self.assertNotIn('hx-redirect', r.headers)
            r = self.post('/setup/channel', {'name': 'Canal', 'handle': '@canal', 'language': 'pt-BR', 'timezone': 'America/Sao_Paulo',
                                             'promise': 'IA sem jargão', 'audience': 'quem usa IA'})
            self.assertIn('hx-redirect', r.headers)
            self.assertEqual(json.loads(self.conf.read_text())['channel']['language'], 'pt-BR')
            self.assertEqual(self.post('/setup/nope', {}).status_code, 404)

    def test_connect_account_saves_to_the_vault_and_turns_the_platform_on(self):
        self.login(); home = self.root / 'home'
        who = {'ok': True, 'platform': 'bluesky', 'account': {'id': 'did:plc:1', 'name': 'canal.bsky.social'}}
        with mock.patch.dict('os.environ', {'NEWSREEL_HOME': str(home)}), mock.patch('newsreel.social.connect', lambda p: who):
            r = self.post('/setup/accounts/bluesky', {'handle': 'canal.bsky.social', 'app_password': 'abcd-efgh-ijkl-mnop'})
            self.assertIn('canal.bsky.social', r.text); self.assertNotIn('abcd-efgh', r.text)
            self.assertTrue(json.loads(self.conf.read_text())['platforms']['bluesky']['enabled'])
            self.assertEqual(json.loads((home / 'bluesky-token.json').read_text())['app_password'], 'abcd-efgh-ijkl-mnop')
            page = self.c.get('/setup', params={'step': 'accounts'}).text
            self.assertIn('token saved', page); self.assertNotIn('abcd-efgh', page)
            self.assertEqual(self.post('/setup/accounts/myspace', {}).status_code, 404)
            self.assertIn('missing', self.post('/setup/accounts/threads', {}).text)

    def test_topic_queue_page(self):
        self.login()
        with mock.patch('newsreel.topics.data_dir', lambda: self.root / 'data'):
            self.assertEqual(self.post('/topics/add', {'subject': 'Local LLMs', 'on': ''}).headers.get('hx-redirect'), '/topics')
            self.post('/topics/add', {'subject': 'Agents', 'at': '1'})
            page = self.c.get('/topics').text
            self.assertLess(page.index('Agents'), page.index('Local LLMs'))
            self.assertIn('already in the queue', self.post('/topics/add', {'subject': 'agents'}).text)
            self.assertEqual(self.post('/topics/nope', {}).status_code, 404)

    def test_portuguese_interface(self):
        self.login()
        self.assertIn('Início', self.c.get('/', headers={'Accept-Language': 'pt-BR,pt;q=0.9'}).text)
        r = self.post('/lang', {'lang': 'en', 'back': '/channel'})
        self.assertEqual((r.status_code, r.headers['location']), (303, '/channel'))
        self.c.cookies.clear(); self.c.cookies.set(serve.COOKIE, self.token); self.c.cookies.set(serve.LANG_COOKIE, 'pt-BR')
        self.assertIn('Salvar', self.c.get('/channel').text)
        self.assertEqual(self.post('/lang', {'lang': 'en', 'back': '//evil.example'}).headers['location'], '/')

    def test_timezone_is_a_select_and_every_model_can_be_downloaded(self):
        self.login()
        channel = self.c.get('/setup', params={'step': 'channel'}).text
        self.assertIn('<select name="timezone">', channel)
        self.assertIn('America/Sao_Paulo', channel)
        from newsreel import hardware
        gb = 1024 ** 3
        fake = {'os': 'Windows 11', 'arch': 'AMD64', 'cores': 16, 'ram_bytes': 32 * gb, 'gpus': [],
                'vram_bytes': 6 * gb, 'disk_free_bytes': 48 * gb, 'ollama': True,
                'ollama_running': False, 'installed_models': []}
        with mock.patch.object(hardware, 'detect', lambda: fake):
            llm = self.c.get('/setup', params={'step': 'llm'}).text
        self.assertIn('All models in the catalog', llm)
        self.assertIn('name="model" value="llama3.2:3b"', llm)  # not only the recommended ones
        self.assertIn('not running. Pressing Download starts it for you', llm)
        self.assertIn('name="writer" value="local"', llm)  # one choice, no model to select
        self.assertIn('name="writer" value="claude"', llm)

    def test_model_download_only_from_the_catalog(self):
        self.login()
        self.assertEqual(self.post('/run', {'action': 'ollama-pull', 'model': 'evil; rm -rf /'}).status_code, 400)
        self.assertEqual(serve.command('ollama-pull', model='qwen3:8b')[-1], 'qwen3:8b')


class Translations(unittest.TestCase):
    def test_every_ui_text_has_a_portuguese_translation(self):
        import importlib.util
        if importlib.util.find_spec('fastapi') is None:
            self.skipTest('needs the ui extra')
        spec = importlib.util.spec_from_file_location('ui_strings', Path(__file__).resolve().parents[1] / 'scripts' / 'ui_strings.py')
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        self.assertEqual(m.missing('pt-BR'), [])


class Hardware(unittest.TestCase):
    def test_recommendation_fits_the_machine(self):
        from newsreel import hardware
        gb = 1024 ** 3
        small = hardware.recommend({'vram_bytes': 6 * gb, 'ram_bytes': 32 * gb, 'disk_free_bytes': 500 * gb})
        for task, r in small['tasks'].items():
            self.assertIn(r['best']['fit'], ('gpu', 'partial'), task)
            self.assertLessEqual(r['best']['size_gb'], 6 * 1.25)
        big = hardware.recommend({'vram_bytes': 24 * gb, 'ram_bytes': 64 * gb, 'disk_free_bytes': 500 * gb})
        self.assertGreater(big['tasks']['script']['best']['params_b'], small['tasks']['script']['best']['params_b'])
        none = hardware.recommend({'vram_bytes': None, 'ram_bytes': 4 * gb, 'disk_free_bytes': 1 * gb})
        self.assertIsNone(none['tasks']['script']['best'])
        self.assertTrue(none['hosted'])

    def test_nvidia_smi_parsing(self):
        from newsreel import hardware
        g = hardware.gpus(lambda cmd: 'NVIDIA GeForce RTX 4050 Laptop GPU, 6141\n')
        self.assertEqual(g[0]['name'], 'NVIDIA GeForce RTX 4050 Laptop GPU'); self.assertEqual(g[0]['vram_bytes'], 6141 * 1024 * 1024)


class OllamaSetup(unittest.TestCase):
    def test_bind_address_is_read_as_this_computer(self):
        from newsreel import onboard
        self.assertEqual(onboard.ollama_base({'OLLAMA_HOST': '0.0.0.0:11434'}), 'http://127.0.0.1:11434')
        self.assertEqual(onboard.ollama_base({}), 'http://127.0.0.1:11434')

    def test_download_starts_a_stopped_server(self):
        from newsreel import onboard
        states = iter([False, False, True])
        started = []
        ok = onboard.ensure_ollama('/usr/bin/ollama', popen=lambda cmd, **kw: started.append(cmd),
                                   running=lambda: next(states), sleep=lambda s: None)
        self.assertTrue(ok); self.assertEqual(started, [['/usr/bin/ollama', 'serve']])

    def test_running_server_is_left_alone(self):
        from newsreel import onboard
        self.assertFalse(onboard.ensure_ollama('/usr/bin/ollama', popen=lambda *a, **k: self.fail('must not start'),
                                               running=lambda: True, sleep=lambda s: None))

    def test_catalog_lists_every_model_with_its_fit(self):
        from newsreel import hardware
        gb = 1024 ** 3
        rec = hardware.recommend({'vram_bytes': 6 * gb, 'ram_bytes': 32 * gb, 'disk_free_bytes': 48 * gb,
                                  'installed_models': ['qwen3:8b']})
        self.assertEqual(len(rec['models']), len(hardware.catalog()['models']))
        by_tag = {m['tag']: m for m in rec['models']}
        self.assertTrue(by_tag['qwen3:8b']['installed'])
        self.assertEqual(by_tag['qwen3.8:27b']['fit'], 'too_big')


class WelcomePatches(Serve):
    def test_schedule_produces_hours_before_publishing_on_chosen_days(self):
        f = {'publish_episode_at': '07:00', 'produce_at': '23:00', 'produce_mode': 'before', 'hours_before': '4',
             'days_shown': '1', 'day_monday': '1', 'day_friday': '1', 'approve': '1', 'shorts_none': '1',
             'voice_mode': 'mine', 'voice_speed': '9', 'host_name': ' Ana ', 'host_role': '', 'host_tone': 'clear'}
        p = serve._host_voice_schedule_patch(f)
        self.assertEqual(p['host'], {'name': 'Ana', 'tone': 'clear'})
        self.assertEqual(p['voice'], {'speed': 1.5, 'reference_wav': ''})  # no recording saved: never point at a missing file
        s = p['schedule']
        self.assertEqual((s['days'], s['hours_before'], s['approve_before_publishing'], s['publish_shorts_at']),
                         (['monday', 'friday'], 4, True, []))
        from newsreel import config_model as cm
        self.assertEqual(cm.Schedule(**s).produce_at, '03:00')

    def test_brand_patch_takes_valid_custom_colors_only(self):
        p = serve._brand_patch({'palette': 'ocean', 'fonts': 'editorial', 'color_primary': '#ff0000', 'color_accent': 'red'})
        from newsreel import onboard
        self.assertEqual(p['colors']['primary'], '#FF0000')
        self.assertEqual(p['colors']['accent'], onboard.PALETTES['ocean'][1]['accent'])
        self.assertEqual(p['fonts'], {'display': 'Fraunces', 'body': 'Source Sans 3'})
        self.assertNotIn('logo', p)

    def test_logo_accepts_svg_and_png_only(self):
        svg = b'<svg xmlns="http://www.w3.org/2000/svg"/>'
        self.assertEqual(serve.logo_svg(svg), svg)
        import struct
        png = b'\x89PNG\r\n\x1a\n' + b'\0\0\0\rIHDR' + struct.pack('>II', 40, 20) + b'\0' * 20
        self.assertIn(b'viewBox="0 0 40 20"', serve.logo_svg(png))
        with self.assertRaises(ValueError):
            serve.logo_svg(b'GIF89a')


class StartProduction(Serve):
    def test_home_shows_the_checklist_and_start_waits_for_parts(self):
        parts = lambda model=None: [{'label': 'Voice', 'ok': False}]  # noqa: E731
        with mock.patch.object(appcore, '_parts', parts), mock.patch.object(serve, '_parts', parts):
            self.login()
            r = self.c.get('/')
            self.assertEqual(r.status_code, 200)
            self.assertIn('Getting the channel ready', r.text)
            self.assertIn('Start production', r.text)
            r = self.post('/start-episode', {})
            self.assertIn('Install these first: Voice', r.text)

    def test_claude_progress_lines_are_readable(self):
        from newsreel import claude_run
        ev = {'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': 'Researching.'},
                                                           {'type': 'tool_use', 'name': 'Bash', 'input': {'command': 'newsreel tts x'}}]}}
        self.assertEqual(claude_run.line(ev), 'Researching.\n→ Bash: newsreel tts x')
        self.assertTrue(claude_run.line({'type': 'result', 'result': 'done', 'total_cost_usd': 1.5}).startswith('✓ done'))
        self.assertIsNone(claude_run.line({'type': 'system'}))
        self.assertTrue(any('publish' in d for d in claude_run.DENIED))


class ServeToken(unittest.TestCase):
    def test_loopback_token_survives_a_restart_and_other_hosts_get_a_new_one(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {'NEWSREEL_HOME': d}):
            a = serve.serve_token('127.0.0.1')
            self.assertEqual(serve.serve_token('127.0.0.1'), a)
            if os.name != 'nt':  # Windows has no POSIX mode bits: the file lives in the user's own profile folder
                self.assertEqual(oct(os.stat(Path(d) / 'serve-token').st_mode & 0o777), '0o600')
            self.assertNotEqual(serve.serve_token('10.0.0.5'), a)


class LocalMake(unittest.TestCase):
    def test_duplicates_merge_and_news_search_links_unwrap(self):
        from newsreel import make
        with mock.patch.object(make, '_embed', lambda texts: None):
            out = make.dedupe([{'title': 'OpenAI launches new model GPT today', 'snippet': '', 'url': 'a', 'weight': 1},
                               {'title': 'OpenAI launches new model GPT', 'snippet': '', 'url': 'b', 'weight': 2},
                               {'title': 'Chip exports change in Brazil', 'snippet': '', 'url': 'c', 'weight': 1}])
        self.assertEqual(len(out), 2); self.assertEqual(out[0]['url'], 'b'); self.assertEqual(out[0]['also'], ['a'])
        self.assertEqual(make._real_url('https://www.bing.com/news/apiclick.aspx?url=https%3a%2f%2fx.com%2fy&c=1'), 'https://x.com/y')
        self.assertTrue(make.SPONSORED.search('https://oglobo.globo.com/patrocinado/dino/x'))

    def test_automatic_scenes_put_an_action_every_few_spoken_words(self):
        from newsreel import make
        turns = [{'id': 't1', 'text': 'Bom dia, hoje temos três notícias importantes sobre inteligência artificial e chips no Brasil.'},
                 {'id': 't2', 'text': 'A primeira fala de regulação, de dinheiro e de quem ganha com isso tudo agora mesmo.'},
                 {'id': 't3', 'text': 'Foi isso de hoje, até amanhã.'}]
        out = make.auto_scenes(turns, 'Título', {'t2': {'title': 'Regulação e dinheiro', 'labels': ['Regulação', 'Dinheiro']}})
        self.assertNotEqual(out[0]['scenes'][0]['type'], 'brand')  # the cold open: a content scene, never the logo card
        for t in out:
            for sc in t['scenes']:
                for w in sc.get('on', []):
                    self.assertIn(w, t['text'])
        self.assertNotEqual(out[1]['scenes'][0]['type'], out[0]['scenes'][-1]['type'])
        self.assertEqual(out[1]['scenes'][0]['title'], 'Regulação e dinheiro')
        self.assertEqual(out[2]['scenes'][0], {'type': 'brand', 'title': 'Foi isso de hoje'})  # the sign-off closes on the logo

    def test_on_screen_text_is_complete_accented_and_from_the_story(self):
        from newsreel import make
        self.assertEqual(make.headline('Hoje temos duas notícias principais que mudam o jogo para estudantes pesquisadores.'),
                         'Hoje temos duas notícias principais')  # never ends on "que"
        self.assertEqual(make.brand_title('Regra CAPES: Como usar IA em trabalhos de pós-graduação sem anular a pesquisa'),
                         'Como usar IA em trabalhos de pós-graduação sem anular a pesquisa')
        src = 'A CAPES publicou uma portaria nova em 14 de dezembro sobre a pós-graduação.'
        self.assertIsNone(make._scene_ok('Governo proíbe robôs de vez', [], src, {}, 'pt-BR'))  # invented words
        self.assertIsNone(make._scene_ok('CAPES publica portaria 15', [], src, {}, 'pt-BR'))  # a number not in the source
        self.assertEqual(make._scene_ok('CAPES publica portaria nova', ['CAPES', '14 de dezembro', 'dia'], src, {}, 'pt-BR'),
                         ('CAPES publica portaria nova', ['CAPES', '14 de dezembro']))  # "dia" alone says nothing

    def test_only_spelling_is_taken_from_the_accent_pass(self):
        from newsreel import make
        self.assertEqual(make.respell('As noticias reforcam regas claras, doze vezes.', 'As notícias reforçam regras claras, onze vezes.', {'regras'}),
                         'As notícias reforçam regras claras, doze vezes.')  # a number word never changes
        self.assertEqual(make.respell('As regas claras.', 'As regras claras.'), 'As regas claras.')  # a typo fix needs the sources' word
        self.assertEqual(make.accent('a pos-graduacao e as informacoes', {'pos': 'pós'}, 'pt-BR'), 'a pós-graduação e as informações')
        self.assertEqual(make.unaccented('a graduacao e as decisoes', 'pt-BR'), ['decisoes', 'graduacao'])
        self.assertEqual(make.unaccented('a graduacao', 'en-US'), [])


class Library(Serve):
    def test_episodes_page_lists_units_with_a_plain_state_and_hides_examples(self):
        self.login()
        ep = self.root / 'episodes' / '2026-12-15'; (ep / 'deliverables').mkdir(parents=True)
        (ep / 'episode.json').write_text(json.dumps({'title': 'Real one', 'coverage_date': '2026-12-15', 'script_turns': [{'id': 't1', 'text': 'Oi'}],
                                                     'outputs': {}}), encoding='utf-8')
        demo = self.root / 'episodes' / 'demo-openui'; demo.mkdir()
        (demo / 'episode.json').write_text(json.dumps({'title': 'Demo one', 'outputs': {}}), encoding='utf-8')
        r = self.c.get('/episodes')
        self.assertEqual(r.status_code, 200)
        self.assertIn('Real one', r.text); self.assertIn('Draft', r.text); self.assertIn('Script', r.text)
        self.assertIn('Examples that come with Newsreel', r.text)  # behind developer mode
        r = self.c.get('/episodes/script?unit=episodes/2026-12-15/episode.json')
        self.assertEqual(r.status_code, 200); self.assertIn('Oi', r.text)
        self.assertEqual(self.c.get('/episodes/script?unit=config/channel.json').status_code, 404)


class SplitLong(unittest.TestCase):
    def test_long_sentences_split_at_a_comma_or_conjunction_near_the_middle(self):
        from newsreel.make import split_long
        out = split_long('O recurso já lançou no mês passado para assinantes pagos mas agora está disponível na versão pessoal em inglês para todos.')
        self.assertEqual(out.count('.'), 2)
        self.assertTrue(all(len(s.split()) <= 16 for s in out.split('. ')))
        self.assertEqual(split_long('Frase curta.'), 'Frase curta.')


class Faithful(unittest.TestCase):
    def test_a_local_rewrite_keeps_the_facts_and_the_accents(self):
        from newsreel.make import faithful
        o = 'O objetivo é preservar a autonomia dos pesquisadores sem comprometer a integridade científica.'
        self.assertEqual(faithful(o, 'O objetivo é preservar a autonomia dos pesquisadores. Sem comprometer a integridade cientifica.'),
                         'O objetivo é preservar a autonomia dos pesquisadores. Sem comprometer a integridade científica.')
        self.assertIsNone(faithful('na segunda dia doze de dezembro.', 'na segunda dia quatorze de dezembro.'))


class LibraryRefresh(Serve):
    def test_the_list_alone_can_be_fetched_for_the_refresh(self):
        self.login()
        ep = self.root / 'episodes' / '2026-12-15'; ep.mkdir(parents=True)
        (ep / 'episode.json').write_text(json.dumps({'title': 'Fresh one', 'outputs': {}}), encoding='utf-8')
        r = self.c.get('/episodes/library')
        self.assertEqual(r.status_code, 200); self.assertIn('Fresh one', r.text); self.assertIn('id="lib-list"', r.text)
        self.assertNotIn('<nav', r.text)


class CancelProduction(unittest.TestCase):
    def test_a_cancelled_job_records_it_and_stops_its_command(self):
        import subprocess as sp
        import sys as _s
        import tempfile
        import time as _t
        from pathlib import Path as P
        if os.name == 'nt':
            self.skipTest('POSIX process groups')
        d = P(tempfile.mkdtemp()); st = d / 'j.json'; st.write_text('{}')
        p = sp.Popen([_s.executable, '-m', 'newsreel.jobrun', str(st), '--', _s.executable, '-c', 'import time; time.sleep(30)'],
                     start_new_session=True, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
        for _ in range(50):
            if json.loads(st.read_text()).get('state') == 'running':
                break
            _t.sleep(.1)
        os.killpg(p.pid, signal.SIGTERM); p.wait(10)
        self.assertEqual(json.loads(st.read_text())['state'], 'cancelled')


class VoiceTakes(Serve):
    def _wav(self, seconds=2.5, amp=.3, noise=.001):
        import io
        import math
        import random
        import struct
        import wave
        b = io.BytesIO(); w = wave.open(b, 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
        fr = b''.join(struct.pack('<h', int(32767 * max(-1, min(1, amp * math.sin(2 * math.pi * 220 * i / 24000) * (math.sin(2 * math.pi * 3 * i / 24000) > -.3)
                                                                 + random.gauss(0, noise))))) for i in range(int(24000 * seconds)))
        w.writeframes(fr); w.close(); return b.getvalue()

    @unittest.skipUnless(shutil.which(voice_samples._ffmpeg()), 'ffmpeg is needed to convert a take')
    def test_a_take_is_saved_checked_and_listed(self):
        self.login()
        r = self.c.get('/voice'); self.assertEqual(r.status_code, 200); self.assertIn('id="vt"', r.text)
        r = self.c.post('/voice/take', data={'n': '0'}, files={'voice': ('t.wav', self._wav(), 'audio/wav')}, headers={'Origin': BASE})
        self.assertEqual(r.status_code, 200, r.text)
        st = voice_samples.state(); self.assertEqual(st['recorded'], 1); self.assertTrue(st['rows'][0]['ok'], st['rows'][0])
        self.assertTrue((self.root / 'brand' / 'voice' / 'samples' / '00.wav').exists())
        r = self.c.post('/voice/take', data={'n': '1'}, files={'voice': ('t.wav', self._wav(.5), 'audio/wav')}, headers={'Origin': BASE})
        self.assertIn('Too short', r.text)
        r = self.c.post('/voice/take/remove', data={'n': '0'}, headers={'Origin': BASE})
        self.assertEqual(voice_samples.state()['good'], 0)

    def test_noise_and_level_are_reported(self):
        import numpy as np
        rng = np.random.default_rng(1)
        self.assertIn('Too much background noise: record in a quieter room.', voice_samples.measure((rng.standard_normal(72000) * .2).astype('float32'))['problems'])
        self.assertIn('Too quiet: get closer to the microphone.', voice_samples.measure((rng.standard_normal(72000) * .002).astype('float32'))['problems'])
