"""Titles and thumbnails (A/B/C) and the SEO of an episode (#17, #18): pick the main pair, edit the titles, copy the
description, tags and hashtags, or make them again."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QPushButton, QRadioButton, QVBoxLayout)

from ..util import ROOT, read
from .common import Result, in_background, t


class PackagingDialog(QDialog):
    def __init__(self, unit: str, parent=None):
        super().__init__(parent)
        self.unit = (ROOT / unit).resolve()
        self.setWindowTitle(t('Titles and thumbnails'))
        self.resize(1180, 780)
        self.lay = QVBoxLayout(self)
        self.intro = QLabel(); self.intro.setWordWrap(True); self.intro.setEnabled(False); self.lay.addWidget(self.intro)
        self.cards = QHBoxLayout(); self.lay.addLayout(self.cards)
        seo = QGroupBox(t('Search (SEO)')); f = QFormLayout(seo)
        self.desc = QPlainTextEdit(); self.desc.setReadOnly(True); self.desc.setMinimumHeight(150)
        self.tags = QLineEdit(); self.tags.setReadOnly(True); self.hashtags = QLineEdit(); self.hashtags.setReadOnly(True)
        f.addRow(t('Description'), self._with_copy(self.desc)); f.addRow(t('Tags'), self._with_copy(self.tags))
        f.addRow(t('Hashtags'), self._with_copy(self.hashtags))
        self.lay.addWidget(seo, 1)
        self.result = Result(); self.lay.addWidget(self.result)
        row = QHBoxLayout()
        self.again = QPushButton(t('Make them again')); self.again.clicked.connect(self.remake)
        self.save_b = QPushButton(t('Save')); self.save_b.setDefault(True); self.save_b.clicked.connect(self.save)
        close = QPushButton(t('Close')); close.clicked.connect(self.reject)
        row.addWidget(self.again); row.addStretch(1); row.addWidget(close); row.addWidget(self.save_b)
        self.lay.addLayout(row)
        self.group = QButtonGroup(self)
        self.load()

    def _with_copy(self, w):
        box = QHBoxLayout(); box.addWidget(w, 1)
        b = QPushButton(t('Copy'))
        b.clicked.connect(lambda: QGuiApplication.clipboard().setText(w.toPlainText() if isinstance(w, QPlainTextEdit) else w.text()))
        box.addWidget(b, 0, Qt.AlignTop)
        return box

    def load(self):
        while self.cards.count():
            w = self.cards.takeAt(0).widget()
            if w:
                w.deleteLater()
        for b in self.group.buttons():
            self.group.removeButton(b)
        d = read(self.unit); self.d = d
        opts = d.get('title_options') or []
        stem = Path((d.get('outputs') or {}).get('video', 'video.mp4')).stem
        self.intro.setText(t('A is the main pair: the title and thumbnail the episode goes out with. B and C are tested against it '
                             '(YouTube "Test and compare").') if opts else
                           t('No titles to test yet. They are made after the render, or now with "Make them again".'))
        self.titles = {}
        for o in opts:
            box = QGroupBox(o['id']); bl = QVBoxLayout(box)
            img = QLabel(); img.setAlignment(Qt.AlignCenter); img.setMinimumHeight(200)
            p = self.unit.parent / 'deliverables' / f"{stem}-thumb-{o['id']}.png"
            pix = QPixmap(str(p)) if p.exists() else QPixmap()
            if not pix.isNull():
                img.setPixmap(pix.scaled(QSize(360, 203), Qt.KeepAspectRatio, Qt.SmoothTransformation))
            else:
                img.setText(t('No thumbnail yet'))
            bl.addWidget(img)
            title = QLineEdit(o['title']); title.setMaxLength(100); self.titles[o['id']] = title
            count = QLabel(); count.setEnabled(False)
            title.textChanged.connect(lambda s, c=count: c.setText(t('{n} characters', n=len(s))))
            count.setText(t('{n} characters', n=len(o['title'])))
            hyp = QLabel(o.get('hypothesis') or ''); hyp.setWordWrap(True); hyp.setEnabled(False)
            main = QRadioButton(t('Main (A)')); main.setChecked(o['id'] == 'A'); main.setProperty('opt', o['id'])
            self.group.addButton(main)
            for w in (title, count, hyp, main):
                bl.addWidget(w)
            self.cards.addWidget(box, 1)
        desc = self.unit.parent / (d.get('outputs') or {}).get('description', 'none.txt')
        self.desc.setPlainText(desc.read_text(encoding='utf-8') if desc.exists() else d.get('description_intro') or '')
        self.tags.setText(', '.join(d.get('tags') or [])); self.hashtags.setText(' '.join(d.get('hashtags') or []))
        self.save_b.setEnabled(bool(opts))

    def save(self):
        from .. import packaging
        from ..util import write
        d = read(self.unit)
        for o in d.get('title_options') or []:
            if o['id'] in self.titles and self.titles[o['id']].text().strip():
                o['title'] = self.titles[o['id']].text().strip()
        write(self.unit, d)
        pick = next((b.property('opt') for b in self.group.buttons() if b.isChecked()), 'A')
        packaging.choose(self.unit, pick)
        if pick == 'A':
            from .. import manifest
            try:
                manifest.description(self.unit)
            except (ValueError, OSError):
                pass
            self.load(); self.result.ok(t('Saved.')); return
        self._busy(t('Drawing the thumbnails again...'))

        def redraw():
            from .. import art, manifest
            art.thumbs(self.unit)
            try:
                manifest.description(self.unit)
            except ValueError:
                pass
        in_background(redraw, done=lambda _r: self._idle(t('Saved.')), failed=lambda m: self._idle(m, bad=True))

    def remake(self):
        from .. import make, packaging
        self._busy(t('Writing titles and drawing thumbnails...'))
        in_background(lambda: packaging.make(self.unit, make._spec('packaging')),
                      done=lambda r: self._idle(t('Done.') + (' ' + '; '.join(r['problems']) if r.get('problems') else '')),
                      failed=lambda m: self._idle(m, bad=True))

    def _busy(self, msg):
        self.again.setEnabled(False); self.save_b.setEnabled(False); self.result.ok(msg)

    def _idle(self, msg, bad=False):
        self.again.setEnabled(True); self.load()
        (self.result.bad if bad else self.result.ok)(msg)


WRITING: dict[str, float] = {}  # article being written: manifest path -> when it started


class ArticleDialog(QDialog):
    """The newsletter and blog post of an episode (#20): made on first open, then copied or opened."""

    def __init__(self, unit: str, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QTextBrowser
        self.unit = (ROOT / unit).resolve()
        self.setWindowTitle(t('Newsletter and blog post'))
        self.resize(900, 760)
        lay = QVBoxLayout(self)
        self.view = QTextBrowser(); self.view.setOpenExternalLinks(True); lay.addWidget(self.view, 1)
        from PySide6.QtWidgets import QProgressBar
        self.busy = QLabel(); self.busy.setWordWrap(True); lay.addWidget(self.busy)
        self.bar = QProgressBar(); self.bar.setRange(0, 0); self.bar.setTextVisible(False); self.bar.setMaximumHeight(6)
        lay.addWidget(self.bar)
        self.tick = QTimer(self); self.tick.timeout.connect(self._tick)
        self.result = Result(); lay.addWidget(self.result)
        row = QHBoxLayout()
        self.again = QPushButton(t('Write it again')); self.copy_b = QPushButton(t('Copy for the newsletter'))
        self.post_b = QPushButton(t('Open the blog post (Markdown)')); close = QPushButton(t('Close'))
        self.again.clicked.connect(self.write); self.copy_b.clicked.connect(self.copy); self.post_b.clicked.connect(self.open_post)
        close.clicked.connect(self.reject)
        for b in (self.again, self.copy_b, self.post_b):
            row.addWidget(b)
        row.addStretch(1); row.addWidget(close); lay.addLayout(row)
        self._idle()
        if WRITING.get(str(self.unit)):  # still being written from an earlier opening
            self._working(); self.tick.start(1000)
        elif not self.load():
            self.write()

    def _idle(self):
        self.busy.hide(); self.bar.hide(); self.tick.stop()

    def _working(self):
        self.again.setEnabled(False); self.bar.show(); self.busy.show(); self._tick()
        if not self.view.toPlainText().strip():
            self.view.setPlainText(t('The article shows up here when it is ready.'))

    def _tick(self):
        import time
        started = WRITING.get(str(self.unit))
        if not started:
            self._idle(); self.again.setEnabled(True); self.load(); return
        secs = int(time.time() - started)
        self.busy.setText(t('Writing the article from the script and the sources, on this computer ({m} min {s} s so far). '
                            'With a local model it takes a few minutes; you can close this window and come back.',
                            m=secs // 60, s=secs % 60))

    def _files(self):
        d = read(self.unit); stem = Path(d['outputs']['video']).stem; dl = self.unit.parent / 'deliverables'
        return dl / f'{stem}-article.html', dl / f'{stem}-post.md', dl / f'{stem}-article.json'

    def load(self) -> bool:
        html, post, meta = self._files()
        ok = html.exists()
        self.view.setHtml(html.read_text(encoding='utf-8') if ok else '')
        self.copy_b.setEnabled(ok); self.post_b.setEnabled(post.exists())
        if meta.exists():
            m = read(meta)
            self.result.ok(t('{w} words, {s} sections, {n} sources.', w=m.get('words'), s=m.get('sections'), n=m.get('sources')))
            if m.get('problems'):
                self.result.bad('; '.join(m['problems'][:3]))
        return ok

    def write(self):
        import time

        from .. import make, outputs
        key = str(self.unit)
        WRITING[key] = time.time(); self.result.clear_msg(); self._working(); self.tick.start(1000)

        def done(_r):
            WRITING.pop(key, None)
            if self.isVisible():
                self._idle(); self.again.setEnabled(True)
                if not self.load():
                    self.result.bad(t('The model answered, but no article came out. Try Write it again.'))

        def failed(m):
            WRITING.pop(key, None)
            if self.isVisible():
                self._idle(); self.again.setEnabled(True)
                self.result.bad(t('The article could not be written: {why}', why=str(m)[:300]))
        in_background(lambda: outputs.article(self.unit, make._local_spec()), done=done, failed=failed)

    def copy(self):
        from PySide6.QtCore import QMimeData
        html, _post, _m = self._files()
        md = QMimeData(); md.setHtml(html.read_text(encoding='utf-8')); md.setText(self.view.toPlainText())
        QGuiApplication.clipboard().setMimeData(md); self.result.ok(t('Copied. Paste it in the newsletter editor.'))

    def open_post(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        _h, post, _m = self._files()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(post)))
