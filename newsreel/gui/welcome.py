"""The first-run wizard in the native app: what the channel makes, the channel, who writes, the brand, the schedule
and the parts to install. Each step saves when you go on, so closing halfway keeps what was answered."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QLabel, QPushButton, QRadioButton, QScrollArea, QVBoxLayout, QWidget, QWizard, QWizardPage)

from .. import appcore
from .. import config_model as cm
from ..util import cfg
from .common import t

KINDS = (
    ('news-episode', 'Daily news episode', 'The day\'s stories, researched and explained, with vertical Shorts.'),
    ('explainer', 'Explainer', 'One subject explained from the start: what it is, how it works, what to do.'),
    ('tutorial', 'Tutorial', 'Step by step, for someone who wants to do it themselves.'),
    ('ranking', 'List or ranking', 'The best, the worst or the most useful, with the reason for each place.'),
    ('review', 'Product review', 'One product or service: what it does, what it costs, for whom, the verdict.'),
    ('story', 'Story', 'A real case told from the beginning, with what it teaches.'),
    ('curiosities', 'Curiosities', 'Surprising facts about a subject, each one with its source.'),
    ('long-form', 'Long-form video', 'One longer video on a topic, in chapters.'),
    ('podcast', 'Audio podcast', 'An audio episode for the podcast apps, with a simple cover video.'),
)
WRITERS = (('claude', 'Claude Code (best quality; uses your Claude subscription)'),
           ('local', 'A model on this computer (free, private, slower)'),
           ('hybrid', 'Both: the local model drafts and Claude Code reviews'))


def _scroll(w: QWidget) -> QScrollArea:
    s = QScrollArea(); s.setWidgetResizable(True); s.setFrameShape(QScrollArea.NoFrame); s.setWidget(w)
    return s


class _Page(QWizardPage):
    def __init__(self, title, sub, parent=None):
        super().__init__(parent)
        self.setTitle(t(title)); self.setSubTitle(t(sub))
        self.lay = QVBoxLayout(self)
        self.error = QLabel(); self.error.setWordWrap(True); self.error.setStyleSheet('color:#E5534B')

    def fail(self, msg) -> bool:
        self.error.setText(msg); return False


class KindPage(_Page):
    def __init__(self):
        super().__init__('What will the channel make?', 'You can change it later, and each series can make a different kind.')
        self.group = QButtonGroup(self); now = cfg('content.type') or 'news-episode'
        for key, label, about in KINDS:
            b = QRadioButton(t(label)); b.setProperty('kind', key); b.setChecked(key == now); self.group.addButton(b)
            note = QLabel(t(about)); note.setEnabled(False); note.setWordWrap(True); note.setContentsMargins(26, 0, 0, 6)
            self.lay.addWidget(b); self.lay.addWidget(note)
        self.lay.addStretch(1); self.lay.addWidget(self.error)

    def validatePage(self):
        b = self.group.checkedButton()
        kind = b.property('kind') if b else 'news-episode'
        tpl = {'news-episode': 'daily-news', 'long-form': 'long-form', 'podcast': 'podcast'}.get(kind, 'blank')
        r = cm.save({'content': {'type': kind, 'template': tpl}})
        return r.get('ok') or self.fail('; '.join(r.get('errors') or []))


class FormPage(_Page):
    """A settings form of the app (Channel, Brand or Schedule) whose own Save is done by Next."""

    def __init__(self, title, sub, form, patch):
        super().__init__(title, sub)
        self.form, self.patch = form, patch
        for b in form.findChildren(QPushButton):  # Next saves the page
            if b is getattr(form, 'save', None) or b.text() == t('Save'):
                b.hide()
        self.lay.addWidget(_scroll(form), 1); self.lay.addWidget(self.error)

    def validatePage(self):
        try:
            p = self.patch(self.form)
        except ValueError as e:
            return self.fail(str(e))
        r = cm.save(p)
        return r.get('ok') or self.fail('; '.join(r.get('errors') or []))


def _channel_patch(form):
    f = form.fields()
    if not f.get('name', '').strip():
        raise ValueError(t('Give the channel a name.'))
    return appcore.channel_form_patch(f)


def _brand_patch(form):
    form._music_file()
    return {'brand': {**appcore.brand_form_patch(form.fields()), 'music': form.music.currentData() or '',
                      'music_gain': form.music_level.value() / 100, 'sfx_gain': form.sfx_level.value() / 100}}


class WriterPage(_Page):
    def __init__(self):
        super().__init__('Who writes the scripts?', 'Claude Code gives the best scripts. A model on this computer is free and '
                                                    'private, and needs a good graphics card to be fast.')
        self.group = QButtonGroup(self); now = cfg('llm.mode') or 'claude'
        for key, label in WRITERS:
            b = QRadioButton(t(label)); b.setProperty('writer', key); b.setChecked(key == now); self.group.addButton(b); self.lay.addWidget(b)
        self.lay.addStretch(1); self.lay.addWidget(self.error)

    def validatePage(self):
        b = self.group.checkedButton()
        patch, err = appcore._writer_patch(b.property('writer') if b else 'claude')
        if err:
            return self.fail(err)
        r = cm.save(patch)
        return r.get('ok') or self.fail('; '.join(r.get('errors') or []))


class PartsPage(_Page):
    def __init__(self):
        super().__init__('Install what is missing', 'Each part installs here, without opening any window. You can also do it '
                                                    'later from Home.')
        from .production import Parts
        self.parts = Parts(); self.lay.addWidget(self.parts); self.lay.addStretch(1)


class Welcome(QWizard):
    def __init__(self, parent=None):
        super().__init__(parent)
        from .settings import BrandForm, ChannelForm, ScheduleForm
        self.setWindowTitle(t('Welcome to newsreel')); self.setWizardStyle(QWizard.ModernStyle)
        self.setOption(QWizard.NoBackButtonOnStartPage); self.resize(900, 760)
        self.setButtonText(QWizard.FinishButton, t('Start using newsreel')); self.setButtonText(QWizard.NextButton, t('Next'))
        self.setButtonText(QWizard.BackButton, t('Back')); self.setButtonText(QWizard.CancelButton, t('Later'))
        self.addPage(KindPage())
        self.addPage(FormPage('Your channel', 'Its name, who it is for, the language of the videos and the host.', ChannelForm(), _channel_patch))
        self.addPage(WriterPage())
        self.addPage(FormPage('The look', 'Colors, fonts, logo and music. A ready style is the quickest start.', BrandForm(), _brand_patch))
        self.addPage(FormPage('When it goes out', 'The days and times of the episodes and Shorts, and whether you approve each one.',
                              ScheduleForm(), lambda f: appcore.schedule_form_patch(f.fields())))
        self.addPage(PartsPage())
        self.setAttribute(Qt.WA_DeleteOnClose, False)

    def done(self, result):
        from .. import onboard
        try:
            if result == QWizard.Accepted:
                for step in ('template', 'channel', 'llm', 'brand', 'schedule'):
                    onboard.mark(step)
                onboard.note('welcome'); onboard.clear_draft()
                appcore.sync_autorun()
            elif onboard.first_run():
                onboard.note('skipped')
        except (OSError, ValueError):
            pass
        super().done(result)


def needed() -> bool:
    from .. import onboard
    try:
        return onboard.first_run()
    except (OSError, ValueError):
        return False
