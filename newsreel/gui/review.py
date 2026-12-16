"""Review of a script before the voice (#6 and #16 of the 16/12 plan): every turn, editable, with what the fact
check found for it; approve to go on with the voice, or render a quick preview first (#7)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout)

from .. import appcore
from ..util import ROOT, read, write
from .common import Result, in_background, t

VERDICT = {'supported': ('✓', 'With a source'), 'partial': ('≈', 'Partly in the source'), 'unsupported': ('✗', 'No source says it')}


class ReviewDialog(QDialog):
    def __init__(self, unit: str, parent=None):
        super().__init__(parent)
        self.unit = ROOT / unit  # an absolute path stays as it is
        self.setWindowTitle(t('Review the script'))
        self.resize(1180, 760)
        lay = QVBoxLayout(self)
        self.head = QLabel(); self.head.setWordWrap(True)
        f = self.head.font(); f.setBold(True); f.setPointSizeF(f.pointSizeF() * 1.15); self.head.setFont(f)
        lay.addWidget(self.head)
        self.sub = QLabel(); self.sub.setWordWrap(True); self.sub.setEnabled(False); lay.addWidget(self.sub)
        split = QSplitter(Qt.Vertical)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([t('Check'), t('On screen and in the captions'), t('What the voice says')])
        hh = self.table.horizontalHeader(); hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch); hh.setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setWordWrap(True); self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        split.addWidget(self.table)
        self.claims = QListWidget(); self.claims.setWordWrap(True)
        self.claims.itemClicked.connect(self.jump)
        split.addWidget(self.claims); split.setSizes([500, 200])
        lay.addWidget(split, 1)
        self.result = Result(); lay.addWidget(self.result)
        row = QHBoxLayout()
        self.save_b = QPushButton(t('Save the changes')); self.check_b = QPushButton(t('Check the facts again'))
        self.preview_b = QPushButton(t('Quick preview')); self.approve_b = QPushButton(t('Approve and make the video'))
        self.approve_b.setDefault(True)
        close = QPushButton(t('Close'))
        for b in (self.save_b, self.check_b, self.preview_b):
            row.addWidget(b)
        row.addStretch(1); row.addWidget(close); row.addWidget(self.approve_b)
        lay.addLayout(row)
        self.save_b.clicked.connect(self.save); self.check_b.clicked.connect(self.recheck)
        self.preview_b.clicked.connect(lambda: self.go_on(preview=True)); self.approve_b.clicked.connect(lambda: self.go_on())
        close.clicked.connect(self.reject)
        self.load()

    # ---- data
    def load(self):
        from .. import factcheck
        d = read(self.unit); self.turns = d.get('script_turns') or []
        fc = factcheck.load(self.unit) or {}
        self.fc = fc
        by_turn = {}
        for c in fc.get('claims') or []:
            by_turn.setdefault(c.get('turn'), []).append(c)
        self.head.setText(d.get('title') or t('Untitled'))
        if fc:
            self.sub.setText(t('{n} turns · {c} claims checked: {u} without a source, {p} only partly in it.', n=len(self.turns),
                               c=len(fc.get('claims') or []), u=fc.get('unsupported', 0), p=fc.get('partial', 0)))
        else:
            self.sub.setText(t('{n} turns · the facts were not checked yet.', n=len(self.turns)))
        self.table.setRowCount(len(self.turns))
        for i, x in enumerate(self.turns):
            cs = by_turn.get(i + 1, [])
            worst = 'unsupported' if any(c['verdict'] == 'unsupported' for c in cs) else 'partial' if any(c['verdict'] == 'partial' for c in cs) else ('supported' if cs else '')
            mark = QTableWidgetItem(VERDICT[worst][0] if worst else ''); mark.setFlags(Qt.ItemIsEnabled)
            mark.setTextAlignment(Qt.AlignCenter)
            if worst:
                mark.setToolTip(t(VERDICT[worst][1]))
                if worst != 'supported':
                    mark.setForeground(QBrush(QColor('#e5484d' if worst == 'unsupported' else '#f5a524')))
            self.table.setItem(i, 0, mark)
            self.table.setItem(i, 1, QTableWidgetItem(x.get('text') or ''))
            self.table.setItem(i, 2, QTableWidgetItem(x.get('voice_text') or x.get('text') or ''))
        self.claims.clear()
        for c in sorted(fc.get('claims') or [], key=lambda c: ('unsupported', 'partial', 'supported').index(c['verdict'])):
            m, label = VERDICT[c['verdict']]
            it = QListWidgetItem(f"{m} {t('Turn')} {c.get('turn')}: {c['claim']}" + (f"\n     {c['note']}" if c.get('note') else '')
                                 + (f"  [{c['source_id']}]" if c.get('source_id') else ''))
            it.setData(Qt.UserRole, c.get('turn')); it.setToolTip(t(label))
            self.claims.addItem(it)
        st = __import__('newsreel.make', fromlist=['state']).state(self.unit)
        self.approve_b.setEnabled(st['script']); self.preview_b.setEnabled(st['script'])

    def jump(self, it):
        n = it.data(Qt.UserRole)
        if n:
            self.table.selectRow(n - 1); self.table.scrollToItem(self.table.item(n - 1, 1))

    def save(self) -> bool:
        d = read(self.unit); changed = False
        for i, x in enumerate(d.get('script_turns') or []):
            text, voice = self.table.item(i, 1).text().strip(), self.table.item(i, 2).text().strip()
            if not text:
                self.result.bad(t('Turn {n} is empty.', n=i + 1)); return False
            if text != (x.get('text') or '') or voice != (x.get('voice_text') or x.get('text') or ''):
                x['text'], x['voice_text'] = text, voice or text; changed = True
        if changed:
            d['review'] = {**(d.get('review') or {}), 'edited': True, 'approved': False}
            write(self.unit, d)
            fc = self.unit.parent / 'script' / 'factcheck.json'
            if fc.exists():
                fc.unlink()  # the check was of the old text
            self.result.ok(t('Saved. Check the facts again before approving.'))
            self.load()
        else:
            self.result.ok(t('Nothing changed.'))
        return True

    def recheck(self):
        if not self.save():
            return
        from .. import factcheck, make
        self.check_b.setEnabled(False); self.check_b.setText(t('Checking...'))

        def done(_r):
            self.check_b.setEnabled(True); self.check_b.setText(t('Check the facts again')); self.load(); self.result.ok(t('Facts checked.'))

        def failed(msg):
            self.check_b.setEnabled(True); self.check_b.setText(t('Check the facts again')); self.result.bad(msg)
        in_background(lambda: factcheck.check(self.unit, make._local_spec()), done=done, failed=failed)

    def go_on(self, preview=False):
        if not self.save():
            return
        fc = self.fc or {}
        if not preview and fc.get('unsupported') and QMessageBox.question(
                self, t('Approve'), t('{n} claims have no source. Approve anyway?', n=fc['unsupported'])) != QMessageBox.Yes:
            return
        try:
            appcore.resume_production(self.unit, approve=not preview, preview=preview)
        except ValueError as e:
            self.result.bad(t('A production is already running. Wait for it to finish.') if 'already running' in str(e) else str(e))
            return
        self.accept()
