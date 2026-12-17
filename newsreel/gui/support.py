"""Two gentle invitations after some real use: a star for newsreel on GitHub, then support through GitHub Sponsors.

Each shows at most once in a while: "Not now" waits two weeks, "Don't show again" ends it, and both stay in the
Help menu. The star is given right here with the GitHub token of Feedback when there is one; Sponsors is a page
of GitHub (payments are made there, never in the app)."""
from __future__ import annotations

import time
import urllib.error
import urllib.request

from PySide6.QtCore import QSettings, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QDialog

from ..desktop import REPO
from .common import t

DAY = 86400
STAR_AFTER = (3, 60 * 60)        # days with the app open, and minutes of use, before the star invitation
SPONSOR_AFTER = (14, 5 * 60 * 60)
SNOOZE = 14 * DAY
OWNER = REPO.split('/')[0]
SPONSORS_URL = f'https://github.com/sponsors/{OWNER}'
REPO_URL = f'https://github.com/{REPO}'


class Usage:
    """Days the app was opened and the time it was in front, kept in the app settings."""

    def __init__(self, settings: QSettings | None = None):
        self.s = settings or QSettings('newsreel', 'newsreel')

    def days(self) -> int:
        return len([d for d in str(self.s.value('usage/days', '') or '').split(',') if d])

    def seconds(self) -> int:
        return int(self.s.value('usage/seconds', 0) or 0)

    def opened_today(self):
        today = time.strftime('%Y-%m-%d')
        days = [d for d in str(self.s.value('usage/days', '') or '').split(',') if d]
        if today not in days:
            self.s.setValue('usage/days', ','.join((days + [today])[-60:]))

    def add(self, seconds: int):
        self.s.setValue('usage/seconds', self.seconds() + seconds)


def due(kind: str, usage: Usage, now=None) -> bool:
    s, now = usage.s, now or time.time()
    if s.value(f'invite/{kind}/never', False, type=bool) or s.value(f'invite/{kind}/done', False, type=bool):
        return False
    if now < float(s.value(f'invite/{kind}/snooze', 0) or 0):
        return False
    days, secs = STAR_AFTER if kind == 'star' else SPONSOR_AFTER
    if usage.days() < days or usage.seconds() < secs:
        return False
    if kind == 'sponsor':  # never two invitations close together
        last = float(s.value('invite/star/shown', 0) or 0)
        return bool(last) and now - last > 7 * DAY
    return True


def star(token: str, opener=urllib.request.urlopen) -> bool:
    req = urllib.request.Request(f'https://api.github.com/user/starred/{REPO}', method='PUT', data=b'',
                                 headers={'Authorization': f'Bearer {token}', 'Accept': 'application/vnd.github+json',
                                          'User-Agent': 'newsreel-app', 'Content-Length': '0'})
    try:
        with opener(req, timeout=15) as r:
            return r.status in (200, 204)
    except (urllib.error.URLError, OSError):
        return False


class Invite(QDialog):
    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        from . import theme
        self.kind = kind; self.s = QSettings('newsreel', 'newsreel')
        self.setWindowTitle(t('Star newsreel') if kind == 'star' else t('Support newsreel'))
        lay = QVBoxLayout(self); lay.setContentsMargins(22, 20, 22, 16); lay.setSpacing(10)
        head = QLabel(t('Enjoying newsreel?') if kind == 'star' else t('Help newsreel keep going'))
        f = head.font(); f.setBold(True); f.setPointSizeF(f.pointSizeF() * 1.3); head.setFont(f)
        body = QLabel(t('newsreel is free and open. A star on GitHub helps other creators find it, and takes one click.')
                      if kind == 'star' else
                      t('newsreel is made in the open and free to use. If it saves you time, you can support its development '
                        'through GitHub Sponsors: any amount helps pay for new features and fixes.'))
        body.setWordWrap(True); body.setFixedWidth(400)
        lay.addWidget(head); lay.addWidget(body)
        self.note = QLabel(); self.note.setWordWrap(True); self.note.setProperty('muted', True); self.note.hide(); lay.addWidget(self.note)
        row = QHBoxLayout()
        never = QPushButton(t("Don't show again")); never.setFlat(True)
        later = QPushButton(t('Not now'))
        self.go = QPushButton(theme.icon('check', '#ffffff'), t('Give a star') if kind == 'star' else t('See GitHub Sponsors'))
        self.go.setDefault(True); self.go.setProperty('primary', True)
        row.addWidget(never); row.addStretch(1); row.addWidget(later); row.addWidget(self.go); lay.addLayout(row)
        never.clicked.connect(lambda: self.close_with('never')); later.clicked.connect(lambda: self.close_with('later'))
        self.go.clicked.connect(self.act)
        self.s.setValue(f'invite/{kind}/shown', time.time())

    def close_with(self, how):
        if how == 'never':
            self.s.setValue(f'invite/{self.kind}/never', True)
        elif how == 'later':
            self.s.setValue(f'invite/{self.kind}/snooze', time.time() + SNOOZE)
        else:
            self.s.setValue(f'invite/{self.kind}/done', True)
        self.accept()

    def act(self):
        if self.kind == 'sponsor':
            QDesktopServices.openUrl(QUrl(SPONSORS_URL)); self.close_with('done'); return
        from .. import feedback
        tok = feedback.token()
        if tok and star(tok):
            QMessageBox.information(self, t('Star newsreel'), t('Thank you! newsreel got your star.'))
            self.close_with('done'); return
        # no GitHub token in the app (or it may not star): the star is given on the project page
        QDesktopServices.openUrl(QUrl(REPO_URL)); self.close_with('done')


def watch(window):
    """Counts the use of the window and shows an invitation when one is due (one per session, never at once)."""
    usage = Usage(); usage.opened_today()
    timer = QTimer(window)
    state = {'shown': False}

    def tick():
        if window.isActiveWindow():
            usage.add(60)
        if state['shown']:
            return
        from PySide6.QtWidgets import QApplication
        if QApplication.activeModalWidget() is not None or getattr(window, 'tour', None) is not None and _visible(window.tour):
            return
        for kind in ('star', 'sponsor'):
            if due(kind, usage):
                state['shown'] = True
                Invite(kind, window).exec(); return
    timer.timeout.connect(tick); timer.start(60_000)
    return timer


def _visible(w) -> bool:
    try:
        return w.isVisible()
    except RuntimeError:
        return False
