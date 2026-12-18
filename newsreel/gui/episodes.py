"""Episodes: everything made on this computer, as a native gallery. Each item shows its thumbnail and plain state;
the panel beside it opens the video or audio in the system's player, shows the script with its sources and opens
the files. Nothing here publishes."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox,
                               QPushButton, QSplitter, QTextBrowser, QVBoxLayout, QWidget)

from .. import appcore
from ..util import ROOT, read
from .common import Page, t
from .production import Production

OUTPUT_NAMES = {'description': 'Description', 'captions': 'Captions', 'qa': 'QA', 'sources': 'Sources', 'seo': 'Tags and hashtags'}


def path(rel: str):
    return ROOT / rel if rel else None


def open_file(rel: str):
    p = path(rel)
    if p and p.exists():
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))


class ScriptDialog(QDialog):
    """The script, turn by turn, with the sources each turn cites."""

    def __init__(self, unit: str, parent=None):
        super().__init__(parent)
        d = read(ROOT / unit)
        self.setWindowTitle(d.get('title') or t('Untitled'))
        self.resize(760, 640)
        lay = QVBoxLayout(self)
        view = QTextBrowser(); view.setOpenLinks(False)  # nothing opens in the browser: the address shows on hover
        srcs = {x['id']: x for x in d.get('sources') or []}
        esc = lambda s: (s or '').replace('&', '&amp;').replace('<', '&lt;')  # noqa: E731
        parts = [f"<h2>{esc(d.get('title') or t('Untitled'))}</h2><p>{esc(d.get('coverage_date') or '')}</p><ol>"]
        for x in d.get('script_turns') or []:
            cites = ' · '.join(f'<a href="{s["url"]}">{esc(s.get("screen_label") or s.get("publisher"))}</a>'
                               for s in (srcs.get(i) for i in x.get('source_ids') or []) if s)
            parts.append(f"<li><p>{esc(x.get('text'))}</p>{f'<p><small>{cites}</small></p>' if cites else ''}</li>")
        parts.append('</ol>')
        if d.get('sources'):
            parts.append(f"<h3>{t('Sources')}</h3><ul>")
            parts += [f'<li><a href="{s["url"]}">{esc(s.get("title"))}</a> · {esc(s.get("publisher"))} · {(s.get("published_at") or "")[:10]}</li>'
                      for s in d['sources']]
            parts.append('</ul>')
        view.setHtml(''.join(parts))
        lay.addWidget(view)
        box = QDialogButtonBox(QDialogButtonBox.Close); box.rejected.connect(self.reject); lay.addWidget(box)


class Detail(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.lay = QVBoxLayout(self); self.lay.setContentsMargins(12, 0, 0, 0)
        self.preview = QLabel(); self.preview.setAlignment(Qt.AlignCenter); self.preview.setMinimumHeight(200)
        self.video = None
        self.on_deleted = None
        self.meta = QLabel(); self.meta.setEnabled(False)
        self.title = QLabel(); self.title.setWordWrap(True)
        f = self.title.font(); f.setBold(True); f.setPointSizeF(f.pointSizeF() * 1.2); self.title.setFont(f)
        self.summary = QLabel(); self.summary.setWordWrap(True)
        self.buttons = QVBoxLayout()
        self.extra = QLabel(); self.extra.setWordWrap(True)
        self.video_slot = QVBoxLayout()
        self.lay.addLayout(self.video_slot)
        for w in (self.preview, self.meta, self.title, self.summary):
            self.lay.addWidget(w)
        self.lay.addLayout(self.buttons); self.lay.addWidget(self.extra); self.lay.addStretch(1)
        self.show_unit(None)

    def show_unit(self, u: dict | None):
        while self.buttons.count():
            w = self.buttons.takeAt(0).widget()
            if w:
                w.deleteLater()
        if self.video is not None:
            self.video.pause(); self.video.setParent(None); self.video.deleteLater(); self.video = None
        if not u:
            self.preview.clear(); self.meta.clear(); self.summary.clear(); self.extra.clear()
            self.title.setText(t('Choose an episode on the left.'))
            return
        thumb = path(u.get('thumb'))
        pix = QPixmap(str(thumb)) if thumb and thumb.exists() else QPixmap()
        self.preview.setPixmap(pix.scaled(QSize(420, 236), Qt.KeepAspectRatio, Qt.SmoothTransformation) if not pix.isNull() else QPixmap())
        self.preview.setVisible(not pix.isNull())
        kind = t('Short') if u['kind'] == 'short' else t('Episode')
        stories = f" · {t('{n} stories', n=u['stories'])}" if u.get('stories') else ''
        self.meta.setText(f"{kind} · {u.get('date') or ''}{stories} · {t(u.get('state') or 'Draft')}")
        self.title.setText(u.get('title') or t('Untitled'))
        self.summary.setText(u.get('summary') or '')

        def add(label, fn, primary=False):
            b = QPushButton(label); b.clicked.connect(fn); b.setDefault(primary); self.buttons.addWidget(b)
        clip = path(u.get('video')) if u.get('video') else None
        quick = (ROOT / u['unit']).parent / 'video' / 'preview.mp4'
        clip = clip if clip and clip.exists() else (quick if quick.exists() else None)
        if clip is not None:  # watched right here, with the thumbnail as its poster
            from .video import VideoPlayer
            self.video = VideoPlayer(clip, thumb if thumb and thumb.exists() else None)
            self.video_slot.addWidget(self.video); self.preview.hide()
        if u.get('audio'):
            from .player import Player
            self.buttons.addWidget(Player(path(u['audio'])))
        if u.get('has_script'):
            add(t('Script'), lambda: ScriptDialog(u['unit'], self.window()).exec())
        if u.get('has_script') and u['kind'] == 'episode' and not u.get('published'):
            from .review import ReviewDialog
            add(t('Review and approve') if not u.get('video') else t('Review the script'),
                lambda: ReviewDialog(u['unit'], self.window()).exec(), not u.get('video'))
        if u.get('video') and not u.get('published') and not u.get('example'):
            from .accounts import ScheduleDialog
            add(t('Schedule publishing...'), lambda _c=False, u=u: ScheduleDialog(u['unit'], u['kind'], self.window()).exec())
        if u['kind'] == 'episode' and u.get('video'):
            from .packaging import PackagingDialog
            add(t('Titles and thumbnails'), lambda: PackagingDialog(u['unit'], self.window()).exec())
            from .packaging import ArticleDialog
            add(t('Newsletter and blog post'), lambda: ArticleDialog(u['unit'], self.window()).exec())
            add(t('Dub into another language...'), lambda: self.dub(u))
        if u.get('state') in ('Stopped', 'Cancelled', 'Draft') and u['kind'] == 'episode' and not u.get('video'):
            def go_on(_c=False, unit=u['unit']):
                try:
                    appcore.resume_production(ROOT / unit)
                except ValueError as e:
                    self.extra.setText(str(e)); return
                if self.on_deleted:
                    self.on_deleted()  # the list and this panel show it in production now
            add(t('Go on from where it stopped'), go_on)
        for k, p in (u.get('outputs') or {}).items():
            if k not in ('video', 'thumbnail', 'cover'):
                add(t(OUTPUT_NAMES.get(k, k)), lambda _c=False, p=p: open_file(p))
        add(t('Open the folder'), lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str((ROOT / u['unit']).parent))))
        if not u.get('published') and not u.get('example') and u.get('state') != 'In production':
            add(t('Delete this episode...') if u['kind'] == 'episode' else t('Delete this Short...'), lambda _c=False, u=u: self.delete(u))
        notes = []
        if u.get('youtube'):
            notes.append(f"YouTube · {u['youtube']}")
        if u.get('pending'):
            notes.append(t('{n} pending', n=u['pending']))
        self.extra.setText('\n'.join(notes))

    def delete(self, u):
        what = u.get('title') or t('Untitled')
        extra = t('Its Shorts, audio and files go with it.') if u['kind'] == 'episode' else ''
        if QMessageBox.question(self, t('Delete'), t('Delete "{title}"? It was never published. {extra}', title=what, extra=extra).strip()
                                + '\n\n' + t('It moves to data/deleted, where you can still recover it by hand.'),
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        try:
            appcore.delete_unit(u['unit'])
        except ValueError as e:
            QMessageBox.warning(self, t('Delete'), str(e)); return
        if self.on_deleted:
            self.on_deleted()

    def dub(self, u):
        """Picks a language and starts the dub; the progress shows in Tools."""
        from PySide6.QtWidgets import QInputDialog
        from .. import i18n
        have = read(ROOT / u['unit']).get('language') or ''
        langs = [(c, appcore.LANGUAGE_NAMES.get(c, c)) for c in i18n.available() if c.split('-')[0] != have.split('-')[0]]
        name, ok = QInputDialog.getItem(self, t('Dub into another language...'),
                                        t('Language of the new version (same voice, new captions and screens):'),
                                        [n for _c, n in langs], 0, False)
        if not ok:
            return
        code = next(c for c, n in langs if n == name)
        try:
            job = appcore.dub_production(u['unit'], code)
        except ValueError as e:
            self.extra.setText(str(e)); return
        self.extra.setText(t('Dubbing into {lang}. The new video goes in the dub folder of this episode.', lang=name))
        win = self.window()
        if hasattr(win, 'go'):
            win.go('tools', job)


class EpisodesPage(Page):
    title = 'Episodes'
    about = 'Everything made on this computer: episodes, Shorts, thumbnails, scripts and audio. Nothing here is published until you say so.'
    max_width = 1400

    def build(self):
        self.production = Production(); self.body.addWidget(self.production)
        self.production.finished.connect(self.refresh)
        split = QSplitter(Qt.Horizontal)
        self.list = QListWidget(); self.list.setViewMode(QListWidget.IconMode); self.list.setIconSize(QSize(192, 108))
        self.list.setResizeMode(QListWidget.Adjust); self.list.setMovement(QListWidget.Static); self.list.setSpacing(8)
        self.list.setWordWrap(True); self.list.setGridSize(QSize(216, 170)); self.list.setMinimumHeight(420)
        from PySide6.QtWidgets import QComboBox, QLineEdit
        from . import theme
        from .common import EmptyState
        self.empty = EmptyState('episodes', 'No episodes yet', 'The first one appears here as soon as production starts.',
                                'Start production', self.start_production)
        self.search = QLineEdit(); self.search.setPlaceholderText(t('Search by title or date...')); self.search.setClearButtonEnabled(True)
        self.search.addAction(theme.icon('search'), QLineEdit.LeadingPosition); self.search.textChanged.connect(lambda _t: self.refresh())
        self.filter = QComboBox()
        for code, label in (('all', 'Everything'), ('waiting', 'Waiting for you'), ('published', 'Published'),
                            ('draft', 'Drafts and stopped'), ('episode', 'Episodes only'), ('short', 'Shorts only')):
            self.filter.addItem(t(label), code)
        self.filter.currentIndexChanged.connect(lambda _i: self.refresh())
        bar = QHBoxLayout(); bar.addWidget(self.search, 1); bar.addWidget(self.filter)
        left = QWidget(); ll = QVBoxLayout(left); ll.setContentsMargins(0, 0, 0, 0); ll.addLayout(bar)
        ll.addWidget(self.empty, 1); ll.addWidget(self.list, 1)
        self.detail = Detail(); self.detail.on_deleted = self.refresh
        split.addWidget(left); split.addWidget(self.detail); split.setStretchFactor(0, 3); split.setStretchFactor(1, 2)
        self.body.addWidget(split, 1)
        self.list.currentItemChanged.connect(lambda cur, _p: self.detail.show_unit(cur.data(Qt.UserRole) if cur else None))
        row = QHBoxLayout(); self.examples = QPushButton(t('Show the ready-made examples')); self.examples.setCheckable(True)
        self.examples.toggled.connect(lambda _on: self.refresh()); row.addWidget(self.examples); row.addStretch(1)
        self.body.addLayout(row)
        self.refresh()

    def refresh(self):
        prod = appcore.production_state()
        self.production.refresh()
        s = appcore.section(appcore.units)
        rows = [u for u in s.get('data') or [] if u.get('kind') in ('episode', 'short')]
        for u in rows:
            u['state'] = appcore.unit_state(u, prod)
        from .palette import matches
        show = [u for u in rows if self.examples.isChecked() or not u.get('example')]
        anything = bool(show)
        f = self.filter.currentData() or 'all'
        keep = {'all': lambda u: True, 'episode': lambda u: u['kind'] == 'episode', 'short': lambda u: u['kind'] == 'short',
                'published': lambda u: u['state'] == 'Published',
                'waiting': lambda u: u['state'] in ('Waiting for your review', 'Waiting for approval', 'Ready'),
                'draft': lambda u: u['state'] in ('Draft', 'Stopped', 'Cancelled')}[f]
        q = self.search.text()
        show = [u for u in show if keep(u) and (not q.strip() or matches(q, f"{u.get('title') or ''} {u.get('date') or ''} {t(u['state'])}"))]
        current = self.list.currentItem().data(Qt.UserRole)['unit'] if self.list.currentItem() else None
        self.list.clear()
        for u in show:
            thumb = path(u.get('thumb'))
            icon = QIcon(str(thumb)) if thumb and thumb.exists() else QIcon()
            label = f"{u.get('title') or t('Untitled')}\n{t(u['state'])}"
            it = QListWidgetItem(icon, label); it.setData(Qt.UserRole, u); it.setToolTip(u.get('title') or '')
            self.list.addItem(it)
            if u['unit'] == current:
                self.list.setCurrentItem(it)
        running = bool(prod and prod['job']['state'] == 'running')
        if not s.get('ok'):
            self.empty.say(t('Could not read the episodes'), s.get('error') or ''); self.empty.button.hide()
        elif not anything:
            self.empty.say(t('No episodes yet'), t('The episode in production shows up here once its edition is created.') if running
                           else t('The first one appears here as soon as production starts.'))
            self.empty.button.setVisible(not running)
        elif not show:
            self.empty.say(t('Nothing matches'), t('Try another word or show everything.')); self.empty.button.hide()
        self.empty.setVisible(not show); self.list.setVisible(bool(show)); self.detail.setVisible(bool(show))
        if self.list.currentRow() < 0 and self.list.count():
            self.list.setCurrentRow(0)
        self.detail.show_unit(self.list.currentItem().data(Qt.UserRole) if self.list.currentItem() else None)
        self.production.refresh()

    def start_production(self):
        self.ensureWidgetVisible(self.production.start); self.production.start.setFocus()
        if self.production.topic.isVisible() and not self.production.topic.text().strip():
            self.production.topic.setFocus(); return
        self.production.go()

    def select_unit(self, unit: str):
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.UserRole)['unit'] == unit:
                self.list.setCurrentRow(i)
