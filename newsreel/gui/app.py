"""Starts the native app: one instance per computer, the system's language, look and light/dark mode, the
newsreel icon, and ffmpeg put on the path in the background."""
from __future__ import annotations

import os
import sys
import threading

from .. import appcore, desktop, winproc
from ..util import ROOT


def icon_path():
    mac = ROOT / 'packaging' / 'mac' / 'newsreel.icns'
    win = ROOT / 'packaging' / 'windows' / 'newsreel.ico'
    svg = ROOT / 'packaging' / 'icon.svg'
    for p in ((mac,) if sys.platform == 'darwin' else (win,)) + (svg,):
        if p.exists():
            return p
    return None


def splash(app):
    """Shown the moment the app starts, before the screens are built: the icon, the name and "Opening..."."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
    from PySide6.QtWidgets import QSplashScreen
    from .theme import BRAND, head_font
    pix = QPixmap(420, 240); pix.fill(QColor(BRAND['ink']))
    p = QPainter(pix); p.setRenderHint(QPainter.Antialiasing)
    ico = app.windowIcon().pixmap(72, 72)
    p.drawPixmap(174, 44, ico)
    f = QFont(app.font()); f.setPointSize(20); f = head_font(f)
    p.setPen(QColor(BRAND['cream'])); p.setFont(f)
    p.drawText(pix.rect().adjusted(0, 120, 0, -60), Qt.AlignHCenter | Qt.AlignTop, 'newsreel')
    f = QFont(app.font()); f.setPointSize(10); p.setFont(f); p.setPen(QColor(BRAND['peach']))
    p.drawText(pix.rect().adjusted(0, 168, 0, -20), Qt.AlignHCenter | Qt.AlignTop, appcore.t('Opening...'))
    p.end()
    s = QSplashScreen(pix, Qt.WindowStaysOnTopHint)
    s.show(); app.processEvents()
    return s


def run(argv=None) -> int:
    from PySide6.QtCore import QDir, QLockFile
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication, QMessageBox

    desktop.console_or_log()
    winproc.hide_consoles()
    desktop.window_icon()  # the taskbar groups the window as newsreel, not as python
    app = QApplication(sys.argv if argv is None else ['newsreel', *argv])
    app.setApplicationName('newsreel'); app.setApplicationDisplayName('Newsreel')
    app.setOrganizationName('newsreel'); app.setApplicationVersion(desktop.version())
    app.setDesktopFileName('newsreel')
    ico = icon_path()
    if ico:
        app.setWindowIcon(QIcon(str(ico)))
    from .preferences import app_lang, apply_look
    appcore._LANG.set(app_lang())
    apply_look(app)

    lock = QLockFile(os.path.join(QDir.tempPath(), 'newsreel-app.lock'))
    if not lock.tryLock(100):
        QMessageBox.information(None, 'Newsreel', appcore.t('Newsreel is already open.'))
        return 0
    s = splash(app)

    threading.Thread(target=desktop.tools_on_path, daemon=True).start()  # ffmpeg download never blocks the window
    threading.Thread(target=desktop.mac_bundle_refresh, daemon=True).start()  # the Dock shows the current icon and name
    threading.Thread(target=desktop.shortcut_app_id, daemon=True).start()  # the taskbar shows newsreel's icon, not pythonw's

    from PySide6.QtCore import QSettings
    from .. import channels
    last = QSettings('newsreel', 'newsreel').value('channel', '') or None
    if last and any(c['name'] == last for c in channels.all_channels()):
        channels.use(last)
    from .common import apply_style
    apply_style(app)  # after the channel, whose colors may tint the app
    from .window import MainWindow
    w = MainWindow()
    w.show()
    s.finish(w)
    from . import welcome
    if welcome.needed():
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, w.show_welcome)
    return app.exec()
