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
        self.accent = QComboBox()
        self.accent.addItem(t('Neutral (the system color)'), 'system'); self.accent.addItem(t('The colors of the channel'), 'channel')
        self.accent.setCurrentIndex(max(0, self.accent.findData(s.value('accent') or 'system')))
        form.addRow(t('Accent color'), self.accent)
        self.size = QComboBox()
        for pct in (90, 100, 110, 125, 140):
            self.size.addItem(f'{pct}%', pct)
        self.size.setCurrentIndex(max(0, self.size.findData(int(s.value('text_size') or 100))))
        form.addRow(t('Text size'), self.size)
        self.motion = QComboBox()
        for code, label in (('', 'Same as the system'), ('on', 'Always on'), ('off', 'Always off')):
            self.motion.addItem(t(label), code)
        self.motion.setCurrentIndex(max(0, self.motion.findData(s.value('motion') or '')))
        form.addRow(t('Animations'), self.motion)
        self.updates = QCheckBox(t('Look for a new version once a day'))
        self.updates.setChecked(check_updates_on_start())
        form.addRow('', self.updates)
        self.advanced = QCheckBox(t('Advanced mode: show every screen and the technical settings'))
        self.advanced.setChecked(s.value('advanced', False, type=bool))
        form.addRow('', self.advanced)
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
        look_before = (s.value('look') or '', s.value('accent') or 'system', int(s.value('text_size') or 100))
        s.setValue('lang', self.lang.currentData()); s.setValue('look', self.look.currentData())
        s.setValue('accent', self.accent.currentData()); s.setValue('text_size', self.size.currentData())
        s.setValue('motion', self.motion.currentData())
        s.setValue('check_updates', self.updates.isChecked())
        adv_changed = s.value('advanced', False, type=bool) != self.advanced.isChecked()
        s.setValue('advanced', self.advanced.isChecked())
        apply_look()
        from . import theme
        from PySide6.QtWidgets import QApplication
        theme.apply(QApplication.instance())
        look_now = (s.value('look') or '', s.value('accent') or 'system', int(s.value('text_size') or 100))
        self.lang_changed = app_lang() != before or look_now != look_before or adv_changed  # the window is drawn again
        self.accept()
