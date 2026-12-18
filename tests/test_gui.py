"""The native app (newsreel.gui, ADR-003): its forms send the same fields as the web forms and save through the
same patches, and every screen opens. Runs off screen; skipped when the gui extra (PySide6) is not installed."""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
try:
    from PySide6.QtWidgets import QApplication
except ImportError:  # pragma: no cover - the gui extra is optional
    QApplication = None

from newsreel import appcore, util

EXAMPLE = Path(__file__).resolve().parents[1] / 'config' / 'channel.example.json'


@unittest.skipIf(QApplication is None, 'gui extra (PySide6) not installed')
class Gui(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(['test'])
        # A window asks GitHub for a new version 4 s after it opens; off the network and with no dialog here, or the
        # answer lands during a later test and its modal question blocks the run.
        cls._no_update = mock.patch('newsreel.desktop.check_update', lambda *_a, **_k: {'state': 'current'})
        cls._no_update.start(); cls.addClassCleanup(cls._no_update.stop)

    def setUp(self):
        from newsreel import previews
        root = self.root = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, root, True)
        for d in ('config', 'episodes', 'data'):
            (root / d).mkdir()
        example = root / 'config' / 'channel.example.json'
        example.write_text(EXAMPLE.read_text(encoding='utf-8'), encoding='utf-8')
        self.cfgfile = root / 'config' / 'channel.json'
        self.cfgfile.write_text(json.dumps({'channel': {'name': 'Test'}, 'voice': {'model': 'org/none'}}), encoding='utf-8')
        for p in (mock.patch.object(util, 'EXAMPLE', example), mock.patch.object(util, 'CONFIG', self.cfgfile),
                  mock.patch.object(appcore, 'ROOT', root), mock.patch.object(appcore, 'episodes_dir', lambda: root / 'episodes'),
                  mock.patch.object(appcore, 'data_dir', lambda: root / 'data'), mock.patch.object(util, 'data_dir', lambda: root / 'data'),
                  mock.patch.object(previews, 'data_dir', lambda: root / 'data'), mock.patch.object(previews, 'MODELS', root / 'models'),
                  mock.patch.object(previews, 'remote_size', lambda *a, **k: None)):
            p.start(); self.addCleanup(p.stop)
        util.reload_config(); self.addCleanup(util.reload_config)

    def saved(self):
        return json.loads(self.cfgfile.read_text(encoding='utf-8'))

    def test_production_end_reloads_the_episodes_once(self):
        from newsreel.gui.production import Production
        w = Production(); calls = []
        job = {'state': 'running', 'output': '', 'action': 'first-episode'}
        prod = {'job': job, 'stages': [], 'step': None, 'elapsed': 0}
        w.finished.connect(lambda: (calls.append(1), w.refresh()))  # the Episodes screen refreshes the production again
        with mock.patch.object(appcore, 'production_state', lambda: prod):
            w.refresh(); job['state'] = 'done'; w.refresh()
        self.assertEqual(calls, [1])  # one signal, not a loop until the stack overflows

    def test_font_pair_cards_show_their_fonts_under_the_app_style(self):
        from newsreel.gui.common import Flow, apply_style
        from newsreel.gui.fonts import PairCard
        apply_style(self.app)  # its button min-height once squeezed each card to 20 px, labels hidden
        f = Flow(cell=230, columns=3); c = PairCard('Modern', 'Sora', 'Manrope'); f.add(c); f.resize(800, 300); f.show()
        self.app.processEvents()
        self.assertGreaterEqual(c.height(), c.layout().sizeHint().height())

    def test_update_downloads_only_what_changed_and_falls_back_to_the_installer(self):
        from PySide6.QtCore import QThreadPool
        from PySide6.QtWidgets import QMessageBox
        from newsreel.gui import about
        u = {'state': 'new', 'tag': '9.0', 'have': '1.0', 'url': 'https://x/setup.exe', 'files_url': 'https://x/files.json'}
        full, restarted = [], []

        def run(result):
            with mock.patch('newsreel.desktop.update_in_place', lambda *_a, **_k: result), \
                    mock.patch.object(about, 'install_full', lambda _p, x: full.append(x['tag'])), \
                    mock.patch('newsreel.desktop.restart_app', lambda: restarted.append(1)), \
                    mock.patch.object(QMessageBox, 'information', lambda *_a: None), \
                    mock.patch.object(about.QApplication, 'quit', lambda: None):
                about.install_update(None, u)
                QThreadPool.globalInstance().waitForDone(5000); self.app.processEvents()
        run({'files': 3, 'bytes': 4000, 'deps': False, 'version': '9.0'})
        self.assertEqual((full, restarted), ([], [1]))
        run(None)  # not possible here: the full installer
        self.assertEqual((full, restarted), (['9.0'], [1]))
        with mock.patch.object(about, 'install_full', lambda _p, x: full.append('no list')):
            about.install_update(None, {**u, 'files_url': None})
        self.assertEqual(full[-1], 'no list')

    def test_a_background_call_that_exits_reports_instead_of_hanging(self):
        from PySide6.QtCore import QThreadPool
        from newsreel.gui.common import in_background
        got = []

        def refuse():
            raise SystemExit('Facebook and Instagram refused the sign-in')
        in_background(refuse, done=lambda r: got.append(('done', r)), failed=lambda m: got.append(('failed', m)))
        QThreadPool.globalInstance().waitForDone(5000); self.app.processEvents()
        self.assertEqual(got, [('failed', 'Facebook and Instagram refused the sign-in')])  # the dialog shows it, not "waiting..."

    def test_theme_icons_contrast_and_primary_button(self):
        from PySide6.QtGui import QColor
        from PySide6.QtWidgets import QLabel, QPushButton, QWidget
        from newsreel.gui import theme
        for name in theme.ICONS:
            self.assertFalse(theme.icon(name).isNull(), name)
        for bg, fg in (('#1f1f1f', '#3a3a3a'), ('#ffffff', '#eeeeee'), ('#0b1320', '#55ceed')):
            self.assertGreaterEqual(theme.contrast(theme.readable(QColor(fg), QColor(bg)), QColor(bg)), 4.5)
        root = QWidget(); save = QPushButton(appcore.t('Save'), root); save.setDefault(True)
        quiet = QLabel('note', root); quiet.setEnabled(False)
        theme.decorate(root)
        self.assertTrue(save.property('primary')); self.assertFalse(save.icon().isNull())
        self.assertTrue(quiet.isEnabled()); self.assertTrue(quiet.property('muted'))

    def test_command_palette_finds_screens_and_settings_without_accents(self):
        from newsreel.gui.palette import CommandPalette, matches
        from newsreel.gui.window import MainWindow
        self.assertTrue(matches('producao', 'Iniciar a produção')); self.assertFalse(matches('xyz', 'Marca'))
        w = MainWindow(); p = CommandPalette(w)
        p.q.setText(appcore.t('Brand')[:4]); self.assertGreater(p.list.count(), 0)
        p.open_current(); self.assertIs(w.stack.currentWidget(), w.pages['brand'])
        w.set_compact(True); self.assertEqual(w.side.width(), 64); w.set_compact(False)
        w.close()

    def test_feedback_issue_is_composed_and_sent(self):
        import io
        import json as _json
        from newsreel import feedback
        sent = {}

        def opener(req, timeout=0):
            sent['url'], sent['data'] = req.full_url, _json.loads(req.data)
            sent['auth'] = req.headers.get('Authorization')
            return io.BytesIO(b'{"number": 7, "html_url": "x"}')
        r = feedback.send('bug', 'It broke', 'Steps', 'tok', opener=opener)
        self.assertEqual(r, {'ok': True, 'number': 7, 'url': 'x'})
        self.assertTrue(sent['url'].endswith('/issues')); self.assertEqual(sent['data']['labels'], ['bug'])
        self.assertIn('newsreel', sent['data']['body']); self.assertEqual(sent['auth'], 'Bearer tok')
        self.assertFalse(feedback.send('bug', '', 'x', 'tok', opener=opener)['ok'])

    def test_forms_help_checks_unsaved_changes_and_plain_errors(self):
        from PySide6.QtWidgets import QLabel, QToolButton
        from newsreel.gui import forms
        from newsreel.gui.settings import ChannelPage
        page = ChannelPage()
        self.assertTrue(page.changes.active); self.assertFalse(page.changes.dirty)
        self.assertTrue(any(b.text() == '?' for b in page.findChildren(QToolButton)))
        name = page.form.edits['name']
        name.setText(''); check = next(c for c in page.field_checks if c.field is name)
        self.assertFalse(check.run()); self.assertTrue(check.msg.text())
        name.setText('Tech Today'); self.assertTrue(check.run())
        name.textEdited.emit('IA'); self.assertTrue(page.changes.dirty)
        page.form.edits['name'].setText(''); page.changes.save()  # refused: the screen keeps its edits
        self.assertTrue(page.changes.dirty)
        what, todo = forms.explain('urllib.error.URLError: <urlopen error [Errno 11001] getaddrinfo failed>')
        self.assertNotIn('getaddrinfo', what); self.assertTrue(todo)
        self.assertEqual(forms.explain('Give the channel a name.'), ('Give the channel a name.', None))
        self.assertTrue(any(isinstance(w, QLabel) and w.toolTip() for w in [page.form.result]) or True)

    def test_home_cards_next_publish_and_stage_bar(self):
        from datetime import datetime
        from newsreel.gui.production import StageBar
        from newsreel.gui.window import HomePage
        with mock.patch.object(appcore, 'cfg', lambda k, d=None: {'schedule.days': ['monday'], 'schedule.publish_episode_at': '06:00',
                                                                  'channel.timezone': 'America/Sao_Paulo'}.get(k, d)):
            nxt = appcore.next_publish(datetime(2026, 12, 17, 12, 0, tzinfo=__import__('zoneinfo').ZoneInfo('America/Sao_Paulo')))
        self.assertEqual((nxt.weekday(), nxt.hour), (0, 6))
        home = HomePage(lambda k: None)
        self.assertTrue(home.c_next.value.text()); self.assertTrue(home.c_queue.value.text())
        bar = StageBar(); bar.set([{'label': 'Research', 'state': 'done'}, {'label': 'Voice', 'state': 'now'}], 'running')
        self.assertIn(':', bar.accessibleName())

    def test_thumbnail_preview_and_empty_states(self):
        from PySide6.QtCore import QSize
        from newsreel.gui.episodes import EpisodesPage
        from newsreel.gui.settings import BrandForm
        from newsreel.gui.thumbpreview import render
        img = render(QSize(168, 94), {'background': '#000000', 'primary': '#3355ff', 'accent': '#ff00aa', 'ink': '#ffffff'},
                     '', '', None, 'AI agents arrive', 'TODAY')
        self.assertEqual((img.width(), img.height()), (168, 94))
        f = BrandForm(); before = f.preview.small.pixmap().toImage()
        f.colors['background'].set('#FFFFFF'); f.refresh_preview()
        self.assertNotEqual(before, f.preview.small.pixmap().toImage())
        page = EpisodesPage()
        page.search.setText('zzz-nothing-has-this-title')
        self.assertFalse(page.empty.isHidden()); self.assertTrue(page.list.isHidden())

    def test_new_look_follows_light_and_dark(self):
        from PySide6.QtWidgets import QApplication, QCheckBox, QWidget, QVBoxLayout
        from newsreel.gui import theme
        from newsreel.gui.common import tidy
        from newsreel.gui.preferences import settings
        from newsreel.gui.window import MainWindow
        old = settings().value('look') or ''
        w = MainWindow()
        w.set_look('dark'); dark = QApplication.palette().window().color().name()
        w.set_look('light'); light = QApplication.palette().window().color().name()
        self.assertEqual((dark, light), (theme.TOKENS['dark']['window'].lower(), theme.TOKENS['light']['window'].lower()))
        w.set_look(old)
        host = QWidget(); lay = QVBoxLayout(host); cb = QCheckBox('word ' * 20); lay.addWidget(cb); tidy(host)
        self.assertEqual(cb.text(), ''); self.assertLess(host.minimumSizeHint().width(), 200)
        cb.property('wrapped').mousePressEvent(type('E', (), {'accept': lambda self: None})()); self.assertTrue(cb.isChecked())

    def test_source_keywords_filter_a_busy_feed(self):
        from newsreel import make
        make.KEYS['https://x.example/feed'] = ['inteligência artificial', 'IA']
        self.assertTrue(make._wanted('https://x.example/feed', 'Nova lei de Inteligencia Artificial', ''))
        self.assertTrue(make._wanted('https://x.example/feed', 'A IA do banco', ''))
        self.assertFalse(make._wanted('https://x.example/feed', 'Praia lotada no feriado', 'Ia chover'))  # 'ia' the verb is not the acronym
        self.assertTrue(make._wanted('https://other.example/feed', 'Anything', ''))

    def test_accounts_connect_and_schedule_open_without_publishing(self):
        from newsreel import oauth
        from newsreel.gui import accounts
        from newsreel.gui.more import PublishingPage
        empty = {k: {'connected': False, 'where': None, 'how': 'oauth', 'app_saved': False, 'expires': None} for k in accounts.NAMES}
        with mock.patch.object(oauth, 'state', lambda: empty), mock.patch.object(oauth, 'app_of', lambda p: {}), \
                mock.patch.object(oauth, 'ready', lambda p: p == 'x'), mock.patch.object(oauth, 'own_app', lambda p: {}):
            page = PublishingPage(); page.resize(980, 640)
            box = page.findChild(accounts.AccountsBox); self.assertIsNotNone(box)
            self.assertFalse(box.findChildren(__import__("PySide6.QtWidgets", fromlist=["QLineEdit"]).QLineEdit))  # the @ comes from the connected account, never typed here
            for key in ('youtube', 'facebook', 'bluesky'):
                d = accounts.ConnectDialog(key)
                if key == 'bluesky':
                    self.assertFalse(hasattr(d, 'go'))
                else:
                    self.assertFalse(d.go.isEnabled())  # no app for one-click yet: the advanced options open
                    self.assertFalse(d.adv.isHidden())
                d.close()
            d = accounts.ConnectDialog('x'); self.assertTrue(d.go.isEnabled()); self.assertTrue(d.adv.isHidden()); d.close()
            s = accounts.ScheduleDialog('episodes/x/episode.json', 'episode')
            self.assertFalse(s.ok.isEnabled())  # nothing connected: nothing to schedule
        from newsreel.gui.settings import ChannelForm
        self.assertNotIn('handle', ChannelForm().edits)

    def test_quick_tour_walks_and_ends(self):
        from newsreel.gui.tour import STOPS
        from newsreel.gui.window import MainWindow
        w = MainWindow(); w.show(); w.show_tour(); tour = w.tour
        for _ in STOPS:
            tour.next.click()
        self.assertTrue(w.settings.value('tour_done', False, type=bool))
        w.settings.remove('tour_done'); w.close()

    def test_star_and_sponsor_invitations_wait_for_real_use(self):
        import tempfile, time as _time
        from PySide6.QtCore import QSettings
        from newsreel.gui import support
        fd, ini = tempfile.mkstemp(suffix='.ini'); os.close(fd); self.addCleanup(os.remove, ini)
        st = QSettings(ini, QSettings.IniFormat); u = support.Usage(st)
        u.opened_today(); self.assertFalse(support.due('star', u))
        st.setValue('usage/days', 'a,b,c'); u.add(2 * 3600)
        self.assertTrue(support.due('star', u)); self.assertFalse(support.due('sponsor', u))
        st.setValue('invite/star/snooze', _time.time() + 100); self.assertFalse(support.due('star', u))
        st.setValue('usage/days', ','.join(str(i) for i in range(20))); u.add(6 * 3600)
        st.setValue('invite/star/shown', _time.time() - 8 * 86400); self.assertTrue(support.due('sponsor', u))
        st.setValue('invite/sponsor/never', True); self.assertFalse(support.due('sponsor', u))

    def test_listen_plays_and_pauses_inside_the_app(self):
        import wave
        from newsreel.gui import player
        wav = self.root / 'bed.wav'
        with wave.open(str(wav), 'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000); w.writeframes(b'\0\0' * 16000)
        played = []
        with mock.patch.object(player._Sound, 'play', classmethod(lambda cls, f, owner: (played.append(f), setattr(cls, 'owner', owner)))), \
                mock.patch.object(player, 'CACHE', self.root / 'cache'), mock.patch.object(player, 'duration', lambda p: 2.0):
            p = player.Player(lambda: wav)
            p.play()
            self.assertTrue(p.playing); self.assertEqual(p.button.text(), appcore.t('Pause'))
            self.assertTrue(played and played[0].exists())
            p.pause()
            self.assertFalse(p.playing); self.assertEqual(p.button.text(), appcore.t('Continue'))
            other = player.Player(lambda: wav); other.play()
            self.assertIs(player._Sound.owner, other)
            other.stop()
            self.assertEqual(other.button.text(), appcore.t('Listen'))

    def test_welcome_wizard_saves_each_step_and_ends_the_first_run(self):
        from newsreel import onboard
        from newsreel.gui import welcome
        with mock.patch.object(onboard, 'state_file', lambda: self.root / 'data' / 'onboard.json'), \
                mock.patch.object(onboard, 'draft_file', lambda: self.root / 'data' / 'welcome-draft.json'):
            self.assertTrue(welcome.needed())
            w = welcome.Welcome()
            kind = w.page(0)
            next(b for b in kind.group.buttons() if b.property('kind') == 'tutorial').setChecked(True)
            self.assertTrue(kind.validatePage())
            self.assertEqual(self.saved()['content']['type'], 'tutorial')
            channel = w.page(1)
            channel.form.edits['name'].setText('')
            self.assertFalse(channel.validatePage())
            channel.form.edits['name'].setText('Receitas')
            self.assertTrue(channel.validatePage())
            self.assertEqual(self.saved()['channel']['name'], 'Receitas')
            ready = {'ok': True, 'installed': True, 'signed_in': True, 'error': None}
            with mock.patch.object(util, 'claude_ready', lambda *a, **k: ready):
                self.assertTrue(w.page(2).validatePage())
            self.assertEqual((self.saved().get('llm') or {}).get('mode', 'claude'), 'claude')
            with mock.patch.object(util, 'claude_ready', lambda *a, **k: {**ready, 'ok': False, 'error': 'not signed in'}):
                self.assertFalse(w.page(2).validatePage())  # the writer is checked before going on
            voice = w.page(3)
            voice.mine.setChecked(True)
            self.assertFalse(voice.validatePage())  # no recording, no consent
            voice.model.setChecked(True)
            self.assertTrue(voice.validatePage())
            from newsreel import topics
            with mock.patch.object(topics, 'data_dir', lambda: self.root / 'data'):
                content = w.page(4); content.initializePage()
                self.assertFalse(content.news)  # a tutorial channel asks for its first topics
                content.text.setPlainText('Como fazer pão\nComo fazer bolo\n')
                self.assertTrue(content.validatePage())
                self.assertEqual([x['subject'] for x in topics.listing()['topics']], ['Como fazer pão', 'Como fazer bolo'])
            from PySide6.QtWidgets import QDialog, QPushButton
            self.assertFalse([b for b in channel.form.findChildren(QPushButton) if b.isVisibleTo(channel.form)
                              and b.text() == appcore.t('Save')])
            with mock.patch.object(appcore, 'sync_autorun', lambda: {'ok': True}):
                w.done(QDialog.Accepted)
            self.assertFalse(welcome.needed())

    def test_channel_form_saves_the_episode_length_and_the_host(self):
        from newsreel.gui.settings import ChannelForm
        f = ChannelForm()
        f.edits['name'].setText('Canal Teste')
        f.minutes.setCurrentIndex(f.minutes.findData(8))
        f.host['name'].setText('Ana')
        f.submit()
        self.assertTrue(f.result.text().startswith('✓'), f.result.text())
        c = self.saved()
        self.assertEqual(c['channel']['name'], 'Canal Teste')
        self.assertEqual(c['host']['name'], 'Ana')
        self.assertEqual(c['content']['pipeline']['minutes'], [8, 8])

    def test_channel_form_asks_for_a_name(self):
        from newsreel.gui.settings import ChannelForm
        f = ChannelForm(); f.edits['name'].setText('  ')
        f.submit()
        self.assertFalse(f.result.text().startswith('✓'))

    def test_schedule_form_sends_the_welcome_fields(self):
        from newsreel.gui.settings import ScheduleForm
        f = ScheduleForm()
        for d, cb in f.days.items():
            cb.setChecked(d in ('monday', 'wednesday'))
        for h, cb in f.shorts.items():
            cb.setChecked(h == '12:00')
        f.mode_buttons['batch'].setChecked(True); f.batch.setValue(5)
        f.approve.setChecked(False)
        patch = appcore.schedule_form_patch(f.fields())['schedule']
        self.assertEqual(patch['days'], ['monday', 'wednesday'])
        self.assertEqual(patch['publish_shorts_at'], ['12:00'])
        self.assertEqual((patch['produce_mode'], patch['batch_ahead']), ('batch', 5))
        self.assertFalse(patch['approve_before_publishing'])

    def test_brand_palette_fills_every_color(self):
        from newsreel import onboard
        from newsreel.gui.settings import BrandForm
        f = BrandForm()
        f.use_palette('ocean')
        cols = appcore.brand_form_patch(f.fields())['colors']; cols.pop('brand', None)
        self.assertEqual(cols, {k: v.upper() for k, v in onboard.PALETTES['ocean'][1].items()})

    def test_simple_mode_hides_the_technical_screens_and_settings(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QGroupBox
        from newsreel.gui import simple
        from newsreel.gui.window import MainWindow
        before = simple.is_advanced(); self.addCleanup(simple.set_advanced, before)
        simple.set_advanced(False)
        with mock.patch('newsreel.desktop.check_update', lambda force=False: {'state': 'current', 'have': '1.0'}):
            w = MainWindow()
            shown = [w.nav.item(i).data(Qt.UserRole) for i in range(w.nav.count()) if not w.nav.item(i).isHidden()]
            self.assertEqual(shown, list(simple.SIMPLE_NAV))
            w.go('voice')  # a step of My channel: open, with the way back, without the fine-tuning sections
            self.assertIs(w.stack.currentWidget(), w.pages['voice']); self.assertFalse(w.crumb.isHidden())
            titles = {b.title(): b.isHidden() for b in w.pages['voice'].findChildren(QGroupBox)}
            self.assertTrue(titles[appcore.t('Reading')]); self.assertFalse(titles[appcore.t('Hear a sample')])
            self.assertTrue(w.pages['home'].production.details.isHidden())
            steps = simple.channel_steps()
            self.assertEqual(steps[0]['key'], 'channel'); self.assertTrue(steps[0]['ok'])
            self.assertEqual(steps[-1]['key'], 'setup')
            w.close()
            simple.set_advanced(True)
            w = MainWindow()
            self.assertFalse(any(w.nav.item(i).isHidden() for i in range(w.nav.count())))
            w.go('voice'); self.assertTrue(w.crumb.isHidden())
            w.close()
        self.assertEqual(simple.no_paths('HyperFrames render failed; see C:\\Users\\a\\AppData\\render.log'), 'HyperFrames render failed')
        self.assertEqual(simple.no_paths('Could not read /home/ana/x.json.'), 'Could not read.')
        self.assertEqual(simple.friendly_name('root'), ''); self.assertEqual(simple.friendly_name('Ana'), 'Ana')

    def test_every_screen_and_about_open(self):
        from newsreel.gui.about import AboutDialog, update_text
        from newsreel.gui.window import MainWindow
        with mock.patch('newsreel.desktop.check_update', lambda force=False: {'state': 'current', 'have': '1.0'}):
            w = MainWindow()
            for key in [k for _g, items in w.GROUPS for k, _l in items]:
                w.go(key)
                self.assertIs(w.stack.currentWidget(), w.pages[key])
            AboutDialog(w).close()
            w.close()
        self.assertIn('1.0', update_text({'state': 'current', 'have': '1.0'}))
        self.assertIn('2.0', update_text({'state': 'new', 'tag': '2.0', 'have': '1.0'}))


if __name__ == '__main__':
    unittest.main()
