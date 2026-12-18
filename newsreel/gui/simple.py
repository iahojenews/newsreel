"""The simple mode of the app, for people who are not technical: a short menu, the channel set up as steps, plain
words instead of tool names, and progress instead of raw logs. Advanced mode (Preferences) shows every screen and
setting as before. Simple mode is the default."""
from __future__ import annotations

import re

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QFrame, QGroupBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import appcore
from ..util import cfg
from .common import Page, t

# The screens on the menu in simple mode, in this order; the rest open from My channel or only in advanced mode.
SIMPLE_NAV = ('home', 'episodes', 'topics', 'mychannel', 'publishing', 'results')
# Screens that open from a step of My channel: in simple mode they show "Back to My channel" on top.
CHANNEL_STEPS = ('channel', 'brand', 'voice', 'schedule', 'sources', 'setup')
# Sections that only matter to someone who wants to fine-tune: hidden in simple mode, by their (English) title.
ADVANCED_SECTIONS = {
    'voice': ('Reading', 'More hosts', 'Avatar (optional)'),
    'brand': ('Music and effects',),
    'publishing': ('Publishing queue', 'Podcast (audio only)'),
    'schedule': ('Shorts during the day',),
}


def settings() -> QSettings:
    return QSettings('newsreel', 'newsreel')


def is_advanced() -> bool:
    return settings().value('advanced', False, type=bool)


def set_advanced(on: bool):
    settings().setValue('advanced', bool(on))


def apply_sections(key: str, page: QWidget, advanced: bool | None = None):
    """Shows or hides the fine-tuning sections of a screen for the current mode."""
    adv = is_advanced() if advanced is None else advanced
    titles = {t(x) for x in ADVANCED_SECTIONS.get(key, ())}
    for box in page.findChildren(QGroupBox):
        if box.title() in titles:
            box.setVisible(adv)
    for w in page.findChildren(QWidget):  # widgets a screen marked as technical (a log, a command line, an address)
        if w.property('advanced') or w.property('simple'):
            show = adv if w.property('advanced') else not adv
            # a long checkbox was wrapped into a row with its own label (common.wrap_check): the row goes with it
            (w.parentWidget() if w.property('wrapped') is not None else w).setVisible(show)
            w.setVisible(show)


def advanced_only(*widgets):
    """Marks widgets as technical: shown only in advanced mode (apply_sections hides them in simple mode)."""
    for w in widgets:
        w.setProperty('advanced', True)
        if not is_advanced():
            w.setVisible(False)
    return widgets[0] if len(widgets) == 1 else widgets


def simple_only(*widgets):
    """The plain stand-in of something technical: shown only in simple mode."""
    for w in widgets:
        w.setProperty('simple', True)
        if is_advanced():
            w.setVisible(False)
    return widgets


_PATH = re.compile(r'''(?:[A-Za-z]:\\|\\\\|~[\\/]|/(?:home|Users|tmp|var|mnt|opt)/)[^\s"'<>|]*[^\s"'<>|.,;:)]''')


def no_paths(text: str) -> str:
    """A message for a person never shows a folder path (it stays in the technical report)."""
    out = _PATH.sub('', text or '')
    out = re.sub(r'[;:,]?\s*(?:see|veja|ver|em|in)\s*(?=[.;,)]|$)', '', out, flags=re.I)
    out = re.sub(r'\s+([.;,)])', r'\1', re.sub(r'\s{2,}', ' ', out))
    return out.strip(' ;:,')


def friendly_name(who: str) -> str:
    """A greeting never says root or admin: a system account is not a person's name."""
    return '' if (who or '').strip().lower() in ('', 'root', 'admin', 'administrator', 'administrador', 'user', 'usuario', 'usuário') else who


class StepCard(QFrame):
    """One step of setting up the channel: its number, what it is, how it stands in plain words and one button."""

    def __init__(self, number: int, title: str, on_open, parent=None):
        super().__init__(parent)
        self.setObjectName('card')
        lay = QHBoxLayout(self); lay.setContentsMargins(18, 16, 18, 16); lay.setSpacing(16)
        self.badge = QLabel(str(number)); self.badge.setFixedSize(34, 34); self.badge.setAlignment(Qt.AlignCenter)
        f = self.badge.font(); f.setBold(True); self.badge.setFont(f)
        col = QVBoxLayout(); col.setSpacing(3)
        self.head = QLabel(t(title)); f = self.head.font(); f.setBold(True); f.setPointSizeF(f.pointSizeF() * 1.12); self.head.setFont(f)
        self.line = QLabel(); self.line.setWordWrap(True); self.line.setProperty('muted', True)
        col.addWidget(self.head); col.addWidget(self.line)
        self.button = QPushButton(); self.button.setCursor(Qt.PointingHandCursor); self.button.setMinimumWidth(120)
        self.button.clicked.connect(on_open)
        lay.addWidget(self.badge, 0, Qt.AlignTop); lay.addLayout(col, 1); lay.addWidget(self.button, 0, Qt.AlignVCenter)

    def fill(self, ok: bool, line: str, number: int):
        self.line.setText(line)
        self.badge.setText('✓' if ok else str(number))
        pal = self.palette(); hi = pal.color(pal.ColorRole.Highlight).name(); on = pal.color(pal.ColorRole.HighlightedText).name()
        mid = pal.color(pal.ColorRole.Mid).name()
        self.badge.setStyleSheet(f'border-radius:17px; background:{hi}; color:{on};' if ok else
                                 f'border-radius:17px; border:2px solid {mid};')
        self.button.setText(t('Change') if ok else t('Set up'))
        self.button.setDefault(not ok); self.button.setProperty('primary', not ok)
        self.button.style().unpolish(self.button); self.button.style().polish(self.button)


def _language_label(code: str) -> str:
    return {'pt-BR': t('Portuguese (Brazil)'), 'en-US': t('English (US)'), 'es-ES': t('Spanish')}.get(code, code)


def channel_steps() -> list[dict]:
    """The steps of My channel with whether each is done and one sentence on how it stands."""
    news = appcore.is_news_channel()
    name = cfg('channel.name') or ''
    host = cfg('host.name') or ''
    host = '' if host == 'Narrator' else host
    sources = [s for s in (cfg('sources') or []) if isinstance(s, dict) and s.get('enabled', True)]
    try:
        parts = appcore._parts(appcore.local_model_needed())
    except Exception:  # noqa: BLE001 - the step list must not take the screen down
        parts = []
    missing = [t(p['label']) for p in parts if not p['ok']]
    days = cfg('schedule.days') or []
    steps = [
        {'key': 'channel', 'title': 'About the channel', 'ok': bool(name),
         'line': (t('{name}, in {lang}.', name=name, lang=_language_label(cfg('channel.language') or ''))
                  + (' ' + t('Presented by {host}.', host=host) if host else '')) if name else t('Give the channel a name and say who it is for.')},
        {'key': 'brand', 'title': 'Look of the videos', 'ok': bool(cfg('brand.logo')),
         'line': t('Logo, colors and fonts are set.') if cfg('brand.logo') else t('Add your logo and choose the colors of the videos.')},
        {'key': 'voice', 'title': 'Voice of the presenter', 'ok': appcore._voice_ok(),
         'line': t('The voice is ready. You can hear a sample.') if appcore._voice_ok() else
         t('Record or choose a short recording of the voice that will narrate the videos.')},
        {'key': 'schedule', 'title': 'When episodes come out', 'ok': bool(days),
         'line': appcore.schedule_summary() if days else t('Choose the days and the time of the episodes.')},
    ]
    if news:
        steps.append({'key': 'sources', 'title': 'Where the news comes from', 'ok': bool(sources),
                      'line': t('{n} news sites are read every day.', n=len(sources)) if sources else
                      t('Choose the news sites the channel follows.')})
    steps.append({'key': 'setup', 'title': 'Prepare this computer', 'ok': not missing,
                  'line': t('Everything needed to make the videos is installed.') if not missing else
                  t('Still missing: {parts}. It installs by itself; it only takes a while.', parts=', '.join(missing))})
    return steps


class MyChannelPage(Page):
    """Setting up the channel as a short list of steps: each one says how it stands and opens its screen."""
    title = 'My channel'
    about = 'Everything your channel needs, step by step. Change any step whenever you want.'

    def __init__(self, go, parent=None):
        self.go = go
        super().__init__(parent)

    def build(self):
        self.progress = QLabel(); self.progress.setProperty('muted', True); self.body.addWidget(self.progress)
        self.cards = {}
        self.list = QVBoxLayout(); self.list.setSpacing(10); self.body.addLayout(self.list)
        for i, s in enumerate(channel_steps(), 1):
            card = StepCard(i, s['title'], lambda _c=False, k=s['key']: self.go(k))
            self.cards[s['key']] = card; self.list.addWidget(card)
        self.refresh()

    def refresh(self):
        steps = channel_steps()
        done = sum(1 for s in steps if s['ok'])
        self.progress.setText(t('Your channel is ready.') if done == len(steps) else
                              t('{done} of {total} steps done.', done=done, total=len(steps)))
        for i, s in enumerate(steps, 1):
            card = self.cards.get(s['key'])
            if card is not None:
                card.fill(s['ok'], s['line'], i)


class SetupPage(Page):
    """Prepare this computer, in simple mode: each part in plain words with Install and a progress bar."""
    title = 'Prepare this computer'
    about = 'The programs that make the voice, the subtitles and the video run on this computer. Install each one once.'

    def build(self):
        from .production import Parts
        box = QGroupBox(); bl = QVBoxLayout(box)
        self.parts = Parts(); bl.addWidget(self.parts)
        self.body.addWidget(box)
        note = QLabel(t('Downloads can be large (the voice is about 8 GB). You can keep using the app while they install.'))
        note.setWordWrap(True); note.setProperty('muted', True); self.body.addWidget(note)

    def refresh(self):
        self.parts.state = None; self.parts.refresh()
