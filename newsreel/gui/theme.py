"""How the app looks: icons, the accent color (the system's or the channel's), text size, contrast and motion.

Everything is read from Preferences and applied to the whole app at once, so every screen follows it."""
from __future__ import annotations

import os
import subprocess
import sys

from PySide6.QtCore import QByteArray, QEasingCurve, QPropertyAnimation, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPalette, QPixmap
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
}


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


def icon(name: str, color=None) -> QIcon:
    if name not in ICONS:
        return QIcon()
    ic = QIcon()
    for s in (16, 18, 24, 32):
        ic.addPixmap(pixmap(name, s, color))
    app = QGuiApplication.instance()
    if app and color is None:  # white on the selected row / primary button
        hi = app.palette().color(QPalette.HighlightedText)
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
    base = app.property('nr_base_point')
    if base is None:
        base = app.font().pointSizeF(); app.setProperty('nr_base_point', base)
    scale = int(s.value('text_size') or 100) / 100
    f = app.font(); f.setPointSizeF(base * scale); app.setFont(f)
    pal = QGuiApplication.palette()
    c = accent(app)
    if c is not None:
        pal.setColor(QPalette.Highlight, c)
        pal.setColor(QPalette.HighlightedText, QColor('#000000') if luminance(c) > .4 else QColor('#ffffff'))
        pal.setColor(QPalette.Link, readable(c, pal.color(QPalette.Window)))
    app.setPalette(pal)
    m = muted(app).name()
    hi = pal.color(QPalette.Highlight).name(); hit = pal.color(QPalette.HighlightedText).name()
    app.setStyleSheet(f'''
QGroupBox {{ border: 1px solid rgba(127,127,127,70); border-radius: 10px; margin-top: 28px; padding-top: 6px; }}
QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top left; left: 2px; top: 2px; padding: 0 2px 6px 2px; }}
QLabel[muted="true"] {{ color: {m}; }}
QFrame#card {{ border: 1px solid rgba(127,127,127,70); border-radius: 10px; background: rgba(127,127,127,18); }}
QFrame#card QLabel {{ background: transparent; border: none; }}
QPushButton[primary="true"] {{ background: {hi}; color: {hit}; border: 1px solid {hi}; border-radius: 6px; padding: 6px 16px; font-weight: 600; }}
QPushButton[primary="true"]:hover {{ background: {QColor(hi).lighter(112).name()}; }}
QPushButton[primary="true"]:disabled {{ background: rgba(127,127,127,60); border-color: transparent; color: {m}; }}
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
