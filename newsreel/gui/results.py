"""Results (#10, #15) and the publishing calendar (#13)."""
from __future__ import annotations

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QBrush, QColor, QTextCharFormat
from PySide6.QtWidgets import (QAbstractItemView, QCalendarWidget, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel, QListWidget, QListWidgetItem, QPushButton, QSpinBox,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from .common import Page, Result, in_background, t


def _n(v, pct=False):
    if v is None:
        return '—'
    if pct:
        return f'{v:.1f}%'.replace('.', ',') if appcore_lang_pt() else f'{v:.1f}%'
    return f'{int(v):,}'.replace(',', '.') if appcore_lang_pt() else f'{int(v):,}'


def appcore_lang_pt() -> bool:
    from .. import appcore
    return str(appcore._LANG.get() or '').startswith('pt')


def _dur(s) -> str:
    if not s:
        return '—'
    s = int(s)
    return f'{s // 3600}h{(s % 3600) // 60:02d}' if s >= 3600 else f'{s // 60}min'


class ResultsPage(Page):
    title = 'Results'
    about = 'How each episode did, what it cost and how long it took, and what to test next.'
    max_width = 1400

    def build(self):
        self.next = QGroupBox(t('What to test next')); self.next_l = QVBoxLayout(self.next); self.body.addWidget(self.next)
        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels([t('Date'), t('Episode'), t('Views'), t('Impressions'), t('Click rate'),
                                              t('Watched'), t('Shorts (YouTube / TikTok)'), t('Cost'), t('Production time')])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers); self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.verticalHeader().setVisible(False)
        h = self.table.horizontalHeader(); h.setSectionResizeMode(QHeaderView.ResizeToContents); h.setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setMinimumHeight(360); self.table.setMinimumWidth(300)
        self.body.addWidget(self.table, 1)
        add, again = QPushButton(t('Add numbers...')), QPushButton(t('Read again'))
        add.clicked.connect(self.add_numbers); again.clicked.connect(self.read_again); self.again = again
        row = QHBoxLayout(); row.addWidget(add); row.addWidget(again); row.addStretch(1); self.body.addLayout(row)
        self.note = Result(); self.body.addWidget(self.note)
        self.body.addWidget(QLabel(t('Cost is the price list of the model calls (a local model costs nothing). Time is working time; '
                                     'the wait for your review is not counted.')))
        self.rows = []

    def refresh(self, said=False):
        from .. import results
        self.said = said
        in_background(lambda: (lambda r: (r, results.next_tests(r)))(results.rows()), done=self.show, failed=self._failed)

    def read_again(self):
        """Reads the numbers saved on this computer again and says what it found (the button gave no sign before)."""
        self.again.setEnabled(False); self.again.setText(t('Reading...'))
        self.refresh(said=True)

    def _failed(self, err):
        self.again.setEnabled(True); self.again.setText(t('Read again')); self.note.bad(str(err))

    def _say(self, rows):
        from datetime import datetime
        self.again.setEnabled(True); self.again.setText(t('Read again'))
        at = datetime.now().strftime('%H:%M')
        published = [r for r in rows if r.get('video_id')]
        with_numbers = [r for r in published if (r.get('youtube') or {}).get('views') is not None]
        if not rows:
            self.note.bad(t('Read at {at}: no episode yet. The numbers show up here after an episode is published.', at=at))
        elif not published:
            self.note.bad(t('Read at {at}: {n} episodes, none published yet, so there are no numbers to read. '
                            'Publish one from Episodes > Publish.', at=at, n=len(rows)))
        elif not with_numbers:
            self.note.bad(t('Read at {at}: {n} published, still without numbers. They come in 48 hours, 7 and 28 days after '
                            'it goes out, or type them with Add numbers.', at=at, n=len(published)))
        else:
            self.note.ok(t('Read at {at}: {n} episodes, {k} with numbers.', at=at, n=len(rows), k=len(with_numbers)))

    def show(self, got):
        rows, tests = got; self.rows = rows
        while self.next_l.count():
            w = self.next_l.takeAt(0).widget()
            if w:
                w.deleteLater()
        for x in tests:
            lab = QLabel(f"<b>{t(x['title'])}</b><br>{t(x['why'], **x['kw'])}"); lab.setWordWrap(True); self.next_l.addWidget(lab)
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            y = r.get('youtube') or {}
            sv = sum((s.get('youtube') or {}).get('views') or 0 for s in r['shorts'])
            tv = sum((s.get('tiktok') or {}).get('views') or 0 for s in r['shorts'])
            c = r['cost']
            cells = [r['date'], r['title'], _n(y.get('views')), _n(y.get('impressions')), _n(y.get('impressions_ctr'), True),
                     _n(y.get('average_view_percentage'), True),
                     f"{_n(sv)} / {_n(tv)}" if r['shorts'] else '—',
                     f"US$ {c['usd']:.2f}".replace('.', ',') if c['calls'] else '—', _dur(c['work_seconds'])]
            for j, v in enumerate(cells):
                it = QTableWidgetItem(str(v))
                if j >= 2:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(i, j, it)
        if getattr(self, 'said', False):
            self.said = False; self._say(rows)
        else:
            self.note.clear_msg()

    def add_numbers(self):
        rows = [r for r in self.rows if r.get('video_id')]
        if not rows:
            self.note.bad(t('No episode has a YouTube video yet: the numbers go with the video.')); return
        d = NumbersDialog(rows, self)
        if d.exec():
            self.refresh()


class NumbersDialog(QDialog):
    """Numbers typed from YouTube Studio for one episode (impressions and click rate are not in the free API)."""

    def __init__(self, rows, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t('Add numbers...')); self.rows = rows
        f = QFormLayout(self)
        self.ep = QComboBox()
        for r in rows:
            self.ep.addItem(f"{r['date']} · {r['title']}", r['video_id'])
        f.addRow(t('Episode'), self.ep)
        self.views, self.impr = QSpinBox(), QSpinBox()
        for s in (self.views, self.impr):
            s.setRange(0, 100_000_000); s.setGroupSeparatorShown(True)
        self.ctr, self.pct = QDoubleSpinBox(), QDoubleSpinBox()
        for s in (self.ctr, self.pct):
            s.setRange(0, 100); s.setDecimals(1); s.setSuffix(' %')
        self.avg = QSpinBox(); self.avg.setRange(0, 36000); self.avg.setSuffix(' s')
        f.addRow(t('Views'), self.views); f.addRow(t('Impressions'), self.impr); f.addRow(t('Click rate'), self.ctr)
        f.addRow(t('Average share watched'), self.pct); f.addRow(t('Average view duration'), self.avg)
        f.addRow(QLabel(t('Leave at 0 what you do not have. Each window (first 48 hours, 7 days, 28 days) takes each number once.')))
        self.result = Result(); f.addRow(self.result)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel); bb.accepted.connect(self.save); bb.rejected.connect(self.reject)
        f.addRow(bb)

    def save(self):
        from .. import metrics
        nums = {k: v for k, v in (('views', self.views.value()), ('impressions', self.impr.value()),
                                  ('impressions_ctr', self.ctr.value()), ('average_view_percentage', self.pct.value()),
                                  ('average_view_duration_s', self.avg.value())) if v}
        if not nums:
            self.result.bad(t('Type at least one number.')); return
        try:
            metrics.manual('youtube', self.ep.currentData(), nums)
        except SystemExit as e:
            self.result.bad(str(e)); return
        self.accept()


COLORS = {'published': '#3FB37F', 'scheduled': '#4C8DFF', 'made': '#B07CFF', 'planned': '#E0A030', 'series': None}
LABELS = {'published': 'Published', 'scheduled': 'Scheduled', 'made': 'Made, not scheduled', 'planned': 'Planned topic',
          'series': 'Series of the day'}


class CalendarPage(Page):
    title = 'Calendar'
    about = 'What went out, what is scheduled and what is planned, day by day.'
    max_width = 1300

    def build(self):
        row = QHBoxLayout()
        self.cal = QCalendarWidget(); self.cal.setGridVisible(True); self.cal.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader); self.cal.setMinimumWidth(400); self.cal.setMinimumHeight(420)
        self.cal.selectionChanged.connect(self.show_day); self.cal.currentPageChanged.connect(lambda *_: self.refresh())
        row.addWidget(self.cal, 3)
        right = QVBoxLayout(); self.day_title = QLabel(); f = self.day_title.font(); f.setBold(True); self.day_title.setFont(f)
        self.day_list = QListWidget(); right.addWidget(self.day_title); right.addWidget(self.day_list, 1)
        legend = ' &nbsp; '.join(f'<span style="color:{c}">■</span> {t(LABELS[k])}' for k, c in COLORS.items() if c)
        lab = QLabel(legend); lab.setWordWrap(True); right.addWidget(lab)
        row.addLayout(right, 2)
        self.body.addLayout(row, 1)
        self.data = {}

    def refresh(self):
        from datetime import date
        from .. import results
        y, m = self.cal.yearShown(), self.cal.monthShown()
        start = date(y, m, 1)
        in_background(results.calendar, start, 42, done=self.paint)

    def paint(self, data):
        self.cal.setDateTextFormat(QDate(), QTextCharFormat())
        self.data = data
        rank = ('published', 'scheduled', 'made', 'planned', 'series')
        for day, items in data.items():
            kind = min((x['kind'] for x in items), key=rank.index)
            fmt = QTextCharFormat(); fmt.setFontWeight(700)
            if COLORS.get(kind):
                fmt.setForeground(QBrush(QColor(COLORS[kind])))
            else:
                fmt.setFontItalic(True)
            self.cal.setDateTextFormat(QDate.fromString(day, 'yyyy-MM-dd'), fmt)
        self.show_day()

    def show_day(self):
        d = self.cal.selectedDate()
        from PySide6.QtCore import QLocale
        from .. import appcore
        self.day_title.setText(QLocale(str(appcore._LANG.get() or 'en-US').replace('-', '_')).toString(d, 'dddd, d MMMM yyyy'))
        self.day_list.clear()
        for x in self.data.get(d.toString('yyyy-MM-dd'), []):
            label = t(LABELS[x['kind']]) + (f" {x['time']}" if x.get('time') else '')
            it = QListWidgetItem(f"{label} · {x['title']}")
            if COLORS.get(x['kind']):
                it.setForeground(QBrush(QColor(COLORS[x['kind']])))
            self.day_list.addItem(it)
        if not self.day_list.count():
            self.day_list.addItem(t('Nothing on this day.'))
