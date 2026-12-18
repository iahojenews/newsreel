"""Background work (installs, checks, production) as a native list with progress: each job's name, state, time
and its latest output lines, refreshed every second while something runs. Jobs are the same files as the web UI's
(data/jobs), so a job started by either one shows up in both."""
from __future__ import annotations

import time

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
                               QProgressBar, QPushButton, QSplitter, QVBoxLayout, QWidget)
from PySide6.QtCore import Qt

from .. import appcore
from .common import t

STATE_NAMES = {'running': 'running', 'done': 'done', 'failed': 'failed', 'cancelled': 'cancelled'}
STATE_MARKS = {'running': '⏳', 'done': '✓', 'failed': '✗', 'cancelled': '■'}


def job_label(j: dict) -> str:
    action = appcore.ACTIONS.get(j['action'])
    name = t(action[2]) if action else t({'first-episode': 'Production', 'voice-build': 'Voice model', 'dub': 'Dubbing'}.get(j['action'], j['action']))
    state = t(STATE_NAMES.get(j['state'], j['state']))
    if j['state'] == 'failed' and j.get('code') not in (None, 0):
        state += ' ' + t('(code {n})', n=j['code'])
    when = time.strftime('%d/%m %H:%M', time.localtime(j['started']))
    return f"{STATE_MARKS.get(j['state'], '')} {name}\n     {state} · {when}"


def plain_status(j: dict | None) -> str:
    """What a job is doing, in one plain sentence (simple mode shows this instead of the raw output)."""
    if not j:
        return ''
    if j['state'] == 'running':
        mins = max(0, int((time.time() - (j.get('started') or time.time())) // 60))
        return t('Working on it · {n} min so far.', n=mins)
    if j['state'] == 'done':
        return '✓ ' + t('Done.')
    if j['state'] == 'cancelled':
        return t('Stopped.')
    from .forms import explain
    from .simple import no_paths
    what, todo = explain(((j.get('output') or '').strip().split('\n', 1)[0])[:300])
    what = no_paths(what)
    return t('It stopped.') + (f' {what}' if what else '') + ('\n' + t('What to do: {x}', x=todo) if todo else '')


def start(action: str, parent=None, **kw) -> dict | None:
    """Starts an allowlisted action; a clear message instead of a crash when it cannot."""
    try:
        return appcore.start_job(action, **kw)
    except ValueError as e:
        QMessageBox.warning(parent, t('Could not start'), str(e))
        return None


class JobsView(QWidget):
    """The job list on the left, the chosen job's output on the right, a Stop button for a running one."""
    changed = Signal()

    def __init__(self, actions: tuple[str, ...] | None = None, parent=None):
        super().__init__(parent)
        self.actions = actions
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        split = QSplitter(Qt.Horizontal)
        self.list = QListWidget(); self.list.setMinimumWidth(240); self.list.setWordWrap(False); self.list.setUniformItemSizes(True)
        self.list.setTextElideMode(Qt.ElideRight); self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setSpacing(2)
        right = QWidget(); rl = QVBoxLayout(right); rl.setContentsMargins(0, 0, 0, 0)
        self.bar = QProgressBar(); self.bar.setRange(0, 0); self.bar.setTextVisible(False); self.bar.hide()
        self.output = QPlainTextEdit(); self.output.setReadOnly(True); self.output.setMinimumWidth(220)
        self.output.setPlaceholderText(t('Nothing running.'))
        f = self.output.font(); f.setFamily('Consolas' if self.output.font().family() else 'monospace'); self.output.setFont(f)
        row = QHBoxLayout(); self.stop = QPushButton(t('Stop')); self.stop.setEnabled(False); row.addStretch(1); row.addWidget(self.stop)
        rl.addWidget(self.bar); rl.addWidget(self.output, 1); rl.addLayout(row)
        split.addWidget(self.list); split.addWidget(right); split.setStretchFactor(1, 1); split.setSizes([340, 600])
        lay.addWidget(split)
        # Simple mode: one sentence and a bar instead of the job list and the raw output (shown in advanced mode).
        self.status = QLabel(); self.status.setWordWrap(True); self.status.setProperty('simple', True)
        self.sbar = QProgressBar(); self.sbar.setRange(0, 0); self.sbar.setTextVisible(False); self.sbar.setMaximumHeight(6)
        self.sbar.hide()
        lay.addWidget(self.sbar); lay.addWidget(self.status)
        from .simple import advanced_only, simple_only
        advanced_only(split); simple_only(self.status)
        self.list.currentItemChanged.connect(lambda *_: self.show_current())
        self.stop.clicked.connect(self.stop_current)
        self.timer = QTimer(self); self.timer.setInterval(1000); self.timer.timeout.connect(self.reload)
        self.jobs: list[dict] = []
        appcore.load_jobs()
        self.reload()
        self.timer.start()

    def reload(self):
        jobs = appcore._jobs()
        if self.actions:
            jobs = [j for j in jobs if j['action'] in self.actions]
        current = self.list.currentItem().data(Qt.UserRole) if self.list.currentItem() else None
        before = [(j['id'], j['state']) for j in self.jobs]
        self.jobs = jobs
        if [(j['id'], j['state']) for j in jobs] != before:
            self.list.blockSignals(True); self.list.clear()
            for j in jobs:
                it = QListWidgetItem(job_label(j)); it.setToolTip(job_label(j).replace('\n     ', ' · ')); it.setData(Qt.UserRole, j['id']); self.list.addItem(it)
                if j['id'] == current:
                    self.list.setCurrentItem(it)
            if self.list.currentRow() < 0 and jobs:
                self.list.setCurrentRow(0)
            self.list.blockSignals(False)
            self.changed.emit()
        self.show_current()
        if not any(j['state'] == 'running' for j in jobs):
            self.timer.setInterval(4000)  # nothing running: look less often
        else:
            self.timer.setInterval(1000)

    def current(self) -> dict | None:
        it = self.list.currentItem()
        return next((j for j in self.jobs if it and j['id'] == it.data(Qt.UserRole)), None)

    def show_current(self):
        j = self.current()
        running = bool(j and j['state'] == 'running')
        self.bar.setVisible(running); self.stop.setEnabled(running)
        text = (j or {}).get('output') or ''
        if self.output.toPlainText() != text:
            self.output.setPlainText(text)
        self.status.setText(plain_status(j))
        from .simple import is_advanced
        self.sbar.setVisible(running and not is_advanced())
        if not is_advanced():
            self.setMinimumHeight(0)

    def stop_current(self):
        j = self.current()
        if j and QMessageBox.question(self, t('Stop'), t('Stop this job?')) == QMessageBox.Yes:
            appcore.cancel_job(next(x for x in appcore.JOBS.values() if x['id'] == j['id']))
            self.reload()

    def follow(self, job: dict | None):
        """Select a job that was just started."""
        if not job:
            return
        self.reload()
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.UserRole) == job['id']:
                self.list.setCurrentRow(i)


class ProgressLabel(QLabel):
    """One line that says what a running job is doing (its newest output line)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWordWrap(True); self.setEnabled(False)

    def show_job(self, j: dict | None):
        if not j:
            self.clear(); return
        first = ((j.get('output') or '').strip().split('\n', 1)[0])[:200]
        self.setText(first)
