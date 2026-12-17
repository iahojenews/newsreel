"""The main window: a native menu bar, the list of screens on the left and the chosen screen on the right."""
from __future__ import annotations

from PySide6.QtCore import QSettings, QSize, Qt, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QFont, QKeySequence
from PySide6.QtWidgets import (QGroupBox, QMessageBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from .. import appcore, desktop, util
from ..util import cfg
from .about import AboutDialog, check_for_updates
from .common import Page, t
from .jobs import JobsView
from .settings import BrandPage, ChannelPage, SchedulePage


class HomePage(Page):
    title = 'Home'

    def __init__(self, go, parent=None):
        self.go = go
        super().__init__(parent)

    def build(self):
        from .production import Parts, Production
        self.name = QLabel(); f = self.name.font(); f.setPointSizeF(f.pointSizeF() * 1.25); self.name.setFont(f)
        self.summary = QLabel(); self.summary.setWordWrap(True); self.summary.setEnabled(False)
        self.body.addWidget(self.name); self.body.addWidget(self.summary)
        box = QGroupBox(); bl = QVBoxLayout(box); self.production = Production(); bl.addWidget(self.production)
        self.body.addWidget(box)
        self.parts_box = QGroupBox(t('Parts installed on this computer')); pl = QVBoxLayout(self.parts_box)
        self.parts = Parts(); pl.addWidget(self.parts); self.body.addWidget(self.parts_box)
        self.parts.changed.connect(self.refresh)
        self.check_box = QGroupBox(); self.checklist = QVBoxLayout(self.check_box); self.body.addWidget(self.check_box)
        self.refresh()

    def refresh(self):
        self.name.setText(cfg('channel.name') or 'newsreel')
        self.summary.setText(appcore.schedule_summary())
        self.parts_box.setVisible(bool(self.parts.missing()))
        while self.checklist.count():
            w = self.checklist.takeAt(0).widget()
            if w:
                w.deleteLater()
        items = [i for i in appcore._home_checklist() if i['href'] != '/welcome/finish']
        left = [i for i in items if not i['ok']]
        self.check_box.setTitle(t('Getting the channel ready') + ' · ' + t('{done} of {total} done', done=len(items) - len(left), total=len(items))
                                if left else t('Everything is set'))
        targets = {'/channel': 'channel', '/brand': 'brand', '/schedule': 'schedule', '/voice': 'voice', '/publishing': 'publishing'}
        for item in items:
            row = QWidget(); rl = QHBoxLayout(row); rl.setContentsMargins(0, 0, 0, 0)
            mark = QLabel('✓' if item['ok'] else '○'); mark.setFixedWidth(18)
            label = QLabel(t(item['label'])); label.setEnabled(not item['ok'])
            rl.addWidget(mark); rl.addWidget(label); rl.addStretch(1)
            if not item['ok']:
                b = QPushButton(t('Open')); b.clicked.connect(lambda _c=False, k=targets.get(item['href'], 'tools'): self.go(k))
                rl.addWidget(b)
            self.checklist.addWidget(row)
        self.production.refresh()


class ToolsPage(Page):
    title = 'Tools'
    about = 'Checks and installs that run on this computer. Nothing here publishes.'

    def build(self):
        from .jobs import start
        from PySide6.QtWidgets import QGridLayout, QSizePolicy
        grid = QGridLayout(); grid.setHorizontalSpacing(8); grid.setVerticalSpacing(8)
        for i, action in enumerate(('doctor', 'config-check', 'install-engine', 'install-fonts', 'install-voice', 'install-captions')):
            b = QPushButton(t(appcore.ACTIONS[action][2])); b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.setToolTip(b.text())
            b.clicked.connect(lambda _c=False, a=action: self.jobs.follow(start(a, self)))
            grid.addWidget(b, i // 2, i % 2)
        self.body.addLayout(grid)
        self.jobs = JobsView(); self.jobs.setMinimumHeight(420)
        self.body.addWidget(self.jobs, 1)


class MainWindow(QMainWindow):
    GROUPS = (('', (('home', 'Home'), ('episodes', 'Episodes'))),
              ('Channel', (('channel', 'Channel'), ('brand', 'Brand'), ('voice', 'Voice'), ('schedule', 'Schedule'),
                           ('sources', 'Sources'), ('topics', 'Topics'), ('series', 'Series'), ('shorts', 'Shorts'))),
              ('Production', (('model', 'Model'), ('publishing', 'Publishing'), ('calendar', 'Calendar'), ('results', 'Results'),
                              ('learning', 'Learning'), ('tools', 'Tools'), ('backups', 'Backups'))))

    def __init__(self):
        super().__init__()
        from .. import channels
        self.setWindowTitle(f"{channels.label(util.CHANNEL)} · newsreel")
        self.setMinimumSize(QSize(980, 640))
        self.pages: dict[str, Page] = {}
        self.stack = QStackedWidget()
        self.nav = QListWidget(); self.nav.setFrameShape(QListWidget.NoFrame)
        self.nav.setSpacing(0)
        self.nav.setAttribute(Qt.WA_MacShowFocusRect, False)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.nav.setIconSize(QSize(17, 17))
        from . import theme
        self.nav.setStyleSheet('QListWidget{background:transparent; outline:0;} QListWidget::item{padding:0 10px; border-radius:6px;}'
                               'QListWidget::item:selected{background:palette(highlight); color:palette(highlighted-text);}'
                               'QListWidget::item:hover:!selected{background:rgba(127,127,127,40);}')
        from .episodes import EpisodesPage
        from .more import BackupsPage, LearningPage, ModelPage, PublishingPage, SeriesPage, ShortsPage, SourcesPage, TopicsPage, VoicePage
        factories = {'home': lambda: HomePage(self.go), 'episodes': EpisodesPage, 'channel': ChannelPage, 'brand': BrandPage,
                     'schedule': SchedulePage, 'tools': ToolsPage}
        factories.update(voice=VoicePage, sources=SourcesPage, topics=TopicsPage, model=ModelPage, publishing=PublishingPage,
                         learning=LearningPage, backups=BackupsPage, series=SeriesPage, shorts=ShortsPage)
        from .results import CalendarPage, ResultsPage
        factories.update(calendar=CalendarPage, results=ResultsPage)
        for group, items in self.GROUPS:
            if group:
                head = QListWidgetItem(t(group).upper()); head.setFlags(Qt.NoItemFlags)
                f = head.font(); f.setPointSizeF(f.pointSizeF() * 0.78); f.setBold(True); f.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 108)
                head.setFont(f); head.setSizeHint(QSize(0, 34)); head.setTextAlignment(Qt.AlignLeft | Qt.AlignBottom)
                head.setForeground(self.palette().color(self.palette().ColorRole.Link))
                self.nav.addItem(head)
            for key, label in items:
                page = factories[key](); self.pages[key] = page; self.stack.addWidget(page)
                it = QListWidgetItem(theme.icon(key), t(label)); it.setData(Qt.UserRole, key); it.setSizeHint(QSize(0, 27))
                self.nav.addItem(it)
        self.nav.currentItemChanged.connect(self._on_nav)
        side = QWidget(); side.setFixedWidth(210); side.setObjectName('side')
        side.setStyleSheet('#side{background:palette(alternate-base); border-right:1px solid rgba(127,127,127,50);}')
        sl = QVBoxLayout(side); sl.setContentsMargins(10, 10, 10, 8); sl.setSpacing(4)
        sl.addWidget(self.nav, 1)
        about = QPushButton(f"newsreel {desktop.version().split('+')[0]}"); about.setFlat(True); about.setCursor(Qt.PointingHandCursor)
        about.setToolTip(t('About newsreel')); about.setStyleSheet('QPushButton{color:palette(placeholder-text); text-align:left; padding:4px 10px;}')
        f = about.font(); f.setPointSizeF(f.pointSizeF() * 0.85); about.setFont(f)
        about.clicked.connect(self.show_about); sl.addWidget(about)
        central = QWidget(); cl = QHBoxLayout(central); cl.setContentsMargins(0, 0, 0, 0); cl.setSpacing(0)
        cl.addWidget(side); cl.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        self._menus()
        self.settings = QSettings('newsreel', 'newsreel')
        geo = self.settings.value('geometry')
        if geo:
            self.restoreGeometry(geo)
        self.go(self.settings.value('page') or 'home')
        from PySide6.QtCore import QTimer
        QTimer.singleShot(4000, self.daily_update_check)
        self.approvals = QTimer(self); self.approvals.timeout.connect(self.check_phone); self.approvals.start(60_000)

    def check_phone(self):
        """Approvals sent from the phone (#24): each one goes on with its edition."""
        from .. import notify
        from .common import in_background
        if not notify.settings()['enabled']:
            return

        def done(got):
            if got:
                self.statusBar().showMessage(t('Approved from the phone: {e}. Going on with the voice and the video.',
                                               e=', '.join(x['edition'] for x in got)), 15000)
        in_background(notify.poll, done=done)

    def daily_update_check(self):
        from .about import install_update, update_text
        from .common import in_background
        from .preferences import check_updates_on_start
        if not check_updates_on_start():
            return

        def show(u):
            from PySide6.QtWidgets import QMessageBox
            if u.get('state') == 'new' and QMessageBox.question(
                    self, t('Update'), update_text(u) + '\n\n' + t('Download and install it now?')) == QMessageBox.Yes:
                install_update(self, u)
        in_background(desktop.check_update, done=show)

    def _menus(self):
        bar = self.menuBar()
        app_menu = bar.addMenu(t('File'))
        open_data = QAction(t('Open the channel folder'), self)
        open_data.triggered.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(util.data_dir()))))
        app_menu.addAction(open_data)
        app_menu.addSeparator()
        from .. import channels
        ch = app_menu.addMenu(t('Channel'))
        for c in channels.all_channels():
            a = QAction(c['label'], self); a.setCheckable(True); a.setChecked(c['name'] == util.CHANNEL)
            a.triggered.connect(lambda _c=False, n=c['name']: self.switch_channel(n)); ch.addAction(a)
        ch.addSeparator()
        for label, fn in (('New channel...', self.new_channel), ('New channel from a template...', self.import_template),
                          ('Export this channel as a template...', self.export_template),
                          ('Replace this channel with a template...', self.replace_with_template)):
            a = QAction(t(label), self); a.triggered.connect(fn); ch.addAction(a)
        app_menu.addSeparator()
        prefs = QAction(t('Preferences...'), self); prefs.setShortcut(QKeySequence.Preferences)
        prefs.setMenuRole(QAction.PreferencesRole); prefs.triggered.connect(self.show_preferences)
        app_menu.addAction(prefs)
        app_menu.addSeparator()
        quit_ = QAction(t('Quit'), self); quit_.setShortcut(QKeySequence.Quit); quit_.setMenuRole(QAction.QuitRole)
        quit_.triggered.connect(self.close); app_menu.addAction(quit_)
        go = bar.addMenu(t('Go'))
        for group, items in self.GROUPS:
            for key, label in items:
                a = QAction(t(label), self); a.triggered.connect(lambda _c=False, k=key: self.go(k)); go.addAction(a)
        help_ = bar.addMenu(t('Help'))
        about = QAction(t('About newsreel'), self); about.setMenuRole(QAction.AboutRole); about.triggered.connect(self.show_about)
        upd = QAction(t('Check for updates'), self); upd.setMenuRole(QAction.ApplicationSpecificRole)
        upd.triggered.connect(lambda: check_for_updates(self))
        site = QAction(t('newsreel on GitHub'), self)
        site.triggered.connect(lambda: QDesktopServices.openUrl(QUrl(f'https://github.com/{desktop.REPO}')))
        wiz = QAction(t('Welcome wizard...'), self); wiz.triggered.connect(self.show_welcome)
        help_.addAction(wiz); help_.addAction(upd); help_.addAction(site); help_.addSeparator(); help_.addAction(about)

    def go(self, key: str, job=None):
        key = key if key in self.pages else 'home'
        for i in range(self.nav.count()):
            if self.nav.item(i).data(Qt.UserRole) == key:
                self.nav.setCurrentRow(i)
        if job is not None and key == 'tools':
            self.pages['tools'].jobs.follow(job)

    def _on_nav(self, item, _prev=None):
        key = item.data(Qt.UserRole) if item else None
        if not key:
            return
        page = self.pages[key]
        page.refresh()
        self.stack.setCurrentWidget(page)
        from . import theme
        theme.fade_in(page.viewport())

    def rebuild(self):
        self.closeEvent_save()
        w = MainWindow(); w.show()
        self.hide(); self.deleteLater()

    def show_welcome(self):
        from .welcome import Welcome
        Welcome(self).exec()
        self.rebuild()

    def switch_channel(self, name):
        from .. import channels
        running = [j for j in appcore._jobs() if j['state'] == 'running']
        if running and QMessageBox.question(self, t('Channel'), t('A job is running on this channel. It keeps running; switch anyway?')) != QMessageBox.Yes:
            return
        channels.use(name); self.settings.setValue('channel', name or '')
        self.rebuild()

    def new_channel(self):
        from PySide6.QtWidgets import QInputDialog
        from .. import channels
        name, ok = QInputDialog.getText(self, t('New channel...'), t('Name of the channel'))
        if not ok or not name.strip():
            return
        copy = QMessageBox.question(self, t('New channel...'), t('Start from the settings of this channel (sources, voice, style)?'))
        from .. import config_model as cm
        base = {k: v for k, v in cm.user().items() if k not in channels.KEEP_OUT} if copy == QMessageBox.Yes else None
        try:
            n = channels.create(name, base)
        except SystemExit as e:
            QMessageBox.warning(self, t('New channel...'), str(e)); return
        self.switch_channel(n)

    def import_template(self):
        from PySide6.QtWidgets import QFileDialog, QInputDialog
        from .. import channels
        f, _ = QFileDialog.getOpenFileName(self, t('New channel from a template...'), '', 'newsreel (*.zip)')
        if not f:
            return
        try:
            meta = channels.read_template(f)
            name, ok = QInputDialog.getText(self, t('New channel from a template...'), t('Name of the channel'), text=meta.get('name') or '')
            if not ok or not name.strip():
                return
            n = channels.import_new(f, name)
        except (SystemExit, OSError, ValueError) as e:
            QMessageBox.warning(self, t('Channel'), str(e)); return
        self.switch_channel(n)

    def export_template(self):
        from PySide6.QtWidgets import QFileDialog
        from .. import channels
        f, _ = QFileDialog.getSaveFileName(self, t('Export this channel as a template...'), f"{channels.slug(channels.label(util.CHANNEL))}-template.zip",
                                           'newsreel (*.zip)')
        if not f:
            return
        voice = QMessageBox.question(self, t('Channel'), t('Include the voice reference? Only share it if the voice is yours to share.'),
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes
        r = channels.export(f, voice)
        QMessageBox.information(self, t('Channel'), t('Template saved: {file}', file=r['file']))

    def replace_with_template(self):
        from PySide6.QtWidgets import QFileDialog
        from .. import channels
        f, _ = QFileDialog.getOpenFileName(self, t('Replace this channel with a template...'), '', 'newsreel (*.zip)')
        if not f or QMessageBox.question(self, t('Channel'), t('Replace the settings of this channel? A backup is kept, and the accounts stay.')) != QMessageBox.Yes:
            return
        try:
            r = channels.import_here(f)
        except (SystemExit, OSError, ValueError) as e:
            QMessageBox.warning(self, t('Channel'), str(e)); return
        if not r.get('ok'):
            QMessageBox.warning(self, t('Channel'), '\n'.join(r.get('errors') or [])); return
        self.rebuild()

    def show_preferences(self):
        from .preferences import Preferences, app_lang
        d = Preferences(self)
        if d.exec() and d.lang_changed:
            appcore._LANG.set(app_lang())
            self.rebuild()

    def closeEvent_save(self):
        self.settings.setValue('geometry', self.saveGeometry())
        cur = self.nav.currentItem()
        if cur and cur.data(Qt.UserRole):
            self.settings.setValue('page', cur.data(Qt.UserRole))

    def show_about(self):
        AboutDialog(self).exec()

    def closeEvent(self, e):
        self.closeEvent_save()
        super().closeEvent(e)
