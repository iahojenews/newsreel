"""The rest of the channel's screens, native: Sources, Topics, Voice, Model, Publishing, Learning and Backups.
Each reads and saves through the same appcore / config_model functions the web pages used."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QDate, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDateEdit, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QRadioButton, QSpinBox, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from .. import appcore
from .. import config_model as cm
from ..util import cfg
from .common import Page, Result, in_background, t

KINDS = ('site', 'rss', 'newsletter', 'social', 'repository', 'other')
KIND_NAMES = {'site': 'Site', 'rss': 'RSS feed', 'newsletter': 'Newsletter', 'social': 'Social network', 'repository': 'Repository',
              'other': 'Other'}


def _row(*widgets, stretch=True):
    r = QHBoxLayout(); r.setContentsMargins(0, 0, 0, 0)
    for w in widgets:
        r.addWidget(w)
    if stretch:
        r.addStretch(1)
    return r


def _muted(text):
    lab = QLabel(text); lab.setEnabled(False); lab.setWordWrap(True)
    return lab


# ------------------------------------------------------------------ Sources
class SourcesPage(Page):
    title = 'Sources'
    about = 'The news sources the research reads first. Turn one off to skip it without losing it.'
    max_width = 1200

    def build(self):
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels([t('On'), t('Name'), t('Address'), t('Kind'), t('Weight')])
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeToContents); h.setSectionResizeMode(1, QHeaderView.Interactive)
        h.setSectionResizeMode(2, QHeaderView.Stretch); h.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.setColumnWidth(1, 220); self.table.verticalHeader().hide()
        h.setMinimumSectionSize(90)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows); self.table.setMinimumHeight(380)
        self.table.itemChanged.connect(self.check_cell)
        self.body.addWidget(self.table, 1)
        add = QPushButton(t('Add a source')); add.clicked.connect(lambda: (self.add_row({}), self.changes.touch()))
        rem = QPushButton(t('Remove the selected')); rem.clicked.connect(self.remove_rows)
        self.save = QPushButton(t('Save')); self.save.setDefault(True); self.save.clicked.connect(self.submit)
        self.body.addLayout(_row(add, rem, stretch=True)); self.body.addLayout(_row(self.save))
        self.result = Result(); self.body.addWidget(self.result)
        self.refresh()

    def add_row(self, s: dict):
        r = self.table.rowCount(); self.table.insertRow(r)
        on = QCheckBox(); on.setChecked(s.get('enabled', True))
        cell = QWidget(); cl = QHBoxLayout(cell); cl.setContentsMargins(8, 0, 0, 0); cl.addWidget(on)
        self.table.setCellWidget(r, 0, cell)
        self.table.setItem(r, 1, QTableWidgetItem(s.get('name', '')))
        self.table.setItem(r, 2, QTableWidgetItem(str(s.get('url', ''))))
        kind = QComboBox()
        for k in KINDS:
            kind.addItem(t(KIND_NAMES[k]), k)
        kind.setCurrentIndex(max(0, kind.findData(s.get('kind', 'site'))))
        self.table.setCellWidget(r, 3, kind)
        w = QDoubleSpinBox(); w.setRange(0, 5); w.setSingleStep(.5); w.setValue(float(s.get('weight', 1.0)))
        self.table.setCellWidget(r, 4, w)
        self.table.item(r, 1).setData(Qt.UserRole, s.get('beats') or [])
        self.table.item(r, 1).setData(Qt.UserRole + 1, s.get('keywords') or [])  # kept as is: edited in the file for now
        if not s:
            self.table.editItem(self.table.item(r, 1))

    def check_cell(self, item):
        """The address of a source must be a web address: the cell turns red and says why while it is wrong."""
        if item.column() != 2:
            return
        from PySide6.QtGui import QBrush, QColor
        from .forms import rule_url
        problem = rule_url(item.text()) if item.text().strip() else ''
        self.table.blockSignals(True)
        item.setBackground(QBrush(QColor(229, 83, 75, 70)) if problem else QBrush())
        item.setToolTip(problem)
        self.table.blockSignals(False)

    def remove_rows(self):
        if self.table.selectedIndexes() and getattr(self, 'changes', None) is not None:
            self.changes.touch()
        for r in sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(r)

    def rows(self) -> list[dict]:
        out = []
        for r in range(self.table.rowCount()):
            name = (self.table.item(r, 1).text() if self.table.item(r, 1) else '').strip()
            url = (self.table.item(r, 2).text() if self.table.item(r, 2) else '').strip()
            if not name and not url:
                continue
            out.append({'name': name, 'url': url, 'kind': self.table.cellWidget(r, 3).currentData(),
                        'enabled': self.table.cellWidget(r, 0).findChild(QCheckBox).isChecked(),
                        'weight': self.table.cellWidget(r, 4).value(), 'beats': self.table.item(r, 1).data(Qt.UserRole) or [],
                        **({'keywords': kw} if (kw := self.table.item(r, 1).data(Qt.UserRole + 1)) else {})})
        return out

    def submit(self):
        from .forms import rule_url
        wrong = next((r for r in self.rows() if r['url'] and rule_url(r['url'])), None)
        if wrong:
            self.result.bad(t('The address of {n} is not a web address. Start it with http:// or https://.', n=wrong['name'] or wrong['url']))
            return
        self.result.show_save(cm.save({'sources': self.rows()}, replace=('sources',)))

    def refresh(self):
        self.table.setRowCount(0)
        for s in cfg('sources') or []:
            self.add_row(s)
        self.result.clear_msg()


# ------------------------------------------------------------------ Topics
class TopicsPage(Page):
    title = 'Topics'
    about = 'Subjects you want covered, in order or on a day. The next edition takes the first one due; with none, it follows the news.'
    max_width = 1300

    def build(self):
        from PySide6.QtWidgets import QCalendarWidget, QSplitter, QTabWidget
        tabs = QTabWidget(); self.body.addWidget(tabs, 1)

        # --- queue
        qw = QWidget(); ql = QVBoxLayout(qw)
        self.next = QLabel(); self.next.setWordWrap(True); ql.addWidget(self.next)
        split = QSplitter(Qt.Horizontal)
        left = QWidget(); ll = QVBoxLayout(left); ll.setContentsMargins(0, 0, 0, 0)
        self.list = QListWidget(); self.list.setMinimumHeight(320); ll.addWidget(self.list, 1); left.setMinimumWidth(200)
        from .common import EmptyState
        self.empty = EmptyState('topics', 'No topics in the queue', 'Write a subject on the right and add it: the next editions follow the queue.',
                                'Write the first topic', lambda: self.subject.setFocus())
        ll.addWidget(self.empty, 1); self.empty.hide()
        from . import theme
        up, down = QPushButton(theme.icon('up'), ''), QPushButton(theme.icon('down'), '')
        for b, tip in ((up, 'Move up'), (down, 'Move down')):
            b.setToolTip(t(tip)); b.setAccessibleName(t(tip)); b.setFixedWidth(40)
        up.clicked.connect(lambda: self.move(-1)); down.clicked.connect(lambda: self.move(1))
        ll.addLayout(_row(up, down))
        split.addWidget(left)
        form = QGroupBox(t('Topic')); f = QFormLayout(form)
        self.subject = QLineEdit(); self.notes = QLineEdit(); self.links = QLineEdit(); self.links.setPlaceholderText(t('Links, separated by spaces'))
        self.series = QComboBox()
        self.files = QLineEdit(); self.files.setPlaceholderText(t('PDF, Word, text or subtitles of your own (optional)'))
        pick = QPushButton(t('Choose files...')); pick.clicked.connect(self.pick_files)
        files_row = QHBoxLayout(); files_row.addWidget(self.files, 1); files_row.addWidget(pick)
        self.on = QDateEdit(); self.on.setCalendarPopup(True); self.on.setDate(QDate.currentDate()); self.on_use = QCheckBox(t('On a set day'))
        f.addRow(t('Subject'), self.subject); f.addRow(t('Notes'), self.notes); f.addRow(t('Links'), self.links); f.addRow(t('Your material'), files_row)
        f.addRow(t('In the series'), self.series)
        day = QHBoxLayout(); day.addWidget(self.on_use); day.addWidget(self.on); day.addStretch(1); f.addRow('', day)
        new, save = QPushButton(t('Add as new')), QPushButton(t('Save changes'))
        new.clicked.connect(self.add); save.clicked.connect(self.save_current)
        f.addRow('', _row(new, save))
        produce, done, skip, rem = QPushButton(t('Produce now')), QPushButton(t('Mark as done')), QPushButton(t('Skip')), QPushButton(t('Remove'))
        produce.clicked.connect(self.produce)
        done.clicked.connect(lambda: self.op('done')); skip.clicked.connect(lambda: self.op('skip')); rem.clicked.connect(lambda: self.op('remove'))
        from .common import Flow
        acts = Flow(cell=120, columns=4, spacing=4)
        for b in (produce, done, skip, rem):
            acts.add(b)
        f.addRow('', acts)
        split.addWidget(form); split.setSizes([480, 520])
        ql.addWidget(split, 1)
        tabs.addTab(qw, t('Queue'))

        # --- calendar
        cw = QWidget(); cl = QHBoxLayout(cw)
        self.cal = QCalendarWidget(); self.cal.setGridVisible(True); self.cal.setMinimumWidth(320); self.cal.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        self.day_list = QListWidget(); self.day_title = QLabel()
        right = QVBoxLayout(); right.addWidget(self.day_title); right.addWidget(self.day_list, 1)
        right.addWidget(_muted(t('Pick a topic in Queue and set its day to place it here.')))
        cl.addWidget(self.cal); cl.addLayout(right, 1)
        self.cal.selectionChanged.connect(self.show_day)
        tabs.addTab(cw, t('Calendar'))

        # --- suggestions
        sw = QWidget(); sl = QVBoxLayout(sw)
        sl.addWidget(_muted(t('What is rising in the niche now: news, Hacker News, GitHub, Google Trends and Reddit, best match first.')))
        self.find = QPushButton(t('Find suggestions')); self.find.clicked.connect(self.find_suggestions)
        sl.addLayout(_row(self.find))
        self.sugg = QListWidget(); self.sugg.setMinimumHeight(320); sl.addWidget(self.sugg, 1)
        take, drop, open_ = QPushButton(t('Add to the queue')), QPushButton(t('Discard')), QPushButton(t('Open the link'))
        take.clicked.connect(self.take); drop.clicked.connect(self.discard); open_.clicked.connect(self.open_link)
        sl.addLayout(_row(take, drop, open_))
        tabs.addTab(sw, t('Suggestions'))

        self.result = Result(); self.body.addWidget(self.result)
        self.list.currentItemChanged.connect(lambda *_: self.load_current())
        self.refresh()

    # ---- helpers
    def current(self):
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _do(self, fn, ok=None):
        try:
            fn(); self.result.ok(ok) if ok else self.result.clear_msg()
        except (SystemExit, ValueError) as e:
            self.result.bad(str(e))
        self.refresh()

    def pick_files(self):
        from ..materials import KINDS
        paths, _ = QFileDialog.getOpenFileNames(self, t('Choose files'), '', t('Documents') + ' (' + ' '.join('*' + k for k in KINDS) + ')')
        if paths:
            have = [x for x in self.files.text().split(';') if x.strip()]
            self.files.setText(';'.join(have + [p for p in paths if p not in have]))
            if not self.subject.text().strip():
                self.subject.setText(Path(paths[0]).stem.replace('_', ' ').replace('-', ' '))

    def _fields(self):
        return {'subject': self.subject.text(), 'notes': self.notes.text(), 'series': self.series.currentData() or '',
                'files': [x.strip() for x in self.files.text().split(';') if x.strip()],
                'links': self.links.text().split(), 'on': self.on.date().toString('yyyy-MM-dd') if self.on_use.isChecked() else None}

    def load_current(self):
        tp = self.current() or {}
        self.subject.setText(tp.get('subject', '')); self.notes.setText(tp.get('notes', ''))
        self.links.setText(' '.join(tp.get('links') or [])); self.files.setText(';'.join(tp.get('files') or []))
        self.series.setCurrentIndex(max(0, self.series.findData(tp.get('series') or '')))
        self.on_use.setChecked(bool(tp.get('on')))
        if tp.get('on'):
            self.on.setDate(QDate.fromString(tp['on'], 'yyyy-MM-dd'))

    # ---- actions
    def add(self):
        from .. import topics as tq
        f = self._fields()
        self._do(lambda: tq.add(f['subject'], f['notes'], f['on'], None, f['series'] or None, f['links'], f['files']), t('Added.'))

    def save_current(self):
        from .. import topics as tq
        tp = self.current()
        if not tp:
            return self.add()
        f = self._fields()

        def go():
            tq.update(tp['id'], subject=f['subject'], notes=f['notes'], series=f['series'], links=f['links'], files=f['files'])
            tq.schedule(tp['id'], f['on'])
        self._do(go, t('Saved.'))

    def move(self, delta):
        from .. import topics as tq
        tp = self.current()
        if tp and tp.get('position'):
            self._do(lambda: tq.move(tp['id'], max(1, tp['position'] + delta)))

    def op(self, name):
        from .. import topics as tq
        tp = self.current()
        if tp:
            self._do({'done': lambda: tq.done(tp['id']), 'skip': lambda: tq.done(tp['id'], skipped=True),
                      'remove': lambda: tq.remove(tp['id'])}[name])

    def produce(self):
        from .. import topics as tq
        tp = self.current()
        if not tp or tp['status'] != 'queued':
            self.result.bad(t('Pick a topic in the queue first.')); return
        today = QDate.currentDate().toString('yyyy-MM-dd')
        tq.schedule(tp['id'], today); tq.move(tp['id'], 1)
        job, err = appcore.start_production()
        if err:
            self.result.bad(err)
        else:
            self.result.ok(t('Production started. Follow it in Home.'))
        self.refresh()

    def refresh(self):
        from .. import series as sr
        from .. import topics as tq
        keep = (self.current() or {}).get('id')
        self.series.blockSignals(True); self.series.clear(); self.series.addItem(t('(none)'), '')
        for s in sr.all_series():
            self.series.addItem(s['name'], s['id'])
        self.series.blockSignals(False)
        self.list.blockSignals(True); self.list.clear()
        try:
            rows = tq.listing(True)['topics']; nxt = tq.next_topic()
        except Exception as e:  # noqa: BLE001
            self.next.setText(str(e)); self.list.blockSignals(False); return
        nt = (nxt or {}).get('topic') if isinstance(nxt, dict) else None
        plan = sr.plan(nt)
        what = t(plan['label']) + (f" · {plan['series']['name']}" if plan.get('series') else '')
        self.next.setText(t('Next edition: {subject}', subject=f"{nt['subject']} ({what})") if nt
                          else t('No topic due: the next edition follows the news.') + f' ({what})')
        names = {s['id']: s['name'] for s in sr.all_series()}
        self.empty.setVisible(not rows); self.list.setVisible(bool(rows))
        for tp in rows:
            mark = {'queued': f"{tp.get('position')}.", 'done': '✓', 'skipped': '–'}.get(tp['status'], '')
            extra = ''.join(f'  ·  {x}' for x in (tp.get('on'), names.get(tp.get('series'))) if x)
            it = QListWidgetItem(f"{mark} {tp['subject']}{extra}"); it.setData(Qt.UserRole, tp); it.setToolTip(tp.get('notes') or '')
            if tp['status'] != 'queued':
                it.setForeground(self.palette().placeholderText())
            self.list.addItem(it)
            if tp['id'] == keep:
                self.list.setCurrentItem(it)
        self.list.blockSignals(False)
        self.paint_calendar(); self.show_day()
        if not self.sugg.count():
            from .. import suggest
            self.fill_suggestions(suggest.last())

    def paint_calendar(self):
        from PySide6.QtGui import QTextCharFormat
        from .. import topics as tq
        self.cal.setDateTextFormat(QDate(), QTextCharFormat())
        fmt = QTextCharFormat(); fmt.setFontWeight(700); fmt.setBackground(self.palette().highlight())
        fmt.setForeground(self.palette().highlightedText())
        self.by_day = tq.by_day()
        for day in self.by_day:
            self.cal.setDateTextFormat(QDate.fromString(day, 'yyyy-MM-dd'), fmt)

    def show_day(self):
        day = self.cal.selectedDate().toString('yyyy-MM-dd')
        self.day_title.setText(self.cal.selectedDate().toString('dd/MM/yyyy'))
        self.day_list.clear()
        for tp in getattr(self, 'by_day', {}).get(day, []):
            self.day_list.addItem(tp['subject'])
        if not self.day_list.count():
            self.day_list.addItem(t('Nothing on this day.'))

    def find_suggestions(self):
        from .. import suggest
        self.find.setEnabled(False); self.find.setText(t('Looking...'))

        def done(items):
            self.find.setEnabled(True); self.find.setText(t('Find suggestions')); self.fill_suggestions(items)
        in_background(suggest.suggest, done=done, failed=lambda m: (self.result.bad(m), done([])))

    def fill_suggestions(self, items):
        self.sugg.clear()
        for s in items:
            it = QListWidgetItem(f"{s['title']}\n     {s.get('origin', '')}"); it.setData(Qt.UserRole, s); it.setToolTip(s.get('url', ''))
            self.sugg.addItem(it)

    def _sel(self):
        it = self.sugg.currentItem()
        return it, (it.data(Qt.UserRole) if it else None)

    def take(self):
        from .. import suggest
        it, s = self._sel()
        if s:
            try:
                suggest.accept(s, None, self.series.currentData() or None)
                self.sugg.takeItem(self.sugg.row(it)); self.result.ok(t('Added.'))
            except SystemExit as e:
                self.result.bad(str(e))
            self.refresh()

    def discard(self):
        from .. import suggest
        it, s = self._sel()
        if s:
            suggest.drop(s); self.sugg.takeItem(self.sugg.row(it))

    def open_link(self):
        _it, s = self._sel()
        if s and s.get('url'):
            QDesktopServices.openUrl(QUrl(s['url']))


# ------------------------------------------------------------------ Series
class SeriesPage(Page):
    title = 'Series'
    about = 'Formats of this channel, each with its own kind of video, days and length. A day without a series makes the default kind.'

    def build(self):
        top = QGroupBox(t('Default kind of video')); tl = QHBoxLayout(top)
        self.default = QComboBox(); tl.addWidget(self.default); tl.addStretch(1)
        self.body.addWidget(top)
        from PySide6.QtWidgets import QSplitter
        split = QSplitter(Qt.Horizontal)
        self.list = QListWidget(); self.list.setMinimumHeight(300); split.addWidget(self.list)
        box = QGroupBox(t('The series')); f = QFormLayout(box)
        self.name = QLineEdit(); self.about_ = QLineEdit(); self.kind = QComboBox(); self.playlist = QLineEdit()
        self.lo, self.hi = QSpinBox(), QSpinBox()
        for s in (self.lo, self.hi):
            s.setRange(1, 120); s.setSuffix(' min')
        mins = QHBoxLayout(); mins.addWidget(self.lo); mins.addWidget(QLabel(t('to'))); mins.addWidget(self.hi); mins.addStretch(1)
        self.days = {}
        drow = QHBoxLayout()
        for d, label in appcore.WEEKDAY_LABELS:
            c = QCheckBox(t(label)[:3]); self.days[d] = c; drow.addWidget(c)
        drow.addStretch(1)
        self.structure = _muted('')
        f.addRow(t('Name'), self.name); f.addRow(t('What it is'), self.about_); f.addRow(t('Kind'), self.kind)
        f.addRow(t('Days'), drow); f.addRow(t('Length'), mins); f.addRow(t('Playlist'), self.playlist); f.addRow('', self.structure)
        new, save, rem = QPushButton(t('Add as new')), QPushButton(t('Save changes')), QPushButton(t('Remove'))
        new.clicked.connect(self.add); save.clicked.connect(self.save_current); rem.clicked.connect(self.remove)
        f.addRow('', _row(new, save, rem))
        split.addWidget(box); split.setSizes([300, 600])
        self.body.addWidget(split, 1)
        self.result = Result(); self.body.addWidget(self.result)
        from .. import content
        for k, v in content.TYPES.items():
            if k != 'text-post':
                self.kind.addItem(t(v['label']), k); self.default.addItem(t(v['label']), k)
        self.kind.currentIndexChanged.connect(self.show_structure)
        self.default.activated.connect(self.save_default)
        self.list.currentItemChanged.connect(lambda *_: self.load_current())
        self.refresh()

    def show_structure(self):
        from .. import content
        st = content.TYPES.get(self.kind.currentData(), {}).get('structure') or []
        self.structure.setText(t('Structure') + ': ' + ' → '.join(t(x) for x in st) if st else '')
        lo, hi = content.TYPES.get(self.kind.currentData(), {}).get('minutes') or [5, 10]
        if not self.list.currentItem():
            self.lo.setValue(lo); self.hi.setValue(hi)

    def save_default(self):
        self.result.show_save(cm.save({'content': {'type': self.default.currentData()}}))

    def rows(self):
        from .. import series as sr
        return sr.all_series()

    def refresh(self):
        from .. import content
        self.default.setCurrentIndex(max(0, self.default.findData(content.kind())))
        keep = self.list.currentItem().data(Qt.UserRole)['id'] if self.list.currentItem() else None
        self.list.blockSignals(True); self.list.clear()
        from .. import content as ct
        for s in self.rows():
            days = ', '.join(t(lbl)[:3] for d, lbl in appcore.WEEKDAY_LABELS if d in (s.get('days') or []))
            it = QListWidgetItem(f"{s['name']}\n     {t(ct.TYPES.get(s.get('type'), {}).get('label', ''))} · {days or t('no fixed day')}")
            it.setData(Qt.UserRole, s); self.list.addItem(it)
            if s['id'] == keep:
                self.list.setCurrentItem(it)
        if self.list.currentRow() < 0 and self.list.count():
            self.list.setCurrentRow(0)
        self.list.blockSignals(False)
        self.load_current(); self.result.clear_msg()

    def load_current(self):
        it = self.list.currentItem(); s = it.data(Qt.UserRole) if it else {}
        self.name.setText(s.get('name', '')); self.about_.setText(s.get('about', '')); self.playlist.setText(s.get('playlist', ''))
        self.kind.setCurrentIndex(max(0, self.kind.findData(s.get('type') or 'explainer')))
        for d, c in self.days.items():
            c.setChecked(d in (s.get('days') or []))
        lo, hi = s.get('minutes') or [6, 12]
        self.lo.setValue(lo); self.hi.setValue(hi); self.show_structure()

    def _form(self, sid=None):
        from .. import series as sr
        name = self.name.text().strip()
        return {'id': sid or sr.slug(name), 'name': name, 'about': self.about_.text().strip(), 'type': self.kind.currentData(),
                'days': [d for d, c in self.days.items() if c.isChecked()], 'minutes': [self.lo.value(), max(self.lo.value(), self.hi.value())],
                'playlist': self.playlist.text().strip()}

    def _save(self, rows):
        r = cm.save({'series': rows}, replace=('series',)); self.result.show_save(r)
        if r.get('ok'):
            self.refresh()

    def add(self):
        new = self._form()
        if not new['name']:
            self.result.bad(t('Give the series a name.')); return
        rows = [s for s in self.rows() if s['id'] != new['id']] + [new]
        self._save(rows)

    def save_current(self):
        it = self.list.currentItem()
        if not it:
            return self.add()
        cur = it.data(Qt.UserRole); new = self._form(cur['id'])
        self._save([new if s['id'] == cur['id'] else s for s in self.rows()])

    def remove(self):
        it = self.list.currentItem()
        if it:
            cur = it.data(Qt.UserRole)
            self._save([s for s in self.rows() if s['id'] != cur['id']])


# ------------------------------------------------------------------ Shorts
class ShortsPage(Page):
    title = 'Shorts'
    about = 'Vertical videos made after each episode, one story each, told whole so they stand alone.'

    def build(self):
        box = QGroupBox(t('Shorts of each episode')); f = QFormLayout(box)
        self.count = QSpinBox(); self.count.setRange(0, 6); self.count.setMaximumWidth(120); self.count.setSpecialValueText(t('None'))
        self.lo, self.hi = QSpinBox(), QSpinBox()
        for x in (self.lo, self.hi):
            x.setRange(15, 180); x.setSuffix(' s')
        secs = QHBoxLayout(); secs.addWidget(self.lo); secs.addWidget(QLabel(t('to'))); secs.addWidget(self.hi); secs.addStretch(1)
        self.cta = QLineEdit(); self.cta.setPlaceholderText(t('e.g. Follow for one AI story explained every day'))
        f.addRow(t('How many'), self.count); f.addRow(t('Length'), secs); f.addRow(t('Closing line'), self.cta)
        f.addRow('', _muted(t('Each Short gets its own script from the story and its sources, its own voice, scenes and cover. '
                              'TikTok pays only for videos over one minute. The times they go out are in Schedule.')))
        self.body.addWidget(box)
        save = QPushButton(t('Save')); save.setDefault(True); save.clicked.connect(self.submit)
        self.body.addLayout(_row(save)); self.result = Result(); self.body.addWidget(self.result)
        self.body.addStretch(1)
        self.refresh()

    def refresh(self):
        from .. import shorts_local
        s = shorts_local.settings()
        self.count.setValue(s['per_episode']); self.lo.setValue(s['min_seconds']); self.hi.setValue(s['max_seconds']); self.cta.setText(s['cta'])
        self.result.clear_msg()

    def submit(self):
        lo, hi = self.lo.value(), max(self.lo.value(), self.hi.value())
        self.result.show_save(cm.save({'shorts': {'per_episode': self.count.value(), 'min_seconds': lo, 'max_seconds': hi,
                                                  'mode': 'exclusive', 'cta': self.cta.text().strip()}}))


# ------------------------------------------------------------------ Voice
class VoicePage(Page):
    title = 'Voice'
    about = 'The host\'s voice: a reference recording, the reading settings and a sample to hear.'

    def build(self):
        from .jobs import JobsView
        ref = QGroupBox(t('Reference voice')); rl = QVBoxLayout(ref)
        rl.addWidget(_muted(t('A clean recording of the voice the narration copies (WAV, 10 to 30 seconds, one person, no music).')))
        self.ref = QLabel(); self.ref.setWordWrap(True)
        pick = QPushButton(t('Choose a file...')); pick.clicked.connect(self.pick_ref)
        from .player import Player
        self.play = Player(self.ref_path)
        rl.addWidget(self.ref); rl.addLayout(_row(pick, self.play))
        self.body.addWidget(ref)

        rec = QGroupBox(t('Or record your own voice')); vl = QVBoxLayout(rec)
        vl.addWidget(_muted(t('Read each sentence and choose its recording (from your phone or a recorder app). With enough good takes, build the voice.')))
        self.takes = QListWidget(); self.takes.setMinimumHeight(180); vl.addWidget(self.takes)
        choose = QPushButton(t('Choose the recording of the selected sentence...')); choose.clicked.connect(self.pick_take)
        drop = QPushButton(t('Remove')); drop.clicked.connect(self.drop_take)
        self.build_btn = QPushButton(t('Build the voice')); self.build_btn.clicked.connect(self.build_voice)
        vl.addLayout(_row(choose, drop, self.build_btn)); self.take_note = _muted(''); vl.addWidget(self.take_note)
        self.body.addWidget(rec)

        st = QGroupBox(t('Reading')); f = QFormLayout(st)
        self.speed = QDoubleSpinBox(); self.speed.setRange(.5, 2); self.speed.setSingleStep(.05); self.speed.setSuffix('×')
        self.cfgv = QDoubleSpinBox(); self.cfgv.setRange(0, 10); self.cfgv.setSingleStep(.1)
        self.steps = QSpinBox(); self.steps.setRange(1, 200)
        self.pause = QSpinBox(); self.pause.setRange(0, 2000); self.pause.setSuffix(' ms')
        self.kind = QComboBox(); self.kind.addItem(t('Male voice'), 'male'); self.kind.addItem(t('Female voice'), 'female')
        f.addRow(t('Voice without a recording'), self.kind)
        f.addRow(t('Speed'), self.speed); f.addRow(t('Guidance (cfg)'), self.cfgv); f.addRow(t('Steps'), self.steps)
        f.addRow(t('Pause between sentences'), self.pause)
        save = QPushButton(t('Save')); save.clicked.connect(self.save); f.addRow('', save)
        self.result = Result(); f.addRow('', self.result)
        self.body.addWidget(st)

        hear = QGroupBox(t('Hear a sample')); hl = QVBoxLayout(hear)
        hl.addWidget(_muted(t('One sentence in the saved voice, made on this computer (a minute or two the first time).')))
        b = QPushButton(t('Make a sample')); b.clicked.connect(self.sample)
        from .. import previews
        from .player import Player
        hl.addLayout(_row(b, Player(lambda: previews.preview_dir('voice') / 'audio' / 'final.wav', 'Listen to the last sample')))
        self.jobs = JobsView(actions=('preview-voice', 'voice-build')); self.jobs.setMinimumHeight(220); hl.addWidget(self.jobs)
        self.body.addWidget(hear)

        hb = QGroupBox(t('More hosts')); hv = QVBoxLayout(hb)
        self.talk = QCheckBox(t('Episodes are a conversation between the hosts'))
        hv.addWidget(self.talk)
        hv.addWidget(_muted(t('The main host is the one in Channel, with the voice above. Each other host needs a reference recording of '
                              'their own voice. In a conversation, the script says who speaks each turn.')))
        self.hosts = QTableWidget(0, 5)
        self.hosts.setHorizontalHeaderLabels([t('Name'), t('Role'), t('Tone'), t('Reference voice'), t('Speed')])
        self.hosts.horizontalHeader().setStretchLastSection(False); self.hosts.verticalHeader().setVisible(False)
        self.hosts.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch); self.hosts.setMinimumHeight(140)
        hv.addWidget(self.hosts)
        add, voice, drop, save = (QPushButton(t('Add a host')), QPushButton(t('Choose the voice of the selected host...')),
                                  QPushButton(t('Remove')), QPushButton(t('Save')))
        add.clicked.connect(lambda: self._host_row({'name': '', 'role': t('co-host'), 'tone': '', 'reference_wav': '', 'speed': 1.0}))
        voice.clicked.connect(self.pick_host_voice); drop.clicked.connect(lambda: self.hosts.removeRow(self.hosts.currentRow()))
        save.clicked.connect(self.save_hosts)
        hv.addLayout(_row(add, voice, drop, save)); self.host_result = Result(); hv.addWidget(self.host_result)
        self.body.addWidget(hb)

        ab = QGroupBox(t('Avatar (optional)')); af = QFormLayout(ab)
        self.av_on = QCheckBox(t('Show the host on the video'))
        self.av_image = QLineEdit(); self.av_image.setReadOnly(True)
        av_pick = QPushButton(t('Choose a photo...')); av_pick.clicked.connect(self.pick_avatar)
        self.av_pos = QComboBox()
        for k, label in (('bottom-right', 'Bottom right'), ('bottom-left', 'Bottom left'), ('top-right', 'Top right'), ('top-left', 'Top left')):
            self.av_pos.addItem(t(label), k)
        self.av_size = QSpinBox(); self.av_size.setRange(10, 40); self.av_size.setSuffix(' %')
        self.av_engine = QComboBox()
        self.av_engine.addItem(t('Photo that reacts to the voice (built in)'), 'photo')
        self.av_engine.addItem(t('Lip sync with a program I installed'), 'command')
        self.av_cmd = QLineEdit(); self.av_cmd.setPlaceholderText('python inference.py --source_image {image} --driven_audio {audio} --result {out}')
        self.av_shorts = QCheckBox(t('Also on the Shorts'))
        af.addRow('', self.av_on); af.addRow(t('Photo'), _row(self.av_image, av_pick, stretch=False))
        af.addRow(t('Position'), self.av_pos); af.addRow(t('Size'), self.av_size); af.addRow(t('How it moves'), self.av_engine)
        af.addRow(t('Command line'), self.av_cmd); af.addRow('', self.av_shorts)
        af.addRow('', _muted(t('The built-in avatar is the photo in a circle that grows a little and lights up while the host speaks. '
                               'Real lip sync needs a program such as SadTalker, MuseTalk or LivePortrait installed on this computer; '
                               'put its command line above with {image}, {audio} and {out}. The video without the avatar is kept.')))
        av_save = QPushButton(t('Save')); av_save.clicked.connect(self.save_avatar)
        af.addRow('', _row(av_save)); self.av_result = Result(); af.addRow('', self.av_result)
        self.body.addWidget(ab)
        self.refresh()

    def pick_avatar(self):
        import shutil
        from ..util import brand_dir, brand_rel
        name, _ = QFileDialog.getOpenFileName(self, t('Choose a photo...'), '', t('Images') + ' (*.png *.jpg *.jpeg *.webp)')
        if not name:
            return
        d = brand_dir(); d.mkdir(parents=True, exist_ok=True)
        dest = d / ('avatar' + Path(name).suffix.lower())
        if Path(name).resolve() != dest.resolve():
            shutil.copy2(name, dest)
        self.av_image.setText(brand_rel(dest.name))

    def save_avatar(self):
        if self.av_on.isChecked() and not self.av_image.text():
            self.av_result.bad(t('Choose a photo first.')); return
        if self.av_on.isChecked() and self.av_engine.currentData() == 'command' and '{out}' not in self.av_cmd.text():
            self.av_result.bad(t('The command line needs {image}, {audio} and {out}.')); return
        self.av_result.show_save(cm.save({'avatar': {'enabled': self.av_on.isChecked(), 'image': self.av_image.text(),
                                                     'position': self.av_pos.currentData(), 'size': self.av_size.value() / 100,
                                                     'engine': self.av_engine.currentData(), 'command': self.av_cmd.text().strip(),
                                                     'shorts': self.av_shorts.isChecked()}}))

    def _host_row(self, h):
        r = self.hosts.rowCount(); self.hosts.insertRow(r)
        for j, k in enumerate(('name', 'role', 'tone', 'reference_wav')):
            it = QTableWidgetItem(str(h.get(k) or ''))
            if k == 'reference_wav':
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            if j == 0:
                it.setData(Qt.UserRole, h.get('id') or '')
            self.hosts.setItem(r, j, it)
        sp = QDoubleSpinBox(); sp.setRange(.5, 2); sp.setSingleStep(.05); sp.setSuffix('×'); sp.setValue(float(h.get('speed') or 1.0))
        self.hosts.setCellWidget(r, 4, sp)

    def pick_host_voice(self):
        import shutil
        from ..util import brand_dir, brand_rel
        from ..channels import slug
        r = self.hosts.currentRow()
        if r < 0:
            self.host_result.bad(t('Select a host first.')); return
        name, _ = QFileDialog.getOpenFileName(self, t('Reference voice'), '', 'WAV (*.wav)')
        if not name:
            return
        who = slug((self.hosts.item(r, 0) or QTableWidgetItem('host')).text() or f'host-{r + 2}')
        d = brand_dir() / 'voice'; d.mkdir(parents=True, exist_ok=True)
        shutil.copy2(name, d / f'{who}.wav')
        self.hosts.item(r, 3).setText(brand_rel('voice', f'{who}.wav'))

    def save_hosts(self):
        from ..channels import slug
        out = []
        for r in range(self.hosts.rowCount()):
            name = (self.hosts.item(r, 0).text() if self.hosts.item(r, 0) else '').strip()
            if not name:
                continue
            hid = self.hosts.item(r, 0).data(Qt.UserRole) or slug(name)
            out.append({'id': hid if hid != 'host' else f'{hid}-{r + 2}', 'name': name,
                        'role': (self.hosts.item(r, 1).text() if self.hosts.item(r, 1) else '').strip(),
                        'tone': (self.hosts.item(r, 2).text() if self.hosts.item(r, 2) else '').strip(),
                        'reference_wav': (self.hosts.item(r, 3).text() if self.hosts.item(r, 3) else '').strip(),
                        'speed': round(self.hosts.cellWidget(r, 4).value(), 2)})
        if self.talk.isChecked() and not out:
            self.host_result.bad(t('A conversation needs at least one more host.')); return
        if self.talk.isChecked() and any(not h['reference_wav'] for h in out):
            self.host_result.bad(t('Every host needs a reference voice.')); return
        self.host_result.show_save(cm.save({'hosts': out, 'presentation': {'mode': 'conversation' if self.talk.isChecked() else 'solo'}},
                                           replace=('hosts',)))

    def ref_path(self) -> Path | None:
        from ..util import project_path
        r = cfg('voice.reference_wav')
        return project_path(r) if r else None

    def refresh(self):
        from .. import voice_samples
        p = self.ref_path()
        self.ref.setText(str(p) if p and p.exists() else t('No reference recording yet.'))
        self.play.setEnabled(bool(p and p.exists()))
        v = cfg('voice') or {}
        self.speed.setValue(float(v.get('speed', 1.0))); self.cfgv.setValue(float(v.get('cfg', 2.0)))
        self.steps.setValue(int(v.get('steps', 20))); self.pause.setValue(int(v.get('pause_ms', 110)))
        self.kind.setCurrentIndex(max(0, self.kind.findData(v.get('default_voice') or 'male')))
        st = voice_samples.state(); self.takes.clear()
        for r in st['rows']:
            mark = '✓' if r.get('ok') else ('!' if r.get('file') else '○')
            it = QListWidgetItem(f"{mark} {r['n'] + 1}. {r['text']}"); it.setData(Qt.UserRole, r['n']); self.takes.addItem(it)
        self.take_note.setText(t('{good} good takes, {s} seconds.', good=st['good'], s=st['seconds']))
        self.result.clear_msg()
        self.talk.setChecked((cfg('presentation.mode') or 'solo') == 'conversation')
        self.hosts.setRowCount(0)
        for h in cfg('hosts') or []:
            self._host_row(h)
        from .. import avatar
        a = avatar.settings(); raw = cfg('avatar') or {}
        self.av_on.setChecked(bool(raw.get('enabled'))); self.av_image.setText(a['image'])
        self.av_pos.setCurrentIndex(max(0, self.av_pos.findData(a['position']))); self.av_size.setValue(int(round(a['size'] * 100)))
        self.av_engine.setCurrentIndex(max(0, self.av_engine.findData(a['engine']))); self.av_cmd.setText(a['command'])
        self.av_shorts.setChecked(a['shorts'])

    def pick_ref(self):
        name, _ = QFileDialog.getOpenFileName(self, t('Reference voice'), '', t('Audio') + ' (*.wav *.mp3 *.m4a *.ogg *.flac)')
        if not name:
            return
        from PySide6.QtWidgets import QInputDialog
        from .. import setup_checks
        who, ok = QInputDialog.getText(self, t('Consent for this voice'), t(setup_checks.CONSENT) + '\n\n' + t('Your name, as the person who confirms'),
                                       text=(cfg('voice.consent') or {}).get('by') or '')
        if not ok or not who.strip():
            self.result.bad(t('Confirm the consent and write your name to use this voice.')); return
        try:
            patch = setup_checks.set_reference(name, who)
        except (ValueError, OSError) as e:
            self.result.bad(str(e)); return
        self.result.show_save(cm.save(patch))
        self.refresh()

    def pick_take(self):
        from .. import voice_samples
        it = self.takes.currentItem()
        if not it:
            self.result.bad(t('Pick a sentence first.')); return
        name, _ = QFileDialog.getOpenFileName(self, t('Recording'), '', t('Audio') + ' (*.wav *.mp3 *.m4a *.ogg *.webm *.flac)')
        if not name:
            return
        try:
            voice_samples.save(it.data(Qt.UserRole), Path(name).read_bytes())
        except ValueError as e:
            self.result.bad(t(str(e)))
        self.refresh()

    def drop_take(self):
        from .. import voice_samples
        it = self.takes.currentItem()
        if it:
            voice_samples.remove(it.data(Qt.UserRole)); self.refresh()

    def build_voice(self):
        from .jobs import start
        self.jobs.follow(start('voice-build', self, cmd=[appcore.console_python(), '-W', 'ignore', '-m', 'newsreel.voice_samples', 'build']))

    def save(self):
        self.result.show_save(cm.save({'voice': {'speed': self.speed.value(), 'cfg': self.cfgv.value(), 'steps': self.steps.value(),
                                                 'pause_ms': self.pause.value(), 'default_voice': self.kind.currentData()}}))

    def sample(self):
        from .jobs import start
        self.jobs.follow(start('preview-voice', self, cmd=[appcore.console_python(), '-m', 'newsreel', 'preview-voice']))


# ------------------------------------------------------------------ Model
class ModelPage(Page):
    title = 'Model'
    about = 'Who writes the scripts: Claude Code (your Claude subscription) or a model that runs on this computer.'

    def build(self):
        box = QGroupBox(t('Writer')); bl = QVBoxLayout(box)
        self.claude = QRadioButton(t('Claude Code (best quality; uses your Claude subscription)'))
        self.local = QRadioButton(t('A model on this computer (free, private, slower)'))
        self.hybrid = QRadioButton(t('Both: the local model drafts and Claude Code reviews'))
        for b in (self.claude, self.local, self.hybrid):
            bl.addWidget(b)
        self.body.addWidget(box)
        lb = QGroupBox(t('Model on this computer')); lf = QFormLayout(lb)
        self.model = QComboBox(); self.model.setEditable(True); self.model.setMinimumWidth(260)
        self.base = QLineEdit()
        lf.addRow(t('Model'), self.model); lf.addRow(t('Address of the model server'), self.base)
        self.rec = _muted(''); lf.addRow('', self.rec)
        self.body.addWidget(lb)
        cb = QGroupBox('Claude Code'); cf = QFormLayout(cb)
        self.cmodel = QLineEdit(); self.cmodel.setPlaceholderText(t('default'))
        self.effort = QComboBox(); self.effort.addItem(t('default'), '')
        for e in ('low', 'medium', 'high', 'xhigh', 'max'):
            self.effort.addItem(e, e)
        cf.addRow(t('Model'), self.cmodel); cf.addRow(t('Effort'), self.effort)
        self.body.addWidget(cb)
        sb = QGroupBox(t('Who does each stage')); sf = QFormLayout(sb)
        sf.addRow('', _muted(t('Each stage can use a different AI. Claude Code or Codex writing the script also does the research, '
                               'following the guide; the other stages are single requests. A cloud model uses your own key, '
                               'which stays on this computer.')))
        from .. import llm as _llm
        self.stage_rows = {}
        for key, label in _llm.STAGES:
            who = QComboBox()
            for value, text in appcore.stage_options():
                who.addItem(t(text), value)
            model = QLineEdit(); model.setPlaceholderText(t('model (empty: the default)')); model.setMaximumWidth(260)
            self.stage_rows[key] = (who, model)
            sf.addRow(t(label), _row(who, model, stretch=False))
        self.key_cloud = QComboBox()
        self.key_cloud.addItem('Claude API (Anthropic)', 'anthropic')
        for k, v in _llm.CLOUDS.items():
            self.key_cloud.addItem(v[0], k)
        self.key_text = QLineEdit(); self.key_text.setEchoMode(QLineEdit.Password); self.key_text.setPlaceholderText(t('paste the key'))
        key_save = QPushButton(t('Save the key')); key_save.clicked.connect(self.save_key)
        self.keys_line = _muted('')
        sf.addRow(t('Key of a cloud model'), _row(self.key_cloud, self.key_text, key_save, stretch=False)); sf.addRow('', self.keys_line)
        self.body.addWidget(sb)
        qb = QGroupBox(t('Before the voice')); ql = QVBoxLayout(qb)
        self.review = QCheckBox(t('I review and approve every script before the voice'))
        self.facts = QCheckBox(t('Check each fact of the script against the sources (a claim without a source stops the episode)'))
        ql.addWidget(self.review); ql.addWidget(self.facts)
        self.body.addWidget(qb)
        nb = QGroupBox(t('Notices on the phone')); nf = QFormLayout(nb)
        self.n_on = QCheckBox(t('Tell me on the phone when a script waits for review and when an episode is ready'))
        self.n_approve = QCheckBox(t('Let me approve the script from the phone'))
        self.n_server = QLineEdit(); self.n_server.setPlaceholderText('https://ntfy.sh')
        self.n_topic = QLineEdit(); self.n_topic.setReadOnly(True)
        new_t, test = QPushButton(t('New address')), QPushButton(t('Send a test'))
        new_t.clicked.connect(lambda: self.n_topic.setText(__import__('newsreel.notify', fromlist=['x']).new_topic()))
        test.clicked.connect(self.test_notice)
        nf.addRow('', self.n_on); nf.addRow('', self.n_approve)
        nf.addRow(t('Server'), self.n_server); nf.addRow(t('Topic (your private address)'), _row(self.n_topic, new_t, test, stretch=False))
        nf.addRow('', _muted(t('Install the free ntfy app on the phone and subscribe to this topic. Whoever knows the topic reads the '
                               'notices and can approve, so keep it to yourself. The notice carries only the step and the name of the '
                               'episode. The approval goes on with the voice and the video; it never publishes. The app checks for '
                               'approvals every minute while it is open.')))
        self.body.addWidget(nb)
        save = QPushButton(t('Save')); save.setDefault(True); save.clicked.connect(self.submit)
        self.body.addLayout(_row(save)); self.result = Result(); self.body.addWidget(self.result)
        self.refresh()

    def refresh(self):
        llm = cfg('llm') or {}
        {'local': self.local, 'hybrid': self.hybrid}.get(llm.get('mode'), self.claude).setChecked(True)
        loc = llm.get('local') or {}
        self.model.clear(); self.model.addItem(loc.get('model') or '')
        self.base.setText(loc.get('base_url') or 'http://127.0.0.1:11434/v1')
        self.cmodel.setText(llm.get('model') or ''); self.effort.setCurrentIndex(max(0, self.effort.findData(llm.get('effort') or '')))
        self.review.setChecked(bool(cfg('review.before_voice'))); self.facts.setChecked(cfg('review.fact_check') is not False)
        stages = llm.get('stages') or {}
        for key, (who, model) in self.stage_rows.items():
            c = stages.get(key) or {}
            who.setCurrentIndex(max(0, who.findData(appcore.stage_value(c)))); model.setText(c.get('model') or '')
        self.show_keys()
        n = cfg('notify') or {}
        self.n_on.setChecked(bool(n.get('enabled'))); self.n_approve.setChecked(n.get('approve_from_phone', True) is not False)
        self.n_server.setText(n.get('server') or ''); self.n_topic.setText(n.get('topic') or '')
        self.rec.setText(t('Looking at this computer...'))
        in_background(self._recommend, done=self.show_rec, failed=lambda m: self.rec.setText(''))
        self.result.clear_msg()

    @staticmethod
    def _recommend():
        from .. import hardware
        return hardware.recommend()

    def show_rec(self, rec):
        cur = self.model.currentText()
        installed = [m['tag'] for m in rec.get('models', []) if m.get('installed')]
        self.model.clear()
        for tag in dict.fromkeys([cur, *installed]):
            if tag:
                self.model.addItem(tag)
        self.model.setCurrentText(cur or (appcore.pick_installed_model(rec) or ''))
        best = ((rec.get('tasks') or {}).get('script') or {}).get('best') or {}
        self.rec.setText(t('Installed: {models}.', models=', '.join(installed) or t('none'))
                         + (' ' + t('Recommended for this computer: {m}.', m=best['tag']) if best.get('tag') else ''))

    def submit(self):
        mode = 'local' if self.local.isChecked() else 'hybrid' if self.hybrid.isChecked() else 'claude'
        provider = 'openai-compatible' if mode == 'local' else 'claude-code'
        self.result.show_save(cm.save({'llm': {'mode': mode, 'provider': provider, 'model': self.cmodel.text().strip() or None,
                                               'effort': self.effort.currentData() or None,
                                               'local': {'model': self.model.currentText().strip() or None,
                                                         'base_url': self.base.text().strip() or None},
                                               'stages': appcore.stages_patch({k: (w.currentData(), m.text())
                                                                               for k, (w, m) in self.stage_rows.items()})},
                                       'review': {'before_voice': self.review.isChecked(), 'fact_check': self.facts.isChecked()},
                                       'notify': self._notify()}))

    def show_keys(self):
        from .. import llm
        have = [name for name in ('anthropic', *llm.CLOUDS) if llm.api_key(name)]
        self.keys_line.setText(t('Keys on this computer: {names}.', names=', '.join(have) or t('none')))

    def save_key(self):
        from .. import llm
        key = self.key_text.text().strip()
        if not key:
            self.result.bad(t('Paste the key first.')); return
        try:
            llm.save_api_key(self.key_cloud.currentData(), key)
        except (SystemExit, OSError) as e:
            self.result.bad(str(e)); return
        self.key_text.clear(); self.show_keys(); self.result.ok(t('Key saved on this computer.'))

    def _notify(self):
        from .. import notify
        if self.n_on.isChecked() and not self.n_topic.text().strip():
            self.n_topic.setText(notify.new_topic())
        return {'enabled': self.n_on.isChecked(), 'approve_from_phone': self.n_approve.isChecked(),
                'server': self.n_server.text().strip() or 'https://ntfy.sh', 'topic': self.n_topic.text().strip()}

    def test_notice(self):
        from .. import notify
        self.submit()
        if not self.n_on.isChecked():
            self.result.bad(t('Turn the notices on first.')); return
        in_background(notify.send, 'Newsreel test', t('It works: notices from Newsreel arrive here.'),
                      done=lambda r: self.result.ok(t('Test sent. It should arrive on the phone in a few seconds.')) if r.get('ok')
                      else self.result.bad(r.get('error') or r.get('skipped') or str(r)), failed=self.result.bad)


# ------------------------------------------------------------------ Publishing
PLATFORM_NAMES = {'youtube': 'YouTube', 'tiktok': 'TikTok', 'instagram': 'Instagram', 'threads': 'Threads',
                  'facebook': 'Facebook', 'bluesky': 'Bluesky', 'x': 'X', 'linkedin': 'LinkedIn'}


class PublishingPage(Page):
    title = 'Social networks'
    about = 'Where the channel publishes. Connect each account once; nothing is published without your approval.'

    def build(self):
        box = QGroupBox(t('Platforms')); self.grid = QVBoxLayout(box); self.checks = {}
        for k, name in PLATFORM_NAMES.items():
            c = QCheckBox(name); self.checks[k] = c; self.grid.addWidget(c)
        self.via_app = QCheckBox(t('Publish YouTube and TikTok from the app, through the accounts connected below'))
        self.grid.addWidget(self.via_app)
        self.via_note = _muted(t('Off: the app prepares each video and you publish it in YouTube Studio and TikTok yourself. On: what you '
                                     'schedule in Episodes goes out at its time, even with the app closed (sent as private until each '
                                     'platform reviews your developer app). The other networks always publish from the app.'))
        self.grid.addWidget(self.via_note)
        from .simple import advanced_only
        advanced_only(self.via_app, self.via_note)  # the developer-app detail is for whoever set those apps up
        self.body.addWidget(box)
        save = QPushButton(t('Save')); save.clicked.connect(self.submit)
        self.body.addLayout(_row(save)); self.result = Result(); self.body.addWidget(self.result)
        from .accounts import AccountsBox
        self.accounts = QGroupBox(t('Accounts')); self.acc = QVBoxLayout(self.accounts); self.body.addWidget(self.accounts)
        box_ = AccountsBox(); box_.changed.connect(self.refresh); self.acc.addWidget(box_)
        self.queue = QGroupBox(t('Publishing queue')); self.q = QVBoxLayout(self.queue); self.body.addWidget(self.queue)
        pod = QGroupBox(t('Podcast (audio only)')); pf = QFormLayout(pod)
        self.p_title, self.p_author, self.p_base, self.p_cat = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        self.p_base.setPlaceholderText('https://...'); self.p_cat.setPlaceholderText('Technology')
        self.p_explicit = QCheckBox(t('Explicit content'))
        pf.addRow(t('Podcast name'), self.p_title); pf.addRow(t('Author'), self.p_author)
        pf.addRow(t('Address of the files'), self.p_base); pf.addRow(t('Category'), self.p_cat); pf.addRow('', self.p_explicit)
        pf.addRow('', _muted(t('Newsreel makes the audio of each finished episode, the covers and feed.xml in a folder. Upload that folder '
                               'to the address above (your site or storage); podcast apps read feed.xml from there.')))
        make_feed, open_feed = QPushButton(t('Make the feed')), QPushButton(t('Open the folder'))
        make_feed.clicked.connect(self.make_feed); open_feed.clicked.connect(self.open_feed)
        pf.addRow('', _row(make_feed, open_feed))
        self.feed_note = Result(); pf.addRow('', self.feed_note)
        self.body.addWidget(pod)
        self.refresh()

    def make_feed(self):
        from .. import outputs
        self.submit()
        self.feed_note.ok(t('Making the audio and the feed...'))

        def done(r):
            msg = t('{n} episodes in the feed.', n=r['episodes']) + (' ' + t(r['note']) if r.get('note') else '')
            (self.feed_note.bad if r.get('problems') else self.feed_note.ok)(msg + (' ' + '; '.join(r['problems'][:3]) if r.get('problems') else ''))
        in_background(outputs.feed, done=done, failed=self.feed_note.bad)

    def open_feed(self):
        from ..util import channel_dir
        d = channel_dir() / 'podcast'; d.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

    def refresh(self):
        plats = cfg('platforms') or {}
        from .. import oauth
        try:
            st = oauth.state()
        except Exception:  # noqa: BLE001 - the page shows what it can
            st = {}
        for k, c in self.checks.items():
            ready = k not in st or st[k]['connected']
            c.setEnabled(ready)
            c.setChecked(ready and bool((plats.get(k) or {}).get('enabled')))
            c.setToolTip('' if ready else t('Connect the account first, in Accounts below.'))
            c.setText(PLATFORM_NAMES[k] + ('' if ready else '  ·  ' + t('connect the account first')))
        pc = cfg('podcast') or {}
        self.p_title.setText(pc.get('title') or ''); self.p_author.setText(pc.get('author') or ''); self.p_base.setText(pc.get('base_url') or '')
        self.p_cat.setText(pc.get('category') or ''); self.p_explicit.setChecked(bool(pc.get('explicit')))
        learn = {k: _data(v) for k, v in appcore.learning().items()}
        self.via_app.setChecked(any((plats.get(k) or {}).get('enabled') and (plats.get(k) or {}).get('publish_via') == 'api'
                                    for k in ('youtube', 'tiktok')))
        for lay in (self.q,):
            while lay.count():
                w = lay.takeAt(0).widget()
                if w:
                    w.deleteLater()
        q = learn.get('queue') or {}
        counts = q.get('counts') if isinstance(q, dict) else None
        self.q.addWidget(QLabel(', '.join(f'{k}: {v}' for k, v in (counts or {}).items()) or t('The queue is empty.')))
        for j in (q.get('attention') or []) if isinstance(q, dict) else []:
            self.q.addWidget(QLabel(f"! {j.get('platform')} · {j.get('unit')} · {j.get('state')} · {j.get('last_error') or ''}"))
        from .. import pubqueue
        try:
            waiting = [j for j in pubqueue.load()['jobs'] if j['state'] in ('PENDING', 'RETRY')]
        except (OSError, ValueError, KeyError):
            waiting = []
        for j in sorted(waiting, key=lambda j: j['not_before']):
            from datetime import datetime
            from zoneinfo import ZoneInfo
            when = datetime.fromisoformat(j['not_before']).astimezone(ZoneInfo(cfg('channel.timezone') or 'UTC')).strftime('%d/%m %H:%M')
            stop = QPushButton(t('Cancel')); stop.setProperty('flat', True)
            stop.clicked.connect(lambda _c=False, jid=j['id']: (pubqueue.cancel(jid), self.refresh()))
            line = QWidget(); line.setLayout(_row(QLabel(f"{when} · {PLATFORM_NAMES.get(j['platform'], j['platform'])} · {j['unit']}"), stop))
            self.q.addWidget(line)
        self.result.clear_msg()

    def submit(self):
        via = 'api' if self.via_app.isChecked() else 'browser'
        self.result.show_save(cm.save({'platforms': {k: {'enabled': c.isChecked(), **({'publish_via': via} if k in ('youtube', 'tiktok') else {})}
                                                     for k, c in self.checks.items()},
                                       'podcast': {'title': self.p_title.text().strip(), 'author': self.p_author.text().strip(),
                                                   'base_url': self.p_base.text().strip(), 'category': self.p_cat.text().strip(),
                                                   'explicit': self.p_explicit.isChecked()}}))


# ------------------------------------------------------------------ Learning
class LearningPage(Page):
    title = 'Learning'
    about = 'What the channel measures and tests: metric readings due, experiments and the reference set.'

    def build(self):
        self.text = QLabel(); self.text.setWordWrap(True); self.text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.body.addWidget(self.text)
        from .common import EmptyState
        self.empty = EmptyState('learning', 'Nothing to learn from yet',
                                'Once an episode is published, its numbers are read here and each edition tries one improvement.',
                                'See the episodes', lambda: self.window().go('episodes') if hasattr(self.window(), 'go') else None)
        self.body.addWidget(self.empty)
        self.refresh()

    def refresh(self):
        learn = {k: _data(v) for k, v in appcore.learning().items()}
        parts = []; filled = 0
        for key, label in (('metrics_due', 'Metric readings due'), ('experiments', 'Experiments'), ('golden', 'Reference set'),
                           ('thumbnails_pending', 'Thumbnails waiting for a result')):
            v = learn.get(key)
            if isinstance(v, dict):
                v = next((x for x in v.values() if isinstance(x, list)), v)
            filled += bool(v)
            if not v:
                body = f'<p style="opacity:.6">{t("Nothing yet.")}</p>'
            elif isinstance(v, list):
                body = '<ul>' + ''.join(f'<li>{_esc(_line(x))}</li>' for x in v[:30]) + '</ul>'
            else:
                body = f'<p>{_esc(_line(v))}</p>'
            parts.append(f'<h3>{t(label)}</h3>{body}')
        self.text.setText(''.join(parts))
        self.text.setVisible(bool(filled)); self.empty.setVisible(not filled)


def _data(v):
    """appcore.section() wraps each part as {'ok', 'data'} (or {'ok': False, 'error'})."""
    if isinstance(v, dict) and 'ok' in v and ('data' in v or 'error' in v):
        return v.get('data') if v.get('ok') else {'error': v.get('error')}
    return v


def _line(x) -> str:
    if isinstance(x, dict):
        return ' · '.join(f'{v}' for k, v in x.items() if v not in (None, '', [], {}))
    return str(x)


def _esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


# ------------------------------------------------------------------ Backups
class BackupsPage(Page):
    title = 'Backups'
    about = 'Every save keeps the previous configuration. Restoring one also keeps the current one first.'

    def build(self):
        self.list = QListWidget(); self.list.setMinimumHeight(320); self.body.addWidget(self.list, 1)
        from .common import EmptyState
        self.empty = EmptyState('backups', 'No backup yet', 'Each time a setting is saved, the one before it is kept here, ready to restore.')
        self.body.addWidget(self.empty)
        b = QPushButton(t('Restore the selected')); b.clicked.connect(self.restore)
        o = QPushButton(t('Open the folder')); o.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(cm.backups_dir()))))
        self.body.addLayout(_row(b, o)); self.result = Result(); self.body.addWidget(self.result)
        self.refresh()

    def refresh(self):
        self.list.clear()
        for name in cm.backups():
            stamp = name.removeprefix('channel-').removesuffix('.json')
            it = QListWidgetItem(_pretty_stamp(stamp)); it.setData(Qt.UserRole, name); self.list.addItem(it)
        self.empty.setVisible(not self.list.count()); self.list.setVisible(bool(self.list.count()))

    def restore(self):
        it = self.list.currentItem()
        name = it.data(Qt.UserRole) if it else None
        if not name:
            return
        if QMessageBox.question(self, t('Backups'), t('Restore the configuration from {when}?', when=it.text())) != QMessageBox.Yes:
            return
        try:
            r = cm.restore(name)
        except SystemExit as e:
            r = {'ok': False, 'errors': [str(e)]}
        self.result.show_save(r); self.refresh()


def _pretty_stamp(s: str) -> str:
    import re
    m = re.match(r'(\d{4})(\d{2})(\d{2})[-T]?(\d{2})(\d{2})(\d{2})?(.*)', s)
    return f'{m[3]}/{m[2]}/{m[1]} {m[4]}:{m[5]}' + (f'  {m[7].strip("-_ ")}' if m and m[7].strip('-_ ') else '') if m else s
