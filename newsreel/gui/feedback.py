"""Feedback: the open issues of newsreel and a form to open a new one, inside the app."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPlainTextEdit, QPushButton, QSplitter, QTabWidget, QTextBrowser, QVBoxLayout,
                               QWidget)

from .. import feedback as fb
from .common import Result, in_background, t


class FeedbackDialog(QDialog):
    def __init__(self, parent=None, tab: int = 0):
        super().__init__(parent)
        from . import theme
        self.setWindowTitle(t('Feedback')); self.resize(900, 620)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(t('Tell us what does not work or what would make newsreel better. Each message becomes an issue '
                               'in the public newsreel project, where anyone can follow the answer.')))
        self.tabs = QTabWidget(); lay.addWidget(self.tabs, 1)

        # ---- issues
        iw = QWidget(); il = QVBoxLayout(iw)
        top = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText(t('Search the issues...')); self.search.setClearButtonEnabled(True)
        self.search.addAction(theme.icon('search'), QLineEdit.LeadingPosition)
        self.state = QComboBox(); self.state.addItem(t('Open issues'), 'open'); self.state.addItem(t('Closed issues'), 'closed')
        again = QPushButton(t('Read again')); again.setIcon(theme.icon('refresh'))
        top.addWidget(self.search, 1); top.addWidget(self.state); top.addWidget(again); il.addLayout(top)
        split = QSplitter(Qt.Horizontal)
        self.list = QListWidget(); self.view = QTextBrowser(); self.view.setOpenExternalLinks(False)
        split.addWidget(self.list); split.addWidget(self.view); split.setSizes([340, 520]); il.addWidget(split, 1)
        self.status = QLabel(); self.status.setProperty('muted', True); il.addWidget(self.status)
        self.tabs.addTab(iw, theme.icon('list'), t('Issues'))
        self.search.textChanged.connect(self.filter); self.state.currentIndexChanged.connect(self.load)
        again.clicked.connect(self.load); self.list.currentItemChanged.connect(self.show_issue)

        # ---- new
        nw = QWidget(); nl = QVBoxLayout(nw); form = QFormLayout()
        self.kind = QComboBox()
        for k, (label, _l) in fb.KINDS.items():
            self.kind.addItem(t(label), k)
        self.title = QLineEdit(); self.title.setPlaceholderText(t('In one line: what happened or what you would like'))
        self.text = QPlainTextEdit(); self.text.setPlaceholderText(t('What you did, what you expected and what happened. For an idea: '
                                                                     'what it would solve for you.'))
        self.with_details = QCheckBox(t('Include the app version and the system ({d})', d=fb.details())); self.with_details.setChecked(True)
        self.tok = QLineEdit(); self.tok.setEchoMode(QLineEdit.Password)
        self.tok.setPlaceholderText(t('Your GitHub token (kept in the system keychain)'))
        self.keep = QCheckBox(t('Remember the token on this computer')); self.keep.setChecked(True)
        form.addRow(t('Kind'), self.kind); form.addRow(t('Title'), self.title); form.addRow(t('Description'), self.text)
        form.addRow('', self.with_details); form.addRow(t('GitHub token'), self.tok); form.addRow('', self.keep)
        how = QLabel(t('Opening an issue needs a GitHub account. Make a fine-grained token with "Issues: read and write" on '
                       'public repositories (github.com › Settings › Developer settings › Personal access tokens) and paste it '
                       'above once. Reading the issues needs nothing.'))
        how.setWordWrap(True); how.setProperty('muted', True); form.addRow('', how)
        nl.addLayout(form)
        row = QHBoxLayout(); self.send_b = QPushButton(t('Send')); self.send_b.setDefault(True)
        self.send_b.setIcon(theme.icon('publishing', '#ffffff')); self.send_b.setProperty('primary', True)
        row.addWidget(self.send_b); row.addStretch(1); nl.addLayout(row)
        self.result = Result(); nl.addWidget(self.result)
        self.tabs.addTab(nw, theme.icon('add'), t('New issue'))
        self.send_b.clicked.connect(self.send)
        saved = fb.token()
        if saved:
            self.tok.setText(saved)

        self.rows = []
        self.tabs.setCurrentIndex(tab)
        self.load()

    # ------------------------------------------------------------ issues
    def load(self):
        self.status.setText(t('Reading the issues...')); self.list.clear()

        def done(rows):
            self.rows = rows; self.filter()
            self.status.setText(t('{n} issues', n=len(rows)))

        def failed(err):
            self.status.setText(t('Could not read the issues (no internet?).'))
        in_background(fb.issues, self.state.currentData(), done=done, failed=failed)

    def filter(self):
        from .palette import matches
        q = self.search.text(); self.list.clear()
        for r in self.rows:
            if q.strip() and not matches(q, f"{r['title']} {' '.join(r['labels'])} #{r['number']}"):
                continue
            tags = f"  [{', '.join(r['labels'])}]" if r['labels'] else ''
            it = QListWidgetItem(f"#{r['number']}  {r['title']}{tags}\n{r['updated']} · {t('{n} comments', n=r['comments'])}")
            it.setData(Qt.UserRole, r); self.list.addItem(it)

    def show_issue(self, cur, _prev=None):
        r = cur.data(Qt.UserRole) if cur else None
        if not r:
            self.view.clear(); return
        head = f"## #{r['number']} {r['title']}\n\n*{r['user']} · {r['updated']}*\n\n"
        self.view.setMarkdown(head + (r['body'] or ''))
        if r['comments']:
            def done(cs):
                if self.list.currentItem() is cur:
                    more = ''.join(f"\n\n---\n**{c['user']}** · {c['at']}\n\n{c['body']}" for c in cs)
                    self.view.setMarkdown(head + (r['body'] or '') + more)
            in_background(fb.comments, r['number'], done=done)

    # ------------------------------------------------------------ new
    def send(self):
        title, text, tok = self.title.text(), self.text.toPlainText(), self.tok.text().strip()
        if not title.strip() or not text.strip():
            self.result.bad(t('Write a title and a description.')); return
        if not tok:
            self.result.bad(t('Paste your GitHub token to open the issue.')); self.tok.setFocus(); return
        self.send_b.setEnabled(False); self.result.ok(t('Sending...'))

        def done(r):
            self.send_b.setEnabled(True)
            if r.get('ok'):
                fb.save_token(tok if self.keep.isChecked() else None)
                self.result.ok(t('Sent as issue #{n}. Thank you!', n=r['number']))
                self.title.clear(); self.text.clear(); self.tabs.setCurrentIndex(0); self.load()
            elif r.get('code') in (401, 403):
                self.result.bad(t('GitHub did not accept the token (it may have expired or lack "Issues: read and write").'))
            else:
                self.result.bad(t('Could not send: {e}', e=r.get('error') or r.get('code')))
        in_background(fb.send, self.kind.currentData(), title, text, tok, self.with_details.isChecked(), done=done,
                      failed=lambda e: (self.send_b.setEnabled(True), self.result.bad(str(e))))
