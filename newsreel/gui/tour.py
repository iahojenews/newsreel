"""A quick tour on the first open: five stops that light up a part of the window and say what it is for.
Skip ends it; Help › Quick tour shows it again."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .common import t

STOPS = (
    ('nav', 'Your screens', 'Day to day first (Home, Episodes, Topics, Calendar, Results), then the channel settings and how it is made. '
                            'The small numbers show what waits for you.'),
    ('cards', 'Home at a glance', 'When the next episode goes out, what waits for your approval, the last episode and the topics in the queue.'),
    ('start', 'Make an episode', 'Research, script, voice and video, step by step. Nothing is published without your OK, and you can pause it.'),
    ('search', 'Find anything', 'Ctrl+K finds any screen, setting, episode or topic. Ctrl+B folds the sidebar into icons.'),
    ('feedback', 'Tell us', 'Something does not work, or you have an idea? Send it from here: it becomes an issue in the newsreel project.'),
)


class Tour(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.win = window; self.i = 0
        self.setAttribute(Qt.WA_StyledBackground, False)
        self.bubble = QFrame(self); self.bubble.setObjectName('tourbubble')
        self.bubble.setStyleSheet('QFrame#tourbubble{background: palette(window); border:1px solid palette(highlight); border-radius:10px;}')
        bl = QVBoxLayout(self.bubble); bl.setContentsMargins(16, 14, 16, 12); bl.setSpacing(6)
        self.step = QLabel(); self.step.setProperty('muted', True)
        self.title = QLabel(); f = self.title.font(); f.setBold(True); f.setPointSizeF(f.pointSizeF() * 1.15); self.title.setFont(f)
        self.text = QLabel(); self.text.setWordWrap(True); self.text.setFixedWidth(320)
        row = QHBoxLayout(); self.skip = QPushButton(t('Skip the tour')); self.skip.setFlat(True)
        self.back = QPushButton(t('Back')); self.next = QPushButton(t('Next')); self.next.setProperty('primary', True)
        self.next.setDefault(True)
        row.addWidget(self.skip); row.addStretch(1); row.addWidget(self.back); row.addWidget(self.next)
        for w in (self.step, self.title, self.text):
            bl.addWidget(w)
        bl.addLayout(row)
        self.skip.clicked.connect(self.finish); self.back.clicked.connect(lambda: self.show_stop(self.i - 1))
        self.next.clicked.connect(lambda: self.show_stop(self.i + 1) if self.i < len(STOPS) - 1 else self.finish())
        window.installEventFilter(self)
        self.setGeometry(window.rect()); self.raise_(); self.show()
        self.show_stop(0)

    def target(self, key) -> QWidget | None:
        w = self.win
        home = w.pages.get('home')
        return {'nav': w.nav, 'cards': getattr(home, 'cards', None), 'start': getattr(getattr(home, 'production', None), 'start', None),
                'search': w.menuBar(), 'feedback': getattr(w, 'feedback_button', None)}.get(key)

    def hole(self) -> QRect:
        tw = self.target(STOPS[self.i][0])
        if tw is None or not tw.isVisible():
            return QRect()
        top = tw.mapTo(self.win, tw.rect().topLeft())
        return QRect(top, tw.size()).adjusted(-6, -6, 6, 6)

    def show_stop(self, i):
        self.i = max(0, min(len(STOPS) - 1, i))
        key, title, text = STOPS[self.i]
        if key in ('cards', 'start'):
            self.win.go('home')
            if key == 'start' and self.target('start') is not None:
                self.win.pages['home'].ensureWidgetVisible(self.target('start'), 40, 120)
        self.step.setText(t('{i} of {n}', i=self.i + 1, n=len(STOPS)))
        self.title.setText(t(title)); self.text.setText(t(text))
        self.back.setVisible(self.i > 0); self.next.setText(t('Done') if self.i == len(STOPS) - 1 else t('Next'))
        self.text.setMinimumHeight(self.text.heightForWidth(320) + 4)  # the whole text, never cut
        self.bubble.adjustSize(); self.place(); self.update(); self.next.setFocus()

    def place(self):
        h = self.hole(); b = self.bubble.size(); r = self.rect()
        if h.isNull():
            x, y = (r.width() - b.width()) // 2, (r.height() - b.height()) // 2
        elif h.right() + 16 + b.width() < r.width():
            x, y = h.right() + 16, h.top()
        else:
            x, y = h.left(), h.bottom() + 12
        self.bubble.move(max(8, min(x, r.width() - b.width() - 8)), max(8, min(y, r.height() - b.height() - 8)))

    def paintEvent(self, _e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath(); path.addRect(QRectF(self.rect()))
        h = self.hole()
        if not h.isNull():
            cut = QPainterPath(); cut.addRoundedRect(QRectF(h), 10, 10); path = path.subtracted(cut)
            p.setPen(self.palette().color(self.palette().ColorRole.Highlight)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(QRectF(h), 10, 10)
        p.fillPath(path, QColor(0, 0, 0, 150))
        p.end()

    def eventFilter(self, obj, e):
        if obj is self.win and e.type() == QEvent.Resize:
            self.setGeometry(self.win.rect()); self.place()
        return False

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.finish()
        elif e.key() in (Qt.Key_Right,):
            self.next.click()
        elif e.key() in (Qt.Key_Left,) and self.i:
            self.show_stop(self.i - 1)

    def mousePressEvent(self, e):  # clicks around the bubble do nothing: the tour is short
        e.accept()

    def finish(self):
        self.win.settings.setValue('tour_done', True)
        self.win.removeEventFilter(self); self.hide(); self.deleteLater()
