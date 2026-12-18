"""The brand fonts drawn in themselves: the catalog fonts ship with the app (OFL), so each choice shows how it looks."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QComboBox, QFrame, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from .common import t

_FAMILIES: dict[str, str] = {}  # catalog name -> name Qt knows it by


def register() -> dict[str, str]:
    """Loads the bundled fonts and the channel's own (brand/fonts) once."""
    if _FAMILIES:
        return _FAMILIES
    from .. import onboard
    from ..util import ROOT
    files = sorted(onboard.BUNDLED_FONTS.glob('*.ttf'))
    files += sorted((ROOT / 'brand' / 'fonts').glob('*.ttf')) if (ROOT / 'brand' / 'fonts').exists() else []
    for f in files:
        fid = QFontDatabase.addApplicationFont(str(f))
        fams = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
        if fams:
            _FAMILIES.setdefault(f.stem.split('-')[0], fams[0])
    return _FAMILIES


def qfont(family: str, points: float = 11, weight=QFont.Normal) -> QFont:
    f = QFont(register().get(family, family)); f.setPointSizeF(points); f.setWeight(weight)
    return f


def known(family: str) -> bool:
    return family in register() or family in QFontDatabase.families()


class _Quiet(QLabel):
    def __init__(self, text='', parent=None):
        super().__init__(text, parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents); self.setWordWrap(True)


class PairCard(QPushButton):
    """One ready pair: its name, the title font writing its own name and the text font writing a sentence."""

    def __init__(self, label: str, display: str, body: str, parent=None):
        super().__init__(parent)
        self.setCheckable(True); self.setCursor(Qt.PointingHandCursor); self.setMinimumHeight(118)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)  # Fixed to sizeHint(), which now counts the labels
        # min-height here too: the app's style sheet gives every button min-height 18px, which wins over setMinimumHeight
        self.setStyleSheet('QPushButton{text-align:left; border:1px solid rgba(127,127,127,70); border-radius:10px; padding:0; min-height:118px;}'
                           'QPushButton:checked{border:2px solid palette(highlight);}'
                           'QPushButton:hover:!checked{border-color: rgba(127,127,127,140);}')
        lay = QVBoxLayout(self); lay.setContentsMargins(14, 10, 14, 12); lay.setSpacing(2)
        name = _Quiet(t(label).upper()); f = name.font(); f.setPointSizeF(f.pointSizeF() * .78); f.setBold(True); name.setFont(f)
        name.setEnabled(False)
        head = _Quiet(display); head.setFont(qfont(display, 17, QFont.Bold))
        text = _Quiet(f"{body} · {t('The text of the video reads like this.')}"); text.setFont(qfont(body, 10.5))
        for w in (name, head, text):
            lay.addWidget(w)

    def sizeHint(self):  # the labels inside, not the (empty) button text
        return self.layout().sizeHint().expandedTo(QSize(200, 118))

    def minimumSizeHint(self):
        return self.sizeHint()


class FontPicker(QWidget):
    """A family to type or pick (each one listed in itself), with a line written in it. text()/setText() like a line edit."""
    changed = Signal(str)

    def __init__(self, sample: str, size: float, weight=QFont.Normal, parent=None):
        super().__init__(parent)
        from .. import onboard
        self.sample, self.size, self.weight = sample, size, weight
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(6)
        self.box = QComboBox(); self.box.setEditable(True); self.box.setInsertPolicy(QComboBox.NoInsert)
        for fam in onboard.FONT_CATALOG:
            self.box.addItem(fam); self.box.setItemData(self.box.count() - 1, qfont(fam, 11), Qt.FontRole)
        self.preview = QLabel(); self.preview.setWordWrap(True)
        self.preview.setFrameShape(QFrame.StyledPanel); self.preview.setContentsMargins(12, 8, 12, 8)
        self.note = QLabel(); self.note.setEnabled(False); self.note.setWordWrap(True)
        lay.addWidget(self.box); lay.addWidget(self.preview); lay.addWidget(self.note)
        self.box.currentTextChanged.connect(self._show)
        self._show(self.box.currentText())

    def text(self) -> str:
        return self.box.currentText().strip()

    def setText(self, family: str):
        self.box.setCurrentText(family or ''); self._show(self.box.currentText())

    def _show(self, family: str):
        family = family.strip()
        self.preview.setText(self.sample); self.preview.setFont(qfont(family, self.size, self.weight))
        self.note.setText('' if not family or known(family) else
                          t('{f} is not on this computer: the preview uses another font. Put its .ttf file in brand/fonts.', f=family))
        self.note.setVisible(bool(self.note.text()))
        self.changed.emit(family)
