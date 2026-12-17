"""Ctrl+K: find any screen, setting, episode or topic by typing part of its name, and go straight to it."""
from __future__ import annotations

import unicodedata

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QDialog, QFormLayout, QGroupBox, QLabel, QLineEdit, QListWidget, QListWidgetItem, QTabWidget,
                               QVBoxLayout)

from .. import appcore
from .common import t


def fold(s: str) -> str:
    """Lower case without accents, so "agendamento" finds "Agendamento" and "producao" finds "Produção"."""
    return ''.join(c for c in unicodedata.normalize('NFKD', s or '').lower() if not unicodedata.combining(c))


def matches(query: str, text: str) -> int:
    """0 = no; higher is better: every word of the query is in the text, the start of a word counts more."""
    q, txt = fold(query).split(), fold(text)
    if not q:
        return 1
    score = 0
    for w in q:
        i = txt.find(w)
        if i < 0:
            return 0
        score += 3 if i == 0 else (2 if txt[i - 1] in ' ·(-/' else 1)
    return score


def entries(window) -> list[dict]:
    """Everything the palette can open: screens, groups and fields of each screen, episodes and topics."""
    out = []
    labels = {}
    for _group, items in window.GROUPS:
        for key, label in items:
            labels[key] = t(label)
            out.append({'kind': 'screen', 'text': t(label), 'key': key})
    for key, page in window.pages.items():
        for box in page.findChildren(QGroupBox):
            if box.title():
                out.append({'kind': 'setting', 'text': f"{box.title()} · {labels.get(key, key)}", 'key': key, 'widget': box})
            for form in box.findChildren(QFormLayout):
                for r in range(form.rowCount()):
                    lab = form.itemAt(r, QFormLayout.LabelRole)
                    field = form.itemAt(r, QFormLayout.FieldRole)
                    w = lab.widget() if lab else None
                    if isinstance(w, QLabel) and w.text().strip():
                        out.append({'kind': 'setting', 'text': f"{w.text()} · {box.title() or labels.get(key, key)}", 'key': key,
                                    'widget': (field.widget() if field and field.widget() else w)})
    try:
        for u in (appcore.section(appcore.units).get('data') or [])[:60]:
            out.append({'kind': 'episode', 'text': f"{u.get('title') or t('Untitled')} · {u.get('date') or ''}", 'key': 'episodes',
                        'unit': u['unit']})
    except Exception:  # noqa: BLE001 - the palette opens even when the episodes folder cannot be read
        pass
    try:
        from .. import topics
        for tp in topics.listing()['topics'][:60]:
            out.append({'kind': 'topic', 'text': tp.get('subject') or '', 'key': 'topics'})
    except Exception:  # noqa: BLE001
        pass
    return out


KIND_ICON = {'screen': None, 'setting': 'edit', 'episode': 'episodes', 'topic': 'topics'}
KIND_LABEL = {'screen': 'Screen', 'setting': 'Setting', 'episode': 'Episode', 'topic': 'Topic'}


class CommandPalette(QDialog):
    def __init__(self, window):
        super().__init__(window)
        from . import theme
        self.win = window
        self.setWindowTitle(t('Search newsreel')); self.setModal(True); self.resize(620, 440)
        lay = QVBoxLayout(self); lay.setContentsMargins(14, 14, 14, 14)
        self.q = QLineEdit(); self.q.setPlaceholderText(t('Type a screen, a setting, an episode or a topic...'))
        self.q.addAction(theme.icon('search'), QLineEdit.LeadingPosition); self.q.setClearButtonEnabled(True)
        self.list = QListWidget(); self.list.setIconSize(QSize(16, 16)); self.list.setUniformItemSizes(True)
        self.hint = QLabel(t('Enter opens · Esc closes')); self.hint.setProperty('muted', True)
        lay.addWidget(self.q); lay.addWidget(self.list, 1); lay.addWidget(self.hint)
        self.all = entries(window)
        self.q.textChanged.connect(self.fill); self.q.returnPressed.connect(self.open_current)
        self.list.itemActivated.connect(lambda _i: self.open_current())
        self.q.installEventFilter(self)
        self.fill('')

    def eventFilter(self, obj, e):
        from PySide6.QtCore import QEvent
        if obj is self.q and e.type() == QEvent.KeyPress and e.key() in (Qt.Key_Down, Qt.Key_Up):
            row = self.list.currentRow() + (1 if e.key() == Qt.Key_Down else -1)
            self.list.setCurrentRow(max(0, min(self.list.count() - 1, row))); return True
        return super().eventFilter(obj, e)

    def fill(self, text):
        from . import theme
        self.list.clear()
        scored = sorted(((matches(text, e['text']) + (2 if e['kind'] == 'screen' else 0), i, e) for i, e in enumerate(self.all)),
                        key=lambda x: (-x[0], x[1]))
        for s, _i, e in scored:
            if s <= (2 if e['kind'] == 'screen' and text.strip() else 0) and text.strip():
                continue
            it = QListWidgetItem(theme.icon(e['key'] if e['kind'] == 'screen' else KIND_ICON[e['kind']]),
                                 f"{e['text']}    —  {t(KIND_LABEL[e['kind']])}")
            it.setData(Qt.UserRole, e); self.list.addItem(it)
            if self.list.count() >= 40:
                break
        self.list.setCurrentRow(0)

    def open_current(self):
        it = self.list.currentItem()
        if not it:
            return
        e = it.data(Qt.UserRole)
        self.accept()
        self.win.go(e['key'])
        page = self.win.pages.get(e['key'])
        w = e.get('widget')
        if w is not None and page is not None:
            tab = w.parentWidget()
            while tab is not None and not isinstance(tab, QTabWidget):  # open the tab the field is on
                prev, tab = tab, tab.parentWidget()
            if isinstance(tab, QTabWidget):
                for i in range(tab.count()):
                    if tab.widget(i).isAncestorOf(w):
                        tab.setCurrentIndex(i)
            page.ensureWidgetVisible(w, 40, 80)
            w.setFocus(Qt.ShortcutFocusReason)
        if e['kind'] == 'episode' and hasattr(page, 'select_unit'):
            page.select_unit(e['unit'])
