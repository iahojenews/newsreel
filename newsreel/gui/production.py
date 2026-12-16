"""The parts to install and the production run, as native widgets with progress bars. They read the same job files
as the web UI, so a job started anywhere shows up here, and refresh themselves while something runs."""
from __future__ import annotations

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
                               QProgressBar, QPushButton, QToolButton, QVBoxLayout, QWidget)

from .. import appcore
from ..util import cfg
from .common import Result, t


def local_model():
    return cfg('llm.local.model') if cfg('llm.mode') in ('local', 'hybrid') else None


def last_line(text: str) -> str:
    return ((text or '').strip().split('\n', 1)[0])[:180]  # clean_output puts the newest line first


class Collapsible(QWidget):
    """A "Details" toggle that shows or hides what is under it."""

    def __init__(self, title: str, child: QWidget, opened=False, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        self.button = QToolButton(); self.button.setText(title); self.button.setCheckable(True)
        self.button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon); self.button.setAutoRaise(True)
        self.child = child
        lay.addWidget(self.button); lay.addWidget(child)
        self.button.toggled.connect(self._toggle)
        self.button.setChecked(opened); self._toggle(opened)

    def _toggle(self, on):
        self.button.setArrowType(Qt.DownArrow if on else Qt.RightArrow)
        self.child.setVisible(on)


class Parts(QWidget):
    """What this computer still needs, each with Install and, while it installs, a progress bar and its latest line."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.grid = QGridLayout(self); self.grid.setContentsMargins(0, 0, 0, 0); self.grid.setHorizontalSpacing(14)
        self.rows = {}
        self.timer = QTimer(self); self.timer.timeout.connect(self.refresh)
        self.state = None
        self.refresh()

    def refresh(self):
        parts = appcore._parts(local_model())
        jobs = {j['action']: j for j in reversed(appcore._jobs())}  # newest per action
        state = [(p['key'], p['ok'], (jobs.get(p['action']) or {}).get('state')) for p in parts]
        running = False
        if state != self.state:
            self._draw(parts, jobs)
            if self.state is not None:
                self.changed.emit()
            self.state = state
        for p in parts:
            j = jobs.get(p['action'])
            row = self.rows.get(p['key'])
            if row and j and j['state'] == 'running':
                running = True
                row['line'].setText(last_line(j.get('output')) or t('Starting...'))
        self.timer.start(1000 if running else 5000)

    def _draw(self, parts, jobs):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.rows = {}
        for i, p in enumerate(parts):
            j = jobs.get(p['action'])
            mark = QLabel('✓' if p['ok'] else '○'); mark.setFixedWidth(18)
            name = QLabel(f"<b>{t(p['label'])}</b><br><span>{t(p['about'])}</span>"); name.setWordWrap(True)
            line = QLabel(); line.setEnabled(False); line.setWordWrap(True)
            bar = QProgressBar(); bar.setRange(0, 0); bar.setTextVisible(False); bar.setMaximumHeight(6)
            right = QWidget(); rl = QVBoxLayout(right); rl.setContentsMargins(0, 0, 0, 0)
            if p['ok']:
                rl.addWidget(QLabel(t('installed')))
                bar.hide()
            elif j and j['state'] == 'running':
                rl.addWidget(QLabel(t('Installing...')))
            else:
                b = QPushButton(t('Try again') if j and j['state'] == 'failed' else t('Install'))
                b.clicked.connect(lambda _c=False, a=p['action'], m=p.get('model'): self.install(a, m))
                rl.addWidget(b); bar.hide()
                if j and j['state'] == 'failed':
                    line.setText(t('The install stopped. See Tools for the details.'))
            if not (j and j['state'] == 'running'):
                bar.hide()
            self.grid.addWidget(mark, i * 2, 0, Qt.AlignTop); self.grid.addWidget(name, i * 2, 1)
            self.grid.addWidget(right, i * 2, 2, Qt.AlignTop | Qt.AlignRight)
            under = QWidget(); ul = QVBoxLayout(under); ul.setContentsMargins(0, 0, 0, 6); ul.addWidget(bar); ul.addWidget(line)
            self.grid.addWidget(under, i * 2 + 1, 1, 1, 2)
            self.rows[p['key']] = {'line': line, 'bar': bar}
        self.grid.setColumnStretch(1, 1)

    def install(self, action, model=None):
        try:
            appcore.start_job(action, model=model)
        except ValueError as e:
            if 'already running' not in str(e):
                QMessageBox.warning(self, t('Could not start'), str(e))
        self.state = None
        self.refresh()

    def missing(self) -> list[str]:
        return [t(p['label']) for p in appcore._parts(local_model()) if not p['ok']]


class Production(QWidget):
    """Start production (with the topic when the channel is not news) and follow it: stages, the current step,
    the time it has taken, Cancel and the log."""
    finished = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        self.title = QLabel(); f = self.title.font(); f.setBold(True); f.setPointSizeF(f.pointSizeF() * 1.1); self.title.setFont(f)
        self.about = QLabel(); self.about.setWordWrap(True); self.about.setEnabled(False)
        lay.addWidget(self.title); lay.addWidget(self.about)
        self.topic = QLineEdit(); self.topic.setMaxLength(200); self.topic.setPlaceholderText(t('e.g. how to use AI agents at work'))
        lay.addWidget(self.topic)
        row = QHBoxLayout(); self.start = QPushButton(t('Start production')); self.start.setDefault(True)
        self.cancel = QPushButton(t('Cancel production'))
        self.review = QPushButton(t('Review the script now')); self.review.clicked.connect(self.open_review)
        row.addWidget(self.start); row.addWidget(self.cancel); row.addWidget(self.review); row.addStretch(1); lay.addLayout(row)
        self.stages = QHBoxLayout(); lay.addLayout(self.stages)
        self.bar = QProgressBar(); self.bar.setRange(0, 0); self.bar.setTextVisible(False); self.bar.setMaximumHeight(6)
        lay.addWidget(self.bar)
        self.step = QLabel(); self.step.setWordWrap(True); lay.addWidget(self.step)
        self.log = QPlainTextEdit(); self.log.setReadOnly(True); self.log.setMinimumHeight(160)
        self.details = Collapsible(t('Log'), self.log); lay.addWidget(self.details)
        self.result = Result(); lay.addWidget(self.result)
        self.start.clicked.connect(self.go)
        self.cancel.clicked.connect(self.stop)
        self.timer = QTimer(self); self.timer.timeout.connect(self.refresh)
        self.last_state = None
        self.refresh()

    def go(self):
        job, err = appcore.start_production(self.topic.text())
        if err:
            self.result.bad(err)
        else:
            self.result.clear_msg()
        self.refresh()

    def open_review(self):
        prod = appcore.production_state()
        if prod and prod.get('unit'):
            from .review import ReviewDialog
            ReviewDialog(prod['unit'], self.window()).exec()
            self.refresh()

    def stop(self):
        if QMessageBox.question(self, t('Cancel production'),
                                t('Cancel this production? What it made so far stays, but it stops here.')) != QMessageBox.Yes:
            return
        prod = appcore.production_state()
        if prod and prod['job']['state'] == 'running':
            job = appcore.JOBS.get(prod['job']['id'])
            if job:
                appcore.cancel_job(job)
        QTimer.singleShot(1500, self.refresh)

    def refresh(self):
        prod = appcore.production_state()
        j = prod['job'] if prod else None
        running = bool(j and j['state'] == 'running')
        news = appcore.is_news_channel()
        writer = cfg('llm.mode') or 'claude'
        if running:
            self.title.setText(t('Producing an episode now'))
            self.about.setText(t('You can close this window: production keeps going and shows up here when you open newsreel again. Nothing is published.'))
        else:
            self.title.setText(t('Make the next episode now?') if news else t('What is the next episode about?'))
            self.about.setText(t('Claude Code researches, writes and produces the episode here, step by step. Nothing is published without your OK.')
                               if writer == 'claude' else
                               t("Everything runs on this computer: it reads the day's news from your sources and news search, the local model picks the stories and writes the script, then voice, scenes and render. It takes a while (the voice is the slow part). Nothing is published."))
        self.topic.setVisible(not news and not running)
        self.start.setVisible(not running); self.cancel.setVisible(running); self.bar.setVisible(running)
        while self.stages.count():
            w = self.stages.takeAt(0).widget()
            if w:
                w.deleteLater()
        if j:
            for s in prod['stages']:
                mark = {'done': '✓', 'now': '●' if running else ('✗' if j['state'] == 'failed' else '■'), 'todo': '○'}[s['state']]
                lab = QLabel(f"{mark} {t(s['label'])}"); lab.setEnabled(s['state'] != 'todo')
                self.stages.addWidget(lab)
                if s is not prod['stages'][-1]:
                    line = QFrame(); line.setFrameShape(QFrame.HLine); line.setEnabled(False); self.stages.addWidget(line, 1)
            if running:
                step = t(prod['step']) if prod.get('step') else '…'
                detail = f" · {prod['detail']}" if prod.get('detail') else ''
                self.step.setText(f"{step}{detail} · {prod['elapsed'] // 60} min")
            elif prod.get('waiting'):
                self.step.setText(t('The script is ready and waits for your review before the voice.'))
            elif j['state'] == 'done':
                self.step.setText('✓ ' + t('Production finished.'))
            elif j['state'] == 'cancelled':
                self.step.setText(t('Production cancelled.'))
            else:
                self.step.setText(t('Production stopped.') + (f" {prod['detail']}" if prod.get('detail') else ''))
            if self.log.toPlainText() != (j.get('output') or ''):
                self.log.setPlainText(j.get('output') or '')
        else:
            self.step.setText('')
        self.review.setVisible(bool(prod and prod.get('waiting') and not running))
        self.details.setVisible(bool(j)); self.step.setVisible(bool(j))
        state = j['state'] if j else None
        if self.last_state == 'running' and state != 'running':
            self.finished.emit()
        self.last_state = state
        self.timer.start(2000 if running else 10000)
