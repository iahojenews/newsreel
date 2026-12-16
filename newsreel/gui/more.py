"""The rest of the channel's screens, native: Sources, Topics, Voice, Model, Publishing, Learning and Backups.
Each reads and saves through the same appcore / config_model functions the web pages used."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QDate, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDateEdit, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QRadioButton, QSpinBox, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from .. import appcore
from .. import config_model as cm
from ..util import cfg
from .common import Page, Result, in_background, t

KINDS = ('site', 'rss', 'newsletter', 'social', 'repository', 'other')
KIND_NAMES = {'site': 'Site', 'rss': 'RSS feed', 'newsletter': 'Newsletter', 'social': 'Social network', 'repository': 'Repository',
              'other': 'Other'}


def _row(*widgets, stretch=True):
    r = QHBoxLayout(); r.setContentsMargins(0, 0, 0, 0)
    for w in widgets:
        r.addWidget(w)
    if stretch:
        r.addStretch(1)
    return r


def _muted(text):
    lab = QLabel(text); lab.setEnabled(False); lab.setWordWrap(True)
    return lab


# ------------------------------------------------------------------ Sources
class SourcesPage(Page):
    title = 'Sources'
    about = 'The news sources the research reads first. Turn one off to skip it without losing it.'
    max_width = 1200

    def build(self):
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels([t('On'), t('Name'), t('Address'), t('Kind'), t('Weight')])
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeToContents); h.setSectionResizeMode(1, QHeaderView.Interactive)
        h.setSectionResizeMode(2, QHeaderView.Stretch); h.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.setColumnWidth(1, 220); self.table.verticalHeader().hide()
        h.setMinimumSectionSize(90)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows); self.table.setMinimumHeight(380)
        self.body.addWidget(self.table, 1)
        add = QPushButton(t('Add a source')); add.clicked.connect(lambda: self.add_row({}))
        rem = QPushButton(t('Remove the selected')); rem.clicked.connect(self.remove_rows)
        self.save = QPushButton(t('Save')); self.save.setDefault(True); self.save.clicked.connect(self.submit)
        self.body.addLayout(_row(add, rem, stretch=True)); self.body.addLayout(_row(self.save))
        self.result = Result(); self.body.addWidget(self.result)
        self.refresh()

    def add_row(self, s: dict):
        r = self.table.rowCount(); self.table.insertRow(r)
        on = QCheckBox(); on.setChecked(s.get('enabled', True))
        cell = QWidget(); cl = QHBoxLayout(cell); cl.setContentsMargins(8, 0, 0, 0); cl.addWidget(on)
        self.table.setCellWidget(r, 0, cell)
        self.table.setItem(r, 1, QTableWidgetItem(s.get('name', '')))
        self.table.setItem(r, 2, QTableWidgetItem(str(s.get('url', ''))))
        kind = QComboBox()
        for k in KINDS:
            kind.addItem(t(KIND_NAMES[k]), k)
        kind.setCurrentIndex(max(0, kind.findData(s.get('kind', 'site'))))
        self.table.setCellWidget(r, 3, kind)
        w = QDoubleSpinBox(); w.setRange(0, 5); w.setSingleStep(.5); w.setValue(float(s.get('weight', 1.0)))
        self.table.setCellWidget(r, 4, w)
        self.table.item(r, 1).setData(Qt.UserRole, s.get('beats') or [])
        if not s:
            self.table.editItem(self.table.item(r, 1))

    def remove_rows(self):
        for r in sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(r)

    def rows(self) -> list[dict]:
        out = []
        for r in range(self.table.rowCount()):
            name = (self.table.item(r, 1).text() if self.table.item(r, 1) else '').strip()
            url = (self.table.item(r, 2).text() if self.table.item(r, 2) else '').strip()
            if not name and not url:
                continue
            out.append({'name': name, 'url': url, 'kind': self.table.cellWidget(r, 3).currentData(),
                        'enabled': self.table.cellWidget(r, 0).findChild(QCheckBox).isChecked(),
                        'weight': self.table.cellWidget(r, 4).value(), 'beats': self.table.item(r, 1).data(Qt.UserRole) or []})
        return out

    def submit(self):
        self.result.show_save(cm.save({'sources': self.rows()}, replace=('sources',)))

    def refresh(self):
        self.table.setRowCount(0)
        for s in cfg('sources') or []:
            self.add_row(s)
        self.result.clear_msg()


# ------------------------------------------------------------------ Topics
class TopicsPage(Page):
    title = 'Topics'
    about = 'Subjects you want covered, in order. The next edition takes the first one due; with none, it follows the news.'

    def build(self):
        box = QGroupBox(t('Add a topic')); f = QFormLayout(box)
        self.subject = QLineEdit(); self.notes = QLineEdit()
        self.on = QDateEdit(); self.on.setCalendarPopup(True); self.on.setDate(QDate.currentDate()); self.on_use = QCheckBox(t('On a set day'))
        add = QPushButton(t('Add')); add.clicked.connect(self.add)
        f.addRow(t('Subject'), self.subject); f.addRow(t('Notes'), self.notes)
        day = QHBoxLayout(); day.addWidget(self.on_use); day.addWidget(self.on); day.addStretch(1); f.addRow('', day)
        f.addRow('', add)
        self.body.addWidget(box)
        self.next = QLabel(); self.next.setWordWrap(True); self.body.addWidget(self.next)
        self.list = QListWidget(); self.list.setMinimumHeight(300); self.body.addWidget(self.list, 1)
        up, down = QPushButton(t('Move up')), QPushButton(t('Move down'))
        done, skip, rem = QPushButton(t('Mark as done')), QPushButton(t('Skip')), QPushButton(t('Remove'))
        up.clicked.connect(lambda: self.move(-1)); down.clicked.connect(lambda: self.move(1))
        done.clicked.connect(lambda: self.op('done')); skip.clicked.connect(lambda: self.op('skip')); rem.clicked.connect(lambda: self.op('remove'))
        self.body.addLayout(_row(up, down, done, skip, rem))
        self.result = Result(); self.body.addWidget(self.result)
        self.refresh()

    def current(self):
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _do(self, fn):
        try:
            fn(); self.result.clear_msg()
        except (SystemExit, ValueError) as e:
            self.result.bad(str(e))
        self.refresh()

    def add(self):
        from .. import topics as tq
        on = self.on.date().toString('yyyy-MM-dd') if self.on_use.isChecked() else None
        self._do(lambda: tq.add(self.subject.text(), self.notes.text(), on))
        self.subject.clear(); self.notes.clear()

    def move(self, delta):
        from .. import topics as tq
        tp = self.current()
        if tp and tp.get('position'):
            self._do(lambda: tq.move(tp['id'], max(1, tp['position'] + delta)))

    def op(self, name):
        from .. import topics as tq
        tp = self.current()
        if tp:
            self._do({'done': lambda: tq.done(tp['id']), 'skip': lambda: tq.done(tp['id'], skipped=True),
                      'remove': lambda: tq.remove(tp['id'])}[name])

    def refresh(self):
        from .. import topics as tq
        keep = (self.current() or {}).get('id')
        self.list.clear()
        try:
            rows = tq.listing(True)['topics']; nxt = tq.next_topic()
        except Exception as e:  # noqa: BLE001
            self.next.setText(str(e)); return
        nt = (nxt or {}).get('topic') if isinstance(nxt, dict) else None
        self.next.setText(t('Next edition: {subject}', subject=nt['subject']) if nt else t('No topic due: the next edition follows the news.'))
        for tp in rows:
            mark = {'queued': f"{tp.get('position')}.", 'done': '✓', 'skipped': '–'}.get(tp['status'], '')
            extra = f"  ·  {tp['on']}" if tp.get('on') else ''
            it = QListWidgetItem(f"{mark} {tp['subject']}{extra}" + (f"\n     {tp['notes']}" if tp.get('notes') else ''))
            it.setData(Qt.UserRole, tp)
            if tp['status'] != 'queued':
                it.setForeground(self.palette().placeholderText())
            self.list.addItem(it)
            if tp['id'] == keep:
                self.list.setCurrentItem(it)


# ------------------------------------------------------------------ Voice
class VoicePage(Page):
    title = 'Voice'
    about = 'The host\'s voice: a reference recording, the reading settings and a sample to hear.'

    def build(self):
        from .jobs import JobsView
        ref = QGroupBox(t('Reference voice')); rl = QVBoxLayout(ref)
        rl.addWidget(_muted(t('A clean recording of the voice the narration copies (WAV, 10 to 30 seconds, one person, no music).')))
        self.ref = QLabel(); self.ref.setWordWrap(True)
        pick = QPushButton(t('Choose a file...')); pick.clicked.connect(self.pick_ref)
        self.play = QPushButton(t('Listen')); self.play.clicked.connect(self.listen_ref)
        rl.addWidget(self.ref); rl.addLayout(_row(pick, self.play))
        self.body.addWidget(ref)

        rec = QGroupBox(t('Or record your own voice')); vl = QVBoxLayout(rec)
        vl.addWidget(_muted(t('Read each sentence and choose its recording (from your phone or a recorder app). With enough good takes, build the voice.')))
        self.takes = QListWidget(); self.takes.setMinimumHeight(180); vl.addWidget(self.takes)
        choose = QPushButton(t('Choose the recording of the selected sentence...')); choose.clicked.connect(self.pick_take)
        drop = QPushButton(t('Remove')); drop.clicked.connect(self.drop_take)
        self.build_btn = QPushButton(t('Build the voice')); self.build_btn.clicked.connect(self.build_voice)
        vl.addLayout(_row(choose, drop, self.build_btn)); self.take_note = _muted(''); vl.addWidget(self.take_note)
        self.body.addWidget(rec)

        st = QGroupBox(t('Reading')); f = QFormLayout(st)
        self.speed = QDoubleSpinBox(); self.speed.setRange(.5, 2); self.speed.setSingleStep(.05); self.speed.setSuffix('×')
        self.cfgv = QDoubleSpinBox(); self.cfgv.setRange(0, 10); self.cfgv.setSingleStep(.1)
        self.steps = QSpinBox(); self.steps.setRange(1, 200)
        self.pause = QSpinBox(); self.pause.setRange(0, 2000); self.pause.setSuffix(' ms')
        f.addRow(t('Speed'), self.speed); f.addRow(t('Guidance (cfg)'), self.cfgv); f.addRow(t('Steps'), self.steps)
        f.addRow(t('Pause between sentences'), self.pause)
        save = QPushButton(t('Save')); save.clicked.connect(self.save); f.addRow('', save)
        self.result = Result(); f.addRow('', self.result)
        self.body.addWidget(st)

        hear = QGroupBox(t('Hear a sample')); hl = QVBoxLayout(hear)
        hl.addWidget(_muted(t('One sentence in the saved voice, made on this computer (a minute or two the first time).')))
        b = QPushButton(t('Make a sample')); b.clicked.connect(self.sample)
        hl.addLayout(_row(b))
        self.jobs = JobsView(actions=('preview-voice', 'voice-build')); self.jobs.setMinimumHeight(220); hl.addWidget(self.jobs)
        self.body.addWidget(hear)
        self.refresh()

    def ref_path(self) -> Path | None:
        from ..util import project_path
        r = cfg('voice.reference_wav')
        return project_path(r) if r else None

    def refresh(self):
        from .. import voice_samples
        p = self.ref_path()
        self.ref.setText(str(p) if p and p.exists() else t('No reference recording yet.'))
        self.play.setEnabled(bool(p and p.exists()))
        v = cfg('voice') or {}
        self.speed.setValue(float(v.get('speed', 1.0))); self.cfgv.setValue(float(v.get('cfg', 2.0)))
        self.steps.setValue(int(v.get('steps', 20))); self.pause.setValue(int(v.get('pause_ms', 110)))
        st = voice_samples.state(); self.takes.clear()
        for r in st['rows']:
            mark = '✓' if r.get('ok') else ('!' if r.get('file') else '○')
            it = QListWidgetItem(f"{mark} {r['n'] + 1}. {r['text']}"); it.setData(Qt.UserRole, r['n']); self.takes.addItem(it)
        self.take_note.setText(t('{good} good takes, {s} seconds.', good=st['good'], s=st['seconds']))
        self.result.clear_msg()

    def pick_ref(self):
        name, _ = QFileDialog.getOpenFileName(self, t('Reference voice'), '', 'WAV (*.wav)')
        if not name:
            return
        import shutil
        d = appcore.ROOT / 'brand' / 'voice'; d.mkdir(parents=True, exist_ok=True)
        dest = d / 'reference.wav'
        if Path(name).resolve() != dest.resolve():
            shutil.copy2(name, dest)
        self.result.show_save(cm.save({'voice': {'reference_wav': 'brand/voice/reference.wav'}}))
        self.refresh()

    def listen_ref(self):
        p = self.ref_path()
        if p and p.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))

    def pick_take(self):
        from .. import voice_samples
        it = self.takes.currentItem()
        if not it:
            self.result.bad(t('Pick a sentence first.')); return
        name, _ = QFileDialog.getOpenFileName(self, t('Recording'), '', t('Audio') + ' (*.wav *.mp3 *.m4a *.ogg *.webm *.flac)')
        if not name:
            return
        try:
            voice_samples.save(it.data(Qt.UserRole), Path(name).read_bytes())
        except ValueError as e:
            self.result.bad(t(str(e)))
        self.refresh()

    def drop_take(self):
        from .. import voice_samples
        it = self.takes.currentItem()
        if it:
            voice_samples.remove(it.data(Qt.UserRole)); self.refresh()

    def build_voice(self):
        from .jobs import start
        self.jobs.follow(start('voice-build', self, cmd=[appcore.console_python(), '-W', 'ignore', '-m', 'newsreel.voice_samples', 'build']))

    def save(self):
        self.result.show_save(cm.save({'voice': {'speed': self.speed.value(), 'cfg': self.cfgv.value(), 'steps': self.steps.value(),
                                                 'pause_ms': self.pause.value()}}))

    def sample(self):
        from .jobs import start
        self.jobs.follow(start('preview-voice', self, cmd=[appcore.console_python(), '-m', 'newsreel', 'preview-voice']))


# ------------------------------------------------------------------ Model
class ModelPage(Page):
    title = 'Model'
    about = 'Who writes the scripts: Claude Code (your Claude subscription) or a model that runs on this computer.'

    def build(self):
        box = QGroupBox(t('Writer')); bl = QVBoxLayout(box)
        self.claude = QRadioButton(t('Claude Code (best quality; uses your Claude subscription)'))
        self.local = QRadioButton(t('A model on this computer (free, private, slower)'))
        self.hybrid = QRadioButton(t('Both: the local model drafts and Claude Code reviews'))
        for b in (self.claude, self.local, self.hybrid):
            bl.addWidget(b)
        self.body.addWidget(box)
        lb = QGroupBox(t('Model on this computer')); lf = QFormLayout(lb)
        self.model = QComboBox(); self.model.setEditable(True); self.model.setMinimumWidth(260)
        self.base = QLineEdit()
        lf.addRow(t('Model'), self.model); lf.addRow(t('Address of the model server'), self.base)
        self.rec = _muted(''); lf.addRow('', self.rec)
        self.body.addWidget(lb)
        cb = QGroupBox('Claude Code'); cf = QFormLayout(cb)
        self.cmodel = QLineEdit(); self.cmodel.setPlaceholderText(t('default'))
        self.effort = QComboBox(); self.effort.addItem(t('default'), '')
        for e in ('low', 'medium', 'high', 'xhigh', 'max'):
            self.effort.addItem(e, e)
        cf.addRow(t('Model'), self.cmodel); cf.addRow(t('Effort'), self.effort)
        self.body.addWidget(cb)
        save = QPushButton(t('Save')); save.setDefault(True); save.clicked.connect(self.submit)
        self.body.addLayout(_row(save)); self.result = Result(); self.body.addWidget(self.result)
        self.refresh()

    def refresh(self):
        llm = cfg('llm') or {}
        {'local': self.local, 'hybrid': self.hybrid}.get(llm.get('mode'), self.claude).setChecked(True)
        loc = llm.get('local') or {}
        self.model.clear(); self.model.addItem(loc.get('model') or '')
        self.base.setText(loc.get('base_url') or 'http://127.0.0.1:11434/v1')
        self.cmodel.setText(llm.get('model') or ''); self.effort.setCurrentIndex(max(0, self.effort.findData(llm.get('effort') or '')))
        self.rec.setText(t('Looking at this computer...'))
        in_background(self._recommend, done=self.show_rec, failed=lambda m: self.rec.setText(''))
        self.result.clear_msg()

    @staticmethod
    def _recommend():
        from .. import hardware
        return hardware.recommend()

    def show_rec(self, rec):
        cur = self.model.currentText()
        installed = [m['tag'] for m in rec.get('models', []) if m.get('installed')]
        self.model.clear()
        for tag in dict.fromkeys([cur, *installed]):
            if tag:
                self.model.addItem(tag)
        self.model.setCurrentText(cur or (appcore.pick_installed_model(rec) or ''))
        best = ((rec.get('tasks') or {}).get('script') or {}).get('best') or {}
        self.rec.setText(t('Installed: {models}.', models=', '.join(installed) or t('none'))
                         + (' ' + t('Recommended for this computer: {m}.', m=best['tag']) if best.get('tag') else ''))

    def submit(self):
        mode = 'local' if self.local.isChecked() else 'hybrid' if self.hybrid.isChecked() else 'claude'
        provider = 'openai-compatible' if mode == 'local' else 'claude-code'
        self.result.show_save(cm.save({'llm': {'mode': mode, 'provider': provider, 'model': self.cmodel.text().strip() or None,
                                               'effort': self.effort.currentData() or None,
                                               'local': {'model': self.model.currentText().strip() or None,
                                                         'base_url': self.base.text().strip() or None}}}))


# ------------------------------------------------------------------ Publishing
PLATFORM_NAMES = {'youtube': 'YouTube', 'tiktok': 'TikTok', 'substack': 'Substack', 'instagram': 'Instagram', 'threads': 'Threads',
                  'facebook': 'Facebook', 'bluesky': 'Bluesky', 'x': 'X', 'linkedin': 'LinkedIn'}


class PublishingPage(Page):
    title = 'Publishing'
    about = 'Where the channel publishes, and the publishing queue. Nothing is published from this screen.'

    def build(self):
        box = QGroupBox(t('Platforms')); self.grid = QVBoxLayout(box); self.checks = {}
        for k, name in PLATFORM_NAMES.items():
            c = QCheckBox(name); self.checks[k] = c; self.grid.addWidget(c)
        self.body.addWidget(box)
        save = QPushButton(t('Save')); save.clicked.connect(self.submit)
        self.body.addLayout(_row(save)); self.result = Result(); self.body.addWidget(self.result)
        self.accounts = QGroupBox(t('Accounts')); self.acc = QVBoxLayout(self.accounts); self.body.addWidget(self.accounts)
        self.queue = QGroupBox(t('Publishing queue')); self.q = QVBoxLayout(self.queue); self.body.addWidget(self.queue)
        self.refresh()

    def refresh(self):
        plats = cfg('platforms') or {}
        for k, c in self.checks.items():
            c.setChecked(bool((plats.get(k) or {}).get('enabled')))
        learn = {k: _data(v) for k, v in appcore.learning().items()}
        for lay in (self.acc, self.q):
            while lay.count():
                w = lay.takeAt(0).widget()
                if w:
                    w.deleteLater()
        sec = learn.get('secrets')
        rows = sec if isinstance(sec, list) else (sec or {}).get('secrets') or (sec or {}).get('rows') if isinstance(sec, dict) else []
        for r in rows or []:
            alert = '; '.join(r.get('alert') or [])
            self.acc.addWidget(QLabel(f"{'✓' if r.get('found') else '○'} {r.get('secret')}" + (f'  ·  {alert}' if alert else '')))
        if not rows:
            self.acc.addWidget(_muted(t('No account connected yet.')))
        q = learn.get('queue') or {}
        counts = q.get('counts') if isinstance(q, dict) else None
        self.q.addWidget(QLabel(', '.join(f'{k}: {v}' for k, v in (counts or {}).items()) or t('The queue is empty.')))
        for j in (q.get('attention') or []) if isinstance(q, dict) else []:
            self.q.addWidget(QLabel(f"! {j.get('platform')} · {j.get('unit')} · {j.get('state')} · {j.get('last_error') or ''}"))
        self.result.clear_msg()

    def submit(self):
        self.result.show_save(cm.save({'platforms': {k: {'enabled': c.isChecked()} for k, c in self.checks.items()}}))


# ------------------------------------------------------------------ Learning
class LearningPage(Page):
    title = 'Learning'
    about = 'What the channel measures and tests: metric readings due, experiments and the reference set.'

    def build(self):
        self.text = QLabel(); self.text.setWordWrap(True); self.text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.body.addWidget(self.text)
        self.refresh()

    def refresh(self):
        learn = {k: _data(v) for k, v in appcore.learning().items()}
        parts = []
        for key, label in (('metrics_due', 'Metric readings due'), ('experiments', 'Experiments'), ('golden', 'Reference set'),
                           ('thumbnails_pending', 'Thumbnails waiting for a result')):
            v = learn.get(key)
            if isinstance(v, dict):
                v = next((x for x in v.values() if isinstance(x, list)), v)
            if not v:
                body = f'<p style="opacity:.6">{t("Nothing yet.")}</p>'
            elif isinstance(v, list):
                body = '<ul>' + ''.join(f'<li>{_esc(_line(x))}</li>' for x in v[:30]) + '</ul>'
            else:
                body = f'<p>{_esc(_line(v))}</p>'
            parts.append(f'<h3>{t(label)}</h3>{body}')
        self.text.setText(''.join(parts))


def _data(v):
    """appcore.section() wraps each part as {'ok', 'data'} (or {'ok': False, 'error'})."""
    if isinstance(v, dict) and 'ok' in v and ('data' in v or 'error' in v):
        return v.get('data') if v.get('ok') else {'error': v.get('error')}
    return v


def _line(x) -> str:
    if isinstance(x, dict):
        return ' · '.join(f'{v}' for k, v in x.items() if v not in (None, '', [], {}))
    return str(x)


def _esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


# ------------------------------------------------------------------ Backups
class BackupsPage(Page):
    title = 'Backups'
    about = 'Every save keeps the previous configuration. Restoring one also keeps the current one first.'

    def build(self):
        self.list = QListWidget(); self.list.setMinimumHeight(320); self.body.addWidget(self.list, 1)
        b = QPushButton(t('Restore the selected')); b.clicked.connect(self.restore)
        o = QPushButton(t('Open the folder')); o.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(cm.backups_dir()))))
        self.body.addLayout(_row(b, o)); self.result = Result(); self.body.addWidget(self.result)
        self.refresh()

    def refresh(self):
        self.list.clear()
        for name in cm.backups():
            stamp = name.removeprefix('channel-').removesuffix('.json')
            it = QListWidgetItem(_pretty_stamp(stamp)); it.setData(Qt.UserRole, name); self.list.addItem(it)
        if not self.list.count():
            self.list.addItem(t('No backup yet.'))

    def restore(self):
        it = self.list.currentItem()
        name = it.data(Qt.UserRole) if it else None
        if not name:
            return
        if QMessageBox.question(self, t('Backups'), t('Restore the configuration from {when}?', when=it.text())) != QMessageBox.Yes:
            return
        try:
            r = cm.restore(name)
        except SystemExit as e:
            r = {'ok': False, 'errors': [str(e)]}
        self.result.show_save(r); self.refresh()


def _pretty_stamp(s: str) -> str:
    import re
    m = re.match(r'(\d{4})(\d{2})(\d{2})[-T]?(\d{2})(\d{2})(\d{2})?(.*)', s)
    return f'{m[3]}/{m[2]}/{m[1]} {m[4]}:{m[5]}' + (f'  {m[7].strip("-_ ")}' if m and m[7].strip('-_ ') else '') if m else s
