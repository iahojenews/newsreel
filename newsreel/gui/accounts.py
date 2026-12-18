"""Publishing > Accounts: one row per platform with Connect, and the dialog that signs in with OAuth (or takes the
pasted token for Meta and the app password for Bluesky). Nothing here publishes."""
from __future__ import annotations

import threading

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout, QWidget)

from .. import oauth, vault
from .common import Result, in_background, t

NAMES = {'youtube': 'YouTube', 'tiktok': 'TikTok', 'instagram': 'Instagram', 'threads': 'Threads', 'facebook': 'Facebook',
         'bluesky': 'Bluesky', 'x': 'X', 'linkedin': 'LinkedIn'}
PASTE_FIELDS = {'threads': (('access_token', 'Access token'), ('user_id', 'Threads user ID')),
                'instagram': (('access_token', 'Access token'), ('ig_user_id', 'Instagram account ID')),
                'facebook': (('page_token', 'Page access token'), ('page_id', 'Page ID')),
                'bluesky': (('handle', 'Handle (you.bsky.social)'), ('app_password', 'App password'))}


def _muted(text):
    lab = QLabel(text); lab.setEnabled(False); lab.setWordWrap(True)
    return lab


class AccountsBox(QWidget):
    """The rows: platform, state with the connected account's @, Connect / Disconnect. The @ is not typed here: it
    comes from the account connected (oauth.remember_handle)."""

    AT = oauth.AT
    changed = Signal()  # an account was connected or disconnected

    def __init__(self, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(_muted(t('The @ of each network comes from the account you connect. It goes in the descriptions and posts.')))
        holder = QWidget(); self.grid = QGridLayout(holder); self.grid.setContentsMargins(0, 0, 0, 0); self.grid.setColumnStretch(1, 1)
        outer.addWidget(holder)
        self.asked = set()  # networks whose @ was already asked for in this session
        self.refresh()

    def refresh(self):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        from ..util import cfg
        st = oauth.state(); handles = cfg('channel.handles') or {}
        for r, (key, name) in enumerate(NAMES.items()):
            s = st[key]
            label = QLabel(f'<b>{name}</b>')
            if s['connected']:
                who = handles.get(key) if key in self.AT else s.get('name')
                when = (s.get('expires') or '')[:10]
                text = t('Connected') + (f'  ·  {who}' if who else '') + (f'  ·  {t("until {d}", d=when)}' if when else '')
                if key in self.AT and not handles.get(key) and key not in self.asked:
                    self.asked.add(key)  # once: the platform is asked in the background, then the row shows it
                    in_background(oauth.remember_handle, key, done=lambda at: at and self.refresh())
            else:
                text = t('Not connected')
            if s.get('expired'):
                text = t('Expired: reconnect')
            state = QLabel(('⚠ ' if s.get('expired') else '✓ ' if s['connected'] else '○ ') + text)
            state.setTextInteractionFlags(Qt.TextSelectableByMouse)
            go = QPushButton(t('Reconnect') if s['connected'] else t('Connect'))
            go.clicked.connect(lambda _c=False, k=key: self.connect(k))
            self.grid.addWidget(label, r, 0); self.grid.addWidget(state, r, 1); self.grid.addWidget(go, r, 2)
            if s['connected']:
                off = QPushButton(t('Disconnect')); off.setProperty('flat', True)
                off.clicked.connect(lambda _c=False, k=key: (oauth.disconnect(k), self.refresh(), self.changed.emit()))
                self.grid.addWidget(off, r, 3)

    def connect(self, key):
        ConnectDialog(key, self.window()).exec()
        if key in ('youtube', 'tiktok') and oauth.state().get(key, {}).get('connected'):
            from .. import config_model as cm
            cm.save({'platforms': {key: {'publish_via': 'api'}}})  # connected here: the app publishes it
        self.refresh(); self.changed.emit()


class ConnectDialog(QDialog):
    """One button: the platform's own sign-in page opens, the person approves, done. The developer-app setup and the
    pasted token are advanced options, hidden until asked for."""

    def __init__(self, key, parent=None):
        super().__init__(parent)
        self.key = key; self.cancel = threading.Event(); self.call = None
        self.setWindowTitle(t('Connect {name}', name=NAMES[key])); self.setMinimumWidth(520)
        lay = QVBoxLayout(self); self.result = Result()
        lay.addWidget(QLabel(f'<h2>{t("Connect {name}", name=NAMES[key])}</h2>'))
        self.adv = QWidget(); adv = QVBoxLayout(self.adv); adv.setContentsMargins(0, 8, 0, 0)
        if oauth.provider(key) in oauth.PROVIDERS:
            self._simple(lay)
            self._oauth(adv)
            if key in PASTE_FIELDS:
                self._paste(adv)
        else:  # Bluesky: its own simple way is the handle and an app password
            self._paste(lay)
        lay.addWidget(self.result)
        if oauth.provider(key) in oauth.PROVIDERS:
            more = QPushButton(t('Advanced options')); more.setProperty('flat', True); more.setCheckable(True)
            more.toggled.connect(lambda on: (self.adv.setVisible(on), self.adjustSize()))
            row = QHBoxLayout(); row.addWidget(more); row.addStretch(1); lay.addLayout(row)
            lay.addWidget(self.adv); self.adv.setVisible(not oauth.ready(key))
            more.setChecked(not oauth.ready(key))
        close = QDialogButtonBox(QDialogButtonBox.Close); close.rejected.connect(self.reject); lay.addWidget(close)

    def _simple(self, lay):
        p = oauth.PROVIDERS[oauth.provider(self.key)]
        if oauth.ready(self.key):
            lay.addWidget(_muted(t('Press the button: the {name} page opens in your browser, you sign in to your account and approve. '
                                   'That is all; then come back here.', name=p['label'])))
        else:
            lay.addWidget(_muted(t('One-click sign-in for {name} comes with the next installer. Until then, use the advanced options below.',
                                   name=p['label'])))
        self.go = QPushButton(t('Sign in with {name}', name=p['label'])); self.go.setProperty('primary', True)
        self.go.setMinimumHeight(40); self.go.clicked.connect(self.sign_in); self.go.setEnabled(oauth.ready(self.key))
        self.stop = QPushButton(t('Cancel')); self.stop.clicked.connect(self.cancel.set); self.stop.hide()
        row = QHBoxLayout(); row.addWidget(self.go); row.addWidget(self.stop); row.addStretch(1); lay.addLayout(row)

    # -- advanced: your own developer app
    def _oauth(self, lay):
        p = oauth.PROVIDERS[oauth.provider(self.key)]; app = oauth.own_app(self.key)
        lay.addWidget(QLabel(f'<b>{t("Use your own developer app")}</b>'))
        lay.addWidget(_muted(t('Only if you prefer your own app (your own limits) or the one-click sign-in is not available yet.')))
        steps = QLabel('<ol>' + ''.join(f'<li>{t(s)}</li>' for s in p['steps']) + '</ol>'); steps.setWordWrap(True)
        lay.addWidget(steps)
        address = oauth.redirect_of(oauth.provider(self.key))
        red = QLineEdit(address); red.setReadOnly(True)
        copy = QPushButton(t('Copy')); copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(address))
        console = QPushButton(t('Open the developer page')); console.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(p['console'])))
        row = QHBoxLayout(); row.addWidget(QLabel(t('Redirect address'))); row.addWidget(red, 1); row.addWidget(copy); lay.addLayout(row)
        form = QFormLayout(); self.inputs = {}
        for f in p['fields']:
            e = QLineEdit(); e.setPlaceholderText(t('saved') if app.get(f) else '')
            if 'secret' in f:
                e.setEchoMode(QLineEdit.Password)
            self.inputs[f] = e; form.addRow(t({'client_id': 'Client ID', 'client_secret': 'Client secret', 'client_key': 'Client key', 'config_id': 'Configuration ID'}[f]), e)
        lay.addLayout(form)
        save = QPushButton(t('Save the app')); save.clicked.connect(self.save_app)
        row = QHBoxLayout(); row.addWidget(save); row.addWidget(console); row.addStretch(1); lay.addLayout(row)
        lay.addWidget(_muted(t(p['review'])))

    def save_app(self):
        try:
            oauth.save_app(self.key, {k: e.text() for k, e in self.inputs.items()})
        except SystemExit as e:
            self.result.bad(str(e)); return
        for e in self.inputs.values():
            e.clear(); e.setPlaceholderText(t('saved'))
        self.go.setEnabled(True); self.result.ok(t('App saved on this computer.'))

    def sign_in(self):
        self.cancel.clear(); self.go.setEnabled(False); self.stop.show()
        self.result.ok(t('Waiting for you to approve in the browser...'))

        def opened(url):
            QDesktopServices.openUrl(QUrl(url))

        def done(r):
            self.stop.hide(); self.go.setEnabled(True)
            acc = r.get('account') if isinstance(r.get('account'), dict) else {}
            extra = ', '.join(f'{NAMES.get(k, k)}: {v}' for k, v in acc.items() if k in NAMES and v)
            self.result.ok(t('{name} connected.', name=oauth.PROVIDERS[oauth.provider(self.key)]['label']) + (f' {extra}' if extra else ''))
            QTimer.singleShot(1500, self.accept)  # back to the accounts, which now show this one connected

        def failed(msg):
            self.stop.hide(); self.go.setEnabled(True); self.result.bad(t(msg))
        self.call = in_background(oauth.connect, self.key, open_url=opened, cancel=self.cancel, done=done, failed=failed)

    def reject(self):
        self.cancel.set()
        super().reject()

    # -- paste a token (Meta) or an app password (Bluesky)
    def _paste(self, lay):
        if self.key != 'bluesky':
            lay.addWidget(QLabel(f'<b>{t("Or paste a token")}</b>'))
        lay.addWidget(_muted(t(oauth.PASTE[self.key])))
        form = QFormLayout(); self.inputs = {}
        for f, label in PASTE_FIELDS[self.key]:
            e = QLineEdit()
            if 'token' in f or 'password' in f:
                e.setEchoMode(QLineEdit.Password)
            self.inputs[f] = e; form.addRow(t(label), e)
        lay.addLayout(form)
        save = QPushButton(t('Connect')); save.setProperty('primary', True); save.clicked.connect(self.save_paste)
        row = QHBoxLayout(); row.addWidget(save); row.addStretch(1); lay.addLayout(row)

    def save_paste(self):
        try:
            vault.connect(self.key, {k: e.text() for k, e in self.inputs.items()})
        except SystemExit as e:
            self.result.bad(str(e)); return
        for e in self.inputs.values():
            e.clear()
        self.result.ok(t('Saved. Checking the account...'))

        def done(r):
            (self.result.ok if r.get('ok') else self.result.bad)(
                t('{name} connected.', name=NAMES[self.key]) if r.get('ok') else str(r.get('error')))
        from .. import social
        in_background(social.connect, self.key, done=done, failed=self.result.bad)



def due_jobs():
    """Jobs whose time has come (so the app's timer only starts the worker when there is something to do)."""
    from datetime import datetime, timezone

    from .. import pubqueue
    now = datetime.now(timezone.utc)
    return [j for j in pubqueue.load()['jobs'] if j['state'] in ('PENDING', 'RETRY') and pubqueue._ts(j['not_before']) <= now
            and (not j.get('next_attempt_at') or pubqueue._ts(j['next_attempt_at']) <= now)]


def targets(kind):
    """Where this unit can go from the app: platforms turned on whose account is connected here (a connected account
    publishes through its official API, whatever way the channel used before)."""
    from ..util import cfg
    st = oauth.state(); out = []
    for k, name in NAMES.items():
        if not st[k]['connected'] or not cfg(f'platforms.{k}.enabled'):
            continue
        if kind == 'episode' and k != 'youtube':
            continue  # the long episode goes to YouTube; the Shorts go everywhere
        out.append((k, name))
    return out


class ScheduleDialog(QDialog):
    """Publish now or at a time, on the accounts connected now (also ones connected after the video was made).
    Queueing is the owner's authorization for that unit and those platforms; "now" asks once more before it goes."""

    def __init__(self, unit: str, kind: str, parent=None, shorts: list | None = None, title: str = ''):
        from datetime import datetime, timedelta
        from zoneinfo import ZoneInfo

        from PySide6.QtCore import QDateTime
        from PySide6.QtWidgets import QButtonGroup, QCheckBox, QDateTimeEdit, QRadioButton

        from ..util import cfg
        super().__init__(parent)
        self.unit = unit; self.kind = kind; self.shorts = list(shorts or []); self.title = title
        self.setWindowTitle(t('Publish')); self.setMinimumWidth(480)
        lay = QVBoxLayout(self); self.result = Result()
        self.boxes = {}
        found = targets(kind)
        self.short_targets = targets('short') if self.shorts else []
        head = QLabel(t('Where')); head.setStyleSheet('font-weight:600'); lay.addWidget(head)
        if not found and not self.short_targets:
            lay.addWidget(_muted(t('No account can publish this yet. Connect one in Social networks > Accounts and turn on its platform there.')))
        for k, name in found:
            c = QCheckBox(t('{what} on {where}', what=t('Long video') if kind == 'episode' else t('This Short'), where=name))
            c.setChecked(True); self.boxes[k] = c; lay.addWidget(c)
        self.with_shorts = None
        if self.shorts and self.short_targets:
            names = ', '.join(n for _k, n in self.short_targets)
            self.with_shorts = QCheckBox(t('The {n} Shorts of this episode, on {where}', n=len(self.shorts), where=names))
            self.with_shorts.setChecked(True); lay.addWidget(self.with_shorts)
        when = QLabel(t('When')); when.setStyleSheet('font-weight:600'); lay.addWidget(when)
        self.now_r = QRadioButton(t('Now')); self.later_r = QRadioButton(t('At this time:'))
        grp = QButtonGroup(self); grp.addButton(self.now_r); grp.addButton(self.later_r)
        tz = ZoneInfo(cfg('channel.timezone') or 'UTC')
        hhmm = cfg('schedule.publish_episode_at') if kind == 'episode' else ((cfg('schedule.publish_shorts_at') or ['12:00'])[0])
        h, m = map(int, str(hhmm or '06:00').split(':'))
        now = datetime.now(tz); at = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if at <= now + timedelta(minutes=5):
            at += timedelta(days=1)
        self.when = QDateTimeEdit(QDateTime.fromSecsSinceEpoch(int(at.timestamp()))); self.when.setCalendarPopup(True)
        self.when.setDisplayFormat('dd/MM/yyyy HH:mm')
        row = QHBoxLayout(); row.addWidget(self.later_r); row.addWidget(self.when, 1)
        lay.addWidget(self.now_r); lay.addLayout(row)
        self.later_r.setChecked(True); self.later_r.toggled.connect(self.when.setEnabled)
        self.note = _muted(''); lay.addWidget(self.note)
        lay.addWidget(self.result)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel); self.ok = buttons.addButton(t('Schedule'), QDialogButtonBox.AcceptRole)
        self.ok.setProperty('primary', True); self.ok.setEnabled(bool(found or self.short_targets))
        self.now_r.toggled.connect(self._labels); self._labels()
        buttons.accepted.connect(self.schedule); buttons.rejected.connect(self.reject); lay.addWidget(buttons)

    def _labels(self, *_):
        now = self.now_r.isChecked()
        self.ok.setText(t('Publish now') if now else t('Schedule'))
        self.note.setText(t('It goes out in a moment, while newsreel is open. You confirm once more before.') if now else
                          t('It goes out at this time if newsreel is open (or the computer runs the scheduled task). Until then '
                            'you can cancel it in Social networks > Publishing queue.'))

    def picked(self):
        """(unit, platform) pairs to queue."""
        out = [(self.unit, k) for k, c in self.boxes.items() if c.isChecked()]
        if self.with_shorts is not None and self.with_shorts.isChecked():
            out += [(s, k) for s in self.shorts for k, _n in self.short_targets]
        return out

    def schedule(self):
        from datetime import datetime, timezone

        from PySide6.QtWidgets import QMessageBox

        from .. import pubqueue
        from ..util import ROOT
        jobs = self.picked()
        if not jobs:
            self.result.bad(t('Pick at least one platform.')); return
        now = self.now_r.isChecked()
        if now:
            where = sorted({NAMES[k] for _u, k in jobs})
            msg = t('Publish "{title}" now on {where}? It becomes public and cannot be undone from here.',
                    title=self.title or t('this video'), where=', '.join(where))
            if self.with_shorts is not None and self.with_shorts.isChecked():
                msg += '\n\n' + t('With it go the {n} Shorts of this episode.', n=len(self.shorts))
            if QMessageBox.question(self, t('Publish now'), msg, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
        at = datetime.now(timezone.utc) if now else datetime.fromtimestamp(self.when.dateTime().toSecsSinceEpoch(), timezone.utc)
        for u, k in jobs:
            pubqueue.add(ROOT / u, k, at=at)
        from .. import autorun
        autorun.ensure_queue()  # it goes out at its time even with newsreel closed
        win = self.parent().window() if self.parent() else None
        if now and hasattr(win, 'publish_due'):
            win.publish_due()  # off the UI thread; the queue shows how each one went
        self.accept()
