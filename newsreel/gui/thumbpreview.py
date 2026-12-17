"""A live sketch of a thumbnail with the brand being edited: colors, fonts and logo change it as they change,
at full size and at the 168x94 the YouTube list shows."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .common import t


def render(size: QSize, colors: dict, display: str, body: str, logo: QPixmap | None, title: str, tag: str) -> QImage:
    w, h = size.width(), size.height()
    img = QImage(size, QImage.Format_ARGB32_Premultiplied); img.fill(Qt.transparent)
    p = QPainter(img); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
    c = lambda k, d='#000000': QColor(colors.get(k) or d)  # noqa: E731
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0, c('background')); g.setColorAt(.65, c('surface', colors.get('background'))); g.setColorAt(1, c('primary'))
    path = QPainterPath(); path.addRoundedRect(QRectF(0, 0, w, h), w * .02, w * .02)
    p.fillPath(path, g)
    # a glow of the accent on the right, where the object of the thumbnail goes
    glow = QColor(c('accent')); glow.setAlpha(150)
    p.setPen(Qt.NoPen); p.setBrush(glow); p.drawEllipse(QRectF(w * .62, h * .18, h * .62, h * .62))
    hi = QColor(c('highlight', colors.get('accent'))); p.setBrush(hi); p.drawRoundedRect(QRectF(w * .70, h * .30, h * .38, h * .38), h * .06, h * .06)
    pad = w * .055
    if logo is not None and not logo.isNull():
        lh = h * .11; lw = lh * logo.width() / max(1, logo.height())
        p.drawPixmap(QRectF(pad, pad, lw, lh).toRect(), logo)
    # the title: up to three words, big, in the display font
    f = QFont(display or 'Sans Serif'); f.setWeight(QFont.Black); f.setPixelSize(int(h * .16))
    p.setFont(f); p.setPen(c('ink', '#ffffff'))
    words = title.split()
    lines = [' '.join(words[:2]), ' '.join(words[2:])] if len(words) > 2 else [title]
    y = h * .40
    for i, line in enumerate(lines):
        if i == len(lines) - 1:
            p.setPen(c('accent'))
        p.drawText(QRectF(pad, y, w * .62, h * .2), Qt.AlignLeft | Qt.AlignVCenter, line)
        y += h * .18
    # the tag in the body font
    fb = QFont(body or 'Sans Serif'); fb.setPixelSize(max(8, int(h * .055))); fb.setWeight(QFont.DemiBold)
    p.setFont(fb)
    tw = p.fontMetrics().horizontalAdvance(tag) + h * .08
    chip = QRectF(pad, h * .22, tw, h * .09)
    p.setPen(Qt.NoPen); p.setBrush(c('brand', colors.get('primary'))); p.drawRoundedRect(chip, h * .045, h * .045)
    p.setPen(QColor('#000000') if c('brand', colors.get('primary')).lightnessF() > .6 else QColor('#ffffff'))
    p.drawText(chip, Qt.AlignCenter, tag)
    p.end()
    return img


class ThumbPreview(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(16)
        self.big = QLabel(); self.big.setMinimumSize(320, 180); self.big.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.big.setAccessibleName(t('Thumbnail preview'))
        side = QVBoxLayout(); side.setSpacing(4)
        self.small = QLabel(); self.small.setFixedSize(168, 94)
        cap = QLabel(t('As the YouTube list shows it (168×94): the title must still read here.'))
        cap.setWordWrap(True); cap.setProperty('muted', True); cap.setMaximumWidth(200)
        side.addWidget(self.small); side.addWidget(cap); side.addStretch(1)
        lay.addWidget(self.big); lay.addLayout(side); lay.addStretch(1)
        self.args = None

    def update_from(self, colors: dict, display: str, body: str, logo: QPixmap | None):
        title = t('AI agents arrive')
        tag = t('TODAY')
        self.args = (colors, display, body, logo, title, tag)
        self._draw()

    def _draw(self):
        if not self.args:
            return
        w = min(480, max(320, self.width() - 200))
        self.big.setPixmap(QPixmap.fromImage(render(QSize(w, w * 9 // 16), *self.args)))
        self.small.setPixmap(QPixmap.fromImage(render(QSize(168, 94), *self.args)))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._draw()
