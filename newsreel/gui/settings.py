"""Channel, Schedule and Brand: native forms with the same choices as the welcome screen. Each form builds the same
fields the web form posts and saves them through the same patch and `config_model.save`, so the rules and the checks
are one and the same in both interfaces."""
from __future__ import annotations

from PySide6.QtCore import QTime, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QComboBox, QFormLayout, QGridLayout,
                               QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QRadioButton, QSpinBox,
                               QTimeEdit, QVBoxLayout, QWidget)

from .. import appcore
from .. import config_model as cm
from ..util import cfg
from .common import Flow, Page, Result, t

MINUTES = (2, 3, 5, 8, 10, 15)
SHORT_TIMES = ('07:00', '09:00', '12:00', '15:00', '18:00', '21:00')
COLOR_NAMES = {'background': 'Background', 'surface': 'Surface', 'primary': 'Main color', 'accent': 'Accent',
               'highlight': 'Highlight', 'good': 'Positive', 'bad': 'Negative', 'ink': 'Text', 'soft': 'Secondary text',
               'brand': 'Brand color'}


def _select(combo: QComboBox, value):
    i = combo.findData(value)
    if i >= 0:
        combo.setCurrentIndex(i)


def _save_button(text='Save'):
    b = QPushButton(t(text)); b.setDefault(True); b.setAutoDefault(True); b.setProperty('saves', True)
    b.setSizePolicy(b.sizePolicy().horizontalPolicy(), b.sizePolicy().verticalPolicy())
    return b


class LongText(QPlainTextEdit):
    """A sentence or two: wraps instead of scrolling sideways, and answers to text()/setText() like a line edit."""

    def __init__(self, lines: int = 3, parent=None):
        super().__init__(parent)
        self.setTabChangesFocus(True)
        self.setFixedHeight(self.fontMetrics().lineSpacing() * lines + 14)

    def text(self) -> str:
        return self.toPlainText().replace('\n', ' ').strip()

    def setText(self, value: str):
        self.setPlainText(value)


class ChannelForm(QWidget):
    """Name, promise, audience, language, time zone, episode length and the host. The @ of each network is in
    Publishing > Accounts, since each network may have a different one."""
    FIELDS = (('name', 'Channel name'), ('promise', 'What the audience gets'),
              ('audience', 'Who it is for'))

    def __init__(self, on_saved=None, submit='Save', parent=None):
        super().__init__(parent)
        self.on_saved = on_saved
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        box = QGroupBox(t('Channel')); form = QFormLayout(box)
        self.edits = {}
        for key, label in self.FIELDS:
            e = LongText() if key in ('promise', 'audience') else QLineEdit(); self.edits[key] = e
            form.addRow(t(label), e)
        self.language = QComboBox(); form.addRow(t('Language of the videos'), self.language)
        self.timezone = QComboBox(); self.timezone.setEditable(False); self.timezone.setMaxVisibleItems(20)
        form.addRow(t('Time zone'), self.timezone)
        self.minutes = QComboBox()
        for m in MINUTES:
            self.minutes.addItem(t('{n} minutes', n=m), m)
        form.addRow(t('Episode length'), self.minutes)
        hint = QLabel(t('The script is written for this length, and the number of stories follows it (about a minute and a half each).'))
        hint.setWordWrap(True); hint.setEnabled(False); form.addRow('', hint)
        lay.addWidget(box)
        hbox = QGroupBox(t('Host (narrator)')); hform = QFormLayout(hbox)
        self.host = {}
        for key, label in (('name', 'Host name'), ('role', 'Role'), ('tone', 'Tone')):
            e = QLineEdit() if key == 'name' else LongText(); self.host[key] = e; hform.addRow(t(label), e)
        lay.addWidget(hbox)
        row = QHBoxLayout(); self.save = _save_button(submit); row.addWidget(self.save); row.addStretch(1)
        lay.addLayout(row)
        self.result = Result(); lay.addWidget(self.result)
        self.save.clicked.connect(self.submit)
        self.load()

    def load(self):
        ctx = appcore._channel_ctx()
        c, host = ctx['c'], ctx['host']
        for key, e in self.edits.items():
            e.setText(str(c.get(key) or ''))
        self.language.clear()
        for code, label in ctx['languages']:
            self.language.addItem(label, code)
        _select(self.language, c.get('language'))
        self.timezone.clear()
        for z, label in ctx['timezones']:
            self.timezone.addItem(label, z)
        _select(self.timezone, c.get('timezone'))
        minutes = ctx['minutes'] if ctx['minutes'] in MINUTES else min(MINUTES, key=lambda m: abs(m - ctx['minutes']))
        _select(self.minutes, minutes)
        for key, e in self.host.items():
            e.setText(str(host.get(key) or ''))
        self.result.clear_msg()

    def fields(self) -> dict:
        f = {k: e.text() for k, e in self.edits.items()}
        f.update(language=self.language.currentData() or '', timezone=self.timezone.currentData() or '',
                 minutes=str(self.minutes.currentData()))
        f.update({f'host_{k}': e.text() for k, e in self.host.items()})
        return f

    def submit(self):
        if not self.edits['name'].text().strip():
            self.result.bad(t('Give the channel a name.')); self.edits['name'].setFocus(); return
        r = cm.save(appcore.channel_form_patch(self.fields()))
        self.result.show_save(r)
        if r.get('ok') and self.on_saved:
            self.on_saved()


class ScheduleForm(QWidget):
    """Episode days, publishing time, when it is made, approval, Shorts times and the weekly edition."""

    def __init__(self, on_saved=None, submit='Save', parent=None):
        super().__init__(parent)
        self.on_saved = on_saved
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        self.summary = QLabel(); self.summary.setWordWrap(True); lay.addWidget(self.summary)

        days = QGroupBox(t('Episode days')); dl = QHBoxLayout(days)
        self.days = {}
        for d, label in appcore.WEEKDAY_LABELS:
            cb = QCheckBox(t(label)[:3]); cb.setToolTip(t(label)); self.days[d] = cb; dl.addWidget(cb)
        dl.addStretch(1); lay.addWidget(days)

        pub = QGroupBox(t('Publishing')); pf = QFormLayout(pub)
        self.publish = QTimeEdit(); self.publish.setDisplayFormat('HH:mm'); pf.addRow(t('Publish the episode at'), self.publish)
        self.weekly = QComboBox()
        for d, label in appcore.WEEKDAY_LABELS:
            self.weekly.addItem(t(label), d)
        pf.addRow(t('Weekly edition on'), self.weekly)
        self.approve = QCheckBox(t('I approve each episode before it is published')); pf.addRow('', self.approve)
        lay.addWidget(pub)

        made = QGroupBox(t('When should it be made?')); grid = QGridLayout(made)
        self.mode = QButtonGroup(self)
        self.hours = QSpinBox(); self.hours.setRange(1, 23); self.hours.setSuffix(' ' + t('hours before publishing'))
        self.produce_at = QTimeEdit(); self.produce_at.setDisplayFormat('HH:mm')
        self.batch = QSpinBox(); self.batch.setRange(1, 14); self.batch.setSuffix(' ' + t('episodes ahead'))
        options = (('before', 'Some hours before', 'Ready just in time, with the freshest news.', self.hours),
                   ('fixed', 'At a fixed time', 'For when you are not using the computer, such as at night.', self.produce_at),
                   ('batch', 'Several ahead', 'Makes a few episodes in advance; you approve each before it goes out.', self.batch))
        self.mode_buttons = {}
        for i, (key, title, about, extra) in enumerate(options):
            rb = QRadioButton(t(title)); self.mode.addButton(rb); self.mode_buttons[key] = rb
            note = QLabel(t(about)); note.setWordWrap(True); note.setEnabled(False)
            grid.addWidget(rb, i * 2, 0); grid.addWidget(extra, i * 2, 1); grid.addWidget(note, i * 2 + 1, 0, 1, 3)
            note.setContentsMargins(24, 0, 0, 6)
            rb.toggled.connect(lambda on, w=extra: w.setEnabled(on))
        self.auto = QCheckBox(t('Make it on its own at this time, even with Newsreel closed'))
        self.auto.setToolTip(t('Creates a task of the computer that makes the episode when one is due and sends what you scheduled. '
                               'Nothing is published without your approval.'))
        grid.addWidget(self.auto, len(options) * 2, 0, 1, 3)
        self.auto_line = QLabel(); self.auto_line.setWordWrap(True); self.auto_line.setEnabled(False)
        grid.addWidget(self.auto_line, len(options) * 2 + 1, 0, 1, 3)
        grid.setColumnStretch(2, 1)
        lay.addWidget(made)

        shorts = QGroupBox(t('Shorts during the day')); sl = QHBoxLayout(shorts)
        self.shorts = {}
        for h in SHORT_TIMES:
            cb = QCheckBox(h); self.shorts[h] = cb; sl.addWidget(cb)
        sl.addStretch(1); lay.addWidget(shorts)

        row = QHBoxLayout(); self.save = _save_button(submit); row.addWidget(self.save); row.addStretch(1)
        lay.addLayout(row)
        self.result = Result(); lay.addWidget(self.result)
        self.save.clicked.connect(self.submit)
        self.load()

    def load(self):
        ctx = appcore._schedule_ctx(); hv = ctx['hv']
        tz = f" · {t('Time zone')}: {ctx['tz']}" if ctx.get('tz') else ''
        self.summary.setText(f"{t('Now')}: {ctx['summary']}{tz}")
        for d, cb in self.days.items():
            cb.setChecked(d in hv['days'])
        self.publish.setTime(QTime.fromString(hv['publish_episode_at'], 'HH:mm'))
        _select(self.weekly, hv['weekly_edition_day'])
        self.approve.setChecked(bool(hv['approve']))
        self.auto.setChecked(bool(hv.get('auto_produce')))
        self.auto_line.setText(appcore.autorun_line())
        self.mode_buttons.get(hv['produce_mode'], self.mode_buttons['before']).setChecked(True)
        for key, w in (('before', self.hours), ('fixed', self.produce_at), ('batch', self.batch)):
            w.setEnabled(self.mode_buttons[key].isChecked())
        self.hours.setValue(int(hv['hours_before'])); self.batch.setValue(int(hv['batch_ahead']))
        self.produce_at.setTime(QTime.fromString(hv['produce_at'], 'HH:mm'))
        for h, cb in self.shorts.items():
            cb.setChecked(h in hv['shorts'])
        self.result.clear_msg()

    def fields(self) -> dict:
        mode = next(k for k, b in self.mode_buttons.items() if b.isChecked())
        f = {'days_shown': '1', 'auto_shown': '1', 'shorts_none': '1', 'produce_mode': mode,
             'publish_episode_at': self.publish.time().toString('HH:mm'), 'produce_at': self.produce_at.time().toString('HH:mm'),
             'hours_before': str(self.hours.value()), 'batch_ahead': str(self.batch.value()),
             'weekly_edition_day': self.weekly.currentData()}
        f.update({f'day_{d}': '1' for d, cb in self.days.items() if cb.isChecked()})
        f.update({f"short_{h.replace(':', '')}": '1' for h, cb in self.shorts.items() if cb.isChecked()})
        if self.approve.isChecked():
            f['approve'] = '1'
        if self.auto.isChecked():
            f['auto_produce'] = '1'
        return f

    def submit(self):
        r = cm.save(appcore.schedule_form_patch(self.fields()))
        self.result.show_save(r)
        if r.get('ok'):
            synced = appcore.sync_autorun()
            self.load(); self.result.show_save(r)
            if not synced.get('ok'):
                self.result.bad(t('Saved, but the automatic production could not be set up: {e}', e=synced.get('error') or ''))
            if self.on_saved:
                self.on_saved()


class Swatch(QPushButton):
    """A color you click to change, showing its value."""
    picked = Signal(str)

    def __init__(self, value: str, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(120)
        self.clicked.connect(self.pick)
        self.set(value)

    def set(self, value: str):
        self.value = value.upper()
        ink = '#000000' if QColor(self.value).lightnessF() > 0.55 else '#FFFFFF'
        self.setText(self.value)
        self.setStyleSheet(f'background:{self.value}; color:{ink}; border:1px solid palette(mid); padding:6px 10px; border-radius:6px;')

    def pick(self):
        c = QColorDialog.getColor(QColor(self.value), self.window(), t('Choose a color'))
        if c.isValid():
            self.set(c.name()); self.picked.emit(self.value)


class BrandForm(QWidget):
    """Ready palettes, every color one by one, font pairs and other font families."""

    def __init__(self, on_saved=None, submit='Save', parent=None):
        super().__init__(parent)
        self.on_saved = on_saved
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)

        sty = QGroupBox(t('Style')); sl = QHBoxLayout(sty)
        self.style_box = QComboBox(); self.style_box.setMinimumWidth(200)
        use = QPushButton(t('Use this style')); use.clicked.connect(self.use_style)
        keep = QPushButton(t('Save the current look as a style...')); keep.clicked.connect(self.keep_style)
        self.drop_style = QPushButton(t('Remove')); self.drop_style.clicked.connect(self.remove_style)
        self.style_box.currentIndexChanged.connect(lambda _i: self.drop_style.setEnabled(bool((self.style_box.currentData() or {}).get('own'))))
        sflow = Flow(cell=150, columns=4, spacing=6)
        for w in (self.style_box, use, keep, self.drop_style):
            sflow.add(w)
        sl.addWidget(sflow)
        lay.addWidget(sty)

        prev = QGroupBox(t('Thumbnail preview')); pvl = QVBoxLayout(prev)
        from .thumbpreview import ThumbPreview
        self.preview = ThumbPreview(); pvl.addWidget(self.preview)
        lay.addWidget(prev)

        logo = QGroupBox(t('Logo')); ll = QHBoxLayout(logo)
        self.logo_view = QLabel(); self.logo_view.setMinimumSize(260, 70); self.logo_view.setAlignment(Qt.AlignCenter)
        self.logo_view.setStyleSheet('border-radius:6px; padding:8px;')
        pick = QPushButton(t('Choose a file...')); pick.clicked.connect(self.pick_logo)
        self.logo_note = QLabel(t('SVG or PNG. Use the version that reads on the background color.')); self.logo_note.setEnabled(False)
        self.logo_note.setWordWrap(True)
        col = QVBoxLayout(); col.addWidget(pick, 0, Qt.AlignLeft); col.addWidget(self.logo_note); col.addStretch(1)
        ll.addWidget(self.logo_view); ll.addLayout(col, 1)
        lay.addWidget(logo)

        pal = QGroupBox(t('Colors')); pl = QVBoxLayout(pal)
        hint = QLabel(t('Pick a ready palette, or adjust each color below.')); hint.setEnabled(False); pl.addWidget(hint)
        row = Flow(cell=110, columns=6, spacing=6); self.palette = QButtonGroup(self); self.palette_buttons = {}
        for key, (label, cols) in appcore_palettes().items():
            b = QPushButton(t(label)); b.setCheckable(True); b.setMinimumHeight(48)
            b.setStyleSheet(
                'QPushButton{border:2px solid transparent; border-radius:8px; padding:6px 14px; color:%s;'
                'background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 %s, stop:0.6 %s, stop:1 %s);}'
                'QPushButton:checked{border-color: palette(highlight);}' % (cols['ink'], cols['background'], cols['primary'], cols['accent']))
            self.palette.addButton(b); self.palette_buttons[key] = b; row.add(b)
            b.clicked.connect(lambda _c=False, k=key: self.use_palette(k))
        pl.addWidget(row); pl.addSpacing(6)
        grid = Flow(cell=250, columns=3, spacing=8); self.colors = {}
        for k, label in COLOR_NAMES.items():
            sw = Swatch('#000000'); sw.setMinimumWidth(100); self.colors[k] = sw
            sw.picked.connect(lambda _v: self.refresh_preview())
            grid.pair(t(label), sw)
        pl.addWidget(grid)
        lay.addWidget(pal)

        fonts = QGroupBox(t('Fonts')); fl = QVBoxLayout(fonts)
        from .fonts import FontPicker, PairCard
        from PySide6.QtGui import QFont
        fl.addWidget(QLabel(t('Ready pairs: each one written in its own fonts.')))
        pairs = Flow(cell=230, columns=3, spacing=8); self.font_group = QButtonGroup(self); self.font_buttons = {}; self.font_pairs = {}
        for key, label, display, body in appcore_font_pairs():
            b = PairCard(label, display, body); self.font_group.addButton(b); self.font_buttons[key] = b; self.font_pairs[key] = (display, body)
            pairs.add(b)
            b.clicked.connect(lambda _c=False, d=display, bd=body: self.use_fonts(d, bd))
        fl.addWidget(pairs); fl.addSpacing(8)
        ff = QFormLayout()
        self.font_display = FontPicker(t('Episode title in large letters'), 20, QFont.Bold)
        self.font_body = FontPicker(t('The captions and the text of the screens are written in this font, like this sentence.'), 11)
        ff.addRow(t('Titles'), self.font_display); ff.addRow(t('Text'), self.font_body)
        fl.addLayout(ff)
        self.font_display.changed.connect(self._match_pair); self.font_body.changed.connect(self._match_pair)
        self.font_display.changed.connect(lambda _f: self.refresh_preview()); self.font_body.changed.connect(lambda _f: self.refresh_preview())
        note = QLabel(t('These fonts come with the app, free to use (OFL). Another font: put its .ttf file in brand/fonts.'))
        note.setEnabled(False); note.setWordWrap(True); fl.addWidget(note)
        lay.addWidget(fonts)

        snd = QGroupBox(t('Music and effects')); sf = QFormLayout(snd)
        self.music = QComboBox(); self.music.setMinimumWidth(200)
        own = QPushButton(t('Your own file...')); own.clicked.connect(self.pick_music)
        from .player import Player
        play = Player(self._music_file)
        mrow = QHBoxLayout(); mrow.addWidget(self.music); mrow.addWidget(own); mrow.addWidget(play); mrow.addStretch(1)
        from PySide6.QtWidgets import QSlider
        self.music_level, self.sfx_level = QSlider(Qt.Horizontal), QSlider(Qt.Horizontal)
        for sl_ in (self.music_level, self.sfx_level):
            sl_.setRange(0, 60); sl_.setMaximumWidth(320)
        sf.addRow(t('Music bed'), mrow); sf.addRow(t('Music level'), self.music_level); sf.addRow(t('Effects level'), self.sfx_level)
        note = QLabel(t('The beds are made on this computer, so they are free of rights. The music drops while the voice speaks. '
                        'Effects at zero turn them off.'))
        note.setEnabled(False); note.setWordWrap(True); sf.addRow('', note)
        lay.addWidget(snd)

        row = QHBoxLayout(); self.save = _save_button(submit); row.addWidget(self.save); row.addStretch(1)
        lay.addLayout(row)
        self.result = Result(); lay.addWidget(self.result)
        self.save.clicked.connect(self.submit)
        self.load()

    def logo_path(self):
        from ..util import project_path
        from ..util import brand_rel
        return project_path(cfg('brand.logo') or brand_rel('logo.svg'))

    def show_logo(self):
        from PySide6.QtGui import QPixmap
        p = self.logo_path()
        self.logo_view.setStyleSheet('border-radius:6px; padding:8px; background:%s;' % self.colors['background'].value)
        pix = QPixmap()
        if p.exists():
            try:
                from PySide6.QtCore import QRectF
                from PySide6.QtGui import QImage, QPainter
                from PySide6.QtSvg import QSvgRenderer
                r = QSvgRenderer(str(p)); size = r.defaultSize().scaled(240, 60, Qt.KeepAspectRatio)
                img = QImage(size, QImage.Format_ARGB32); img.fill(Qt.transparent)
                pa = QPainter(img); r.render(pa, QRectF(0, 0, size.width(), size.height())); pa.end()
                pix = QPixmap.fromImage(img)
            except Exception:  # noqa: BLE001 - no SVG module: the name stands in
                pix = QPixmap()
        self.logo_pix = pix
        if pix.isNull():
            self.logo_view.setText(cfg('channel.name') or t('No logo yet'))
        else:
            self.logo_view.setPixmap(pix)
        self.refresh_preview()

    def pick_logo(self):
        from PySide6.QtWidgets import QFileDialog
        name, _ = QFileDialog.getOpenFileName(self, t('Logo'), '', 'SVG / PNG (*.svg *.png)')
        if not name:
            return
        from pathlib import Path
        try:
            svg = appcore.logo_svg(Path(name).read_bytes())
        except (OSError, ValueError) as e:
            self.result.bad(str(e)); return
        from ..util import brand_dir, brand_rel
        d = brand_dir(); d.mkdir(parents=True, exist_ok=True)
        (d / 'logo.svg').write_bytes(svg)
        if cfg('brand.logo') != brand_rel('logo.svg'):
            cm.save({'brand': {'logo': brand_rel('logo.svg')}})
        self.show_logo(); self.result.ok(t('Logo saved.'))

    def fill_styles(self, keep=None):
        from .. import styles
        self.style_box.blockSignals(True); self.style_box.clear(); self.style_box.addItem(t('Choose a style...'), None)
        for x in styles.all_styles():
            self.style_box.addItem(t(x['label']) if not x['own'] else x['label'], x)
        self.style_box.blockSignals(False)
        i = next((k for k in range(1, self.style_box.count()) if self.style_box.itemData(k)['id'] == keep), 0)
        self.style_box.setCurrentIndex(i); self.drop_style.setEnabled(bool((self.style_box.currentData() or {}).get('own')))

    def use_style(self):
        from .. import styles
        x = self.style_box.currentData()
        if not x:
            return
        r = cm.save(styles.patch(x)); self.result.show_save(r)
        if r.get('ok'):
            self.load()
            if self.on_saved:
                self.on_saved()

    def keep_style(self):
        from PySide6.QtWidgets import QInputDialog
        from .. import styles
        name, ok = QInputDialog.getText(self, t('Save the current look as a style...'), t('Name'))
        if ok and name.strip():
            self.submit()
            sid = styles.save_current(name)['id']; self.fill_styles(sid); self.result.ok(t('Style saved.'))

    def remove_style(self):
        from .. import styles
        x = self.style_box.currentData()
        if x and x.get('own'):
            styles.remove(x['id']); self.fill_styles()

    def fill_music(self, current=''):
        from .. import sound
        self.music.blockSignals(True); self.music.clear(); self.music.addItem(t('No music'), '')
        for k, v in sound.MOODS.items():
            self.music.addItem(t(v[0]), f'brand/music/{k}.wav')
        if current and self.music.findData(current) < 0:
            from pathlib import Path
            self.music.addItem(Path(current).name, current)
        self.music.setCurrentIndex(max(0, self.music.findData(current)))
        self.music.blockSignals(False)

    def pick_music(self):
        import shutil
        from pathlib import Path
        from PySide6.QtWidgets import QFileDialog
        name, _ = QFileDialog.getOpenFileName(self, t('Music bed'), '', 'Audio (*.wav *.mp3 *.m4a *.ogg *.flac)')
        if name:
            from ..util import brand_dir, brand_rel
            d = brand_dir() / 'music'; d.mkdir(parents=True, exist_ok=True)
            dst = d / Path(name).name
            if Path(name).resolve() != dst.resolve():
                shutil.copy2(name, dst)
            self.fill_music(brand_rel('music', dst.name))

    def _music_file(self):
        rel = self.music.currentData()
        if not rel:
            return None
        p = appcore.ROOT / rel
        if not p.exists() and p.parent.name == 'music' and p.stem in __import__('newsreel.sound', fromlist=['MOODS']).MOODS:
            from .. import sound
            sound.write_bed(p.stem, p.parent)
        return p if p.exists() else None

    def refresh_preview(self):
        if not hasattr(self, 'preview') or not hasattr(self, 'font_body'):
            return
        self.preview.update_from({k: sw.value for k, sw in self.colors.items()}, self.font_display.text(), self.font_body.text(),
                                 getattr(self, 'logo_pix', None))

    def use_palette(self, key):
        for k, v in appcore_palettes()[key][1].items():
            if k in self.colors:
                self.colors[k].set(v)
        self.refresh_preview()

    def use_fonts(self, display, body):
        self.font_display.setText(display); self.font_body.setText(body)

    def _match_pair(self, _f=None):
        if not hasattr(self, 'font_body'):
            return
        now = (self.font_display.text(), self.font_body.text())
        self.font_group.setExclusive(False)
        for k, b in self.font_buttons.items():
            b.setChecked(self.font_pairs[k] == now)
        self.font_group.setExclusive(True)

    def load(self):
        ctx = appcore._brand_ctx({}, appcore.util_config_exists())
        b = cfg('brand') or {}
        cols = {**appcore_palettes()['night'][1], **(b.get('colors') or {})}
        cols.setdefault('brand', cols.get('primary'))
        for k, sw in self.colors.items():
            sw.set(cols.get(k) or '#000000')
        self.show_logo()
        self.palette.setExclusive(False)
        for k, btn in self.palette_buttons.items():  # marked only when the saved colors are exactly that palette
            btn.setChecked(all(cols.get(c, '').lower() == v.lower() for c, v in appcore_palettes()[k][1].items()))
        self.palette.setExclusive(True)
        fonts = b.get('fonts') or {}
        self.font_display.setText(fonts.get('display') or ''); self.font_body.setText(fonts.get('body') or '')
        self.refresh_preview()
        self.fill_music(b.get('music') or '')
        mg, sg = b.get('music_gain'), b.get('sfx_gain')
        self.music_level.setValue(round(100 * (.18 if mg is None else float(mg))))
        self.sfx_level.setValue(round(100 * (.17 if sg is None else float(sg))))
        from .. import styles
        self.fill_styles(styles.active())  # the style in use stays chosen after the app opens again
        self._match_pair()
        self.result.clear_msg()

    def fields(self) -> dict:
        f = {f'color_{k}': sw.value for k, sw in self.colors.items()}
        f.update(font_display=self.font_display.text(), font_body=self.font_body.text())
        return f

    def submit(self):
        self._music_file()  # a newsreel bed is made the first time it is chosen
        patch = {**appcore.brand_form_patch(self.fields()), 'music': self.music.currentData() or '',
                 'music_gain': self.music_level.value() / 100, 'sfx_gain': self.sfx_level.value() / 100}
        r = cm.save({'brand': patch})
        self.result.show_save(r)
        if r.get('ok') and self.on_saved:
            self.on_saved()


def appcore_palettes():
    from .. import onboard
    return onboard.PALETTES


def appcore_font_pairs():
    from .. import onboard
    return onboard.FONT_PAIRS


class ChannelPage(Page):
    title = 'Channel'
    about = 'What the channel is, who it is for, the language of the videos and the host.'

    def build(self):
        self.form = ChannelForm(); self.body.addWidget(self.form)

    def refresh(self):
        self.form.load()


class SchedulePage(Page):
    title = 'Schedule'
    about = 'When episodes are made and published.'

    def build(self):
        self.form = ScheduleForm(); self.body.addWidget(self.form)

    def refresh(self):
        self.form.load()


class BrandPage(Page):
    title = 'Brand'
    about = 'Colors and fonts of the videos and thumbnails.'

    def build(self):
        self.form = BrandForm(); self.body.addWidget(self.form)

    def refresh(self):
        self.form.load()


__all__ = ['ChannelForm', 'ScheduleForm', 'BrandForm', 'ChannelPage', 'SchedulePage', 'BrandPage', 'Qt']
