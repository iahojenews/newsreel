"""What every form of the app shares: the unsaved-changes guard, checks as you type, the "?" help of each field,
notices that go away by themselves and errors in plain words with the next step."""
from __future__ import annotations

import re

from PySide6.QtCore import QEasingCurve, QObject, QPropertyAnimation, Qt, QTimer
from PySide6.QtWidgets import (QAbstractButton, QAbstractSpinBox, QComboBox, QFormLayout, QGraphicsOpacityEffect, QHBoxLayout,
                               QLabel, QLineEdit, QPlainTextEdit, QPushButton, QTableWidget, QToolButton, QToolTip, QWidget)

from .common import t

# ------------------------------------------------------------------ errors in plain words (#23)
# (pattern in the technical message, what happened, what to do next)
ERRORS = (
    (r'threads is refusing connections', 'Threads is refusing connections from this computer or network (error 429).',
     'Connect Threads on another computer, or on this one over another network (a phone hotspot, for example). '
     'Newsreel cannot lift the block.'),
    (r'no space left|winerror 112|disk full', 'The disk is full.', 'Free some space and try again.'),
    (r'memoryerror|0xc0000005|winerror 1455|paging file', 'The computer ran out of memory.',
     'Close other programs (browser tabs too) and try again.'),
    (r'ffmpeg.*(not found|não|cannot)|no ffmpeg', 'The video tool (ffmpeg) is missing.', 'Open Tools and install the parts that are missing.'),
    (r'http error 401|http error 403|\b401\b|\b403\b|unauthori[sz]ed|forbidden|invalid_grant|token.*(expired|revoked)',
     'The service did not accept the sign-in.', 'Sign in again in Publishing.'),
    (r'http error 404|\b404\b|not found: http', 'The address was not found.', 'Check the address you typed.'),
    (r'http error 429|rate limit|too many requests', 'The service asked us to slow down.', 'Wait a few minutes and try again.'),
    (r'http error 5\d\d|\b50[0-4]\b|bad gateway|service unavailable', 'The service is having trouble right now.',
     'Try again in a few minutes.'),
    (r'timed? ?out|timeout', 'It took too long to answer.', 'Check the internet connection and try again.'),
    (r'urlerror|getaddrinfo|name or service not known|nodename|connection (refused|reset|aborted)|unreachable|winerror 1006\d|'
     r'no route to host|ssl', 'Could not reach the service.', 'Check the internet connection and try again.'),
    (r'permission ?denied|permissionerror|winerror 5\b|winerror 32|access is denied|being used by another process',
     'A file could not be written.', 'Close programs that may be using the channel folder and try again.'),
    (r'jsondecodeerror|expecting value|invalid json|yaml', 'A settings file is damaged.', 'Restore a backup in Backups, or save the screen again.'),
    (r'no such file|filenotfounderror|winerror 2\b|winerror 3\b|cannot find the (file|path)', 'A file that is needed was not found.',
     'Open Tools and install the parts that are missing.'),
)


def explain(message: str) -> tuple[str, str | None]:
    """(what happened, what to do) for a technical message; the message itself when it is already plain."""
    low = (message or '').lower()
    for pattern, what, todo in ERRORS:
        if re.search(pattern, low):
            return t(what), t(todo)
    return message, None


# ------------------------------------------------------------------ notices that go away (#8)
class Toast(QLabel):
    """A short notice in the corner of the window that fades away after a few seconds."""

    def __init__(self, host: QWidget):
        super().__init__(host)
        self.setObjectName('toast'); self.setWordWrap(True); self.setMaximumWidth(380)
        self.setAttribute(Qt.WA_TransparentForMouseEvents); self.hide()
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.timeout.connect(self.fade)
        self.fx = QGraphicsOpacityEffect(self); self.setGraphicsEffect(self.fx)
        self.anim = QPropertyAnimation(self.fx, b'opacity', self); self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.finished.connect(lambda: self.hide() if self.fx.opacity() < .05 else None)

    def show_text(self, text: str, kind: str = 'ok', ms: int = 4000):
        from . import theme
        ok = kind == 'ok'
        bg = self.palette().color(self.palette().ColorRole.Highlight) if ok else theme.QColor('#C62828')
        ink = '#000000' if bg.lightnessF() > .6 else '#FFFFFF'
        self.setStyleSheet(f'QLabel#toast{{background:{bg.name()}; color:{ink}; border-radius:8px; padding:10px 16px;}}')
        self.setText(('✓  ' if ok else '') + text); self.adjustSize(); self.place()
        self.raise_(); self.show()
        if theme.motion():
            self.anim.stop(); self.anim.setDuration(160); self.anim.setStartValue(0.0); self.anim.setEndValue(1.0); self.anim.start()
        else:
            self.fx.setOpacity(1.0)
        self.timer.start(ms)

    def place(self):
        p = self.parentWidget()
        self.move(p.width() - self.width() - 24, p.height() - self.height() - 24)

    def fade(self):
        from . import theme
        if not theme.motion():
            self.hide(); return
        self.anim.stop(); self.anim.setDuration(400); self.anim.setStartValue(self.fx.opacity()); self.anim.setEndValue(0.0)
        self.anim.start()


def toast(widget: QWidget, text: str, kind: str = 'ok'):
    win = widget.window() if widget else None
    host = getattr(win, 'toast_host', None)
    if host is None:
        return False
    host.show_text(text, kind)
    return True


# ------------------------------------------------------------------ "?" help of a field (#7)
HELP = {
    'Channel name': 'How the channel is called in the videos, the thumbnails and the descriptions.',
    'Handle (starts with @)': 'The address of the channel on YouTube and TikTok, such as @iahojenews. It goes in the end screen and the descriptions.',
    'What the audience gets': 'One or two sentences with the promise of the channel. The script and the titles follow it.',
    'Who it is for': 'Who watches: age, work, what they already know. The script explains things at their level.',
    'Language of the videos': 'The language the script, the voice and the subtitles are written in.',
    'Time zone': 'Used to know what "today" and "yesterday" are, and when to produce and publish.',
    'Episode length': 'The script is written for this length. Longer episodes cover more stories.',
    'Host name': 'The name of the narrator, said at the opening. The narrator is never presented as an expert.',
    'Role': 'How the host is introduced, in a few words.',
    'Tone': 'How the host talks: for example, friendly and direct, without jokes.',
    'Publish the episode at': 'The time the episode goes public. If you approve each episode, it waits for your OK.',
    'Weekly edition on': 'The day of the week with the weekly study instead of the daily news.',
    'Titles': 'The font of titles, thumbnails and big numbers.',
    'Text': 'The font of subtitles and body text.',
    'Music bed': 'The music under the voice. It lowers by itself when the host talks.',
    'Music level': 'How loud the music is under the voice.',
    'Effects level': 'How loud the sound effects of the scenes are.',
    'Speed': '1.00 is the natural speed of the voice.',
    'Guidance (cfg)': 'How closely the voice follows the reference. Higher is closer but can sound stiff.',
    'Steps': 'More steps sound a little better and take longer.',
    'Pause between sentences': 'Silence added between one sentence and the next.',
    'Model': 'The AI that researches and writes the script.',
    'Address of the model server': 'Only for a model running on this computer or your network, such as http://localhost:11434.',
    'Effort': 'More effort writes a better script and takes longer.',
    'Links': 'Pages about the topic, separated by spaces. They become the sources of the episode.',
    'In the series': 'The series this topic belongs to. Its episodes go to the playlist of the series.',
    'Podcast name': 'The name of the podcast feed made from the episodes.',
    'Address of the files': 'The public address where the audio files of the podcast are.',
}


def add_help(root: QWidget):
    """A "?" next to each field that has an explanation: hover or click it to read it."""
    known = {t(k): t(v) for k, v in HELP.items()}
    for form in root.findChildren(QFormLayout):
        for r in range(form.rowCount()):
            item = form.itemAt(r, QFormLayout.LabelRole)
            lab = item.widget() if item else None
            if not isinstance(lab, QLabel) or lab.property('nr_help') or lab.text() not in known:
                continue
            lab.setProperty('nr_help', True)
            text = known[lab.text()]
            box = QWidget(); row = QHBoxLayout(box); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(4)
            form.removeItem(item)
            q = QToolButton(); q.setText('?'); q.setAutoRaise(True); q.setCursor(Qt.WhatsThisCursor); q.setFixedSize(18, 18)
            q.setToolTip(text); q.setAccessibleName(t('Help: {f}', f=lab.text()))
            q.setStyleSheet('QToolButton{border:1px solid palette(mid); border-radius:9px; font-size:10px; font-weight:600;}')
            q.clicked.connect(lambda _c=False, b=q, tx=text: QToolTip.showText(b.mapToGlobal(b.rect().bottomLeft()), tx, b))
            lab.setToolTip(text)
            row.addWidget(lab); row.addWidget(q); row.addStretch(1)
            form.setWidget(r, QFormLayout.LabelRole, box)


# ------------------------------------------------------------------ checks as you type (#6)
HANDLE = re.compile(r'@[A-Za-z0-9._-]{3,30}')


def rule_required(msg):
    return lambda s: '' if s.strip() else t(msg)


def rule_handle(s):
    return '' if not s.strip() or HANDLE.fullmatch(s.strip()) else t('Start with @ and use only letters, numbers, dot, dash or underscore (3 to 30).')


def rule_url(s):
    return '' if not s.strip() or re.match(r'https?://\S+\.\S+|https?://(localhost|127\.0\.0\.1)', s.strip()) else \
        t('Start the address with http:// or https://.')


def rule_urls(s):
    bad = [w for w in s.split() if not re.match(r'https?://\S+\.\S+', w)]
    return '' if not bad else t('Each link needs to start with http:// or https:// ({w}).', w=bad[0][:40])


RULES = {'Channel name': rule_required('Give the channel a name.'), 'Handle (starts with @)': rule_handle, 'Links': rule_urls,
         'Address of the model server': rule_url, 'Address of the files': rule_url, 'Server': rule_url}


class Check(QObject):
    """Shows what is wrong right under the field while it is typed, and a red border."""

    def __init__(self, field, rule, form: QFormLayout):
        super().__init__(field)
        self.field, self.rule = field, rule
        self.msg = QLabel(); self.msg.setWordWrap(True); self.msg.setStyleSheet('color:#E5534B; font-size:11px;'); self.msg.hide()
        r, _role = form.getWidgetPosition(field)
        form.insertRow(r + 1, '', self.msg)
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(350); self.timer.timeout.connect(self.run)
        sig = field.textChanged
        sig.connect(lambda *_: self.timer.start())

    def text(self):
        return self.field.toPlainText() if isinstance(self.field, QPlainTextEdit) else self.field.text()

    def run(self) -> bool:
        problem = self.rule(self.text())
        self.msg.setText(problem); self.msg.setVisible(bool(problem))
        self.field.setProperty('invalid', bool(problem))
        self.field.setStyleSheet('border:1px solid #E5534B; border-radius:4px;' if problem else '')
        return not problem


def add_checks(root: QWidget) -> list[Check]:
    known = {t(k): v for k, v in RULES.items()}
    out = []
    for form in root.findChildren(QFormLayout):
        for r in range(form.rowCount()):
            li, fi = form.itemAt(r, QFormLayout.LabelRole), form.itemAt(r, QFormLayout.FieldRole)
            lab = li.widget() if li else None
            if lab is not None and not isinstance(lab, QLabel):  # the help box wraps the label
                lab = lab.findChild(QLabel)
            field = fi.widget() if fi else None
            if field is not None and not isinstance(field, (QLineEdit, QPlainTextEdit)):
                field = field.findChild(QLineEdit)
            if isinstance(lab, QLabel) and isinstance(field, (QLineEdit, QPlainTextEdit)) and lab.text() in known \
                    and not field.property('nr_check'):
                field.setProperty('nr_check', True)
                out.append(Check(field, known[lab.text()], form))
    return out


# ------------------------------------------------------------------ unsaved changes (#5)
def save_buttons(root: QWidget) -> list[QPushButton]:
    names = {t('Save'), t('Save changes')}
    return [b for b in root.findChildren(QPushButton) if b.property('saves') or (b.isDefault() and b.text().strip() in names)]


class Changes(QObject):
    """Knows when a screen has edits that were not saved. Only what the person does counts (typing, picking,
    ticking): values the screen fills in by itself never do."""

    def __init__(self, page):
        super().__init__(page)
        self.page, self.dirty, self.loading = page, False, False
        self.saves = save_buttons(page.widget())
        if not self.saves:
            return
        for b in self.saves:  # pressed comes before clicked: a refusal during the save marks the screen again
            b.pressed.connect(self.saved)
        for w in page.widget().findChildren(QWidget):
            if w in self.saves:
                continue
            if isinstance(w, QLineEdit):
                w.textEdited.connect(self.touch)
            elif isinstance(w, QPlainTextEdit):
                w.textChanged.connect(lambda _w=w: self.touch() if _w.hasFocus() else None)
            elif isinstance(w, QComboBox):
                w.activated.connect(self.touch)
            elif isinstance(w, QAbstractSpinBox):
                sig = getattr(w, 'valueChanged', None) or getattr(w, 'dateTimeChanged', None)
                if sig is not None:
                    sig.connect(lambda *_a, _w=w: self.touch() if _w.hasFocus() else None)
            elif isinstance(w, QTableWidget):
                w.itemChanged.connect(lambda *_a, _w=w: self.touch() if _w.hasFocus() or _w.state() == _w.State.EditingState else None)
            elif isinstance(w, QAbstractButton) and (w.isCheckable() or hasattr(w, 'picked')):
                (w.picked if hasattr(w, 'picked') else w.clicked).connect(self.touch)

    @property
    def active(self):
        return bool(self.saves)

    def touch(self, *_):
        if not self.loading:
            self.dirty = True

    def saved(self):
        self.dirty = False

    def clean(self):
        self.dirty = False

    def save(self) -> bool:
        """Clicks the Save of the screen; True when nothing was refused."""
        for b in self.saves:
            if b.isVisible() and b.isEnabled():
                b.click()
        return not self.dirty


def mark_refused(widget: QWidget):
    """A save that was refused leaves the screen with its edits still unsaved."""
    w = widget
    while w is not None:
        ch = getattr(w, 'changes', None)
        if ch is not None and ch.active:
            ch.dirty = True; return
        w = w.parentWidget()
