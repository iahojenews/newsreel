"""The main window: a native menu bar, the list of screens on the left and the chosen screen on the right."""
from __future__ import annotations

from PySide6.QtCore import QSettings, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QFont, QKeySequence
from PySide6.QtWidgets import (QFrame, QGroupBox, QMessageBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow,
                               QProgressBar, QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from .. import appcore, desktop, util
from ..util import cfg
from .about import AboutDialog, check_for_updates
from .common import Page, t
from .jobs import JobsView
from .settings import BrandPage, ChannelPage, SchedulePage


class Card(QFrame):
    """One tile of the Home dashboard: a big value, what it is, a line under it and one action."""

    def __init__(self, icon: str, title: str, parent=None):
        super().__init__(parent)
        from . import theme
        self.setObjectName('card'); self.setMinimumHeight(132)
        lay = QVBoxLayout(self); lay.setContentsMargins(16, 14, 16, 14); lay.setSpacing(4)
        top = QHBoxLayout(); ic = QLabel(); ic.setPixmap(theme.pixmap(icon, 18, self.palette().color(self.palette().ColorRole.Link)))
        head = QLabel(t(title)); head.setProperty('muted', True)
        top.addWidget(ic); top.addWidget(head, 1); lay.addLayout(top)
        self.value = QLabel(); f = self.value.font(); f.setPointSizeF(f.pointSizeF() * 1.5); f.setBold(True); self.value.setFont(f)
        self.value.setWordWrap(True)
        self.line = QLabel(); self.line.setWordWrap(True); self.line.setProperty('muted', True)
        self.action = QPushButton(); self.action.setFlat(True); self.action.setCursor(Qt.PointingHandCursor)
        self.action.setStyleSheet('QPushButton{color: palette(link); text-align:left; padding:2px 0;}')
        lay.addWidget(self.value); lay.addWidget(self.line); lay.addStretch(1); lay.addWidget(self.action, 0, Qt.AlignLeft)
        self._slot = None

    def fill(self, value: str, line: str = '', action: str = '', on=None):
        self.value.setText(value); self.line.setText(line); self.line.setVisible(bool(line))
        self.action.setText(action); self.action.setVisible(bool(action))
        if self._slot is not None:
            self.action.clicked.disconnect(self._slot)
        self._slot = on
        if on is not None:
            self.action.clicked.connect(on)


class HomePage(Page):
    title = 'Home'
    max_width = 1100

    def __init__(self, go, parent=None):
        self.go = go
        super().__init__(parent)

    def build(self):
        from .common import Flow
        from .production import Parts, Production
        self.name = QLabel(); f = self.name.font(); f.setPointSizeF(f.pointSizeF() * 1.25); self.name.setFont(f)
        self.summary = QLabel(); self.summary.setWordWrap(True); self.summary.setProperty('muted', True)
        self.body.addWidget(self.name); self.body.addWidget(self.summary)
        self.summary.hide()  # the Next episode card says it
        self.cards = Flow(cell=230, columns=4, spacing=12)
        self.c_next, self.c_wait = Card('calendar', 'Next episode'), Card('check', 'Waiting for you')
        self.c_last, self.c_queue = Card('episodes', 'Last episode'), Card('topics', 'Topics in the queue')
        for c in (self.c_next, self.c_wait, self.c_last, self.c_queue):
            self.cards.add(c)
        self.body.addWidget(self.cards)
        box = QGroupBox(); bl = QVBoxLayout(box); self.production = Production(); bl.addWidget(self.production)
        self.body.addWidget(box)
        self.check_box = QGroupBox(); cl = QVBoxLayout(self.check_box)
        self.check_bar = QProgressBar(); self.check_bar.setTextVisible(False); self.check_bar.setMaximumHeight(8)
        cl.addWidget(self.check_bar)
        self.checklist = QVBoxLayout(); cl.addLayout(self.checklist); self.body.addWidget(self.check_box)
        self.parts_box = QGroupBox(t('Parts installed on this computer')); pl = QVBoxLayout(self.parts_box)
        self.parts = Parts(); pl.addWidget(self.parts); self.body.addWidget(self.parts_box)
        self.parts.changed.connect(self.refresh)
        self.refresh()

    def fill_cards(self):
        nxt = appcore.next_publish()
        days = (nxt.date() - __import__('datetime').date.today()).days if nxt else None
        when = (t('Today') if days == 0 else t('Tomorrow') if days == 1 else nxt.strftime('%d/%m')) if nxt else '—'
        self.c_next.fill(f"{when} · {nxt:%H:%M}" if nxt else '—', appcore.schedule_summary(), t('Change the schedule'),
                         lambda: self.go('schedule'))
        try:
            prod = appcore.production_state(); rows = appcore.section(appcore.units).get('data') or []
        except Exception:  # noqa: BLE001 - the dashboard shows what it can
            prod, rows = None, []
        rows = [u for u in rows if u.get('kind') == 'episode' and not u.get('example')]
        waiting = [u for u in rows if appcore.unit_state(u, prod) in ('Waiting for your review', 'Waiting for approval')]
        self.c_wait.fill(str(len(waiting)), (waiting[0].get('title') or '') if waiting else t('Nothing to approve now.'),
                         t('Review') if waiting else '', (lambda: self.go('episodes')) if waiting else None)
        last = rows[0] if rows else None
        self.c_last.fill(last.get('title') or t('Untitled') if last else t('None yet'),
                         f"{last.get('date') or ''} · {t(appcore.unit_state(last, prod))}" if last else t('The first one shows up here.'),
                         t('Open') if last else '', (lambda: self.go('episodes')) if last else None)
        try:
            from .. import topics
            queued = topics.listing()['topics']
        except Exception:  # noqa: BLE001
            queued = []
        self.c_queue.fill(str(len(queued)), queued[0].get('subject', '') if queued else t('Add topics you want covered.'),
                          t('See the topics'), lambda: self.go('topics'))

    def refresh(self):
        self.name.setText(cfg('channel.name') or 'newsreel')
        self.summary.setText(appcore.schedule_summary())
        self.parts_box.setVisible(bool(self.parts.missing()))
        self.fill_cards()
        while self.checklist.count():
            w = self.checklist.takeAt(0).widget()
            if w:
                w.deleteLater()
        items = [i for i in appcore._home_checklist() if i['href'] != '/welcome/finish']
        left = [i for i in items if not i['ok']]
        self.check_box.setTitle(t('Getting the channel ready') + ' · ' + t('{done} of {total} done', done=len(items) - len(left), total=len(items))
                                if left else t('Everything is set'))
        self.check_box.setVisible(bool(left))  # once everything is set, the list gives its room to the rest
        self.check_bar.setRange(0, len(items)); self.check_bar.setValue(len(items) - len(left))
        targets = {'/channel': 'channel', '/brand': 'brand', '/schedule': 'schedule', '/voice': 'voice', '/publishing': 'publishing'}
        for item in items:
            row = QWidget(); rl = QHBoxLayout(row); rl.setContentsMargins(0, 0, 0, 0)
            mark = QLabel('✓' if item['ok'] else '○'); mark.setFixedWidth(18)
            label = QLabel(t(item['label']))
            if item['ok']:
                label.setProperty('muted', True)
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


def theme_icon(key):
    from . import theme
    return theme.icon(key)


class MainWindow(QMainWindow):
    # Day to day first, then what is set once (the channel), then how it is made.
    GROUPS = (('', (('home', 'Home'), ('episodes', 'Episodes'), ('topics', 'Topics'), ('calendar', 'Calendar'), ('results', 'Results'))),
              ('Channel settings', (('channel', 'Channel'), ('brand', 'Brand'), ('voice', 'Voice'), ('schedule', 'Schedule'),
                                    ('sources', 'Sources'), ('series', 'Series'), ('shorts', 'Shorts'))),
              ('How it is made', (('model', 'Model'), ('publishing', 'Publishing'), ('learning', 'Learning'), ('tools', 'Tools'),
                                  ('backups', 'Backups'))))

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
        from .badges import BadgeDelegate
        self.nav.setItemDelegate(BadgeDelegate(self.nav))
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
                head.setFont(f); head.setSizeHint(QSize(0, 30)); head.setTextAlignment(Qt.AlignLeft | Qt.AlignBottom)
                head.setForeground(self.palette().color(self.palette().ColorRole.Link))
                self.nav.addItem(head)
            for key, label in items:
                page = factories[key](); self.pages[key] = page; self.stack.addWidget(page)
                it = QListWidgetItem(theme.icon(key), t(label)); it.setData(Qt.UserRole, key); it.setSizeHint(QSize(0, 25))
                it.setToolTip(t(label))
                if group == '':  # day-to-day screens a little heavier
                    f = it.font(); f.setWeight(QFont.DemiBold); it.setFont(f)
                self.nav.addItem(it)
        self.nav.currentItemChanged.connect(self._on_nav)
        side = self.side = QWidget(); side.setFixedWidth(210); side.setObjectName('side')
        side.setStyleSheet('#side{background:palette(alternate-base); border-right:1px solid rgba(127,127,127,50);}')
        sl = QVBoxLayout(side); sl.setContentsMargins(10, 10, 10, 8); sl.setSpacing(4)
        sl.addWidget(self.nav, 1)
        about = QPushButton(f"newsreel {desktop.version().split('+')[0]}"); about.setFlat(True); about.setCursor(Qt.PointingHandCursor)
        about.setToolTip(t('About newsreel')); about.setStyleSheet('QPushButton{color:palette(placeholder-text); text-align:left; padding:4px 10px;}')
        f = about.font(); f.setPointSizeF(f.pointSizeF() * 0.85); about.setFont(f)
        about.clicked.connect(self.show_about)
        fbk = self.feedback_button = QPushButton(theme.icon('help'), t('Feedback')); fbk.setFlat(True); fbk.setCursor(Qt.PointingHandCursor)
        fbk.setToolTip(t('Report a problem or suggest an improvement')); fbk.setStyleSheet('QPushButton{text-align:left; padding:5px 10px;}')
        fbk.clicked.connect(self.show_feedback)
        sl.addWidget(fbk); sl.addWidget(about); self.version_button = about
        central = QWidget(); cl = QHBoxLayout(central); cl.setContentsMargins(0, 0, 0, 0); cl.setSpacing(0)
        cl.addWidget(side); cl.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        from .forms import Toast
        self.toast_host = Toast(central)
        self._menus()
        self.settings = QSettings('newsreel', 'newsreel')
        geo = self.settings.value('geometry')
        if geo:
            self.restoreGeometry(geo)
        self.go(self.settings.value(f'page/{util.CHANNEL or "default"}') or self.settings.value('page') or 'home')
        from PySide6.QtCore import QTimer
        QTimer.singleShot(4000, self.daily_update_check)
        self.approvals = QTimer(self); self.approvals.timeout.connect(self.check_phone); self.approvals.start(60_000)
        self.badge_timer = QTimer(self); self.badge_timer.timeout.connect(self.update_badges); self.badge_timer.start(30_000)
        QTimer.singleShot(600, self.update_badges)
        QTimer.singleShot(1500, self.first_tour)
        from .support import watch
        self.usage_timer = watch(self)
        self.set_compact(self.settings.value('compact', False, type=bool))

    def update_badges(self):
        from .badges import compute
        from .common import in_background

        def show(counts):
            for i in range(self.nav.count()):
                it = self.nav.item(i); key = it.data(Qt.UserRole)
                if key:
                    n, why = counts.get(key, (0, ''))
                    it.setData(Qt.UserRole + 1, n)
                    label = it.data(Qt.UserRole + 2) or it.text()
                    it.setData(Qt.UserRole + 2, label)
                    it.setToolTip(f'{label} · {why}' if n and why else label)
            self.nav.viewport().update()
        in_background(compute, done=show)

    def set_compact(self, on: bool):
        """Icons only in the sidebar: more room for the screen on a small laptop."""
        self.compact = on; self.settings.setValue('compact', on)
        self.side.setFixedWidth(58 if on else 210)
        for i in range(self.nav.count()):
            it = self.nav.item(i)
            label = it.data(Qt.UserRole + 2) or it.text(); it.setData(Qt.UserRole + 2, label)
            if it.data(Qt.UserRole):
                it.setText('' if on else label)
            else:
                it.setHidden(on and bool(label))
        self.version_button.setVisible(not on); self.feedback_button.setText('' if on else t('Feedback'))
        if hasattr(self, 'compact_action'):
            self.compact_action.setChecked(on)

    def focus_start(self):
        """Ctrl+N: Home with the Start button ready (Enter starts; nothing starts by itself)."""
        self.go('home'); prod = self.pages['home'].production
        target = prod.topic if prod.topic.isVisible() else prod.start
        self.pages['home'].ensureWidgetVisible(prod.start); target.setFocus(Qt.ShortcutFocusReason)

    def first_tour(self):
        from PySide6.QtWidgets import QApplication
        if self.settings.value('tour_done', False, type=bool) or not self.isVisible():
            return
        if QApplication.activeModalWidget() is not None:  # the welcome wizard first
            QTimer.singleShot(2000, self.first_tour); return
        self.show_tour()

    def show_tour(self):
        from .tour import Tour
        old = getattr(self, 'tour', None)
        try:
            if old is not None and old.isVisible():
                return
        except RuntimeError:  # the last tour was closed and deleted
            pass
        if self.compact:
            self.set_compact(False)
        self.tour = Tour(self)

    def open_palette(self):
        from .palette import CommandPalette
        CommandPalette(self).exec()

    def save_current(self):
        """Ctrl+S: the highlighted button of the screen in front (its Save, as a rule)."""
        from PySide6.QtWidgets import QPushButton
        page = self.stack.currentWidget()
        for b in page.findChildren(QPushButton):
            if b.property('primary') and b.isVisible() and b.isEnabled():
                b.click(); return
        self.statusBar().showMessage(t('Nothing to save on this screen.'), 3000)

    def show_feedback(self):
        from .feedback import FeedbackDialog
        FeedbackDialog(self).exec()

    def show_shortcuts(self):
        rows = [('Ctrl+K', 'Search newsreel'), ('Ctrl+S', 'Save the screen'), ('Ctrl+N', 'Start production'),
                ('Ctrl+1 … Ctrl+5', 'Home, Episodes, Topics, Calendar, Results'), ('Ctrl+B', 'Compact sidebar'),
                ('Ctrl+,', 'Preferences...'), ('Tab / Shift+Tab', 'Move between fields')]
        html = '<table cellspacing="8">' + ''.join(f'<tr><td><b>{k}</b></td><td>{t(v)}</td></tr>' for k, v in rows) + '</table>'
        QMessageBox.information(self, t('Keyboard shortcuts'), html)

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
        find = QAction(t('Search newsreel'), self); find.setShortcuts([QKeySequence('Ctrl+K'), QKeySequence.Find])
        find.triggered.connect(self.open_palette); go.addAction(find)
        save = QAction(t('Save the screen'), self); save.setShortcut(QKeySequence.Save); save.triggered.connect(self.save_current)
        go.addAction(save)
        new = QAction(t('Start production'), self); new.setShortcut(QKeySequence.New)
        new.triggered.connect(self.focus_start)
        go.addAction(new)
        self.compact_action = QAction(t('Compact sidebar'), self); self.compact_action.setCheckable(True)
        self.compact_action.setShortcut(QKeySequence('Ctrl+B')); self.compact_action.toggled.connect(self.set_compact)
        go.addAction(self.compact_action); go.addSeparator()
        n = 0
        for group, items in self.GROUPS:
            for key, label in items:
                a = QAction(theme_icon(key), t(label), self); a.triggered.connect(lambda _c=False, k=key: self.go(k))
                if not group:
                    n += 1; a.setShortcut(QKeySequence(f'Ctrl+{n}'))
                go.addAction(a)
            go.addSeparator()
        help_ = bar.addMenu(t('Help'))
        about = QAction(t('About newsreel'), self); about.setMenuRole(QAction.AboutRole); about.triggered.connect(self.show_about)
        upd = QAction(t('Check for updates'), self); upd.setMenuRole(QAction.ApplicationSpecificRole)
        upd.triggered.connect(lambda: check_for_updates(self))
        wiz = QAction(t('Welcome wizard...'), self); wiz.triggered.connect(self.show_welcome)
        keys = QAction(t('Keyboard shortcuts'), self); keys.triggered.connect(self.show_shortcuts)
        fb_ = QAction(t('Send feedback...'), self); fb_.triggered.connect(self.show_feedback)
        tour = QAction(t('Quick tour'), self); tour.triggered.connect(self.show_tour)
        from .support import Invite
        star_ = QAction(t('Star newsreel on GitHub...'), self); star_.triggered.connect(lambda: Invite('star', self).exec())
        sponsor = QAction(t('Support newsreel...'), self); sponsor.triggered.connect(lambda: Invite('sponsor', self).exec())
        help_.addAction(fb_); help_.addAction(tour); help_.addAction(wiz); help_.addAction(keys); help_.addAction(upd); help_.addSeparator()
        help_.addAction(star_); help_.addAction(sponsor); help_.addSeparator(); help_.addAction(about)

    def go(self, key: str, job=None):
        key = key if key in self.pages else 'home'
        for i in range(self.nav.count()):
            if self.nav.item(i).data(Qt.UserRole) == key:
                self.nav.setCurrentRow(i)
        if job is not None and key == 'tools':
            self.pages['tools'].jobs.follow(job)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if getattr(self, 'toast_host', None) is not None and self.toast_host.isVisible():
            self.toast_host.place()

    def leave_ok(self, page) -> bool:
        """Before leaving a screen with edits not saved: Save, Discard or stay."""
        ch = getattr(page, 'changes', None)
        if ch is None or not ch.active or not ch.dirty:
            return True
        box = QMessageBox(self); box.setIcon(QMessageBox.Warning); box.setWindowTitle(t('Unsaved changes'))
        box.setText(t('{s} has changes that were not saved.', s=t(page.title)))
        save = box.addButton(t('Save'), QMessageBox.AcceptRole); drop = box.addButton(t('Discard'), QMessageBox.DestructiveRole)
        box.addButton(t('Stay here'), QMessageBox.RejectRole); box.setDefaultButton(save)
        box.exec()
        if box.clickedButton() is save:
            return ch.save()
        if box.clickedButton() is drop:
            ch.clean(); return True
        return False

    def _on_nav(self, item, _prev=None):
        key = item.data(Qt.UserRole) if item else None
        if not key:
            return
        page = self.pages[key]
        current = self.stack.currentWidget()
        if current is not page and current is not None and not self.leave_ok(current):
            self.nav.blockSignals(True)
            for i in range(self.nav.count()):
                if self.nav.item(i).data(Qt.UserRole) and self.pages.get(self.nav.item(i).data(Qt.UserRole)) is current:
                    self.nav.setCurrentRow(i)
            self.nav.blockSignals(False)
            return
        ch = getattr(page, 'changes', None)
        if ch is not None:
            ch.loading = True
        try:
            page.refresh()
        finally:
            if ch is not None:
                ch.loading = False; ch.clean()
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
            self.settings.setValue(f'page/{util.CHANNEL or "default"}', cur.data(Qt.UserRole))

    def show_about(self):
        AboutDialog(self).exec()

    def closeEvent(self, e):
        if not self.leave_ok(self.stack.currentWidget()):
            e.ignore(); return
        self.closeEvent_save()
        super().closeEvent(e)
