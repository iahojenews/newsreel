"""About newsreel and Check for updates: a native dialog with the version, the folders, the creator and the
credits, and the update check against the latest GitHub release."""
from __future__ import annotations

import platform

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QFormLayout, QLabel, QMessageBox,
                               QProgressDialog, QPushButton, QVBoxLayout)

from .. import desktop, util
from .common import in_background, t

CREDITS = (('Voice', 'VoxCPM2 (OpenBMB)'), ('Captions and the voice check', 'Whisper (OpenAI)'),
           ('Local language models', 'Ollama'), ('Video engine', 'HyperFrames, Node.js, Chromium'), ('3D scenes', 'three.js (MIT)'),
           ('Audio and video', 'FFmpeg'), ('Fonts', 'Google Fonts (SIL Open Font License)'),
           ('Interface', 'Qt for Python (PySide6, LGPL)'))


def update_text(u: dict) -> str:
    if u.get('state') == 'new':
        return t('Version {tag} of Newsreel is available (you have {have}).', tag=u['tag'], have=u['have'])
    if u.get('state') == 'current':
        return t('Newsreel {have} is up to date.', have=u['have'])
    return t('Could not reach GitHub to check for updates. Try again later.')


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t('About Newsreel'))
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        head = QLabel('Newsreel'); from .theme import head_font; head.setFont(head_font(head.font(), 1.8))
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
        self.download = QPushButton(t('Download and install')); self.download.hide()
        self.download.clicked.connect(lambda: install_update(self, self.u))
        self.u = {}
        lay.addWidget(self.download)
        repo = f'https://github.com/{desktop.REPO}'
        by = QLabel(f"<b>{t('Created by')}</b><br>{t('Created by Felipe Venturini and kept by the Newsreel contributors.')}"
                    f'<br><a href="{repo}">{repo}</a> · {t("MIT licence")}')
        by.setWordWrap(True); by.setOpenExternalLinks(True); lay.addWidget(by)
        items = ''.join(f'<li>{t(k)}: {v}</li>' for k, v in CREDITS)
        cred = QLabel(f"<b>{t('Credits')}</b><br>{t('Newsreel stands on these open projects. Each one keeps its own licence.')}<ul>{items}</ul>")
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
        self.u = u
        self.check.setEnabled(True)
        self.update_line.setText(update_text(u))
        self.download.setVisible(u.get('state') == 'new')


def install_update(parent, u: dict):
    """Updates newsreel downloading only the files that changed, then opens it again. When that cannot be done
    here (or fails), it falls back to the full installer (install_full)."""
    if not u.get('files_url'):
        install_full(parent, u); return
    dlg = QProgressDialog(t('Updating Newsreel to {tag} (only what changed)...', tag=u['tag']), t('Cancel'), 0, 100, parent)
    dlg.setWindowTitle(t('Update')); dlg.setWindowModality(Qt.WindowModal); dlg.setMinimumDuration(0); dlg.setValue(0)
    bridge = _Progress(); bridge.step.connect(lambda done, total: dlg.setValue(int(done * 100 / total)) if total else None)
    stop = []

    def progress(done, total):
        if stop:
            raise OSError('cancelled')
        bridge.step.emit(done, total)
    dlg.canceled.connect(lambda: stop.append(1))

    def done(r):
        dlg.close()
        if r is None:  # not possible here: the full installer, as before
            install_full(parent, u); return
        size = f"{r['bytes'] / 1e6:.1f} MB" if r['bytes'] >= 1e5 else f"{max(1, round(r['bytes'] / 1e3))} KB"
        QMessageBox.information(parent, t('Update'), t('Newsreel {tag} is installed ({size} downloaded). Newsreel opens again now.',
                                                       tag=u['tag'], size=size))
        desktop.restart_app()
        QApplication.quit()

    def failed(msg):
        dlg.close()
        if stop:
            return
        if QMessageBox.question(parent, t('Update'), t('The quick update did not finish. Download the full installer instead?')
                                + f'\n\n{msg}') == QMessageBox.Yes:
            install_full(parent, u)
    in_background(desktop.update_in_place, u, progress, done=done, failed=failed)


def install_full(parent, u: dict):
    """Downloads the new installer with a progress bar and starts it: it closes newsreel, updates it and opens it
    again (on macOS the disk image opens). Without an installer for this system, the download page opens."""
    if not u.get('url'):
        QDesktopServices.openUrl(QUrl(u.get('page') or desktop.RELEASES)); return
    dlg = QProgressDialog(t('Downloading Newsreel {tag}...', tag=u['tag']), t('Cancel'), 0, 100, parent)
    dlg.setWindowTitle(t('Update')); dlg.setWindowModality(Qt.WindowModal); dlg.setMinimumDuration(0); dlg.setValue(0)
    bridge = _Progress(); bridge.step.connect(lambda done, total: dlg.setValue(int(done * 100 / total)) if total else None)
    stop = []

    def progress(done, total):
        if stop:
            raise OSError('cancelled')
        bridge.step.emit(done, total)
    dlg.canceled.connect(lambda: stop.append(1))

    def done(path):
        dlg.close()
        if QMessageBox.question(parent, t('Update'), t('Newsreel {tag} was downloaded. Install it now? Newsreel closes and opens again by itself.', tag=u['tag'])) \
                == QMessageBox.Yes:
            desktop.run_installer(path)
            QApplication.quit()

    def failed(msg):
        dlg.close()
        if not stop:
            QMessageBox.warning(parent, t('Update'), t('The download failed. Try again later.') + f'\n\n{msg}')
    in_background(desktop.download_update, u['url'], progress, digest=u.get('digest'), done=done, failed=failed)


class _Progress(QObject):
    step = Signal(int, int)


def check_for_updates(parent):
    """Menu > Check for updates: ask GitHub now; when there is a new version, offer to download and install it."""
    def show(u):
        if u.get('state') == 'new':
            if QMessageBox.question(parent, t('Check for updates'), update_text(u) + '\n\n' + t('Download and install it now?')) \
                    == QMessageBox.Yes:
                install_update(parent, u)
        else:
            QMessageBox.information(parent, t('Check for updates'), update_text(u))
    in_background(desktop.check_update, force=True, done=show, failed=lambda _m: show({'state': 'error'}))
