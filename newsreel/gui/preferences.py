"""Preferences of the app itself (not of the channel): its language, light or dark look and the update check. Kept by
the system's own settings store (QSettings: the registry on Windows, a .plist on macOS)."""
from __future__ import annotations

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QVBoxLayout

from .. import appcore, desktop
from .common import t

LANGS = (('', 'Same as the system'), ('en', 'English'), ('pt-BR', 'Português (Brasil)'))
LOOKS = (('', 'Same as the system'), ('light', 'Light'), ('dark', 'Dark'))


def settings() -> QSettings:
    return QSettings('newsreel', 'newsreel')


def app_lang() -> str:
    """The language the app shows: the one chosen in Preferences, else the system's."""
    chosen = settings().value('lang') or ''
    return chosen if chosen in appcore.LANGS else desktop.desktop_lang()


def apply_look(app=None):
    hints = (app or QGuiApplication.instance()).styleHints()
    look = settings().value('look') or ''
    if look == 'light':
        hints.setColorScheme(Qt.ColorScheme.Light)
    elif look == 'dark':
        hints.setColorScheme(Qt.ColorScheme.Dark)
    else:
        hints.unsetColorScheme()


def check_updates_on_start() -> bool:
    return settings().value('check_updates', True, type=bool)


class Preferences(QDialog):
    """Returns accepted with .lang_changed when the language changed (the window is rebuilt in it)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t('Preferences'))
        self.setMinimumWidth(460)
        s = settings()
        lay = QVBoxLayout(self); form = QFormLayout()
        self.lang = QComboBox()
        for code, label in LANGS:
            self.lang.addItem(t(label) if not code else label, code)
        self.lang.setCurrentIndex(max(0, self.lang.findData(s.value('lang') or '')))
        form.addRow(t('Language of newsreel'), self.lang)
        self.look = QComboBox()
        for code, label in LOOKS:
            self.look.addItem(t(label), code)
        self.look.setCurrentIndex(max(0, self.look.findData(s.value('look') or '')))
        form.addRow(t('Appearance'), self.look)
        self.updates = QCheckBox(t('Look for a new version once a day'))
        self.updates.setChecked(check_updates_on_start())
        form.addRow('', self.updates)
        lay.addLayout(form)
        note = QLabel(t('The language of the videos is set per channel, in Channel.')); note.setEnabled(False); note.setWordWrap(True)
        lay.addWidget(note)
        box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        box.accepted.connect(self.save); box.rejected.connect(self.reject)
        lay.addWidget(box)
        self.lang_changed = False

    def save(self):
        s = settings()
        before = app_lang()
        s.setValue('lang', self.lang.currentData()); s.setValue('look', self.look.currentData())
        s.setValue('check_updates', self.updates.isChecked())
        apply_look()
        self.lang_changed = app_lang() != before
        self.accept()
