"""Screens that are not native yet: while they are being rebuilt in Qt, a button opens that screen of the previous
interface in the browser, served by this same app on 127.0.0.1 with its access token. Goes away screen by screen."""
from __future__ import annotations

import threading

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton

from .common import Page, t

_SERVER: dict = {}
_LOCK = threading.Lock()


def web_url(path: str) -> str:
    """Starts the local web UI once (in a thread of this app) and returns the address of one of its pages."""
    with _LOCK:
        if not _SERVER:
            import time

            import uvicorn

            from .. import desktop, serve
            port = desktop.free_port()
            token = serve.serve_token('127.0.0.1')
            server = uvicorn.Server(uvicorn.Config(serve.create_app(token, '127.0.0.1', port), host='127.0.0.1', port=port,
                                                   log_level='warning', proxy_headers=False, server_header=False))
            threading.Thread(target=server.run, daemon=True).start()
            for _ in range(200):
                if server.started:
                    break
                time.sleep(.05)
            _SERVER.update(port=port, token=token)
    sep = '&' if '?' in path else '?'
    return f"http://127.0.0.1:{_SERVER['port']}{path}{sep}token={_SERVER['token']}"


class LegacyPage(Page):
    """A screen still in the previous interface."""

    def __init__(self, key: str, title: str, about: str, path: str, parent=None):
        self.title, self.about, self.path = title, about, path
        super().__init__(parent)

    def build(self):
        note = QLabel(t('This screen is being rebuilt in the new interface. Until then it opens in the previous one.'))
        note.setWordWrap(True); self.body.addWidget(note)
        row = QHBoxLayout(); b = QPushButton(t('Open {screen}', screen=t(self.title))); b.setDefault(True)
        b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(web_url(self.path))))
        row.addWidget(b); row.addStretch(1); self.body.addLayout(row)


# key, title, about, path of the previous interface
SCREENS = (('voice', 'Voice', 'The host\'s voice: settings, your own recordings and a sample.', '/voice'),
           ('sources', 'Sources', 'The news sources the research reads first.', '/sources'),
           ('topics', 'Topics', 'Topics you want this channel to cover, in order.', '/topics'),
           ('model', 'Model', 'Which model writes the scripts, and the local models.', '/model'),
           ('publishing', 'Publishing', 'Accounts, the publishing queue and tokens.', '/setup?step=accounts'),
           ('learning', 'Learning', 'Metric readings, experiments and the golden set.', '/learning'),
           ('backups', 'Backups', 'Earlier versions of the configuration, to restore.', '/backups'))
