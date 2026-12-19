"""Channel setup and production flow: automatic production, one pipeline for every writer, a model per stage,
the welcome checks, pending items at the end and deleting an unpublished episode."""
import json
import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from zoneinfo import ZoneInfo

from newsreel import appcore, autorun, claude_run, llm, setup_checks, util

EXAMPLE = Path(__file__).resolve().parents[1] / 'config' / 'channel.example.json'


class Channel(unittest.TestCase):
    """A throwaway channel: config, episodes and data in a temp folder."""

    def setUp(self):
        root = self.root = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, root, True)
        for d in ('config', 'episodes', 'data'):
            (root / d).mkdir()
        example = root / 'config' / 'channel.example.json'
        example.write_text(EXAMPLE.read_text(encoding='utf-8'), encoding='utf-8')
        self.cfgfile = root / 'config' / 'channel.json'
        self.write_cfg({'channel': {'name': 'Test', 'timezone': 'America/Sao_Paulo'}})
        for p in (mock.patch.object(util, 'EXAMPLE', example), mock.patch.object(util, 'CONFIG', self.cfgfile),
                  mock.patch.object(appcore, 'ROOT', root), mock.patch.object(appcore, 'episodes_dir', lambda: root / 'episodes'),
                  mock.patch.object(appcore, 'data_dir', lambda: root / 'data'), mock.patch.object(util, 'data_dir', lambda: root / 'data'),
                  mock.patch.object(util, 'episodes_dir', lambda: root / 'episodes')):
            p.start(); self.addCleanup(p.stop)
        util.reload_config(); self.addCleanup(util.reload_config)

    def write_cfg(self, data):
        self.cfgfile.write_text(json.dumps(data), encoding='utf-8'); util.reload_config()


class AutoProduction(Channel):
    def test_schedule_patch_keeps_auto_produce_only_when_the_form_shows_it(self):
        f = {'days_shown': '1', 'day_monday': '1', 'produce_mode': 'fixed', 'produce_at': '23:00', 'publish_episode_at': '06:00'}
        self.assertNotIn('auto_produce', appcore.schedule_form_patch(f)['schedule'])  # the old web form never turns it off
        self.assertTrue(appcore.schedule_form_patch({**f, 'auto_shown': '1', 'auto_produce': '1'})['schedule']['auto_produce'])
        self.assertFalse(appcore.schedule_form_patch({**f, 'auto_shown': '1'})['schedule']['auto_produce'])

    def test_an_episode_is_due_only_the_night_before_an_episode_day(self):
        self.write_cfg({'channel': {'name': 'T', 'timezone': 'America/Sao_Paulo'},
                        'schedule': {'days': ['monday'], 'produce_at': '23:00', 'publish_episode_at': '06:00', 'produce_mode': 'fixed',
                                     'auto_produce': True}})
        tz = ZoneInfo('America/Sao_Paulo')
        self.assertTrue(autorun.due(datetime(2026, 12, 20, 23, 0, tzinfo=tz))[0])  # Sunday night: Monday's episode
        self.assertFalse(autorun.due(datetime(2026, 12, 22, 23, 0, tzinfo=tz))[0])  # Tuesday night: next is a week away
        self.assertEqual(autorun.next_run(datetime(2026, 12, 18, 12, 0, tzinfo=tz)).date().isoformat(), '2026-12-20')

    def test_nothing_starts_when_it_is_off(self):
        with mock.patch.object(appcore, 'start_production') as start:
            r = autorun.autoproduce(wait=False)
        self.assertFalse(r['started']); start.assert_not_called()

    def test_the_tasks_of_each_system(self):
        cmd = ['C:\\Newsreel\\.venv\\Scripts\\pythonw.exe', '-m', 'newsreel', 'autoproduce']
        xml = autorun.windows_xml('produce', cmd, 23, 5)
        self.assertIn('<StartBoundary>2026-01-01T23:05:00</StartBoundary>', xml)
        self.assertIn('<WakeToRun>true</WakeToRun>', xml); self.assertIn('<StartWhenAvailable>true</StartWhenAvailable>', xml)
        self.assertIn('<ExecutionTimeLimit>PT0S</ExecutionTimeLimit>', xml)
        self.assertIn('<Interval>PT15M</Interval>', autorun.windows_xml('queue', cmd))
        plist = autorun.launchd_plist('produce', ['/usr/bin/python3', '-m', 'newsreel', 'autoproduce'], 6, 30)
        self.assertIn('<key>Hour</key><integer>6</integer>', plist)
        lines = autorun.cron_lines(23, 0)
        self.assertTrue(lines[0].startswith('0 23 * * * ') and 'autoproduce' in lines[0])
        self.assertTrue(lines[1].startswith('*/15 * * * * ') and 'queue-run' in lines[1])

    def test_sync_on_linux_writes_and_clears_the_crontab(self):
        tab = {'text': 'MAILTO=x\n'}

        def run(cmd, **kw):
            if cmd[:2] == ['crontab', '-l']:
                return SimpleNamespace(returncode=0, stdout=tab['text'], stderr='')
            tab['text'] = kw.get('input', '')
            return SimpleNamespace(returncode=0, stdout='', stderr='')
        self.write_cfg({'channel': {'name': 'T'}, 'schedule': {'produce_at': '23:00', 'publish_episode_at': '06:00', 'auto_produce': True}})
        with mock.patch.object(autorun, '_system', lambda: 'Linux'):
            self.assertTrue(autorun.sync(run)['ok'])
            self.assertIn('autoproduce', tab['text']); self.assertIn('MAILTO=x', tab['text'])
            self.write_cfg({'channel': {'name': 'T'}, 'schedule': {'produce_at': '23:00', 'publish_episode_at': '06:00', 'auto_produce': False}})
            autorun.sync(run)
        self.assertNotIn('autoproduce', tab['text'])
        self.assertIn('queue-run', tab['text'])  # what the owner scheduled still goes out


class Stages(Channel):
    def test_each_stage_can_have_its_own_ai(self):
        rows = {'research': ('', ''), 'script': ('cloud:openai', 'gpt-x'), 'factcheck': ('local', ''), 'packaging': ('codex-cli', ''),
                'shorts': ('claude-code', 'sonnet')}
        p = appcore.stages_patch(rows)
        self.assertEqual(p['research'], {'provider': None, 'cloud': None, 'model': None, 'base_url': None})  # clears an old choice
        self.write_cfg({'channel': {'name': 'T'}, 'llm': {'stages': p, 'local': {'model': 'qwen3:8b'}}})
        s = llm.stage_spec('script')
        self.assertEqual((s.provider, s.model, s.base_url, s.options['key_name']), ('openai-compatible', 'gpt-x', llm.CLOUDS['openai'][1], 'openai'))
        self.assertEqual(llm.stage_spec('factcheck').model, 'qwen3:8b')
        self.assertEqual(llm.stage_spec('packaging').provider, 'codex-cli')
        self.assertEqual(llm.stage_spec('research', default=llm.Spec('claude-code')).provider, 'claude-code')
        self.assertIsNone(llm.agent_for('script'))  # a cloud model writes the script through newsreel make
        self.assertEqual(appcore.local_model_needed(), 'qwen3:8b')
        self.assertEqual(appcore.stage_value(p['script']), 'cloud:openai')

    def test_the_default_writer_is_the_claude_code_agent(self):
        self.assertEqual(llm.agent_for('script'), 'claude-code')
        self.write_cfg({'channel': {'name': 'T'}, 'llm': {'stages': {'script': {'provider': 'codex-cli'}}}})
        self.assertEqual(llm.agent_for('script'), 'codex-cli')

    def test_a_cloud_key_is_read_from_the_environment_first(self):
        with mock.patch.dict('os.environ', {'NEWSREEL_GEMINI_API_KEY': 'k-1'}):
            self.assertEqual(llm.api_key('gemini'), 'k-1')

    def test_a_cloud_model_sends_the_owners_key(self):
        sent = {}

        def post(url, body, timeout=3600, key=None):
            sent.update(url=url, key=key)
            return {'choices': [{'message': {'content': '{"a": 1}'}, 'finish_reason': 'stop'}]}
        s = llm.Spec('openai-compatible', model='m', base_url='https://api.example.com/v1', options={'key_name': 'openai'})
        with mock.patch.object(llm, '_post', post), mock.patch.object(llm, 'api_key', lambda n: 'sk-test'):
            r = llm.chat(s, [{'role': 'user', 'content': 'x'}], schema={'type': 'object'})
        self.assertEqual(sent, {'url': 'https://api.example.com/v1/chat/completions', 'key': 'sk-test'})
        self.assertEqual(r['data'], {'a': 1})

    def test_codex_answers_through_its_last_message(self):
        def run(cmd, prompt):
            self.assertEqual(cmd[:3], ['codex', 'exec', '--skip-git-repo-check']); self.assertIn('read-only', cmd)
            Path(cmd[cmd.index('-o') + 1]).write_text('{"ok": true}', encoding='utf-8')
            return SimpleNamespace(returncode=0, stdout='', stderr='')
        r = llm.chat(llm.Spec('codex-cli'), [{'role': 'user', 'content': 'x'}], schema={'type': 'object'}, transport=run)
        self.assertEqual(r['data'], {'ok': True})

    def test_writer_choices_of_the_wizard(self):
        p, err = appcore._writer_patch('codex')
        self.assertIsNone(err); self.assertTrue(all(c['provider'] == 'codex-cli' for c in p['llm']['stages'].values()))
        p, _ = appcore._writer_patch('cloud:gemini')
        self.assertTrue(all(c['cloud'] == 'gemini' for c in p['llm']['stages'].values()))
        p, _ = appcore._writer_patch('claude')
        self.assertTrue(all(c['provider'] is None for c in p['llm']['stages'].values()))  # back to Claude for every stage


class Agent(Channel):
    def test_the_agent_stops_at_the_script(self):
        for task in (claude_run.FIRST_EPISODE, claude_run.TOPIC_EPISODE):
            self.assertIn('do not run `newsreel produce`', task); self.assertIn('UNIT:', task)
        self.assertTrue(any('produce' in d for d in claude_run.DENIED))
        self.assertEqual(claude_run.CLAUDE_ENV['BASH_DEFAULT_TIMEOUT_MS'], '600000')

    def test_the_edition_is_found_by_its_unit_line_or_by_time(self):
        ep = self.root / 'episodes' / '2026-12-18'; ep.mkdir()
        (ep / 'episode.json').write_text(json.dumps({'script_turns': [{'id': 't1'}]}), encoding='utf-8')
        with mock.patch.object(util, 'ROOT', self.root):
            self.assertEqual(claude_run.find_unit('UNIT: episodes/2026-12-18/episode.json', 0), (ep / 'episode.json').resolve())
            self.assertEqual(claude_run.find_unit('done', 0), (ep / 'episode.json').resolve())
            self.assertIsNone(claude_run.find_unit('done', 4_000_000_000))

    def test_denied_commands_are_said(self):
        out = claude_run.line({'type': 'result', 'result': 'stopped', 'permission_denials': [
            {'tool_name': 'Bash', 'tool_input': {'command': 'curl x'}}]})
        self.assertIn('Blocked by the permissions: Bash: curl x', out)

    def test_codex_events_become_lines(self):
        self.assertEqual(claude_run.codex_line({'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'Pesquisando.'}}),
                         'Pesquisando.')
        self.assertEqual(claude_run.codex_line({'type': 'item.completed', 'item': {'type': 'command_execution', 'command': 'ls'}}),
                         '→ Bash: ls')
        self.assertIsNone(claude_run.codex_line({'type': 'turn.started'}))


class ClaudeReady(unittest.TestCase):
    def test_signed_in_or_not(self):
        with mock.patch.object(util, 'claude_exe', lambda: '/bin/claude'):
            ok = util.claude_ready(lambda cmd: SimpleNamespace(returncode=0, stdout=json.dumps({'loggedIn': True}), stderr=''))
            self.assertTrue(ok['ok'] and ok['signed_in'])
            no = util.claude_ready(lambda cmd: SimpleNamespace(returncode=1, stdout='Not logged in', stderr=''))
            self.assertFalse(no['ok']); self.assertIn('not signed in', no['error'])
            old = util.claude_ready(lambda cmd: SimpleNamespace(returncode=1, stdout='', stderr="error: unknown command 'auth'"))
            self.assertTrue(old['ok']); self.assertIsNone(old['signed_in'])

            def boom(cmd):
                raise OSError('secret path C:\\Users\\x\\claude.exe')
            broken = util.claude_ready(boom)  # an exception's text never reaches the browser
            self.assertTrue(broken['ok']); self.assertIsNone(broken['error'])
        with mock.patch.object(util, 'claude_exe', lambda: None):
            self.assertFalse(util.claude_ready()['installed'])


class Welcome(Channel):
    def test_a_source_is_checked_for_recent_news(self):
        now = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)
        feed = ('<?xml version="1.0"?><rss version="2.0"><channel><title>Tech News</title>'
                '<item><title>A</title><link>https://x/a</link><pubDate>Fri, 18 Dec 2026 09:00:00 GMT</pubDate></item>'
                '<item><title>B</title><link>https://x/b</link><pubDate>Mon, 01 Dec 2026 09:00:00 GMT</pubDate></item>'
                '</channel></rss>').encode()
        r = setup_checks.check_source('https://x/feed', now=now, get=lambda u: feed)
        self.assertEqual((r['feed'], r['items'], r['recent'], r['title']), ('https://x/feed', 2, 1, 'Tech News'))
        self.assertEqual(setup_checks.source_entry(r)['kind'], 'rss')
        bad = setup_checks.check_source('https://nothing.example', now=now, get=lambda u: b'<html></html>', discover=False)
        self.assertIsNone(bad['feed']); self.assertTrue(bad['error'])

    def test_a_reference_voice_needs_the_consent(self):
        src = self.root / 'me.wav'; src.write_bytes(b'RIFF0000WAVE')
        with mock.patch.object(setup_checks, 'brand_dir', lambda: self.root / 'brand'), \
                mock.patch.object(setup_checks, 'brand_rel', lambda *p: 'brand/' + '/'.join(p)):
            with self.assertRaises(ValueError):
                setup_checks.set_reference(src, '  ')
            p = setup_checks.set_reference(src, 'Ana')
        self.assertEqual(p['voice']['consent']['by'], 'Ana'); self.assertTrue((self.root / 'brand' / 'voice' / 'reference.wav').exists())
        self.write_cfg({'channel': {'name': 'T'}, 'voice': {'reference_wav': 'brand/voice/reference.wav'}})
        self.assertFalse(setup_checks.voice_ok())
        self.write_cfg({'channel': {'name': 'T'}, 'voice': p['voice']})
        self.assertTrue(setup_checks.voice_ok())

    def test_the_microphone_of_each_system(self):
        self.assertEqual(setup_checks.microphone_input('Darwin'), ['-f', 'avfoundation', '-i', ':0'])
        listing = '[dshow @ 0] "Microfone (Realtek Audio)" (audio)\n'
        with mock.patch.object(util, 'tool', lambda n: 'ffmpeg'):
            got = setup_checks.microphone_input('Windows', run=lambda cmd: SimpleNamespace(stderr=listing))
        self.assertEqual(got, ['-f', 'dshow', '-i', 'audio=Microfone (Realtek Audio)'])

    def test_first_topics_go_into_the_queue_once(self):
        from newsreel import topics
        with mock.patch.object(topics, 'data_dir', lambda: self.root / 'data'):
            setup_checks.add_topics('Pão\n\nBolo\nPão\n')
            self.assertEqual([x['subject'] for x in topics.listing()['topics']], ['Pão', 'Bolo'])


class Episodes(Channel):
    def make_ep(self, name, **d):
        ep = self.root / 'episodes' / name; ep.mkdir(parents=True)
        (ep / 'episode.json').write_text(json.dumps({'title': name, **d}), encoding='utf-8')
        return f'episodes/{name}/episode.json'

    def test_an_unpublished_episode_moves_to_deleted(self):
        unit = self.make_ep('2026-12-18')
        with mock.patch.object(appcore, 'production_state', lambda: None):
            r = appcore.delete_unit(unit)
        self.assertFalse((self.root / 'episodes' / '2026-12-18').exists())
        self.assertTrue(Path(r['moved_to']).exists() and Path(r['moved_to']).parent.name == 'deleted')

    def test_a_published_episode_is_kept(self):
        unit = self.make_ep('2026-12-17', youtube={'video_id': 'abc'})
        with mock.patch.object(appcore, 'production_state', lambda: None), self.assertRaises(ValueError):
            appcore.delete_unit(unit)
        self.assertTrue((self.root / 'episodes' / '2026-12-17').exists())

    def test_the_episode_in_production_is_kept(self):
        unit = self.make_ep('2026-12-19')
        prod = {'job': {'state': 'running'}, 'unit': unit}
        with mock.patch.object(appcore, 'production_state', lambda: prod), self.assertRaises(ValueError):
            appcore.delete_unit(unit)


def test_hardware_line_says_where_the_voice_runs():
    from newsreel import setup_checks
    gb = 1024 ** 3
    best = {'tag': 'qwen3:8b', 'size_gb': 5}
    rec = lambda accel: (lambda: {'hardware': {'ram_bytes': 32 * gb, 'vram_bytes': 12 * gb, 'accelerator': accel},
                                  'tasks': {'script': {'best': best}}})
    assert 'NVIDIA card' in setup_checks.hardware_line(rec('cuda'))
    assert 'processor' in setup_checks.hardware_line(rec('cpu'))
    assert setup_checks.hardware_line(rec(None)).endswith('GB to download).')


def test_the_at_comes_from_the_connected_account(monkeypatch):
    from newsreel import config_model as cm
    from newsreel import oauth, vault
    saved = {}
    conf = {'channel': {'name': 'IA Hoje', 'handles': {'youtube': '@typed'}, 'handle': '@typed'}}
    monkeypatch.setattr('newsreel.util.cfg', lambda k, d=None: (conf['channel'].get(k.split('.')[1], d) if k.startswith('channel.')
                                                                 else conf.get(k, d)))
    monkeypatch.setattr(cm, 'save', lambda patch, replace=(): (saved.update(patch), conf.update(patch), {'ok': True})[-1])
    store = {'instagram': {'access_token': 'x', 'username': 'iahojenews'}, 'youtube': {'token': 'y'}}
    monkeypatch.setattr(vault, 'load', lambda name: (store.get(name), 'file'))
    assert oauth.remember_handle('instagram') == '@iahojenews'
    assert conf['channel']['handles']['instagram'] == '@iahojenews'
    assert oauth.remember_handle('youtube', lookup=lambda p, v: '@IAHojeNews') == '@IAHojeNews'
    assert conf['channel']['handle'] == '@IAHojeNews'
    assert oauth.remember_handle('youtube', lookup=lambda p, v: (_ for _ in ()).throw(OSError('offline'))) == ''
    monkeypatch.setattr(vault, 'path_of', lambda name: __import__('pathlib').Path('/nonexistent/x'))
    monkeypatch.setattr(vault, 'backend', lambda: 'file')
    oauth.disconnect('instagram')
    assert 'instagram' not in conf['channel']['handles']
    assert oauth.state()['instagram']['name'] == 'iahojenews'


def test_a_token_that_renews_itself_shows_no_short_expiry(monkeypatch):
    from newsreel import oauth, vault
    store = {'x': {'access_token': 'a', 'refresh_token': 'r', 'expires_at': '2020-01-01T00:00:00+00:00'},
             'linkedin': {'access_token': 'a', 'expires_at': '2020-01-01T00:00:00+00:00'}}
    monkeypatch.setattr(vault, 'load', lambda name: (store.get(name), 'file'))
    st = oauth.state()
    assert st['x']['expires'] is None and st['x']['renews'] and not st['x']['expired']
    assert st['linkedin']['expired']


def test_a_scene_text_too_long_is_shortened_not_a_stop():
    from newsreel import scenes
    long = 'Lightroom funções de inteligência artificial para retocar fotos sem esforço nenhum hoje'
    out = scenes.fit(long, 300)
    assert out.endswith('…') and scenes.textw(out, 26) <= 300 and long.startswith(out[:-1])
    assert scenes.fit('Lightroom', 300) == 'Lightroom'
    assert '…' in scenes.txt(long, 300, 46)
    assert 'Crescimento<' in scenes.txt('Crescimento', 162, 30)  # one word: smaller, never cut
    two = scenes.txt('Lightroom funções', 170, 30)  # a label in a small box: two lines, not "Lightroom…"
    assert '<br>' in two and '…' not in two
    assert '…' not in scenes.txt('Empreendedores testam ideias no Brasil', 240, 42)
    assert scenes.textw(scenes.fit('Supercalifragilisticexpialidocious' * 3, 120), 26) <= 120


def test_an_unknown_icon_gets_a_neutral_one(monkeypatch):
    from newsreel import scenes
    fake = {'icons': {'sparkles': {'body': '<path d="M0 0"/>'}}, 'width': 24, 'height': 24}
    monkeypatch.setattr(scenes, '_iconset', lambda prefix: fake)
    assert '<path d="M0 0"/>' in scenes.icon('lucide:hand-off')


def test_long_sentences_of_a_short_are_cut_before_the_speech_check():
    from newsreel import checks, shorts_local
    t = ('A Adobe lançou hoje uma versão do Lightroom que remove objetos das fotos automaticamente, usando inteligência '
         'artificial treinada com milhões de imagens licenciadas, e promete que o recurso chega a todos os assinantes '
         'ainda este mês sem custo extra.')
    out = checks.split_long(t)
    assert all(len(checks.words(s)) <= checks.LONG_HARD for s in checks.sentences(out))
    assert checks.words(out) == checks.words(t.replace(', e promete', '. E promete'))
    turns = shorts_local._short_sentences([{'id': 't1', 'text': t, 'voice_text': t}, {'id': 't2', 'text': 'Curta.'}], 'pt-BR')
    assert turns[0]['text'] == turns[0]['voice_text'] == out and turns[1] == {'id': 't2', 'text': 'Curta.'}


def test_a_voice_crash_is_tried_once_more(monkeypatch):
    import subprocess

    from newsreel import audio
    assert audio.crashed(3221225477) and audio.crashed(-11) and not audio.crashed(1)
    calls = []
    monkeypatch.setattr(audio, 'venv_python', lambda name: 'py')
    from newsreel import llm
    monkeypatch.setattr(llm, 'unload_local', lambda: [])
    monkeypatch.setattr(subprocess, 'run', lambda *a, **k: (calls.append(1), subprocess.CompletedProcess(a[0], 3221225477 if len(calls) == 1 else 0))[1])
    audio.run_tts('episodes/x/short.json')
    assert len(calls) == 2


def test_chapters_from_the_story_list_of_each_turn():
    from newsreel import packaging
    starts = {'st1': 0.0, 'st2': 96.1, 'st3': 154.7}
    turns = [{'id': f't{i}', 'start': v + k * 20, 'story_ids': [s]} for i, (s, v) in enumerate(starts.items()) for k in range(2)]
    turns.append({'id': 'end', 'start': 200.0})
    d = {'language': 'pt-BR', 'script_turns': turns, 'duration_seconds': 230,
         'stories': [{'id': 'st1', 'title': 'Adobe'}, {'id': 'st2', 'title': 'Pocket'}, {'id': 'st3', 'title': 'Instagram'}]}
    assert packaging.chapters(d) == [{'start': 0, 'title': 'Adobe'}, {'start': 96, 'title': 'Pocket'}, {'start': 154, 'title': 'Instagram'}]


def test_render_uses_one_process_when_the_disk_is_short(monkeypatch, tmp_path):
    import shutil as sh
    from collections import namedtuple

    from newsreel import scenes
    du = namedtuple('du', 'total used free')
    monkeypatch.setattr(scenes, 'cfg', lambda k, d=None: d)
    monkeypatch.setattr(sh, 'disk_usage', lambda p: du(1, 1, 9 * 1024 ** 3))
    assert scenes.render_workers(tmp_path) == 1
    monkeypatch.setattr(sh, 'disk_usage', lambda p: du(1, 1, 80 * 1024 ** 3))
    assert scenes.render_workers(tmp_path) == 4
    calls = []

    def hf(project, args, log):
        calls.append(args[args.index('--workers') + 1])
        if len(calls) == 1:
            (project / log).write_text('Not enough disk space for 4 workers')
            raise SystemExit('HyperFrames render falhou')
    monkeypatch.setattr(scenes, 'hf', hf)
    scenes._render(tmp_path, ['--quality', 'draft'], tmp_path / 'v.mp4', 'render.log')
    assert calls == ['4', '1']


def test_a_video_without_sound_stops_the_master(monkeypatch, tmp_path):
    import pytest

    from newsreel import audio
    mp4 = tmp_path / 'v.mp4'; mp4.write_bytes(b'x')
    monkeypatch.setattr(audio, 'loud', lambda p: (float('-inf'), float('-inf')))
    with pytest.raises(SystemExit, match='no sound'):
        audio.master(mp4, tmp_path / 'm.json')


def test_the_new_video_waits_for_the_old_one_to_be_closed(monkeypatch, tmp_path):
    from pathlib import Path

    from newsreel import audio
    src, dst = tmp_path / 'new.mp4', tmp_path / 'old.mp4'
    src.write_text('new'); dst.write_text('old')
    real, n = Path.replace, []

    def flaky(self, target):
        n.append(1)
        if len(n) < 3:
            raise PermissionError('in use')
        return real(self, target)
    monkeypatch.setattr(Path, 'replace', flaky)
    audio._swap(src, dst, wait=0)
    assert dst.read_text() == 'new' and len(n) == 3


def test_sound_effects_only_where_something_moves(monkeypatch, tmp_path):
    from newsreel import scenes
    monkeypatch.setattr(scenes, 'cfg', lambda k, d=None: .2 if k == 'brand.sfx_gain' else d)
    monkeypatch.setattr(scenes.subprocess, 'run', lambda *a, **k: None)
    monkeypatch.setattr(scenes, 'tool', lambda name: name)  # the mix command is not run: no ffmpeg needed
    (tmp_path / 'assets').mkdir()
    scenes.USED.clear()
    sc = [{'type': 'flow', 't': 0.0, 'marks': [1.0, 3.0, 5.0, 7.0]}]
    scenes.mk(sc[0]['marks'], 0, 0, 9); scenes.mk(sc[0]['marks'], 1, 0, 9)  # the scene animates two of its four marks
    scenes.mix(tmp_path, tmp_path / 'voice.wav', sc, 9.0)
    assert [x['at'] for x in scenes.read(tmp_path / 'sound-log.json')] == [1.0, 3.0]


def test_merge_columns_hold_their_own_icon():
    from newsreel import scenes
    import inspect
    assert '.col{flex:1;position:relative' in inspect.getsource(scenes)  # else the three icons pile up in the middle


def test_card_icons_follow_what_the_card_says(monkeypatch):
    from newsreel import make, scenes
    brands = {'icons': {'apple': {}, 'google': {}, 'googleplay': {}}}
    monkeypatch.setattr(scenes, '_iconset', lambda prefix: brands)
    names = set(make.entities('Agora a Apple e o Google aceitam envio pela Apple Store e pela Google Play.'))
    assert make.topic_icon('Apple', names) == 'simple-icons:apple'
    assert make.topic_icon('Google Play', names) == 'simple-icons:googleplay'
    assert make.topic_icon('Apple', set()) != 'lucide:smartphone'  # "app" is a stem of its own, not of "Apple"
    assert make.topic_icon('R$ 1.499', names) == 'lucide:banknote'
    assert make.topic_icon('despertador', names) == 'lucide:alarm-clock'
    assert make.topic_icon('Novas leis', names) == 'lucide:scale'
    assert make.topic_icon('caixa', names) == 'lucide:sparkles'  # nothing known: neutral, never a random icon


def test_a_card_that_holds_another_is_one_card():
    from newsreel import make
    assert make.distinct(['Apple', 'Apple Store', 'Google']) == ['Apple', 'Google']
    assert make.distinct(['Apple Store', 'Google', 'Apple']) == ['Apple', 'Google']


def test_cards_side_by_side_stay_inside_the_frame():
    from newsreel import scenes
    for n, w, gap in ((3, 270, 110), (3, 330, 70), (4, 240, 40), (2, 270, 110)):
        cw, cg, x0 = scenes.row(n, w, gap)
        assert x0 >= scenes.SAFE - .01 and x0 + n * cw + (n - 1) * cg <= scenes.BW - scenes.SAFE + .01


def test_stories_off_the_channels_subject_are_left_out(monkeypatch):
    from newsreel import make
    ans = {'stories': [{'candidate': 0, 'fit': 9, 'title': 'Novo modelo', 'headline': 'h', 'why': 'w', 'summary': 's'},
                       {'candidate': 1, 'fit': 3, 'title': 'Relógio novo', 'headline': 'h', 'why': 'w', 'summary': 's'},
                       {'candidate': 2, 'fit': 8, 'title': 'Agente de IA', 'headline': 'h', 'why': 'w', 'summary': 's'}]}
    monkeypatch.setattr(make, '_ask', lambda *a, **k: json.loads(json.dumps(ans)))
    monkeypatch.setattr(make, 'cfg', lambda k, d=None: 'x')
    cands = [{'title': f't{k}', 'publisher': 'p', 'published_at': '2026-12-17T10:00', 'coverage': 1, 'snippet': ''} for k in range(3)]
    out = make.pick(None, cands, None, 2)
    assert [x['candidate'] for x in out['stories']] == [0, 2] and out['off_beat'] == ['Relógio novo'] and not out.get('few_on_beat')
    ans['stories'][2]['fit'] = 2  # only one on the subject: the closest of the rest completes the edition, with a warning
    out = make.pick(None, cands, None, 2)
    assert [x['candidate'] for x in out['stories']] == [0, 1] and out['few_on_beat']


def test_episode_scenes_change_layout_and_a_photo_takes_the_frame():
    from newsreel import scenes
    sc = [{'type': t} for t in ('brand', 'terminal', 'merge', 'photo', 'switches', 'replace', 'flow')]
    scenes.layouts(sc)
    ways = [s['layout'] for s in sc]
    assert ways[0] == 'right' and ways[3] == 'full' and all(a != b for a, b in zip(ways, ways[1:]))
    assert set(ways) >= {'right', 'left', 'center'}


def test_official_photo_comes_from_the_companys_own_page(tmp_path):
    from newsreel import photos, util
    import struct
    import zlib

    def png(w, h):
        def ch(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
        return b'\x89PNG\r\n\x1a\n' + ch(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + ch(b'IDAT', b'x' * 30000) + ch(b'IEND', b'')

    def real_png(w, h):  # a PNG that decodes in full (noise, so it stays over MIN_BYTES)
        import random
        rnd = random.Random(1)
        raw = b''.join(b'\x00' + rnd.randbytes(w * 3) for _ in range(h))
        def ch(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
        return b'\x89PNG\r\n\x1a\n' + ch(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + ch(b'IDAT', zlib.compress(raw)) + ch(b'IEND', b'')
    pages = {
        'https://techcrunch.com/amazon-watch': b'<a href="https://techcrunch.com/other">x</a><a href="https://twitter.com/amazon">t</a>'
                                               b'<a href="https://www.aboutamazon.com/news/devices/echo-time">the announcement</a>',
        'https://www.aboutamazon.com/news/devices/echo-time': b'<meta property="og:image" content="https://m.media-amazon.com/echo.png">',
        'https://m.media-amazon.com/echo.png': real_png(800, 450),
    }
    unit = tmp_path / 'episode.json'
    util.write(unit, {'sources': [{'id': 's1', 'url': 'https://techcrunch.com/amazon-watch', 'excerpt': ''}],
                      'stories': [{'id': 'st1', 'title': 'Amazon lança o relógio Echo Time', 'source_ids': ['s1']},
                                  {'id': 'st2', 'title': 'Nada oficial aqui', 'source_ids': []}]})
    assert photos.find(unit, get=lambda u: pages[u]) == 1
    d = util.read(unit); ph = d['stories'][0]['photo']
    assert ph['credit'] == 'Amazon' and ph['page'].startswith('https://www.aboutamazon.com/') and (tmp_path / ph['file']).exists()
    assert d['stories'][1].get('photo') is None and d['stories'][1]['photo_checked']
    assert photos.owner('https://techcrunch.com/x', ['TechCrunch'], {'techcrunch.com'}) is None  # the outlet is never official
    assert photos.size(png(1600, 900)) == (1600, 900)
    assert photos.owner('https://pocketoption.com/x', ['Pocket'], set()) is None  # a name that only contains it
    assert photos.owner('https://news.samsung.com/br/x', ['Samsung'], set()) == 'Samsung'
    acrobat = '<title>Adobe Acrobat Reader: leitor de PDF gratuito</title>'  # a loose search hit, not the story's page
    assert not photos.about_story(acrobat, 'https://www.adobe.com/br/acrobat/pdf-reader.html',
                                  {'title': 'Photoshop e Lightroom desativam a IA generativa'}, ['Adobe'], 2)


def test_a_story_with_an_official_photo_opens_on_it():
    from newsreel import make
    words = 'A Amazon apresentou o relógio Echo Time com assistente de voz em português'
    turns = [{'id': 't1', 'text': 'Bom dia, este é o resumo de hoje com tudo o que aconteceu.', 'story_ids': ['st0']},
             {'id': 't2', 'text': words, 'story_ids': ['st1']},
             {'id': 't3', 'text': 'O aparelho chega ao Brasil em janeiro com preço de lançamento.', 'story_ids': ['st1']},
             {'id': 't4', 'text': 'Até amanhã.', 'story_ids': ['st9']}]
    out = make.auto_scenes(turns, 'Título', {}, {'st1': {'file': 'images/st1.png', 'credit': 'Amazon'}})
    assert out[1]['scenes'][0]['type'] == 'photo' and out[1]['scenes'][0]['credit'] == 'Amazon'
    assert out[2]['scenes'][0]['type'] != 'photo'


def test_the_language_model_leaves_memory_before_the_voice():
    from newsreel import llm
    sent = []
    got = llm.unload_local('http://ollama', get=lambda u: {'models': [{'name': 'gemma4:e4b', 'size': 8_000_000_000}]},
                           post=lambda u, body: sent.append((u, body)), wait=0)
    assert got == ['gemma4:e4b'] and sent == [('http://ollama/api/generate', {'model': 'gemma4:e4b', 'keep_alive': 0})]
    # keep_alive 0 is answered before the memory is free: the voice waits until Ollama no longer lists the model
    answers = iter([{'models': [{'name': 'gemma4:e4b'}]}, {'models': [{'name': 'gemma4:e4b'}]}, {'models': []}])
    naps = []
    assert llm.unload_local('http://ollama', get=lambda u: next(answers), post=lambda u, b: None, sleep=naps.append) == ['gemma4:e4b']
    assert naps == [0.5]
    assert llm.unload_local('http://none', get=lambda u: (_ for _ in ()).throw(OSError('refused'))) == []


def test_a_chapter_title_is_cut_at_a_word():
    from newsreel import packaging
    t = 'Samsung mostra o Galaxy com IA que resume chamadas antes de transbordar a caixa de entrada'
    out = packaging._short(t)
    assert len(out) <= 60 and t.startswith(out) and out.split()[-1] not in ('de', 'antes') and not out.endswith('transbo')


def test_a_short_stretch_without_action_gets_a_camera_accent():
    from newsreel import scenes
    sc = [{'type': 'flow', 't': 0.0, 'marks': [1.0, 3.0], 'beat_marks': []}, {'type': 'terminal', 't': 6.74, 'marks': [8.0], 'beat_marks': []}]
    scenes.fill_gaps(sc, 9.0)  # 3.0 -> 6.74 is 3.74 s without action
    assert scenes.gaps(sc, 9.0) == [] and sc[0]['beat_marks'] == [4.87]
    long = [{'type': 'flow', 't': 0.0, 'marks': [1.0], 'beat_marks': []}]
    scenes.fill_gaps(long, 12.0)  # 11 s (words the captions could not place): accents across it, nothing stops
    assert scenes.gaps(long, 12.0) == [] and len(long[0]['beat_marks']) >= 3


def test_a_card_never_repeats_the_headline():
    from newsreel import make
    turns = [{'id': 't0', 'text': 'Abertura do programa de hoje com as notícias.'},
             {'id': 't1', 'text': 'Empreendedores testam ideias no Brasil com a nova plataforma da empresa.'},
             {'id': 't2', 'text': 'Até amanhã.'}]
    out = make.auto_scenes(turns, 'T', {'t1': {'title': 'Empreendedores testam ideias no Brasil', 'labels': ['Empreendedores testam ideias no Brasil']}})
    sc = out[1]['scenes'][0]
    labels = [i['label'] for i in sc.get('items') or []] + [x['text'] for x in sc.get('lines') or []] + [sc.get('name') or '']
    assert 'Empreendedores testam ideias no Brasil' not in labels


def test_a_short_stopped_by_a_gate_does_not_stop_the_others(monkeypatch, tmp_path):
    from newsreel import make, manifest, shorts_local
    monkeypatch.setattr(shorts_local, 'plan', lambda ep: [{'id': 'st1'}, {'id': 'st2'}])
    monkeypatch.setattr(manifest, 'init_short', lambda ep, slug, ids: {'short': str(tmp_path / f'{slug}.json')})
    for k in (1, 2):
        util.write(tmp_path / f'{k}-st{k}.json', {'script_turns': [{'id': 't1', 'text': 'x'}]})
    calls = []

    def finish(path):
        calls.append(path)
        if len(calls) == 1:
            raise SystemExit('Stretches over 3.6s without action')
        return {'ok': False, 'stop': 'test'}
    monkeypatch.setattr(make, 'finish', finish)
    out = shorts_local.make_all(tmp_path / 'episode.json', None, progress=lambda m: None)
    assert len(calls) == 2 and 'Stretches' in out[0]['error']


def test_turns_without_ids_get_their_own_and_the_voice_is_made_again(tmp_path):
    from newsreel import make
    unit = tmp_path / 'short.json'; (tmp_path / 'audio').mkdir()
    (tmp_path / 'audio' / 'final.wav').write_bytes(b'x'); (tmp_path / 'audio' / 'voice-check.json').write_text('{}')
    util.write(unit, {'script_turns': [{'id': '', 'text': 'Um.'}, {'id': '', 'text': 'Dois.'}]})
    make.tidy_turns(unit)
    assert [t['id'] for t in util.read(unit)['script_turns']] == ['t1', 't2'] and not (tmp_path / 'audio' / 'final.wav').exists()
    assert not make.unique_ids([{'id': 'a'}, {'id': 'b'}])


def test_short_gets_the_scene_kinds_the_build_asks_for():
    from newsreel import make
    turns = [{'id': f't{k}', 'text': f'A Adobe anunciou que o Firefly agora gera vídeos para criadores profissionais em {k} mercados.'}
             for k in range(7)]
    texts = {f't{k}': {'title': f'Título {k}', 'labels': ['Desenvolvedores profissionais', 'Automatização']} for k in range(7)}
    out = make.auto_scenes(turns, 'T', texts, need=5)
    kinds = [s['type'] for t in out for s in t['scenes']]
    assert len(set(kinds) - {'brand'}) >= 5
    assert all(a != b for a, b in zip(kinds, kinds[1:]) if a != 'brand')


def test_short_script_drops_fragments_invented_lines_and_runs_to_its_length():
    from newsreel import shorts_local
    d = {'stories': [{'title': 'Instagram lança edição de vídeos com inteligência artificial',
                      'summary': 'O Instagram anunciou ferramentas de edição de vídeos com inteligência artificial para criadores.'}],
         'sources': []}
    good = [{'id': '', 'text': 'O Instagram anunciou ferramentas de edição de vídeos com inteligência artificial.'}] * 40
    bad = [{'id': '', 'text': 'Restaurantes servem pizzas deliciosas enquanto astronautas exploram planetas distantes.'},
           {'id': '', 'text': 'Segu'}]
    cta = [{'id': '', 'text': 'Siga o canal para mais notícias.'}]
    out = shorts_local._trim(good[:3] + bad + good + cta, d, {'min_seconds': 60, 'max_seconds': 90, 'cta': 'Siga o canal'})
    texts = [t['text'] for t in out]
    assert 'Segu' not in texts and not any('pizzas' in x for x in texts)
    assert texts[-1].startswith('Siga o canal')
    assert sum(len(x.split()) for x in texts[:-1]) <= round(75 * 2.3 * 1.25)


def test_short_script_check_skips_sources_in_another_language():
    from newsreel import shorts_local
    d = {'stories': [{'title': 'Instagram launches AI video editing'}], 'sources': []}
    turns = [{'id': '', 'text': 'O Instagram lançou ferramentas novas de edição de vídeos para criadores.'}] * 5
    assert len(shorts_local._trim(turns, d, {'min_seconds': 60, 'max_seconds': 90, 'cta': ''})) == 5


def test_a_long_short_title_gets_smaller_type_instead_of_failing():
    import pytest

    from newsreel import scenes
    html = scenes.headline('h', 'Pocket prepara agente para automação de tarefas no trabalho')
    px = int(html.split('font-size:')[1].split('px')[0])
    assert 50 <= px < 72
    with pytest.raises(SystemExit):
        scenes.headline('h', 'Uma frase muito longa ' * 8)


def test_only_a_companys_listed_domains_are_its_official_source():
    from newsreel import photos
    for url in ('https://apple.attacker.io/news/x', 'https://apple.xyz/press', 'https://newsapple.com', 'https://apple-news.com',
                'https://apple.com.evil.io', 'https://pineapple.com', 'https://evilapple.com', 'http://www.apple.com/newsroom'):
        assert photos.owner(url, ['Apple'], set()) is None, url
    assert photos.owner('https://www.apple.com/newsroom/2026/x', ['Apple'], set()) == 'Apple'
    assert photos.owner('https://www.aboutamazon.com.br/noticias/x', ['Amazon'], set()) == 'Amazon'
    assert photos.owner('https://unknownstartup.com/blog', ['Unknownstartup'], set()) is None  # not listed: not official
    assert photos.registrable('news.samsung.com') == 'samsung.com' and photos.registrable('a.amazon.com.br') == 'amazon.com.br'
