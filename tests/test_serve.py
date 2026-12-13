"""Smoke and security tests of the local UI (#46, #53). Skipped when the ui extra is not installed."""
import json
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
from newsreel import util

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
                   mock.patch.object(serve, 'data_dir', lambda: root / 'data'), mock.patch.object(previews, 'data_dir', lambda: root / 'data'),
                   mock.patch.object(previews, 'MODELS', root / 'models'), mock.patch.object(previews, 'remote_size', lambda *a, **k: None)]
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
        r = self.post('/schedule', {'produce_at': '25:00', 'publish_episode_at': '06:00', 'publish_shorts_at': '09:00', 'weekly_edition_day': 'sunday'})
        self.assertIn('Not saved', r.text); self.assertEqual(cm.backups(), [])
        r = self.post('/schedule', {'produce_at': '22:30', 'publish_episode_at': '06:00', 'publish_shorts_at': '09:00, 18:00', 'weekly_edition_day': 'sunday'})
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
            self.assertEqual((r.status_code, r.headers['location']), (303, '/setup'))
            for step in ('machine', 'template', 'channel', 'llm', 'voice', 'brand', 'accounts', 'schedule', 'test'):
                self.assertEqual(self.c.get('/setup', params={'step': step}).status_code, 200, step)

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
        self.assertIn('Visão geral', self.c.get('/', headers={'Accept-Language': 'pt-BR,pt;q=0.9'}).text)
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
