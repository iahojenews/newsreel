"""About newsreel and Check for updates: a native dialog with the version, the folders, the creator and the
credits, and the update check against the latest GitHub release."""
from __future__ import annotations

import platform

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QLabel, QMessageBox, QPushButton,
                               QVBoxLayout)

from .. import desktop, util
from .common import in_background, t

CREDITS = (('Voice', 'VoxCPM2 (OpenBMB)'), ('Captions and the voice check', 'Whisper (OpenAI)'),
           ('Local language models', 'Ollama'), ('Video engine', 'HyperFrames, Node.js, Chromium'),
           ('Audio and video', 'FFmpeg'), ('Fonts', 'Google Fonts (SIL Open Font License)'),
           ('Interface', 'Qt for Python (PySide6, LGPL)'))


def update_text(u: dict) -> str:
    if u.get('state') == 'new':
        return t('Version {tag} of newsreel is available (you have {have}).', tag=u['tag'], have=u['have'])
    if u.get('state') == 'current':
        return t('newsreel {have} is up to date.', have=u['have'])
    return t('Could not reach GitHub to check for updates. Try again later.')


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t('About newsreel'))
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        head = QLabel('newsreel'); f = head.font(); f.setPointSizeF(f.pointSizeF() * 1.8); f.setBold(True); head.setFont(f)
        lay.addWidget(head)
        sub = QLabel(t('Posts, videos and podcasts made on your own computer, with no paid AI licence required.'))
        sub.setWordWrap(True); lay.addWidget(sub)
        form = QFormLayout()
        form.addRow(t('Version'), QLabel(desktop.version()))
        form.addRow(t('System'), QLabel(f'{platform.system()} {platform.release()}'))
        for label, path in ((t('Installed in'), util.ROOT), (t('Channel data in'), util.data_dir())):
            link = QLabel(f'<a href="{QUrl.fromLocalFile(str(path)).toString()}">{path}</a>')
            link.setOpenExternalLinks(True); link.setWordWrap(True); form.addRow(label, link)
        lay.addLayout(form)
        self.update_line = QLabel(); self.update_line.setWordWrap(True); lay.addWidget(self.update_line)
        self.download = QPushButton(t('Open the download page')); self.download.hide()
        self.download.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(desktop.RELEASES)))
        lay.addWidget(self.download)
        repo = f'https://github.com/{desktop.REPO}'
        by = QLabel(f"<b>{t('Created by')}</b><br>{t('Created by Felipe Venturini, for the IA Hoje channel, and kept by the newsreel contributors.')}"
                    f'<br><a href="{repo}">{repo}</a> · {t("MIT licence")}')
        by.setWordWrap(True); by.setOpenExternalLinks(True); lay.addWidget(by)
        items = ''.join(f'<li>{t(k)}: {v}</li>' for k, v in CREDITS)
        cred = QLabel(f"<b>{t('Credits')}</b><br>{t('newsreel stands on these open projects. Each one keeps its own licence.')}<ul>{items}</ul>")
        cred.setWordWrap(True); lay.addWidget(cred)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        self.check = buttons.addButton(t('Check for updates'), QDialogButtonBox.ActionRole)
        self.check.clicked.connect(lambda: self.run_check(force=True))
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.run_check(force=False)

    def run_check(self, force: bool):
        self.check.setEnabled(False)
        self.update_line.setText(t('Checking for updates...'))
        in_background(desktop.check_update, force=force, done=self.show_update,
                      failed=lambda _m: self.show_update({'state': 'error'}))

    def show_update(self, u: dict):
        self.check.setEnabled(True)
        self.update_line.setText(update_text(u))
        self.download.setVisible(u.get('state') == 'new')


def check_for_updates(parent):
    """Menu > Check for updates: ask GitHub now and say the answer in a native message box."""
    def show(u):
        if u.get('state') == 'new':
            if QMessageBox.question(parent, t('Check for updates'), update_text(u) + '\n\n' + t('Open the download page?')) \
                    == QMessageBox.Yes:
                QDesktopServices.openUrl(QUrl(desktop.RELEASES))
        else:
            QMessageBox.information(parent, t('Check for updates'), update_text(u))
    in_background(desktop.check_update, force=True, done=show, failed=lambda _m: show({'state': 'error'}))
