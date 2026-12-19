"""The parts to install and the production run, as native widgets with progress bars. They read the same job files
as the web UI, so a job started anywhere shows up here, and refresh themselves while something runs."""
from __future__ import annotations

import time

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
                               QProgressBar, QPushButton, QToolButton, QVBoxLayout, QWidget)

from .. import appcore
from ..util import cfg
from .common import Result, t


def local_model():
    return appcore.local_model_needed()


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
                from .simple import is_advanced
                mins = max(0, int((time.time() - (j.get('started') or time.time())) // 60))
                row['line'].setText(last_line(j.get('output')) or t('Starting...') if is_advanced() else
                                    t('Downloading and installing · {n} min so far. You can keep using the app.', n=mins))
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
                    from .simple import is_advanced
                    line.setText(t('The install stopped. See Tools for the details.') if is_advanced() else
                                 t('The install stopped. Check the internet connection and try again.'))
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


class StageBar(QWidget):
    """The stages of a production as one bar: done, the one running now (with its share of the time) and what is next."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.stages, self.state = [], None
        self.setMinimumHeight(46)

    def set(self, stages, state):
        self.stages, self.state = stages, state
        self.setAccessibleName(' · '.join(f"{t(s['label'])}: {t({'done': 'done', 'now': 'now', 'todo': 'next'}[s['state']])}"
                                          for s in stages))
        self.update()

    def paintEvent(self, _e):
        from PySide6.QtGui import QColor, QPainter, QPalette
        if not self.stages:
            return
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette(); hi = pal.color(QPalette.Highlight); mid = pal.color(QPalette.Mid)
        bad = QColor('#E5534B')
        n, gap, h = len(self.stages), 4, 8
        w = (self.width() - gap * (n - 1)) / n
        for i, s in enumerate(self.stages):
            x = i * (w + gap)
            color = hi if s['state'] == 'done' else (bad if s['state'] == 'now' and self.state == 'failed' else
                                                     hi.lighter(135) if s['state'] == 'now' else mid)
            p.setPen(Qt.NoPen); p.setBrush(color); p.drawRoundedRect(int(x), 4, int(w), h, 4, 4)
            f = p.font(); f.setBold(s['state'] == 'now'); f.setPointSizeF(f.pointSizeF() * .9); p.setFont(f)
            p.setPen(pal.color(QPalette.WindowText if s['state'] != 'todo' else QPalette.PlaceholderText))
            mark = {'done': '✓ ', 'now': '● ' if self.state == 'running' else '', 'todo': ''}[s['state']]
            p.drawText(int(x), 18, int(w), 24, Qt.AlignLeft | Qt.AlignVCenter, mark + t(s['label']))
        p.end()


class Production(QWidget):
    """Start production (with the topic when the channel is not news) and follow it: stages, the current step,
    the time it has taken, Cancel and the log."""
    finished = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        self.title = QLabel(); f = self.title.font(); f.setBold(True); f.setPointSizeF(f.pointSizeF() * 1.1); self.title.setFont(f)
        self.about = QLabel(); self.about.setWordWrap(True); self.about.setEnabled(False)
        self.auto = QLabel(); self.auto.setWordWrap(True); self.auto.setEnabled(False)
        lay.addWidget(self.title); lay.addWidget(self.about); lay.addWidget(self.auto)
        self.topic = QLineEdit(); self.topic.setMaxLength(200); self.topic.setPlaceholderText(t('e.g. how to use AI agents at work'))
        lay.addWidget(self.topic)
        from PySide6.QtWidgets import QComboBox
        self.day = QComboBox(); self.day.setToolTip(t('Which day the episode covers. It is ready in a while, and you publish it '
                                                       'from Episodes > Publish, now or at a time.'))
        self.day_note = QLabel(); self.day_note.setWordWrap(True); self.day_note.setEnabled(False)
        self.day_label = QLabel(t('Covers')); drow = QHBoxLayout(); drow.addWidget(self.day_label); drow.addWidget(self.day); drow.addStretch(1)
        lay.addLayout(drow); lay.addWidget(self.day_note)
        self.day.currentIndexChanged.connect(self._day_note)
        row = QHBoxLayout(); self.start = QPushButton(t('Start production')); self.start.setDefault(True)
        self.cancel = QPushButton(t('Cancel production'))
        self.pause = QPushButton(t('Pause')); self.pause.setToolTip(t('Stops the production where it is, without losing anything. Continue whenever you want.'))
        self.pause.clicked.connect(self.toggle_pause)
        self.review = QPushButton(t('Review the script now')); self.review.clicked.connect(self.open_review)
        self.fix = QPushButton(t('Open the script to fix it')); self.fix.clicked.connect(self.open_review)
        self.again = QPushButton(t('Try again from where it stopped')); self.again.clicked.connect(self.try_again)
        self.accept = QPushButton(t('Accept and go on')); self.accept.clicked.connect(self.accept_and_go_on)
        self.accept.setToolTip(t('You looked at the problems the edit check found and this episode goes on as it is.'))
        row.addWidget(self.start); row.addWidget(self.pause); row.addWidget(self.cancel); row.addWidget(self.review)
        row.addWidget(self.fix); row.addWidget(self.accept); row.addWidget(self.again); row.addStretch(1)
        lay.addLayout(row)
        self.stagebar = StageBar(); lay.addWidget(self.stagebar)
        self.bar = QProgressBar(); self.bar.setRange(0, 0); self.bar.setTextVisible(False); self.bar.setMaximumHeight(6)
        lay.addWidget(self.bar)
        self.step = QLabel(); self.step.setWordWrap(True); lay.addWidget(self.step)
        self.log = QPlainTextEdit(); self.log.setReadOnly(True); self.log.setMinimumHeight(160)
        self.details = Collapsible(t('Show details'), self.log); lay.addWidget(self.details)  # the technical log, closed
        from .simple import advanced_only
        advanced_only(self.details)  # simple mode: the steps say what happens; the log is for support
        self.copy = QPushButton(t('Copy the technical report')); self.copy.setFlat(True); self.copy.hide()
        self.copy.setToolTip(t('Copies what the computer recorded, to send to whoever helps you.'))
        self.copy.clicked.connect(self.copy_report); lay.addWidget(self.copy, 0, Qt.AlignLeft)
        self.result = Result(); lay.addWidget(self.result)
        self.start.clicked.connect(self.go)
        self.cancel.clicked.connect(self.stop)
        self.timer = QTimer(self); self.timer.timeout.connect(self.refresh)
        self.last_state = None
        self.refresh()

    def fill_days(self):
        days = appcore.edition_days()
        if [d['label'] for d in days] == [self.day.itemText(i) for i in range(self.day.count())]:
            return
        keep = self.day.currentData()
        self.day.blockSignals(True); self.day.clear()
        for d in days:
            self.day.addItem(d['label'], d)
            if (keep and keep['today'] == d['today']) or (not keep and d['default']):
                self.day.setCurrentIndex(self.day.count() - 1)
        self.day.blockSignals(False); self._day_note()

    def _day_note(self, *_):
        d = self.day.currentData() or {}
        self.start.setEnabled(not d.get('done'))
        self.day_note.setText(t('This day already has an episode: see it in Episodes.') if d.get('done') else
                              t('When it is ready, publish it from Episodes > Publish: now, or at a time you choose.'))

    def go(self):
        d = self.day.currentData() if appcore.is_news_channel() else None
        job, err = appcore.start_production(self.topic.text(), (d or {}).get('today'))
        if err:
            self.result.bad(err)
        else:
            self.result.clear_msg()
        self.refresh()

    def copy_report(self):
        from PySide6.QtGui import QGuiApplication
        QGuiApplication.clipboard().setText(self.log.toPlainText())
        self.result.ok(t('Report copied. Paste it in a message to whoever helps you.'))

    def open_review(self):
        prod = appcore.production_state()
        if prod and prod.get('unit'):
            from .review import ReviewDialog
            ReviewDialog(prod['unit'], self.window()).exec()
            self.refresh()

    def try_again(self):
        prod = appcore.production_state()
        if prod and prod.get('unit'):
            try:
                appcore.resume_production(prod['unit'])
            except ValueError as e:
                self.result.bad(str(e))
            self.refresh()

    def accept_and_go_on(self):
        prod = appcore.production_state()
        if prod and prod.get('unit'):
            try:
                appcore.resume_production(prod['unit'], accept=True)
            except ValueError as e:
                self.result.bad(str(e))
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

    def toggle_pause(self):
        prod = appcore.production_state()
        if prod and prod['job']['state'] == 'running':
            job = appcore.JOBS.get(prod['job']['id'])
            if job and not appcore.pause_job(job, not prod.get('paused')):
                self.result.bad(t('Could not pause the production.'))
        self.refresh()

    def refresh(self):
        prod = appcore.production_state()
        j = prod['job'] if prod else None
        running = bool(j and j['state'] == 'running')
        paused = bool(prod and prod.get('paused'))
        news = appcore.is_news_channel()
        writer = cfg('llm.mode') or 'claude'
        if running:
            self.title.setText(t('Producing an episode now'))
            self.about.setText(t('You can close this window: production keeps going and shows up here when you open Newsreel again. Nothing is published.'))
        else:
            self.title.setText(t('Make the next episode now?') if news else t('What is the next episode about?'))
            self.about.setText(t('Claude Code researches, writes and produces the episode here, step by step. Nothing is published without your OK.')
                               if writer == 'claude' else
                               t("Everything runs on this computer: it reads the day's news from your sources and news search, the local model picks the stories and writes the script, then voice, scenes and render. It takes a while (the voice is the slow part). Nothing is published."))
        self.auto.setVisible(not running)
        if not running and getattr(self, '_auto_at', 0) + 60 < time.time():  # the OS task is asked once a minute
            self._auto_at = time.time(); self.auto.setText(appcore.autorun_line())
        self.topic.setVisible(not news and not running)
        for w in (self.day_label, self.day, self.day_note):
            w.setVisible(news and not running)
        if news and not running:
            self.fill_days()  # a few file checks: an episode deleted or made elsewhere shows at once
        self.start.setVisible(not running); self.cancel.setVisible(running); self.bar.setVisible(running and not paused)
        self.pause.setVisible(running); self.pause.setText(t('Continue') if paused else t('Pause'))
        self.stagebar.setVisible(bool(j))
        if j:
            self.stagebar.set(prod['stages'], j['state'])
            if running:
                step = t(prod['step']) if prod.get('step') else '…'
                detail = f" · {prod['detail']}" if prod.get('detail') else ''
                mins = prod['elapsed'] // 60
                left = ''
                if prod.get('total'):  # this step counts its parts (the voice: turn by turn): percent and time left
                    pct = int(100 * prod['count'] / prod['total'])
                    self.bar.setRange(0, 100); self.bar.setValue(pct)
                    detail = ' · ' + t('{n} of {total} turns', n=prod['count'], total=prod['total']) + f' · {pct}%'
                    if prod.get('eta') is not None:
                        rest = round(prod['eta'] / 60)
                        left = ' · ' + (t('about {n} min left in this step', n=rest) if rest > 1 else t('this step is almost done'))
                else:
                    self.bar.setRange(0, 0)
                    if prod.get('typical'):
                        rest = prod['typical'] - mins
                        left = ' · ' + (t('about {n} min left', n=rest) if rest > 1 else t('almost done'))
                self.step.setText((t('Paused') + ' · ' if paused else '') + f"{step}{detail} · {mins} min{left}")
            elif prod.get('waiting') and 'no source' in (prod.get('step') or ''):
                n = prod.get('detail') or ''
                if not n and prod.get('unit'):
                    try:
                        from .. import factcheck
                        from ..util import ROOT
                        n = str((factcheck.load(ROOT / prod['unit']) or {}).get('unsupported') or '')
                    except Exception:  # noqa: BLE001 - the count is only a detail
                        n = ''
                self.step.setText(t('Stopped before the voice: {n} sentences of the script have no source. Check them (fix, remove '
                                    'or keep them) and production goes on. This is not the approval to publish.', n=n) if n else
                                  t('Stopped before the voice: some sentences of the script have no source. Check them (fix, remove '
                                    'or keep them) and production goes on. This is not the approval to publish.'))
            elif prod.get('waiting'):
                self.step.setText(t('The script is ready and waits for your review before the voice.'))
            elif j['state'] == 'done' and prod.get('pending'):
                self.step.setText('✓ ' + t('Production finished, with pending items:') + '\n• ' + '\n• '.join(t(x) for x in prod['pending']))
            elif j['state'] == 'done':
                self.step.setText('✓ ' + t('Production finished.'))
            elif j['state'] == 'cancelled':
                self.step.setText(t('Production cancelled.'))
            elif prod.get('stop') == 'speech':
                turns = prod.get('detail') or ''
                self.step.setText((t('Production stopped: some sentences of the script would not sound right in the voice ({turns}).', turns=turns)
                                   if turns else t('Production stopped: some sentences of the script would not sound right in the voice.'))
                                  + ' ' + t('Open the script, fix them and approve it to go on.'))
            elif prod.get('stop') == 'checks':
                found = prod.get('detail') or ''
                self.step.setText(t('Production stopped for your look: the edit check found problems in the edit ({found}).', found=found)
                                  + ' ' + t('Fix the script and try again, or accept them and go on. (Set the channel to publish without '
                                            'your approval and these problems only warn.)'))
            elif prod.get('stop') == 'voice':
                turns = prod.get('detail') or ''
                self.step.setText((t('Production stopped: some turns did not sound right after three tries ({turns}).', turns=turns)
                                   if turns else t('Production stopped: some turns did not sound right after three tries.'))
                                  + ' ' + t('Try again (the voice is made again with other settings), or open the script and rewrite them.'))
            else:
                from .forms import explain
                what, todo = explain(prod.get('detail') or last_line(j.get('output')) or '')
                from .simple import is_advanced, no_paths
                what = what if is_advanced() else no_paths(what)
                self.step.setText(t('Production stopped.') + (f' {what}' if what else '') + ('\n' + t('What to do: {x}', x=todo) if todo else
                                  '\n' + (t('Open "Show details" to see where it stopped, then try again.') if is_advanced() else
                                          t('Try again. If it stops at the same place, copy the technical report and send it to whoever helps you.'))))
            if self.log.toPlainText() != (j.get('output') or ''):
                self.log.setPlainText(j.get('output') or '')
        else:
            self.step.setText('')
        from .simple import is_advanced
        self.copy.setVisible(bool(j) and j['state'] == 'failed' and not is_advanced())
        self.review.setVisible(bool(prod and prod.get('waiting') and not running))
        self.review.setText(t('Check the sentences without a source') if prod and 'no source' in (prod.get('step') or '')
                            else t('Review the script now'))
        stopped = bool(prod and not running and j and j['state'] == 'failed' and prod.get('unit'))
        self.fix.setVisible(stopped and prod.get('stop') in ('speech', 'voice'))
        self.again.setVisible(stopped)
        self.accept.setVisible(stopped and prod.get('stop') == 'checks')
        self.details.setVisible(bool(j)); self.step.setVisible(bool(j))
        state = j['state'] if j else None
        was, self.last_state = self.last_state, state  # before the signal: its handlers call refresh() again
        if was is not None and was != state:  # started, stopped or finished: the episodes list says it too
            self.finished.emit()
        self.timer.start(2000 if running else 10000)
