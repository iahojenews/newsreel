"""How the app looks: icons, the accent color (the system's or the channel's), text size, contrast and motion.

Everything is read from Preferences and applied to the whole app at once, so every screen follows it."""
from __future__ import annotations

import os
import subprocess
import sys

from PySide6.QtCore import QByteArray, QEasingCurve, QPropertyAnimation, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import QApplication, QGraphicsOpacityEffect, QWidget

# Line icons drawn for newsreel on a 24 x 24 grid (stroke = the text color).
ICONS = {
    'home': '<path d="M3 11l9-8 9 8v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
    'episodes': '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 4v16M17 4v16M3 9h4M3 15h4M17 9h4M17 15h4"/>',
    'channel': '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 3l4 4 4-4"/>',
    'brand': '<path d="M12 3a9 9 0 1 0 0 18c1.1 0 1.6-.9 1.2-1.8-.5-1.1.2-2.2 1.4-2.2H17a4 4 0 0 0 4-4c0-5.5-4-10-9-10z"/>'
             '<circle cx="7.5" cy="11" r="1"/><circle cx="10" cy="7" r="1"/><circle cx="15" cy="7.5" r="1"/>',
    'voice': '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
    'schedule': '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    'sources': '<path d="M4 11a9 9 0 0 1 9 9M4 4a16 16 0 0 1 16 16"/><circle cx="5" cy="19" r="1.2"/>',
    'topics': '<path d="M9 6h12M9 12h12M9 18h12"/><circle cx="4.5" cy="6" r="1"/><circle cx="4.5" cy="12" r="1"/><circle cx="4.5" cy="18" r="1"/>',
    'series': '<path d="M12 3l9 5-9 5-9-5zM3 13l9 5 9-5"/>',
    'shorts': '<rect x="7" y="2" width="10" height="20" rx="2"/><path d="M11 18h2"/>',
    'model': '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
    'publishing': '<path d="M22 2L11 13M22 2l-7 20-4-9-9-4z"/>',
    'calendar': '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    'results': '<path d="M4 20V11M10 20V5M16 20v-7M2 20h20"/>',
    'learning': '<path d="M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7V16h8v-1.3A7 7 0 0 0 12 2z"/>',
    'tools': '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.6 2.6-2.4-.6-.6-2.4z"/>',
    'mychannel': '<path d="M12 3l2.5 5 5.5.8-4 3.9.9 5.5L12 15.6 7.1 18.2l.9-5.5-4-3.9 5.5-.8z"/>',
    'setup': '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4M12 7v5M9.5 9.5L12 12l2.5-2.5"/>',
    'backups': '<path d="M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5M12 7v5l4 2"/>',
    'play': '<path d="M7 4l13 8-13 8z" fill="currentColor"/>',
    'pause': '<path d="M8 4v16M16 4v16" stroke-width="3"/>',
    'save': '<path d="M5 3h11l3 3v15H5zM8 3v5h8M8 21v-7h8v7"/>',
    'folder': '<path d="M3 7a1 1 0 0 1 1-1h5l2 2h9a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z"/>',
    'add': '<path d="M12 5v14M5 12h14"/>',
    'check': '<path d="M4 12l5 5L20 6"/>',
    'search': '<circle cx="11" cy="11" r="7"/><path d="M21 21l-5-5"/>',
    'refresh': '<path d="M21 12a9 9 0 1 1-3-6.7L21 8M21 3v5h-5"/>',
    'trash': '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
    'help': '<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6V14M12 17.5v.5"/>',
    'close': '<path d="M6 6l12 12M18 6L6 18"/>',
    'alert': '<path d="M12 3l10 18H2zM12 10v4M12 17.5v.5"/>',
    'start': '<circle cx="12" cy="12" r="9"/><path d="M10 8.5l5 3.5-5 3.5z" fill="currentColor"/>',
    'edit': '<path d="M4 20h4L20 8l-4-4L4 16zM14 6l4 4"/>',
    'download': '<path d="M12 3v12M7 10l5 5 5-5M4 21h16"/>',
    'stop': '<rect x="6" y="6" width="12" height="12" rx="1.5"/>',
    'grid': '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/>'
            '<rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
    'list': '<path d="M8 6h13M8 12h13M8 18h13M3 6h1M3 12h1M3 18h1"/>',
    'up': '<path d="M12 19V5M6 11l6-6 6 6"/>',
    'down': '<path d="M12 5v14M6 13l6 6 6-6"/>',
    'phone': '<rect x="6" y="2" width="12" height="20" rx="2"/><path d="M11 18h2"/>',
    'sun': '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    'moon': '<path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/>',
    'monitor': '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    'sidebar': '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/>',
    'settings': '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-2.9 1.2V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-2.9-1.2l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1A1.7 1.7 0 0 0 3 14H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.2-2.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1A1.7 1.7 0 0 0 10 3V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 2.9 1.2l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0 1.2 2.9H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
    'keyboard': '<rect x="2" y="6" width="20" height="12" rx="2"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/>',
    'info': '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/>',
    'chat': '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/>',
    'expand': '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
    'chevron': '<path d="M6 9l6 6 6-6"/>',
    'chevronup': '<path d="M6 15l6-6 6 6"/>',
    'chevronright': '<path d="M9 6l6 6-6 6"/>',
}

# The look of newsreel, in two modes: the "Estúdio" identity (December 2026, the same as the website). Klein blue as
# the one accent, peach as the recording light, cream paper in light mode and deep ink in dark mode.
BRAND = {'blue': '#2B3BFF', 'peach': '#FFB39C', 'cream': '#FFF7F0', 'ink': '#0F1020'}
HEAD_FONT = 'Bricolage Grotesque'  # titles; the text is Inter
TOKENS = {
    'dark': {'side': '#0B0C18', 'window': '#0F1020', 'surface': '#171830', 'raised': '#20223C', 'input': '#0B0C18',
             'border': 'rgba(255,247,240,0.09)', 'hover': 'rgba(255,247,240,0.06)', 'active': 'rgba(255,247,240,0.10)',
             'text': '#F5EFE9', 'muted': '#A3A5C2', 'accent': '#4A57FF', 'peach': '#FFB39C'},
    'light': {'side': '#F7EDE4', 'window': '#FFF7F0', 'surface': '#FFFFFF', 'raised': '#F3E8DE', 'input': '#FFFFFF',
              'border': 'rgba(15,16,32,0.10)', 'hover': 'rgba(15,16,32,0.045)', 'active': 'rgba(15,16,32,0.075)',
              'text': '#0F1020', 'muted': '#545772', 'accent': '#2B3BFF', 'peach': '#E8876C'},
}


def head_font(f: QFont, scale: float = 1.0, weight=None) -> QFont:
    """A title in the brand's heading font (Bricolage Grotesque), from a label's own font."""
    from . import fonts
    fam = fonts.register().get(HEAD_FONT)
    f = QFont(f)
    if fam:
        f.setFamily(fam)
    if scale != 1.0:
        f.setPointSizeF(f.pointSizeF() * scale)
    f.setWeight(weight if weight is not None else QFont.Bold)
    return f


def nav_icon(name: str) -> QIcon:
    """Sidebar icon: the text color, the accent when its screen is open."""
    return icon(name, selected=QGuiApplication.palette().color(QPalette.Link))


def mode() -> str:
    from .preferences import settings
    look = settings().value('look') or ''
    if look in ('dark', 'light'):
        return look
    return 'dark' if QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark else 'light'


def tokens() -> dict:
    return TOKENS[mode()]


def _icon_file(name: str, color: str) -> str:
    """A small SVG on disk, for the style sheet (arrows of lists and number boxes)."""
    import tempfile
    from pathlib import Path
    d = Path(tempfile.gettempdir()) / 'newsreel-ui'; d.mkdir(parents=True, exist_ok=True)
    f = d / f"{name}-{color.strip('#')}.svg"
    if not f.exists():
        f.write_bytes(_svg(name, color))
    return f.as_posix()


def _svg(name: str, color: str) -> bytes:
    body = ICONS[name].replace('currentColor', color)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.8" '
            f'stroke-linecap="round" stroke-linejoin="round">{body}</svg>').encode()


def pixmap(name: str, size: int = 18, color: QColor | str | None = None) -> QPixmap:
    from PySide6.QtSvg import QSvgRenderer
    app = QGuiApplication.instance()
    c = QColor(color) if color is not None else (app.palette().color(QPalette.WindowText) if app else QColor('#888'))
    ratio = app.devicePixelRatio() if app else 1.0
    pm = QPixmap(int(size * ratio), int(size * ratio)); pm.fill(Qt.transparent); pm.setDevicePixelRatio(ratio)
    p = QPainter(pm); QSvgRenderer(QByteArray(_svg(name, c.name()))).render(p, QRectF(0, 0, size, size)); p.end()
    return pm


def icon(name: str, color=None, selected=None) -> QIcon:
    if name not in ICONS:
        return QIcon()
    ic = QIcon()
    for s in (16, 18, 24, 32):
        ic.addPixmap(pixmap(name, s, color))
    app = QGuiApplication.instance()
    if app and (color is None or selected is not None):  # the selected row / primary button
        hi = selected if selected is not None else app.palette().color(QPalette.HighlightedText)
        for s in (16, 18, 24, 32):
            ic.addPixmap(pixmap(name, s, hi), QIcon.Selected)
    return ic


# ---------------------------------------------------------------- contrast
def luminance(c: QColor) -> float:
    def ch(v):
        v /= 255
        return v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
    return .2126 * ch(c.red()) + .7152 * ch(c.green()) + .0722 * ch(c.blue())


def contrast(a: QColor, b: QColor) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + .05) / (lb + .05)


def mix(a: QColor, b: QColor, k: float) -> QColor:
    return QColor(round(a.red() * k + b.red() * (1 - k)), round(a.green() * k + b.green() * (1 - k)), round(a.blue() * k + b.blue() * (1 - k)))


def readable(fg: QColor, bg: QColor, need: float = 4.5) -> QColor:
    """fg, pushed toward black or white until it reads on bg at the AA ratio."""
    target = QColor('#ffffff') if luminance(bg) < .4 else QColor('#000000')
    k = 1.0
    c = QColor(fg)
    while contrast(c, bg) < need and k > 0:
        k -= .05; c = mix(fg, target, k)
    return c


def muted(app=None) -> QColor:
    """Secondary text: softer than the text, still at AA contrast on the window."""
    pal = (app or QGuiApplication.instance()).palette()
    win, text = pal.color(QPalette.Window), pal.color(QPalette.WindowText)
    return readable(mix(text, win, .68), win)


# ---------------------------------------------------------------- motion
def system_reduces_motion() -> bool:
    try:
        if sys.platform == 'win32':
            import ctypes
            on = ctypes.c_bool(True)
            ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)  # SPI_GETCLIENTAREAANIMATION
            return not on.value
        if sys.platform == 'darwin':
            out = subprocess.run(['defaults', 'read', 'com.apple.universalaccess', 'reduceMotion'], capture_output=True, text=True, timeout=2)
            return out.stdout.strip() == '1'
    except (OSError, ValueError, subprocess.SubprocessError, AttributeError):
        pass
    return bool(os.environ.get('NEWSREEL_REDUCE_MOTION'))


def motion() -> bool:
    from .preferences import settings
    pref = settings().value('motion') or ''
    if pref == 'off':
        return False
    if pref == 'on':
        return True
    return not system_reduces_motion()


def fade_in(w: QWidget, ms: int = 160):
    if not motion():
        return
    eff = QGraphicsOpacityEffect(w); w.setGraphicsEffect(eff)
    a = QPropertyAnimation(eff, b'opacity', w); a.setDuration(ms); a.setStartValue(0.0); a.setEndValue(1.0)
    a.setEasingCurve(QEasingCurve.OutCubic)
    a.finished.connect(lambda: w.setGraphicsEffect(None))
    a.start(QPropertyAnimation.DeleteWhenStopped)


# ---------------------------------------------------------------- the whole app
def accent(app) -> QColor | None:
    """The channel's main color when Preferences ask for it."""
    from .preferences import settings
    if (settings().value('accent') or 'system') != 'channel':
        return None
    from ..util import cfg
    c = QColor((cfg('brand.colors') or {}).get('primary') or '')
    return c if c.isValid() else None


def apply(app: QApplication):
    from .preferences import settings
    s = settings()
    if app.style().name().lower() != 'fusion':
        app.setStyle('Fusion')  # the same drawing on Windows and Mac, so the design is the same
    base = app.property('nr_base_point')
    if base is None:
        base = 10.0; app.setProperty('nr_base_point', base)
    scale = int(s.value('text_size') or 100) / 100
    from . import fonts
    fam = fonts.register().get('Inter')
    f = app.font()
    if fam:
        f.setFamily(fam)
    f.setPointSizeF(base * scale); app.setFont(f)
    k = tokens()
    acc = accent(app) or QColor(k['accent'])
    pal = QPalette()
    win, txt = QColor(k['window']), QColor(k['text'])
    for role, col in ((QPalette.Window, win), (QPalette.WindowText, txt), (QPalette.Base, QColor(k['input'])),
                      (QPalette.AlternateBase, QColor(k['surface'])), (QPalette.Text, txt), (QPalette.Button, QColor(k['raised'])),
                      (QPalette.ButtonText, txt), (QPalette.ToolTipBase, QColor(k['raised'])), (QPalette.ToolTipText, txt),
                      (QPalette.PlaceholderText, QColor(k['muted'])), (QPalette.Mid, QColor(k['muted']).darker(140)),
                      (QPalette.Highlight, acc), (QPalette.BrightText, QColor('#ffffff'))):
        pal.setColor(role, col)
    pal.setColor(QPalette.HighlightedText, QColor('#000000') if luminance(acc) > .45 else QColor('#ffffff'))
    pal.setColor(QPalette.Link, readable(acc.lighter(125) if mode() == 'dark' else acc, win))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor(k['muted']))
    app.setPalette(pal)
    m = muted(app).name()
    hi = acc.name(); hit = pal.color(QPalette.HighlightedText).name()
    down, up = _icon_file('chevron', k['muted']), _icon_file('chevronup', k['muted'])
    check = _icon_file('check', '#ffffff')
    app.setStyleSheet(f'''
* {{ outline: 0; }}
QToolTip {{ background: {k['raised']}; color: {k['text']}; border: 1px solid {k['border']}; border-radius: 6px; padding: 5px 8px; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: {k['window']}; border: none; }}
#side {{ background: {k['side']}; border-right: 1px solid {k['border']}; }}
QGroupBox {{ background: {k['surface']}; border: 1px solid {k['border']}; border-radius: 12px; margin-top: 30px; padding: 8px 4px 4px 4px; }}
QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top left; left: 2px; top: 4px; padding: 0 2px 6px 2px; color: {k['text']}; }}
QFrame#card {{ background: {k['surface']}; border: 1px solid {k['border']}; border-radius: 12px; }}
QFrame#card QLabel, QGroupBox QLabel, QGroupBox QCheckBox, QGroupBox QRadioButton {{ background: transparent; }}
QLabel[muted="true"] {{ color: {m}; }}
QPushButton {{ background: {k['raised']}; color: {k['text']}; border: 1px solid {k['border']}; border-radius: 8px; padding: 6px 14px; min-height: 18px; }}
QPushButton:hover {{ background: {QColor(k['raised']).lighter(115 if mode() == 'dark' else 97).name()}; }}
QPushButton:pressed {{ background: {k['active']}; }}
QPushButton:disabled {{ color: {m}; background: transparent; }}
QPushButton:checked {{ border: 1px solid {hi}; }}
QPushButton:flat {{ background: transparent; border: none; }}
QPushButton:flat:hover {{ background: {k['hover']}; }}
QPushButton[primary="true"] {{ background: {hi}; color: {hit}; border: 1px solid {hi}; font-weight: 600; }}
QPushButton[primary="true"]:hover {{ background: {acc.lighter(112).name()}; }}
QPushButton[primary="true"]:disabled {{ background: {k['raised']}; border-color: transparent; color: {m}; }}
QToolButton {{ border: none; border-radius: 6px; padding: 3px; }}
QToolButton:hover {{ background: {k['hover']}; }}
QToolButton:checked {{ background: {k['active']}; }}
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTimeEdit, QDateEdit, QDateTimeEdit {{
    background: {k['input']}; color: {k['text']}; border: 1px solid {k['border']}; border-radius: 8px; padding: 5px 9px;
    selection-background-color: {hi}; selection-color: {hit}; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTimeEdit:focus,
QDateEdit:focus {{ border: 1px solid {hi}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: url({down}); width: 14px; height: 14px; }}
QComboBox QAbstractItemView {{ background: {k['raised']}; border: 1px solid {k['border']}; border-radius: 8px; padding: 4px;
    selection-background-color: {k['active']}; selection-color: {k['text']}; }}
QSpinBox::up-button, QDoubleSpinBox::up-button, QTimeEdit::up-button, QDateEdit::up-button,
QSpinBox::down-button, QDoubleSpinBox::down-button, QTimeEdit::down-button, QDateEdit::down-button {{ border: none; width: 18px; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow, QTimeEdit::up-arrow, QDateEdit::up-arrow {{ image: url({up}); width: 11px; height: 11px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow, QTimeEdit::down-arrow, QDateEdit::down-arrow {{ image: url({down}); width: 11px; height: 11px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; border: 1px solid {QColor(k['muted']).name()}; background: {k['input']}; }}
QCheckBox::indicator {{ border-radius: 5px; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:checked {{ background: {hi}; border-color: {hi}; image: url({check}); }}
QRadioButton::indicator:checked {{ border: 1px solid {hi}; background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
    stop:0 {hit}, stop:0.38 {hit}, stop:0.46 {hi}, stop:1 {hi}); }}
QListWidget, QTableWidget, QTableView, QTreeWidget, QListView, QTextBrowser, QCalendarWidget QAbstractItemView {{
    background: {k['surface']}; border: 1px solid {k['border']}; border-radius: 10px; padding: 4px; }}
QListWidget::item, QTreeWidget::item {{ border-radius: 6px; padding: 4px 6px; }}
QListWidget::item:hover, QTreeWidget::item:hover {{ background: {k['hover']}; }}
QListWidget::item:selected, QTreeWidget::item:selected, QTableWidget::item:selected {{ background: {k['active']}; color: {k['text']}; }}
QHeaderView::section {{ background: {k['surface']}; color: {m}; border: none; border-bottom: 1px solid {k['border']}; padding: 6px 8px; }}
QTableCornerButton::section {{ background: {k['surface']}; border: none; }}
QTabWidget::pane {{ border: none; top: 6px; }}
QTabBar::tab {{ background: {k['raised']}; color: {k['text']}; padding: 6px 16px; margin-right: 2px; border-radius: 8px; }}
QTabBar::tab:selected {{ background: {hi}; color: {hit}; }}
QTabBar::tab:hover:!selected {{ background: {k['hover']}; }}
QProgressBar {{ background: {k['raised']}; border: none; border-radius: 4px; }}
QProgressBar::chunk {{ background: {hi}; border-radius: 4px; }}
QSlider::groove:horizontal {{ height: 4px; background: {k['active']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {hi}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {k['text']}; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {k['active']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {QColor(k['muted']).name()}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {k['active']}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; border: none; width: 0; height: 0; }}
QMenu {{ background: {k['raised']}; border: 1px solid {k['border']}; border-radius: 8px; padding: 4px; }}
QMenu::item {{ padding: 6px 22px 6px 12px; border-radius: 6px; }}
QMenu::item:selected {{ background: {k['active']}; }}
QMenu::separator {{ height: 1px; background: {k['border']}; margin: 4px 8px; }}
QMenuBar {{ background: {k['side']}; }}
QMenuBar::item:selected {{ background: {k['hover']}; border-radius: 6px; }}
QSplitter::handle {{ background: transparent; }}
QDialog {{ background: {k['window']}; }}
''')


BUTTON_ICONS = {'Save': 'save', 'Open the folder': 'folder', 'Choose a file...': 'folder', 'Choose files...': 'folder',
                'Remove': 'trash', 'Read again': 'refresh', 'Install': 'download', 'Start production': 'start', 'Move up': 'up', 'Move down': 'down',
                'Add a host': 'add', 'Add as new': 'add', 'Add numbers...': 'add', 'Make the feed': 'publishing',
                'Make a sample': 'voice', 'Send a test': 'phone', 'Check for updates': 'refresh', 'Edit': 'edit',
                'Produce now': 'start', 'Watch': 'play', 'Script': 'episodes', 'Stop': 'stop', 'Cancel the production': 'stop'}


def decorate(root: QWidget):
    """Icons on the usual buttons, the default button of each form as the primary one, secondary text muted."""
    from PySide6.QtWidgets import QLabel, QPushButton
    from .common import t
    names = {t(k): v for k, v in BUTTON_ICONS.items()}
    for b in root.findChildren(QPushButton):
        if b.icon().isNull() and b.text() in names:
            b.setIcon(icon(names[b.text()]))
        if b.isDefault() and not b.property('primary'):
            b.setProperty('primary', True)
            b.setIcon(icon(names.get(b.text(), 'check'), QGuiApplication.palette().color(QPalette.HighlightedText)))
        if not b.text() and not b.accessibleName():
            b.setAccessibleName(b.toolTip() or 'button')
    for lab in root.findChildren(QLabel):
        if not lab.isEnabled() and lab.parent() is not None and lab.parentWidget().isEnabled():
            lab.setEnabled(True); lab.setProperty('muted', True)
