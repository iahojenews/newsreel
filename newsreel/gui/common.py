"""Small pieces every screen of the native app uses: translation, the result line under a form, a scrolling page
and a background call that reports back on the UI thread."""
from __future__ import annotations

import contextvars
import traceback

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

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
        self.setStyleSheet('color: palette(link);')
        self.setText('✓ ' + text); self.show()

    def bad(self, text: str):
        self.setStyleSheet('color: #c62828;')
        self.setText(text); self.show()

    def clear_msg(self):
        self.setText(''); self.hide()


class Page(QScrollArea):
    """A screen of the app: a title, a short explanation and its content, scrolling when the window is small."""
    title = ''
    about = ''
    max_width = 900  # forms read best in a column; the rest of a wide window stays empty

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        outer = QWidget(); row = QHBoxLayout(outer); row.setContentsMargins(0, 0, 0, 0)
        inner = QWidget(); inner.setMaximumWidth(self.max_width)
        row.addWidget(inner, 1); row.addStretch(0)
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(28, 22, 28, 22)
        self.body.setSpacing(12)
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
