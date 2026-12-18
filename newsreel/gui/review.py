"""Review of a script before the voice (#6 and #16 of the 16/12 plan): every turn, editable, with what the fact
check found for it; approve to go on with the voice, or render a quick preview first (#7)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout,
                               QWidget)

from .. import appcore
from ..util import ROOT, read, write
from .common import Result, in_background, t

VERDICT = {'supported': ('✓', 'With a source'), 'partial': ('≈', 'Partly in the source'), 'unsupported': ('✗', 'No source says it'),
           'removed': ('−', 'No source said it: the AI took the sentence out')}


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
        split = QSplitter(Qt.Horizontal)  # the script on the left, its check and its sources beside it
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([t('Check'), t('On screen and in the captions'), t('What the voice says')])
        hh = self.table.horizontalHeader(); hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch); hh.setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setWordWrap(True); self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        split.addWidget(self.table)
        side = QSplitter(Qt.Vertical)
        cw = QWidget(); cl = QVBoxLayout(cw); cl.setContentsMargins(0, 0, 0, 0)
        self.claims_title = QLabel(); self.claims_title.setProperty('nr_bold', True)
        f2 = self.claims_title.font(); f2.setBold(True); self.claims_title.setFont(f2)
        self.claims = QListWidget(); self.claims.setWordWrap(True)
        self.claims.itemClicked.connect(self.jump)
        cl.addWidget(self.claims_title); cl.addWidget(self.claims, 1)
        sw = QWidget(); sl = QVBoxLayout(sw); sl.setContentsMargins(0, 0, 0, 0)
        st = QLabel(t('Sources')); st.setFont(f2)
        self.sources = QListWidget(); self.sources.setWordWrap(True)
        self.source_text = QTextBrowser(); self.source_text.setOpenLinks(False)
        self.sources.currentItemChanged.connect(self.show_source)
        sl.addWidget(st); sl.addWidget(self.sources, 1); sl.addWidget(self.source_text, 2)
        side.addWidget(cw); side.addWidget(sw); side.setSizes([300, 420])
        split.addWidget(side); split.setSizes([720, 440])
        self.table.itemSelectionChanged.connect(self.focus_turn)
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
            fixes = [x for x in fc.get('fixes') or [] if x.get('action')]
            if fixes:
                self.sub.setText(self.sub.text() + '\n' + t('The AI fixed {k} passages so they say only what the sources say: '
                                                             '{r} rewritten, {g} taken out. They are listed under Fact check.',
                                                             k=len(fixes), r=sum(x['action'] == 'rewritten' for x in fixes),
                                                             g=sum(x['action'] != 'rewritten' for x in fixes)))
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
        self.src = {x['id']: x for x in d.get('sources') or [] if x.get('id')}
        self.story_src = {x.get('id'): x.get('source_ids') or [] for x in d.get('stories') or []}
        self.fill_claims(None); self.fill_sources(None)
        st = __import__('newsreel.make', fromlist=['state']).state(self.unit)
        self.approve_b.setEnabled(st['script']); self.preview_b.setEnabled(st['script'])

    def turn_sources(self, n):
        x = self.turns[n - 1] if n and 0 < n <= len(self.turns) else {}
        ids = list(x.get('source_ids') or self.story_src.get(x.get('story_id')) or [])
        ids += [c['source_id'] for c in self.fc.get('claims') or [] if c.get('turn') == n and c.get('source_id') and c['source_id'] not in ids]
        return ids

    def fill_claims(self, n):
        self.claims.clear()
        claims = [c for c in self.fc.get('claims') or [] if n is None or c.get('turn') == n]
        self.claims_title.setText(t('Fact check of turn {n}', n=n) if n else t('Fact check'))
        for c in sorted(claims, key=lambda c: ('unsupported', 'removed', 'partial', 'supported').index(c['verdict']) if c['verdict'] in VERDICT else 9):
            m, label = VERDICT[c['verdict']]
            src = self.src.get(c.get('source_id') or '', {})
            it = QListWidgetItem(f"{m} {t('Turn')} {c.get('turn')}: {c['claim']}" + (f"\n     {c['note']}" if c.get('note') else '')
                                 + (f"\n     {t('Source')}: {src.get('publisher') or c['source_id']}" if c.get('source_id') else ''))
            it.setData(Qt.UserRole, c.get('turn')); it.setData(Qt.UserRole + 1, c.get('source_id')); it.setToolTip(t(label))
            if c['verdict'] != 'supported':
                it.setForeground(QBrush(QColor('#e5484d' if c['verdict'] == 'unsupported' else '#f5a524')))
            self.claims.addItem(it)
        if n is None:
            for x in self.fc.get('fixes') or []:
                if not x.get('action'):
                    continue
                head = t('Rewritten by the AI') if x['action'] == 'rewritten' else t('Taken out by the AI')
                it = QListWidgetItem(f"✎ {head}: {'; '.join(x.get('claims') or [])}\n     {t('Before')}: {x.get('before', '')}"
                                     + (f"\n     {t('After')}: {x['after']}" if x.get('after') else ''))
                it.setForeground(QBrush(QColor('#4f7cff'))); self.claims.addItem(it)
        if not claims:
            self.claims.addItem(t('Nothing checked here yet.') if self.fc else t('The facts were not checked yet.'))

    def fill_sources(self, n):
        used = self.turn_sources(n) if n else []
        order = used + [i for i in self.src if i not in used]
        self.sources.clear()
        for i in order:
            x = self.src[i]
            it = QListWidgetItem(('● ' if i in used else '') + f"{x.get('publisher') or ''} · {x.get('title') or i}")
            it.setData(Qt.UserRole, i)
            if used and i not in used:
                it.setForeground(self.palette().color(self.palette().ColorRole.PlaceholderText))
            self.sources.addItem(it)
        if order:
            self.sources.setCurrentRow(0)
        else:
            self.source_text.setPlainText(t('This edition has no sources listed.'))

    def show_source(self, cur, _prev=None):
        sid = cur.data(Qt.UserRole) if cur else None
        x = self.src.get(sid)
        if not x:
            return
        full = self.unit.parent / 'research' / f'{sid}.txt'
        text = full.read_text(encoding='utf-8', errors='replace')[:4000] if full.exists() else (x.get('excerpt') or '')
        when = x.get('published_at') or x.get('undated_reason') or ''
        self.source_text.setMarkdown(f"**{x.get('title') or sid}**\n\n{x.get('publisher') or ''} · {when}\n\n`{x.get('url') or ''}`\n\n---\n\n"
                                     + (text or t('No excerpt was saved for this source.')))

    def focus_turn(self):
        rows = {i.row() for i in self.table.selectedIndexes()}
        n = min(rows) + 1 if rows else None
        self.fill_claims(n); self.fill_sources(n)

    def jump(self, it):
        n, sid = it.data(Qt.UserRole), it.data(Qt.UserRole + 1)
        if n and self.claims_title.text() == t('Fact check'):  # from the list of all claims: go to its turn
            self.table.selectRow(n - 1); self.table.scrollToItem(self.table.item(n - 1, 1))
        if sid:
            for i in range(self.sources.count()):
                if self.sources.item(i).data(Qt.UserRole) == sid:
                    self.sources.setCurrentRow(i)

    def save(self) -> bool:
        d = read(self.unit); changed = False
        for i, x in enumerate(d.get('script_turns') or []):
            text, voice = self.table.item(i, 1).text().strip(), self.table.item(i, 2).text().strip()
            if not text:
                self.result.bad(t('Turn {n} is empty.', n=i + 1)); return False
            if text != (x.get('text') or '') or voice != (x.get('voice_text') or x.get('text') or ''):
                x['text'], x['voice_text'] = text, voice or text; x['edited'] = True; changed = True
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
        in_background(lambda: factcheck.check(self.unit, make._spec('factcheck')), done=done, failed=failed)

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
