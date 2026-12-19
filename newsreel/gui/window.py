"""The main window: a native menu bar, the list of screens on the left and the chosen screen on the right."""
from __future__ import annotations

from PySide6.QtCore import QSettings, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QFont, QGuiApplication, QKeySequence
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
        self.value = QLabel(); from .theme import head_font; self.value.setFont(head_font(self.value.font(), 1.5))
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
        hello = QHBoxLayout(); hello.addWidget(self.name, 1)
        edit = QPushButton(theme_icon('edit'), t('Edit the channel')); edit.setCursor(Qt.PointingHandCursor)
        edit.setToolTip(t('Name, logo and colors, voice, schedule and news sources'))
        edit.clicked.connect(lambda: self.go('mychannel')); hello.addWidget(edit, 0, Qt.AlignVCenter)
        self.body.addLayout(hello); self.body.addWidget(self.summary)
        self.summary.hide()  # the Next episode card says it
        self.hero = QFrame(); self.hero.setObjectName('card'); hl = QHBoxLayout(self.hero); hl.setContentsMargins(22, 20, 22, 20)
        hc = QVBoxLayout(); hc.setSpacing(4)
        self.hero_kicker = QLabel(); self.hero_kicker.setProperty('muted', True)
        self.hero_title = QLabel(); f = self.hero_title.font(); f.setPointSizeF(f.pointSizeF() * 1.35); f.setBold(True)
        self.hero_title.setFont(f); self.hero_title.setWordWrap(True)
        self.hero_line = QLabel(); self.hero_line.setWordWrap(True); self.hero_line.setProperty('muted', True)
        hc.addWidget(self.hero_kicker); hc.addWidget(self.hero_title); hc.addWidget(self.hero_line)
        self.hero_go = QPushButton(); self.hero_go.setDefault(True); self.hero_go.setProperty('primary', True)
        self.hero_go.setMinimumHeight(40); self.hero_go.setMinimumWidth(150); self.hero_go.setCursor(Qt.PointingHandCursor)
        self.hero_go.clicked.connect(lambda: self.go(self.hero_target) if self.hero_target else None); self.hero_target = None
        hl.addLayout(hc, 1); hl.addWidget(self.hero_go, 0, Qt.AlignVCenter)
        self.body.addWidget(self.hero)
        from .simple import is_advanced
        self.cards = Flow(cell=230, columns=4 if is_advanced() else 3, spacing=12)
        self.c_next, self.c_wait = Card('calendar', 'Next episode'), Card('check', 'Waiting for you')
        self.c_last, self.c_queue = Card('episodes', 'Last episode'), Card('topics', 'Topics in the queue')
        for c in (self.c_next, self.c_wait, self.c_last) + ((self.c_queue,) if is_advanced() or not appcore.is_news_channel() else ()):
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

    def fill_hero(self):
        """One next step at a time: an episode to review, else the next step of setting up the channel."""
        from .simple import channel_steps
        try:
            prod = appcore.production_state(); rows = appcore.section(appcore.units).get('data') or []
        except Exception:  # noqa: BLE001 - the dashboard shows what it can
            prod, rows = None, []
        running = bool(prod and prod['job']['state'] == 'running')
        waiting = [u for u in rows if u.get('kind') == 'episode' and not u.get('example')
                   and appcore.unit_state(u, prod) in ('Waiting for your review', 'Waiting for approval')]
        steps = channel_steps(); left = [s for s in steps if not s['ok']]
        if waiting and not running:
            kicker, title, line, button, target = (t('Your turn'), t('An episode is waiting for you'),
                                                   (waiting[0].get('title') or '') + ' · ' + t('Watch it and approve it to publish.'),
                                                   t('Review now'), 'episodes')
        elif left and not running:
            nxt = left[0]
            kicker = t('Setting up your channel · {done} of {total} steps', done=len(steps) - len(left), total=len(steps))
            title, line, button, target = t(nxt['title']), nxt['line'], t('Continue'), nxt['key']
        else:
            self.hero.hide(); return
        self.hero_kicker.setText(kicker); self.hero_title.setText(title); self.hero_line.setText(line)
        self.hero_go.setText(button); self.hero_target = target; self.hero.show()

    def refresh(self):
        from . import simple
        adv = simple.is_advanced()
        hour = __import__('datetime').datetime.now().hour
        hello = t('Good morning') if 5 <= hour < 12 else t('Good afternoon') if 12 <= hour < 18 else t('Good evening')
        who = simple.friendly_name((cfg('owner.name') or '').split(' ')[0] or _first_name())
        self.name.setText(f'{hello}, {who}!' if who else f'{hello}!')
        self.summary.setText(appcore.schedule_summary())
        self.parts_box.setVisible(adv and bool(self.parts.missing()))  # simple mode: the next step says it
        self.fill_hero()
        self.fill_cards()
        while self.checklist.count():
            w = self.checklist.takeAt(0).widget()
            if w:
                w.deleteLater()
        items = [i for i in appcore._home_checklist() if i['href'] != '/welcome/finish']
        left = [i for i in items if not i['ok']]
        self.check_box.setTitle(t('Getting the channel ready') + ' · ' + t('{done} of {total} done', done=len(items) - len(left), total=len(items))
                                if left else t('Everything is set'))
        self.check_box.setVisible(bool(left) and simple.is_advanced())  # simple mode: the next step and My channel say it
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
        from .common import FlowLayout
        host = QWidget(); grid = FlowLayout(host)
        for action in ('doctor', 'config-check', 'install-engine', 'install-fonts', 'install-voice', 'install-captions'):
            b = QPushButton(t(appcore.ACTIONS[action][2])); b.setToolTip(b.text())
            b.clicked.connect(lambda _c=False, a=action: self.jobs.follow(start(a, self)))
            grid.addWidget(b)
        self.body.addWidget(host)
        self.jobs = JobsView(); self.jobs.setMinimumHeight(420)
        self.body.addWidget(self.jobs, 1)


def _roomy(win):
    scr = win.screen() or QGuiApplication.primaryScreen()
    if scr is None:
        return
    a = scr.availableGeometry()
    w, h = max(win.minimumWidth(), int(a.width() * .88)), max(win.minimumHeight(), int(a.height() * .88))
    win.resize(min(w, a.width()), min(h, a.height()))
    win.move(a.x() + (a.width() - win.width()) // 2, a.y() + (a.height() - win.height()) // 2)


def theme_icon(key):
    from . import theme
    return theme.icon(key)


def _first_name() -> str:
    """The first name of the person signed in to the computer, for the greeting."""
    import sys
    try:
        if sys.platform == 'win32':
            import ctypes
            size = ctypes.c_ulong(256); buf = ctypes.create_unicode_buffer(256)
            if ctypes.windll.secur32.GetUserNameExW(3, buf, ctypes.byref(size)):  # NameDisplay
                return buf.value.split(' ')[0]
        else:
            import pwd, os
            return pwd.getpwuid(os.getuid()).pw_gecos.split(',')[0].split(' ')[0]
    except Exception:  # noqa: BLE001 - only a greeting
        pass
    return ''


class MainWindow(QMainWindow):
    # Day to day first, then what is set once (the channel), then how it is made.
    GROUPS = (('', (('home', 'Home'), ('episodes', 'Episodes'), ('topics', 'Topics'), ('mychannel', 'My channel'),
                    ('publishing', 'Social networks'), ('calendar', 'Calendar'), ('results', 'Results'))),
              ('Channel settings', (('channel', 'Channel'), ('brand', 'Brand'), ('voice', 'Voice'), ('schedule', 'Schedule'),
                                    ('sources', 'Sources'), ('series', 'Series'), ('shorts', 'Shorts'))),
              ('How it is made', (('setup', 'Prepare this computer'), ('model', 'Artificial intelligence'), ('learning', 'Learning'),
                                  ('tools', 'Tools'), ('backups', 'Backups'))))

    def __init__(self):
        super().__init__()
        self.setWindowTitle('Newsreel')  # the product name only: the channel is in the sidebar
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
        self.nav.setStyleSheet('QListWidget{background:transparent; border:none; padding:0; outline:0;}'
                               'QListWidget::item{padding:0 10px; border-radius:8px; margin:1px 0;}'
                               'QListWidget::item:selected{background:palette(button); color:palette(text);}'
                               'QListWidget::item:hover:!selected{background:rgba(127,127,127,28);}')
        self.nav.setIconSize(QSize(18, 18)); self.nav.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        from .episodes import EpisodesPage
        from .more import BackupsPage, LearningPage, ModelPage, PublishingPage, SeriesPage, ShortsPage, SourcesPage, TopicsPage, VoicePage
        factories = {'home': lambda: HomePage(self.go), 'episodes': EpisodesPage, 'channel': ChannelPage, 'brand': BrandPage,
                     'schedule': SchedulePage, 'tools': ToolsPage}
        factories.update(voice=VoicePage, sources=SourcesPage, topics=TopicsPage, model=ModelPage, publishing=PublishingPage,
                         learning=LearningPage, backups=BackupsPage, series=SeriesPage, shorts=ShortsPage)
        from .results import CalendarPage, ResultsPage
        factories.update(calendar=CalendarPage, results=ResultsPage)
        from .simple import MyChannelPage, SetupPage
        factories.update(mychannel=lambda: MyChannelPage(self.go), setup=SetupPage)
        for group, items in self.GROUPS:
            if group:
                head = QListWidgetItem(t(group)); head.setFlags(Qt.NoItemFlags)
                f = head.font(); f.setPointSizeF(f.pointSizeF() * 0.86); f.setWeight(QFont.DemiBold); head.setFont(f)
                head.setSizeHint(QSize(0, 34)); head.setTextAlignment(Qt.AlignLeft | Qt.AlignBottom)
                head.setForeground(self.palette().color(self.palette().ColorRole.PlaceholderText))
                head.setData(Qt.UserRole + 3, 'group')
                self.nav.addItem(head)
            for key, label in items:
                page = factories[key](); self.pages[key] = page; self.stack.addWidget(page)
                it = QListWidgetItem(theme.nav_icon(key), t(label)); it.setData(Qt.UserRole, key); it.setSizeHint(QSize(0, 34))
                it.setToolTip(t(label))
                f = QFont(self.font()); f.setWeight(QFont.Medium); it.setFont(f)
                self.nav.addItem(it)
        self.nav.currentItemChanged.connect(self._on_nav)
        side = self.side = QWidget(); side.setFixedWidth(self.SIDE); side.setObjectName('side')
        side.setAttribute(Qt.WA_StyledBackground, True)
        sl = QVBoxLayout(side); sl.setContentsMargins(12, 14, 12, 12); sl.setSpacing(6)
        sl.addWidget(self._side_head())
        sl.addSpacing(4); sl.addWidget(self._side_search()); sl.addSpacing(4)
        sl.addWidget(self.nav, 1)
        fbk = self.feedback_button = self._side_row('chat', t('Feedback'), self.show_feedback, t('Opens the Newsreel issues on GitHub, to report a problem or suggest an improvement'))
        prefs = self.prefs_button = self._side_row('settings', t('Preferences'), self.show_preferences)
        about = self.version_button = self._side_row('info', t('About'), self.show_about, t('About Newsreel'))
        for b in (fbk, prefs, about):
            sl.addWidget(b)
        sl.addSpacing(6); sl.addWidget(self._side_look())
        central = QWidget(); cl = QHBoxLayout(central); cl.setContentsMargins(0, 0, 0, 0); cl.setSpacing(0)
        right = QWidget(); rl = QVBoxLayout(right); rl.setContentsMargins(0, 0, 0, 0); rl.setSpacing(0)
        self.crumb = QPushButton('‹  ' + t('Back to My channel')); self.crumb.setFlat(True); self.crumb.setCursor(Qt.PointingHandCursor)
        self.crumb.setStyleSheet('QPushButton{color: palette(link); text-align:left; padding:14px 34px 0 34px; border:none;'
                                 ' background:transparent;}')
        self.crumb.clicked.connect(lambda: self.go('mychannel')); self.crumb.hide()
        rl.addWidget(self.crumb); rl.addWidget(self.stack, 1)
        cl.addWidget(side); cl.addWidget(right, 1)
        self.setCentralWidget(central)
        from .forms import Toast
        self.toast_host = Toast(central)
        self._menus()
        self.apply_mode()
        self.settings = QSettings('newsreel', 'newsreel')
        geo = self.settings.value('geometry')
        if geo and self.settings.value('roomy'):
            self.restoreGeometry(geo)  # the size and place the person left it in
        else:
            self.roomy()  # first opening (and once after this change): most of the screen, centered
            self.settings.setValue('roomy', 1)
            self.settings.setValue('geometry', self.saveGeometry())  # kept even if the app is not closed
        first = self.settings.value(f'page/{util.CHANNEL or "default"}') or self.settings.value('page') or 'home'
        from .simple import CHANNEL_STEPS, SIMPLE_NAV, is_advanced
        self.go(first if is_advanced() or first in SIMPLE_NAV + CHANNEL_STEPS else 'home')
        from PySide6.QtCore import QTimer
        QTimer.singleShot(4000, self.daily_update_check)
        self.approvals = QTimer(self); self.approvals.timeout.connect(self.check_phone); self.approvals.start(60_000)
        self.badge_timer = QTimer(self); self.badge_timer.timeout.connect(self.update_badges); self.badge_timer.start(30_000)
        QTimer.singleShot(600, self.update_badges)
        QTimer.singleShot(1500, self.first_tour)
        self.publisher = QTimer(self); self.publisher.timeout.connect(self.publish_due); self.publisher.start(120_000)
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

    SIDE = 236

    def _side_head(self):
        from PySide6.QtWidgets import QToolButton
        from . import theme
        box = QWidget(); row = QHBoxLayout(box); row.setContentsMargins(6, 0, 0, 0); row.setSpacing(10)
        self.side_logo = QLabel(); self.side_logo.setFixedSize(30, 30); self.side_logo.setAlignment(Qt.AlignCenter)
        col = QVBoxLayout(); col.setSpacing(0)
        self.side_name = QLabel(); f = self.side_name.font(); f.setPointSizeF(f.pointSizeF() * 1.3); self.side_name.setFont(f)
        self.side_hello = QLabel(); self.side_hello.setProperty('muted', True)
        f = self.side_hello.font(); f.setPointSizeF(f.pointSizeF() * .9); self.side_hello.setFont(f)
        col.addWidget(self.side_name); col.addWidget(self.side_hello)
        self.side_toggle = QToolButton(); self.side_toggle.setIcon(theme.icon('sidebar')); self.side_toggle.setIconSize(QSize(18, 18))
        self.side_toggle.setFixedSize(34, 34); self.side_toggle.setToolTip(t('Sidebar with icons only') + ' (Ctrl+B)')
        self.side_toggle.setStyleSheet('QToolButton{border-radius:17px; background:palette(button);} QToolButton:hover{background:palette(mid);}')
        self.side_toggle.clicked.connect(lambda: self.set_compact(not self.compact))
        row.addWidget(self.side_logo); row.addLayout(col, 1); row.addWidget(self.side_toggle, 0, Qt.AlignTop)
        self.side_text = [self.side_name, self.side_hello]
        self.fill_side_head()
        return box

    def fill_side_head(self):
        """newsreel's own mark and name on top; under it, the channel that is open."""
        from .app import icon_path
        from .theme import head_font
        from PySide6.QtGui import QIcon
        self.side_name.setText('newsreel'); self.side_name.setFont(head_font(self.side_name.font(), 1.0, QFont.ExtraBold))
        self.side_hello.setText(cfg('channel.name') or t('No channel yet'))
        self.side_hello.setToolTip(t('The channel open now. To change it: File > Channel.'))
        ico = icon_path()
        pix = QIcon(str(ico)).pixmap(30, 30) if ico else None
        if pix is not None and not pix.isNull():
            self.side_logo.setPixmap(pix); self.side_logo.setStyleSheet('')

    def _side_search(self):
        from . import theme
        b = self.search_button = QPushButton(theme.icon('search'), '  ' + t('Search...'))
        b.setCursor(Qt.PointingHandCursor); b.setToolTip(t('Find a screen, setting, episode or topic') + ' (Ctrl+K)')
        b.setStyleSheet('QPushButton{text-align:left; padding:7px 10px; border-radius:8px; background:transparent; border:none;'
                        ' color:palette(placeholder-text);} QPushButton:hover{background:rgba(127,127,127,28);}')
        key = QLabel('Ctrl K', b); key.setProperty('muted', True); key.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.search_key = key
        b.installEventFilter(self)
        b.clicked.connect(self.open_palette)
        return b

    def _side_row(self, icon_name, text, on, tip=''):
        from . import theme
        b = QPushButton(theme.icon(icon_name), '  ' + text); b.setFlat(True); b.setCursor(Qt.PointingHandCursor)
        b.setToolTip(tip or text); b.setIconSize(QSize(18, 18)); b.setProperty('label', text)
        b.setStyleSheet('QPushButton{text-align:left; padding:7px 10px; border-radius:8px; font-weight:500;}')
        b.clicked.connect(on)
        return b

    def _side_look(self):
        """Light, system or dark, one click away like in the best desktop apps."""
        from PySide6.QtWidgets import QButtonGroup, QFrame, QToolButton
        from . import theme
        from .preferences import settings
        box = self.look_box = QFrame(); box.setObjectName('lookbox')
        box.setStyleSheet('#lookbox{background:palette(base); border-radius:9px;}')
        row = QHBoxLayout(box); row.setContentsMargins(3, 3, 3, 3); row.setSpacing(2)
        grp = QButtonGroup(box); cur = settings().value('look') or ''; self.look_buttons = []
        for key, ic, tip in (('light', 'sun', 'Light'), ('', 'monitor', 'Same as the system'), ('dark', 'moon', 'Dark')):
            b = QToolButton(); b.setIcon(theme.icon(ic)); b.setIconSize(QSize(15, 15)); b.setCheckable(True); b.setFixedSize(30, 24)
            b.setToolTip(t(tip)); b.setChecked(key == cur); grp.addButton(b); self.look_buttons.append((b, ic))
            b.setStyleSheet('QToolButton{border-radius:6px;} QToolButton:checked{background:palette(button); border:1px solid palette(highlight);}')
            b.clicked.connect(lambda _=False, k=key: self.set_look(k))
            row.addWidget(b)
        row.addStretch(1)
        return box

    def set_look(self, key):
        from PySide6.QtWidgets import QApplication
        from .preferences import apply_look, settings
        settings().setValue('look', key); apply_look()
        from . import theme
        theme.apply(QApplication.instance())
        for name, b in (('chat', self.feedback_button), ('settings', self.prefs_button), ('info', self.version_button)):
            b.setIcon(theme.icon(name))
        self.search_button.setIcon(theme.icon('search')); self.side_toggle.setIcon(theme.icon('sidebar'))
        for i in range(self.nav.count()):
            it = self.nav.item(i)
            if it.data(Qt.UserRole):
                it.setIcon(theme.nav_icon(it.data(Qt.UserRole)))
        for b, ic in self.look_buttons:
            b.setIcon(theme.icon(ic))

    def eventFilter(self, obj, e):
        from PySide6.QtCore import QEvent
        if obj is getattr(self, 'search_button', None) and e.type() == QEvent.Resize:
            k = self.search_key; k.adjustSize(); k.move(obj.width() - k.width() - 10, (obj.height() - k.height()) // 2)
        return super().eventFilter(obj, e)

    def set_compact(self, on: bool):
        """Icons only in the sidebar: more room for the screen on a small laptop."""
        self.compact = on; self.settings.setValue('compact', on)
        self.side.setFixedWidth(64 if on else self.SIDE)
        for w in self.side_text + [self.side_logo]:
            w.setVisible(not on)
        self.search_button.setText('' if on else '  ' + t('Search...')); self.search_key.setVisible(not on)
        self.look_box.setVisible(not on)
        for i in range(self.nav.count()):
            it = self.nav.item(i)
            label = it.data(Qt.UserRole + 2) or it.text(); it.setData(Qt.UserRole + 2, label)
            if it.data(Qt.UserRole):
                it.setText('' if on else label)
            else:
                from .simple import is_advanced
                it.setHidden((on and bool(label)) or not is_advanced())
        for b in (self.feedback_button, self.prefs_button, self.version_button):
            b.setText('' if on else '  ' + b.property('label'))
        if hasattr(self, 'compact_action'):
            self.compact_action.setChecked(on)

    def focus_start(self):
        """Ctrl+N: Home with the Start button ready (Enter starts; nothing starts by itself)."""
        self.go('home'); prod = self.pages['home'].production
        target = prod.topic if prod.topic.isVisible() else prod.start
        self.pages['home'].ensureWidgetVisible(prod.start); target.setFocus(Qt.ShortcutFocusReason)

    def publish_due(self):
        """Sends what the owner scheduled once its time comes (Publishing queue), off the UI thread, one worker at a time."""
        if getattr(self, '_publishing', False):
            return
        from .accounts import due_jobs
        try:
            if not due_jobs():
                return
        except (OSError, ValueError, KeyError):
            return
        from .. import pubqueue
        from .common import in_background
        self._publishing = True

        def end(*_):
            self._publishing = False
            self.update_badges()
        in_background(pubqueue.run, done=end, failed=end)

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

    FEEDBACK_URL = 'https://github.com/iahojenews/newsreel/issues/new/choose'

    def show_feedback(self):
        """Feedback lives on GitHub: the issue forms open in the browser, nothing is sent from the app."""
        QDesktopServices.openUrl(QUrl(self.FEEDBACK_URL))

    def show_shortcuts(self):
        rows = [('Ctrl+K', 'Search Newsreel'), ('Ctrl+S', 'Save the screen'), ('Ctrl+N', 'Start production'),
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

    def roomy(self):
        _roomy(self)

    def _menus(self):
        bar = self.menuBar()
        app_menu = bar.addMenu(t('File'))
        settings_ = QAction(theme_icon('mychannel'), t('Channel settings...'), self)
        settings_.setShortcut(QKeySequence(Qt.CTRL | Qt.SHIFT | Qt.Key_E)); settings_.triggered.connect(lambda: self.go('mychannel'))
        app_menu.addAction(settings_); app_menu.addSeparator()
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
        go.addAction(settings_); go.addSeparator()
        find = QAction(t('Search Newsreel'), self); find.setShortcuts([QKeySequence('Ctrl+K'), QKeySequence.Find])
        find.triggered.connect(self.open_palette); go.addAction(find)
        save = QAction(t('Save the screen'), self); save.setShortcut(QKeySequence.Save); save.triggered.connect(self.save_current)
        go.addAction(save)
        new = QAction(t('Start production'), self); new.setShortcut(QKeySequence.New)
        new.triggered.connect(self.focus_start)
        go.addAction(new)
        self.compact_action = QAction(t('Compact sidebar'), self); self.compact_action.setCheckable(True)
        self.compact_action.setShortcut(QKeySequence('Ctrl+B')); self.compact_action.toggled.connect(self.set_compact)
        go.addAction(self.compact_action)
        self.advanced_action = QAction(t('Advanced mode (every screen and setting)'), self); self.advanced_action.setCheckable(True)
        self.advanced_action.toggled.connect(self.set_advanced); go.addAction(self.advanced_action)
        go.addSeparator()
        n = 0; self.go_actions = {}
        for group, items in self.GROUPS:
            for key, label in items:
                a = QAction(theme_icon(key), t(label), self); a.triggered.connect(lambda _c=False, k=key: self.go(k))
                self.go_actions[key] = a
                if not group:
                    n += 1; a.setShortcut(QKeySequence(f'Ctrl+{n}'))
                go.addAction(a)
            go.addSeparator()
        help_ = bar.addMenu(t('Help'))
        about = QAction(t('About Newsreel'), self); about.setMenuRole(QAction.AboutRole); about.triggered.connect(self.show_about)
        upd = QAction(t('Check for updates'), self); upd.setMenuRole(QAction.ApplicationSpecificRole)
        upd.triggered.connect(lambda: check_for_updates(self))
        wiz = QAction(t('Welcome wizard...'), self); wiz.triggered.connect(self.show_welcome)
        keys = QAction(t('Keyboard shortcuts'), self); keys.triggered.connect(self.show_shortcuts)
        fb_ = QAction(t('Feedback on GitHub'), self); fb_.triggered.connect(self.show_feedback)
        tour = QAction(t('Quick tour'), self); tour.triggered.connect(self.show_tour)
        from .support import Invite
        star_ = QAction(t('Star Newsreel on GitHub...'), self); star_.triggered.connect(lambda: Invite('star', self).exec())
        sponsor = QAction(t('Support Newsreel...'), self); sponsor.triggered.connect(lambda: Invite('sponsor', self).exec())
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
        from . import simple, theme
        simple.apply_sections(key, page)
        self.crumb.setVisible(not simple.is_advanced() and key in simple.CHANNEL_STEPS)
        theme.fade_in(page.viewport())

    def apply_mode(self):
        """Simple mode: the short menu, no group titles; advanced mode: every screen, as before."""
        from . import simple
        adv = simple.is_advanced()
        for i in range(self.nav.count()):
            it = self.nav.item(i); key = it.data(Qt.UserRole)
            if it.data(Qt.UserRole + 3) == 'group':
                it.setHidden(not adv)
            elif key:
                it.setHidden(not adv and key not in simple.SIMPLE_NAV)
        for key, a in getattr(self, 'go_actions', {}).items():
            a.setVisible(adv or key in simple.SIMPLE_NAV)
        if getattr(self, 'advanced_action', None) is not None:
            self.advanced_action.blockSignals(True); self.advanced_action.setChecked(adv); self.advanced_action.blockSignals(False)
        cur = self.stack.currentWidget()
        key = next((k for k, p in self.pages.items() if p is cur), None)
        if key:
            simple.apply_sections(key, cur)
            self.crumb.setVisible(not adv and key in simple.CHANNEL_STEPS)

    def set_advanced(self, on: bool):
        from . import simple
        simple.set_advanced(on)
        self.rebuild()  # every screen is drawn again in the new mode

    def rebuild(self):
        self.closeEvent_save()
        w = MainWindow(); w.show()
        self.hide(); self.deleteLater()

    def show_welcome(self):
        from .welcome import Welcome
        Welcome(self).exec()
        self.rebuild()

    def switch_channel(self, name, welcome=False):
        from .. import channels
        running = [j for j in appcore._jobs() if j['state'] == 'running']
        if running and QMessageBox.question(self, t('Channel'), t('A job is running on this channel. It keeps running; switch anyway?')) != QMessageBox.Yes:
            return
        channels.use(name); self.settings.setValue('channel', name or '')
        from .welcome import Welcome, needed
        if welcome and needed():  # a new channel starts with its own welcome wizard
            Welcome(self).exec()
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
        self.switch_channel(n, welcome=True)

    def import_template(self):
        from PySide6.QtWidgets import QFileDialog, QInputDialog
        from .. import channels
        f, _ = QFileDialog.getOpenFileName(self, t('New channel from a template...'), '', 'Newsreel (*.zip)')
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
                                           'Newsreel (*.zip)')
        if not f:
            return
        voice = QMessageBox.question(self, t('Channel'), t('Include the voice reference? Only share it if the voice is yours to share.'),
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes
        r = channels.export(f, voice)
        QMessageBox.information(self, t('Channel'), t('Template saved: {file}', file=r['file']))

    def replace_with_template(self):
        from PySide6.QtWidgets import QFileDialog
        from .. import channels
        f, _ = QFileDialog.getOpenFileName(self, t('Replace this channel with a template...'), '', 'Newsreel (*.zip)')
        if not f:
            return
        try:
            changes = '\n'.join(channels.summary(channels.read_template(f)))
        except (SystemExit, OSError, ValueError) as e:
            QMessageBox.warning(self, t('Channel'), str(e)); return
        if QMessageBox.question(self, t('Channel'), t('Replace the settings of this channel? A backup is kept, and the accounts stay.')
                                + '\n\n' + changes) != QMessageBox.Yes:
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
