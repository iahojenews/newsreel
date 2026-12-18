"""The first-run wizard in the native app: what the channel makes, the channel, who writes (checked on this computer),
the voice with its consent, the sources or the first topics, the brand, the schedule, the parts to install and a test.
Each step saves when you go on, so closing halfway keeps what was answered. It also opens for a new channel."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPlainTextEdit, QPushButton, QRadioButton, QScrollArea, QVBoxLayout, QWidget, QWizard, QWizardPage)

from .. import appcore
from .. import config_model as cm
from ..util import cfg
from .common import in_background, t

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
           ('codex', 'Codex (uses your ChatGPT or OpenAI sign-in)'),
           ('local', 'A model on this computer (free, private, slower)'),
           ('hybrid', 'Both: the local model drafts and Claude Code reviews'),
           ('cloud', 'A cloud model with your own key (OpenAI, Gemini, OpenRouter...)'))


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
        super().__init__('Who writes the scripts?', 'Claude Code or Codex give the best scripts. A model on this computer is free and '
                                                    'private, and needs a good graphics card to be fast. Each stage can use a '
                                                    'different AI later, in Model.')
        from .. import llm
        self.group = QButtonGroup(self)
        chosen = {appcore.stage_value(c or {}) for c in (cfg('llm.stages') or {}).values()} - {''}
        one = next(iter(chosen)) if len(chosen) == 1 else ''
        now = 'codex' if one == 'codex-cli' else 'cloud' if one.startswith('cloud:') else (cfg('llm.mode') or 'claude')
        for key, label in WRITERS:
            b = QRadioButton(t(label)); b.setProperty('writer', key); b.setChecked(key == now); self.group.addButton(b); self.lay.addWidget(b)
        self.cloud = QWidget(); cl = QHBoxLayout(self.cloud); cl.setContentsMargins(26, 0, 0, 0)
        from PySide6.QtWidgets import QComboBox
        self.cloud_name = QComboBox()
        for k, v in llm.CLOUDS.items():
            self.cloud_name.addItem(v[0], k)
        self.key = QLineEdit(); self.key.setEchoMode(QLineEdit.Password); self.key.setPlaceholderText(t('paste the key'))
        cl.addWidget(self.cloud_name); cl.addWidget(self.key, 1); self.lay.addWidget(self.cloud)
        self.status = QLabel(); self.status.setWordWrap(True); self.lay.addWidget(self.status)
        self.hw = QLabel(); self.hw.setWordWrap(True); self.hw.setEnabled(False); self.lay.addWidget(self.hw)
        self.lay.addStretch(1); self.lay.addWidget(self.error)
        if one.startswith('cloud:'):
            self.cloud_name.setCurrentIndex(max(0, self.cloud_name.findData(one[6:])))
        self.group.buttonToggled.connect(lambda *_: self.check())
        self.cloud_name.currentIndexChanged.connect(lambda *_: self.check())
        self.check()

    def writer(self) -> str:
        b = self.group.checkedButton(); w = b.property('writer') if b else 'claude'
        return f'cloud:{self.cloud_name.currentData()}' if w == 'cloud' else w

    def check(self):
        w = self.writer()
        self.cloud.setVisible(w.startswith('cloud:'))
        self.status.setText(t('Checking this computer...')); self.hw.setText('')
        from .. import setup_checks

        def show(r):
            if w != self.writer():
                return
            self.status.setText(('✓ ' if r['ok'] else '⚠ ') + t(r['message'])); self.hw.setText(t(r['hardware']) if r['hardware'] else '')
        in_background(setup_checks.writer_status, w, done=show, failed=lambda m: self.status.setText(m))

    def validatePage(self):
        from .. import llm, setup_checks
        w = self.writer()
        if w.startswith('cloud:') and self.key.text().strip():
            try:
                llm.save_api_key(w[6:], self.key.text().strip()); self.key.clear()
            except (SystemExit, OSError) as e:
                return self.fail(str(e))
        st = setup_checks.writer_status(w, recommend=lambda: {})
        if not st['ok']:
            return self.fail(t(st['message']))
        patch, err = appcore._writer_patch(w)
        if err:
            return self.fail(err)
        r = cm.save(patch)
        return r.get('ok') or self.fail('; '.join(r.get('errors') or []))


class VoicePage(_Page):
    """The host's voice: the voice model's own, or the owner's (a file or a recording here), with the consent."""

    def __init__(self):
        super().__init__('The voice of the host', 'Use the voice model\'s own voice, or your voice: choose a clean recording '
                                                  '(10 to 30 seconds, one person, no music) or record it here.')
        from .. import setup_checks
        self.model = QRadioButton(t('The voice model\'s own voice'))
        self.mine = QRadioButton(t('My voice (or a voice I have consent to use)'))
        has = bool(cfg('voice.reference_wav'))
        (self.mine if has else self.model).setChecked(True)
        self.lay.addWidget(self.model); self.lay.addWidget(self.mine)
        row = QHBoxLayout()
        self.pick = QPushButton(t('Choose a recording...')); self.rec = QPushButton(t('Record 25 seconds now'))
        row.addWidget(self.pick); row.addWidget(self.rec); row.addStretch(1); self.lay.addLayout(row)
        self.file = QLabel(t('Reference saved.') if has else ''); self.file.setWordWrap(True); self.lay.addWidget(self.file)
        self.read_me = QLabel(t('While recording, read in your normal voice: "Good morning. These are the stories of the day, explained '
                                'calmly, with the source of each one. Let us start with the most important."'))
        self.read_me.setWordWrap(True); self.read_me.setEnabled(False); self.lay.addWidget(self.read_me)
        self.consent = QCheckBox(t(setup_checks.CONSENT)); self.consent.setChecked(bool((cfg('voice.consent') or {}).get('by')))
        self.lay.addWidget(self.consent)
        self.who = QLineEdit(); self.who.setPlaceholderText(t('Your name, as the person who confirms'))
        self.who.setText((cfg('voice.consent') or {}).get('by') or ''); self.lay.addWidget(self.who)
        self.lay.addStretch(1); self.lay.addWidget(self.error)
        self.src = None
        self.pick.clicked.connect(self.choose); self.rec.clicked.connect(self.record)
        for w in (self.model, self.mine):
            w.toggled.connect(self.show_mine)
        self.show_mine()

    def show_mine(self, *_):
        on = self.mine.isChecked()
        for w in (self.pick, self.rec, self.file, self.read_me, self.consent, self.who):
            w.setVisible(on)

    def choose(self):
        name, _ = QFileDialog.getOpenFileName(self, t('Reference voice'), '', t('Audio') + ' (*.wav *.mp3 *.m4a *.ogg *.flac)')
        if name:
            self.src = name; self.file.setText(name)

    def record(self):
        from .. import setup_checks
        self.rec.setEnabled(False); self.file.setText(t('Recording... read the text below until it stops (25 seconds).'))

        def done(r):
            self.rec.setEnabled(True); self.src = r['file']; self.file.setText(t('Recorded: {file}', file=r['file']))

        def failed(m):
            self.rec.setEnabled(True); self.file.setText(t(m))
        in_background(setup_checks.record, 25, done=done, failed=failed)

    def validatePage(self):
        from .. import setup_checks
        if self.model.isChecked():
            r = cm.save({'voice': {'reference_wav': ''}})
            return r.get('ok') or self.fail('; '.join(r.get('errors') or []))
        if not self.src and not cfg('voice.reference_wav'):
            return self.fail(t('Choose or record the voice first, or use the voice model\'s own voice.'))
        if not self.consent.isChecked() or not self.who.text().strip():
            return self.fail(t('Confirm the consent and write your name to use this voice.'))
        try:
            patch = (setup_checks.set_reference(self.src, self.who.text()) if self.src else
                     {'voice': {'consent': setup_checks.consent(self.who.text())}})
        except (ValueError, OSError, FileNotFoundError) as e:
            return self.fail(str(e))
        r = cm.save(patch)
        return r.get('ok') or self.fail('; '.join(r.get('errors') or []))


class ContentPage(_Page):
    """Where the news comes from (a news channel) or the first topics (every other kind)."""

    def __init__(self):
        super().__init__('Where the news comes from', '')
        self.note = QLabel(); self.note.setWordWrap(True); self.lay.addWidget(self.note)
        self.text = QPlainTextEdit(); self.lay.addWidget(self.text, 1)
        row = QHBoxLayout()
        self.check_b = QPushButton(t('Check these sources')); self.suggest_b = QPushButton(t('Suggest sources'))
        row.addWidget(self.check_b); row.addWidget(self.suggest_b); row.addStretch(1); self.lay.addLayout(row)
        self.found = QListWidget(); self.found.setMaximumHeight(170); self.lay.addWidget(self.found)
        self.lay.addWidget(self.error)
        self.checked = {}
        self.check_b.clicked.connect(self.check); self.suggest_b.clicked.connect(self.suggest)

    def initializePage(self):
        news = appcore.is_news_channel()
        self.news = news
        for w in (self.check_b, self.suggest_b, self.found):
            w.setVisible(news)
        if news:
            self.setTitle(t('Where the news comes from'))
            self.setSubTitle(t('The sites and feeds the research reads first, one address per line. Check them to see which ones '
                               'have news from the last two days. Without sources, the research guesses feeds and searches the news.'))
            self.note.setText('')
            self.text.setPlainText('\n'.join(str(s.get('url')) for s in cfg('sources') or []))
        else:
            from .. import topics
            self.setTitle(t('The first topics'))
            self.setSubTitle(t('This kind of channel needs a topic for each episode. Write the first ones, one per line, in the order '
                               'you want them. You can change them later in Topics.'))
            self.note.setText('')
            self.text.setPlainText('\n'.join(x['subject'] for x in topics.listing()['topics']))

    def urls(self):
        return [u.strip() for u in self.text.toPlainText().splitlines() if u.strip()]

    def check(self):
        from .. import setup_checks
        self.found.clear()
        for u in self.urls():
            it = QListWidgetItem(t('Checking {url}...', url=u)); self.found.addItem(it)

            def done(r, it=it):
                self.checked[r['url']] = r
                it.setText((f"✓ {r['title'] or r['url']} · " + t('{n} news from the last two days', n=r['recent'])) if r['feed'] else
                           f"✗ {r['url']} · {t(r['error'] or '')}")
            in_background(setup_checks.check_source, u, done=done, failed=lambda m, it=it: it.setText(f'✗ {m}'))

    def suggest(self):
        from .. import setup_checks
        self.suggest_b.setEnabled(False); self.note.setText(t('Asking the research model for the outlets of this beat...'))

        def done(feeds):
            self.suggest_b.setEnabled(True)
            have = set(self.urls())
            self.text.setPlainText('\n'.join([*self.urls(), *[f for f in feeds if f not in have]]))
            self.note.setText(t('{n} sources suggested and checked. Remove the ones you do not want.', n=len(feeds)))

        def failed(m):
            self.suggest_b.setEnabled(True); self.note.setText(t('Could not suggest sources: {e}', e=m))
        in_background(setup_checks.suggest_sources, done=done, failed=failed)

    def validatePage(self):
        from .. import setup_checks
        from .forms import rule_url
        if not self.news:
            setup_checks.add_topics(self.text.toPlainText())
            return True
        wrong = next((u for u in self.urls() if rule_url(u)), None)
        if wrong:
            return self.fail(t('{u} is not a web address. Start it with http:// or https://.', u=wrong))
        known = {str(s.get('url')).rstrip('/'): s for s in cfg('sources') or []}
        rows, seen = [], set()
        for u in self.urls():
            c = self.checked.get(u)
            entry = known.get(u.rstrip('/')) or (setup_checks.source_entry(c) if c and c.get('feed') else setup_checks.source_entry({'url': u}))
            key = str(entry['url']).rstrip('/')
            if key in seen:
                continue
            seen.add(key)
            names = {r['name'].casefold() for r in rows}
            if entry['name'].casefold() in names:
                entry = {**entry, 'name': f"{entry['name']} {len(rows) + 1}"}
            rows.append(entry)
        r = cm.save({'sources': rows}, replace=('sources',))
        return r.get('ok') or self.fail('; '.join(r.get('errors') or []))


class PartsPage(_Page):
    def __init__(self):
        super().__init__('Install what is missing', 'Each part installs here, without opening any window. You can also do it '
                                                    'later from Home.')
        from .production import Parts
        self.parts = Parts(); self.lay.addWidget(self.parts)
        test = QLabel(t('When the parts are in, test them: hear the voice and see the look on a sample video.'))
        test.setWordWrap(True); self.lay.addWidget(test)
        row = QHBoxLayout()
        self.voice_b = QPushButton(t('Hear the voice')); self.look_b = QPushButton(t('See the look on a video'))
        row.addWidget(self.voice_b); row.addWidget(self.look_b); row.addStretch(1); self.lay.addLayout(row)
        self.test_line = QLabel(); self.test_line.setWordWrap(True); self.lay.addWidget(self.test_line)
        self.voice_b.clicked.connect(lambda: self.test('preview-voice')); self.look_b.clicked.connect(lambda: self.test('preview-brand'))
        self.lay.addStretch(1)

    def test(self, action):
        missing = self.parts.missing()
        if missing:
            self.test_line.setText(t('Install these first: {parts}', parts=', '.join(missing))); return
        try:
            appcore.start_job(action)
        except ValueError as e:
            self.test_line.setText(str(e)); return
        from .. import onboard
        onboard.mark('test', action=action)
        self.test_line.setText(t('The test is running. When it finishes, open it in Tools (it takes a minute or two the first time).'))


class Welcome(QWizard):
    def __init__(self, parent=None):
        super().__init__(parent)
        from .settings import BrandForm, ChannelForm, ScheduleForm
        self.setWindowTitle(t('Welcome to Newsreel')); self.setWizardStyle(QWizard.ModernStyle)
        self.setOption(QWizard.NoBackButtonOnStartPage); self.resize(900, 760)
        self.setButtonText(QWizard.FinishButton, t('Start using Newsreel')); self.setButtonText(QWizard.NextButton, t('Next'))
        self.setButtonText(QWizard.BackButton, t('Back')); self.setButtonText(QWizard.CancelButton, t('Later'))
        self.addPage(KindPage())
        self.addPage(FormPage('Your channel', 'Its name, who it is for, the language of the videos and the host.', ChannelForm(), _channel_patch))
        self.addPage(WriterPage())
        self.addPage(VoicePage())
        self.addPage(ContentPage())
        self.addPage(FormPage('The look', 'Colors, fonts, logo and music. A ready style is the quickest start.', BrandForm(), _brand_patch))
        self.addPage(FormPage('When it goes out', 'The days and times of the episodes and Shorts, and whether you approve each one.',
                              ScheduleForm(), lambda f: appcore.schedule_form_patch(f.fields())))
        self.addPage(PartsPage())
        self.setAttribute(Qt.WA_DeleteOnClose, False)

    def done(self, result):
        from .. import onboard
        try:
            if result == QWizard.Accepted:
                for step in ('template', 'channel', 'llm', 'voice', 'brand', 'schedule'):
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
