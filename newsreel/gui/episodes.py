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


def datetime_now_hhmm():
    from datetime import datetime
    return datetime.now().strftime('%H:%M')


def _day(iso):
    return f'{iso[8:10]}/{iso[5:7]}' if iso and len(iso) >= 10 else ''


def when_line(u: dict) -> str:
    """Which day's news, when it was made and when it goes out, said plainly (the folder date alone was ambiguous)."""
    from ..util import cfg
    parts = []
    if u.get('news_date'):
        parts.append(t('News of {d}', d=_day(u['news_date'])))
    if u.get('made_date'):
        parts.append(t('made on {d}', d=_day(u['made_date'])))
    if u.get('published'):
        parts.append(t('published'))
    elif u.get('publish_date'):
        from datetime import date
        hhmm = cfg('schedule.publish_episode_at') if u.get('kind') == 'episode' else None
        late = u['publish_date'][:10] < date.today().isoformat() or (
            u['publish_date'][:10] == date.today().isoformat() and hhmm and hhmm < datetime_now_hhmm())
        if late:
            parts.append(t('was planned for {d}, not published yet', d=_day(u['publish_date'])))
        else:
            parts.append(t('planned for {d} at {h}', d=_day(u['publish_date']), h=hhmm) if hhmm
                         else t('planned for {d}', d=_day(u['publish_date'])))
    return ' · '.join(parts)


def group(rows: list[dict]) -> list[dict]:
    """Each episode with the Shorts made from it (its shorts/ folder) inside it; a Short of no episode stays on its own."""
    eps = {str((ROOT / u['unit']).parent): u for u in rows if u['kind'] == 'episode'}
    out = []
    for u in rows:
        u['shorts'] = [] if u['kind'] == 'episode' else u.get('shorts', [])
    for u in rows:
        if u['kind'] == 'short':
            home = eps.get(str((ROOT / u['unit']).parent.parent.parent))
            if home is not None:
                home['shorts'].append(u); continue
        out.append(u)
    for u in out:
        u['shorts'].sort(key=lambda x: x['unit'])
    return out


class ShortTile(QPushButton):
    """A Short of the episode: its cover standing up, its title under it."""

    def __init__(self, u: dict, parent=None):
        super().__init__(parent)
        self.setCheckable(True); self.setCursor(Qt.PointingHandCursor); self.setFixedSize(QSize(96, 150))
        self.setToolTip(u.get('title') or '')
        lay = QVBoxLayout(self); lay.setContentsMargins(6, 6, 6, 6); lay.setSpacing(4)
        pic = QLabel(); pic.setAlignment(Qt.AlignCenter); pic.setAttribute(Qt.WA_TransparentForMouseEvents)
        thumb = path(u.get('thumb')); pix = QPixmap(str(thumb)) if thumb and thumb.exists() else QPixmap()
        if not pix.isNull():
            pic.setPixmap(pix.scaled(QSize(150, 92), Qt.KeepAspectRatio, Qt.SmoothTransformation) if pix.width() > pix.height()
                          else pix.scaled(QSize(84, 92), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        name = QLabel(u.get('title') or t('Untitled')); name.setWordWrap(True); name.setAttribute(Qt.WA_TransparentForMouseEvents)
        f = name.font(); f.setPointSizeF(f.pointSizeF() * .85); name.setFont(f); name.setMaximumHeight(36)
        lay.addWidget(pic, 1); lay.addWidget(name)
        self.setStyleSheet('QPushButton{border:1px solid transparent; border-radius:10px; padding:0;}'
                           'QPushButton:hover{border-color: rgba(127,127,127,90);}'
                           'QPushButton:checked{border:2px solid palette(highlight);}')


class Detail(QWidget):
    """The chosen episode: the whole video (never cut, full screen a click away), what to do with it in one row and a
    menu, and its Shorts beside it, each one a click away in the same player."""

    def __init__(self, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QScrollArea
        self.lay = QVBoxLayout(self); self.lay.setContentsMargins(12, 0, 0, 0); self.lay.setSpacing(10)
        self.preview = QLabel(); self.preview.setAlignment(Qt.AlignCenter)
        self.video = None
        self.on_deleted = None
        self.episode = None  # the episode whose Shorts are shown
        self.meta = QLabel(); self.meta.setProperty('muted', True)
        self.title = QLabel(); self.title.setWordWrap(True)
        from .theme import head_font
        self.title.setFont(head_font(self.title.font(), 1.3))
        self.summary = QLabel(); self.summary.setWordWrap(True); self.summary.setProperty('muted', True)
        self.buttons = QHBoxLayout(); self.buttons.setSpacing(8)
        self.extra = QLabel(); self.extra.setWordWrap(True); self.extra.setProperty('muted', True)
        self.video_slot = QVBoxLayout()
        for w in (self.title, self.meta, self.summary):
            self.lay.addWidget(w)
        self.lay.addLayout(self.buttons)
        self.lay.addWidget(self.extra)
        self.shorts_head = QLabel(); self.shorts_head.setProperty('muted', True)
        self.lay.addWidget(self.shorts_head)
        self.strip_box = QWidget(); self.strip = QHBoxLayout(self.strip_box); self.strip.setContentsMargins(0, 0, 0, 0); self.strip.setSpacing(8)
        self.strip_area = QScrollArea(); self.strip_area.setWidget(self.strip_box); self.strip_area.setWidgetResizable(True)
        self.strip_area.setFrameShape(QScrollArea.NoFrame); self.strip_area.setFixedHeight(160)
        self.strip_area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lay.addWidget(self.strip_area)
        self.lay.addLayout(self.video_slot); self.lay.addWidget(self.preview); self.lay.addStretch(1)
        self.show_unit(None)

    def show_unit(self, u: dict | None, keep_strip: bool = False):
        while self.buttons.count():
            w = self.buttons.takeAt(0).widget()
            if w:
                w.hide(); w.deleteLater()  # gone now, not at the next turn of the event loop
        if self.video is not None:
            self.video.pause(); self.video.setParent(None); self.video.deleteLater(); self.video = None
        if not keep_strip:
            self.episode = u if u and u.get('shorts') else None
            self._fill_strip(u)
        if not u:
            self.preview.clear(); self.preview.hide(); self.meta.clear(); self.summary.clear(); self.extra.clear()
            self.title.setText(t('Choose an episode on the left.'))
            return
        thumb = path(u.get('thumb'))
        pix = QPixmap(str(thumb)) if thumb and thumb.exists() else QPixmap()
        self.preview.setPixmap(pix.scaled(QSize(480, 270), Qt.KeepAspectRatio, Qt.SmoothTransformation) if not pix.isNull() else QPixmap())
        self.preview.setVisible(not pix.isNull())
        kind = t('Short') if u['kind'] == 'short' else t('Episode')
        stories = f" · {t('{n} stories', n=u['stories'])}" if u.get('stories') else ''
        self.meta.setText(f"{kind}{stories} · {t(u.get('state') or 'Draft')}\n{when_line(u)}")
        self.title.setText(u.get('title') or t('Untitled'))
        self.summary.setText(u.get('summary') or ''); self.summary.setVisible(bool(u.get('summary')))
        from PySide6.QtWidgets import QMenu
        from . import theme
        more = QMenu(self)

        def add(label, fn, primary=False, icon=None):
            b = QPushButton(theme.icon(icon), label) if icon else QPushButton(label)
            b.clicked.connect(fn); b.setProperty('primary', primary); self.buttons.addWidget(b)

        def menu(label, fn):
            more.addAction(label).triggered.connect(lambda _c=False: fn())
        clip = path(u.get('video')) if u.get('video') else None
        quick = (ROOT / u['unit']).parent / 'video' / 'preview.mp4'
        clip = clip if clip and clip.exists() else (quick if quick.exists() else None)
        if clip is not None:  # watched right here, whole, with the thumbnail as its poster
            from .video import VideoPlayer
            self.video = VideoPlayer(clip, thumb if thumb and thumb.exists() else None)
            self.video_slot.addWidget(self.video); self.preview.hide()
        if u.get('audio') and clip is None:
            from .player import Player
            self.buttons.addWidget(Player(path(u['audio'])))
        if u.get('has_script') and u['kind'] == 'episode' and not u.get('published') and not u.get('video'):
            from .review import ReviewDialog
            prod = appcore.production_state() or {}
            facts = prod.get('waiting') and 'no source' in (prod.get('step') or '') and u['unit'] == prod.get('unit')
            add(t('Check the sentences without a source') if facts else t('Review and approve'),
                lambda: ReviewDialog(u['unit'], self.window()).exec(), True)
        if u.get('video') and not u.get('published') and not u.get('example'):
            from .accounts import ScheduleDialog
            mine = [x['unit'] for x in (self.episode or {}).get('shorts') or [] if not x.get('published')] \
                if u['kind'] == 'episode' and self.episode and self.episode['unit'] == u['unit'] else []
            add(t('Publish...'), lambda _c=False, u=u, mine=mine: ScheduleDialog(u['unit'], u['kind'], self, shorts=mine,
                                                                                  title=u.get('title') or '').exec(), True, 'publishing')
        if u.get('has_script'):
            add(t('Script'), lambda: ScriptDialog(u['unit'], self.window()).exec(), icon='episodes')
        if u.get('state') in ('Stopped', 'Cancelled', 'Draft') and u['kind'] == 'episode' and not u.get('video'):
            def go_on(_c=False, unit=u['unit']):
                try:
                    appcore.resume_production(ROOT / unit)
                except ValueError as e:
                    self.extra.setText(str(e)); return
                if self.on_deleted:
                    self.on_deleted()  # the list and this panel show it in production now
            add(t('Go on from where it stopped'), go_on, True)
        if u.get('has_script') and u['kind'] == 'episode' and not u.get('published') and u.get('video'):
            from .review import ReviewDialog
            menu(t('Review the script'), lambda: ReviewDialog(u['unit'], self.window()).exec())
        if u['kind'] == 'episode' and u.get('video'):
            from .packaging import ArticleDialog, PackagingDialog
            menu(t('Titles and thumbnails'), lambda: PackagingDialog(u['unit'], self.window()).exec())
            menu(t('Newsletter and blog post'), lambda: ArticleDialog(u['unit'], self.window()).exec())
            menu(t('Dub into another language...'), lambda: self.dub(u))
        if u.get('audio') and clip is not None:
            menu(t('Audio only'), lambda: open_file(u['audio']))
        outs = [(k, p) for k, p in (u.get('outputs') or {}).items() if k not in ('video', 'thumbnail', 'cover')]
        if outs:
            more.addSeparator()
            for k, p in outs:
                menu(t(OUTPUT_NAMES.get(k, k)), lambda p=p: open_file(p))
        more.addSeparator()
        menu(t('Open the folder'), lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str((ROOT / u['unit']).parent))))
        if not u.get('published') and not u.get('example') and u.get('state') != 'In production':
            menu(t('Delete this episode...') if u['kind'] == 'episode' else t('Delete this Short...'), lambda u=u: self.delete(u))
        more_b = QPushButton(theme.icon('chevron'), t('More')); more_b.setMenu(more); self.buttons.addWidget(more_b)
        self.buttons.addStretch(1)
        notes = []
        if u.get('youtube'):
            notes.append(f"YouTube · {u['youtube']}")
        if u.get('pending'):
            notes.append(t('{n} pending', n=u['pending']))
        self.extra.setText('\n'.join(notes)); self.extra.setVisible(bool(notes))
        for b in self.strip_box.findChildren(QPushButton):
            b.setChecked(b.property('unit') == u['unit'])

    def _fill_strip(self, u):
        while self.strip.count():
            w = self.strip.takeAt(0).widget()
            if w:
                w.hide(); w.deleteLater()  # gone now, not at the next turn of the event loop
        ep = self.episode
        self.shorts_head.setVisible(bool(ep)); self.strip_area.setVisible(bool(ep))
        if not ep:
            return
        self.shorts_head.setText(t('This episode: the long video and {n} Shorts. Choose one to watch.', n=len(ep['shorts'])))
        main = ShortTile({**ep, 'title': t('Long video')}); main.setFixedSize(QSize(170, 150)); main.setProperty('unit', ep['unit'])
        main.clicked.connect(lambda _c=False: self.show_unit(ep, keep_strip=True)); self.strip.addWidget(main)
        for s in ep['shorts']:
            tile = ShortTile(s); tile.setProperty('unit', s['unit'])
            tile.clicked.connect(lambda _c=False, s=s: self.show_unit(s, keep_strip=True)); self.strip.addWidget(tile)
        self.strip.addStretch(1)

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
    max_width = 1600

    def build(self):
        self.production = Production(); self.body.addWidget(self.production)
        self.production.finished.connect(self.refresh)
        split = QSplitter(Qt.Horizontal)
        self.list = QListWidget(); self.list.setIconSize(QSize(128, 72)); self.list.setSpacing(2)
        self.list.setWordWrap(True); self.list.setMinimumHeight(420); self.list.setMinimumWidth(300)
        self.list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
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
        self.holder = self.detail
        split.addWidget(left); split.addWidget(self.detail); split.setStretchFactor(0, 2); split.setStretchFactor(1, 5)
        split.setSizes([360, 900]); split.setChildrenCollapsible(False)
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
        if f != 'short':
            show = group(show)  # the long video and its Shorts are one episode
        current = self.list.currentItem().data(Qt.UserRole)['unit'] if self.list.currentItem() else None
        self.list.clear()
        for u in show:
            thumb = path(u.get('thumb'))
            icon = QIcon(str(thumb)) if thumb and thumb.exists() else QIcon()
            n = len(u.get('shorts') or [])
            label = (f"{u.get('title') or t('Untitled')}\n{t('News of {d}', d=_day(u.get('news_date'))) if u.get('news_date') else ''} · {t(u['state'])}"
                     + (f" · {t('{n} Shorts', n=n)}" if n else ''))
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
        self.empty.setVisible(not show); self.list.setVisible(bool(show)); self.holder.setVisible(bool(show))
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
