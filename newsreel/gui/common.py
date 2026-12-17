"""Small pieces every screen of the native app uses: translation, the result line under a form, a scrolling page
and a background call that reports back on the UI thread."""
from __future__ import annotations

import contextvars
import traceback

from PySide6.QtCore import QObject, QRunnable, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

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

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)  # the content fits the width instead of running off it
        outer = QWidget(); row = QHBoxLayout(outer); row.setContentsMargins(0, 0, 0, 0)
        inner = QWidget(); inner.setMaximumWidth(self.max_width)
        row.addWidget(inner, 1); row.addStretch(0)
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(32, 24, 32, 28)
        self.body.setSpacing(16)
        head = QLabel(t(self.title))
        f = head.font(); f.setPointSizeF(f.pointSizeF() * 1.6); f.setBold(True); head.setFont(f)
        self.body.addWidget(head)
        if self.about:
            sub = QLabel(t(self.about)); sub.setWordWrap(True); sub.setForegroundRole(sub.foregroundRole())
            sub.setEnabled(False)  # the system's secondary text color
            self.body.addWidget(sub)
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
        except Exception as e:  # noqa: BLE001 - shown to the person, never a crash
            traceback.print_exc()
            try:
                self.signals.failed.emit(f'{type(e).__name__}: {e}')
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
