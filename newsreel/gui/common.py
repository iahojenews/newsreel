"""Small pieces every screen of the native app uses: translation, the result line under a form, a scrolling page
and a background call that reports back on the UI thread."""
from __future__ import annotations

import contextvars
import traceback

from PySide6.QtCore import QObject, QPoint, QRect, QRunnable, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QLayout, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from .. import appcore


def t(text: str, **kw) -> str:
    return appcore.t(text, **kw)


class Result(QLabel):
    """The line under a form: what was saved, or what is wrong, in plain words."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWordWrap(True)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.hide()

    def show_save(self, r: dict, ok_msg: str = 'Saved'):
        if r.get('ok'):
            self.ok(t(ok_msg))
        else:
            self.bad('\n'.join(str(e) for e in (r.get('errors') or [t('Could not save.')])))

    def ok(self, text: str):
        from . import forms
        self.setStyleSheet('color: palette(link);')
        self.setText('✓ ' + text); self.show()
        forms.toast(self, text)
        shown = self.text()
        QTimer.singleShot(6000, lambda: self.clear_msg() if self.text() == shown else None)  # notices go away by themselves

    def bad(self, text: str):
        from . import forms
        what, todo = forms.explain(str(text))
        self.setStyleSheet('color: #E5534B;')
        self.setText(what + ('\n' + t('What to do: {x}', x=todo) if todo else ''))
        self.setToolTip(str(text) if todo else '')  # the technical message stays one hover away
        self.show()
        forms.mark_refused(self)

    def clear_msg(self):
        self.setText(''); self.hide()


def apply_style(app):
    """The look of the whole app: cards for groups, the accent color, text size and muted text (see theme)."""
    from . import theme
    theme.apply(app)


class FlowLayout(QLayout):
    """Buttons side by side while they fit, then on the next line: a row of actions never widens the screen."""

    def __init__(self, parent=None, spacing=8):
        super().__init__(parent); self._items = []; self._sp = spacing; self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientations(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._do(QRect(0, 0, w, 0), True)

    def setGeometry(self, r):
        super().setGeometry(r); self._do(r, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for it in self._items:
            size = size.expandedTo(it.minimumSize())
        return size

    def _do(self, r, test):
        x, y, line = r.x(), r.y(), 0
        for it in self._items:
            if it.widget() is not None and it.widget().isHidden():
                continue
            hint = it.sizeHint()
            if x > r.x() and x + hint.width() > r.right() + 1:
                x, y, line = r.x(), y + line + self._sp, 0
            if not test:
                it.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._sp; line = max(line, hint.height())
        return y + line - r.y()


def reflow(lay, limit=520):
    """A row of buttons wider than `limit` becomes a FlowLayout in place."""
    from PySide6.QtWidgets import QAbstractButton
    widgets = [lay.itemAt(i).widget() for i in range(lay.count())]
    if not widgets or lay.minimumSize().width() <= limit:
        return
    buttons = [w for w in widgets if w is not None]
    if not buttons or not all(isinstance(w, (QAbstractButton, QLabel)) for w in buttons):
        return
    host = QWidget(); flow = FlowLayout(host)
    while lay.count():
        it = lay.takeAt(0)
        if it.widget() is not None:
            flow.addWidget(it.widget())
    host.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
    lay.addWidget(host, 1)


class _Toggle(QLabel):
    def __init__(self, text, box):
        super().__init__(text); self.box = box; self.setWordWrap(True); self.setCursor(Qt.PointingHandCursor)
        self.setBuddy(box)

    def mousePressEvent(self, e):
        if self.box.isEnabled():
            self.box.toggle(); self.box.setFocus()
        e.accept()


def wrap_check(cb):
    lay = cb.parentWidget().layout()
    row = QWidget(); h = QHBoxLayout(row); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
    text = cb.text(); lab = _Toggle(text, cb)
    if lay.replaceWidget(cb, row) is None:
        row.deleteLater(); return
    cb.setText(''); cb.setAccessibleName(text); cb.setToolTip(cb.toolTip() or '')
    h.addWidget(cb, 0, Qt.AlignTop); h.addWidget(lab, 1)
    cb.setProperty('wrapped', lab)


def tidy(root: QWidget):
    """The same air everywhere: labels apart from their fields, rows apart from each other."""
    from PySide6.QtWidgets import QFormLayout, QGroupBox
    for form in root.findChildren(QFormLayout):
        form.setHorizontalSpacing(18); form.setVerticalSpacing(10)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    for lab in root.findChildren(QLabel):  # a long sentence wraps instead of widening the screen
        if len(lab.text()) > 60 and not lab.wordWrap():
            lab.setWordWrap(True)
    from PySide6.QtWidgets import QCheckBox
    for cb in root.findChildren(QCheckBox):  # a long option wraps too: the box and a label that also toggles it
        if len(cb.text()) > 70 and cb.parentWidget() is not None and cb.parentWidget().layout() is not None:
            wrap_check(cb)
    from PySide6.QtWidgets import QHBoxLayout as _H
    for row in root.findChildren(_H):
        reflow(row)
    for box in root.findChildren(QGroupBox):  # group titles in bold, their content in the normal weight
        if not box.property('nr_bold'):
            box.setProperty('nr_bold', True)
            normal = QFont(box.font()); bold = QFont(box.font()); bold.setBold(True)
            box.setFont(bold)
            for child in box.findChildren(QWidget, options=Qt.FindDirectChildrenOnly):
                child.setFont(normal)
        lay = box.layout()
        if lay is not None:
            lay.setContentsMargins(16, 14, 16, 14)
            if lay.spacing() < 8:
                lay.setSpacing(8)


class Flow(QWidget):
    """Cells in as many columns as fit the width (at most `columns`), each at least `cell` pixels wide: a narrow window
    gets fewer columns instead of a form cut at the right edge."""

    def __init__(self, cell: int = 220, columns: int = 3, spacing: int = 10, parent=None):
        super().__init__(parent)
        self.cell, self.max_cols = cell, columns
        self.grid = QGridLayout(self); self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(spacing * 2); self.grid.setVerticalSpacing(spacing)
        self.items: list[QWidget] = []; self.cols = 0
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)

    def add(self, w: QWidget):
        self.items.append(w); self._place(force=True)

    def pair(self, label: str, w: QWidget) -> QWidget:
        """A label and its field as one cell, the field taking the rest of the cell."""
        cell = QWidget(); r = QHBoxLayout(cell); r.setContentsMargins(0, 0, 0, 0); r.setSpacing(10)
        lab = QLabel(label); lab.setMinimumWidth(90); r.addWidget(lab); r.addWidget(w, 1)
        self.add(cell)
        return cell

    def _place(self, force=False):
        width = self.width() if self.isVisible() else self.cell * self.max_cols
        cols = max(1, min(self.max_cols, (width + self.grid.horizontalSpacing()) // (self.cell + self.grid.horizontalSpacing())))
        if cols == self.cols and not force:
            return
        self.cols = cols
        for w in self.items:
            self.grid.removeWidget(w)
        for i, w in enumerate(self.items):
            self.grid.addWidget(w, i // cols, i % cols)
        for c in range(self.max_cols):
            self.grid.setColumnStretch(c, 1 if c < cols else 0)

    def resizeEvent(self, e):
        super().resizeEvent(e); self._place()

    def showEvent(self, e):
        super().showEvent(e); self._place()

    def minimumSizeHint(self):  # one column is always possible, so never ask the page for more than one cell
        h = super().minimumSizeHint()
        return QSize(min(h.width(), self.cell), h.height())


class EmptyState(QWidget):
    """What an empty list shows instead: an icon, what is missing, why it matters and the one thing to do now."""

    def __init__(self, icon: str, title: str, text: str = '', action: str = '', on=None, parent=None):
        super().__init__(parent)
        from . import theme
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 32, 24, 32); lay.setSpacing(8); lay.setAlignment(Qt.AlignCenter)
        ic = QLabel(); ic.setAlignment(Qt.AlignCenter)
        ic.setPixmap(theme.pixmap(icon, 40, self.palette().color(self.palette().ColorRole.PlaceholderText)))
        self.title = QLabel(t(title)); self.title.setAlignment(Qt.AlignCenter); self.title.setWordWrap(True)
        f = self.title.font(); f.setBold(True); f.setPointSizeF(f.pointSizeF() * 1.15); self.title.setFont(f)
        self.text = QLabel(t(text) if text else ''); self.text.setAlignment(Qt.AlignCenter); self.text.setWordWrap(True)
        self.text.setProperty('muted', True); self.text.setVisible(bool(text)); self.text.setMaximumWidth(460)
        lay.addWidget(ic); lay.addWidget(self.title); lay.addWidget(self.text, 0, Qt.AlignCenter)
        self.button = QPushButton(t(action) if action else ''); self.button.setVisible(bool(action))
        self.button.setProperty('primary', True)
        if on is not None:
            self.button.clicked.connect(on)
        lay.addWidget(self.button, 0, Qt.AlignCenter)

    def say(self, title: str, text: str = ''):
        self.title.setText(title); self.text.setText(text); self.text.setVisible(bool(text))


class Page(QScrollArea):
    """A screen of the app: a title, a short explanation and its content, scrolling when the window is small."""
    title = ''
    about = ''
    max_width = 900  # forms read best in a column; the rest of a wide window stays empty

    def resizeEvent(self, e):  # less air at the sides on a small window, more on a big one
        side = 34 if self.width() > 800 else 22
        if self.body.contentsMargins().left() != side:
            self.body.setContentsMargins(side, 28, side, 32)
        super().resizeEvent(e)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)  # the content fits the width instead of running off it
        outer = QWidget(); row = QHBoxLayout(outer); row.setContentsMargins(0, 0, 0, 0)
        inner = QWidget(); inner.setMaximumWidth(self.max_width)
        row.addStretch(0); row.addWidget(inner, 100); row.addStretch(0)  # centered on a wide window
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(34, 28, 34, 32)
        self.body.setSpacing(16)
        head = QLabel(t(self.title))
        f = head.font(); f.setPointSizeF(f.pointSizeF() * 2.0); f.setWeight(QFont.Bold); head.setFont(f)
        self.body.addWidget(head)
        if self.about:
            sub = QLabel(t(self.about)); sub.setWordWrap(True); sub.setProperty('muted', True)
            self.body.addWidget(sub); self.body.addSpacing(4)
        self.setWidget(outer)
        self.build()
        self.body.addStretch(1)
        tidy(inner)
        from . import forms, theme
        theme.decorate(inner)
        forms.add_help(inner); self.field_checks = forms.add_checks(inner)
        self.changes = forms.Changes(self)

    def build(self):  # pragma: no cover - every page overrides it
        pass

    def refresh(self):
        """Called when the page is shown again: read the saved state once more."""


class _Signals(QObject):
    done = Signal(object)
    failed = Signal(str)


class _Call(QRunnable):
    def __init__(self, fn, args, kw):
        super().__init__()
        self.fn, self.args, self.kw = fn, args, kw
        self.ctx = contextvars.copy_context()  # the chosen language follows the call
        self.signals = _Signals()

    def run(self):
        try:
            out = self.ctx.run(self.fn, *self.args, **self.kw)
        except (Exception, SystemExit) as e:  # noqa: BLE001 - shown to the person, never a crash; the core says why with SystemExit
            traceback.print_exc()
            try:
                self.signals.failed.emit(str(e) if isinstance(e, SystemExit) else f'{type(e).__name__}: {e}')
            except RuntimeError:
                pass
        else:
            try:
                self.signals.done.emit(out)
            except RuntimeError:  # the app closed while this ran
                pass


_PENDING: set = set()  # calls in flight keep their signal object alive until they report


def in_background(fn, *args, done=None, failed=None, **kw):
    """Runs fn(*args) off the UI thread; done(result) or failed(message) come back on the UI thread."""
    call = _Call(fn, args, kw)
    call.setAutoDelete(False)
    _PENDING.add(call)
    call.signals.done.connect(lambda out: (_PENDING.discard(call), done and done(out)))
    call.signals.failed.connect(lambda msg: (_PENDING.discard(call), failed and failed(msg)))
    QThreadPool.globalInstance().start(call)
    return call
