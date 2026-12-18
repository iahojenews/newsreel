"""Watches a video inside the app, with no extra download.

The app ships Qt without its multimedia module, so the picture comes from ffmpeg (frames sent straight to the
window, scaled down for the screen) and the sound from the same system player the Listen button uses. Both start
from the same point and the picture follows the clock of the sound, dropping a frame when it falls behind.
"""
from __future__ import annotations

import collections
import subprocess
import threading
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSlider, QVBoxLayout, QWidget

from .common import in_background, t
from .player import _clock, _quiet, _Sound, as_wav, duration

FPS = 24


def frame_size(path: Path, width: int = 640) -> tuple[int, int]:
    from ..util import tool
    try:
        out = subprocess.run([tool('ffprobe'), '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height',
                              '-of', 'csv=p=0:s=x', str(path)], capture_output=True, text=True, timeout=20, **_quiet()).stdout.strip()
        w, h = (int(x) for x in out.split('x')[:2])
    except (OSError, ValueError, subprocess.SubprocessError):
        w, h = 16, 9
    width = min(width, w) if w > 0 else width
    return width - width % 2, max(2, round(width * h / max(w, 1) / 2) * 2)


class _Frames:
    """ffmpeg sending raw frames from a point of the video; a small buffer so it never runs far ahead."""

    def __init__(self, path: Path, start: float, size: tuple[int, int]):
        from ..util import tool
        self.size = size; self.buf = collections.deque(); self.lock = threading.Condition(); self.done = False
        w, h = size
        self.proc = subprocess.Popen([tool('ffmpeg'), '-v', 'error', '-ss', f'{start:.3f}', '-i', str(path), '-an',
                                      '-vf', f'fps={FPS},scale={w}:{h}', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **_quiet())
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        n = self.size[0] * self.size[1] * 3
        while True:
            data = self.proc.stdout.read(n)
            if len(data) < n:
                break
            with self.lock:
                while len(self.buf) >= 12 and not self.done:
                    self.lock.wait(.2)
                if self.done:
                    break
                self.buf.append(data)
        with self.lock:
            self.done = True; self.lock.notify_all()

    def take(self, count: int):
        """The newest of the next `count` frames (the ones before it are late and skipped)."""
        last = None
        with self.lock:
            for _ in range(min(count, len(self.buf))):
                last = self.buf.popleft()
            self.lock.notify_all()
        return last

    @property
    def empty(self):
        with self.lock:
            return self.done and not self.buf

    def stop(self):
        with self.lock:
            self.done = True; self.lock.notify_all()
        if self.proc.poll() is None:
            self.proc.kill()


def still(path: Path, at: float, size: tuple[int, int]) -> QImage | None:
    from ..util import tool
    w, h = size
    try:
        data = subprocess.run([tool('ffmpeg'), '-v', 'error', '-ss', f'{at:.3f}', '-i', str(path), '-frames:v', '1', '-vf', f'scale={w}:{h}',
                               '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True, timeout=30, **_quiet()).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return QImage(data, w, h, w * 3, QImage.Format_RGB888).copy() if len(data) >= w * h * 3 else None


class VideoPlayer(QWidget):
    """Play / Pause, a bar to jump to any moment and the time, for one video file."""

    def __init__(self, path: Path, poster: Path | None = None, parent=None):
        super().__init__(parent)
        self.path = Path(path); self.size_ = frame_size(self.path); self.length = duration(self.path)
        self.pos = 0.0; self.started = 0.0; self.playing = False; self.frames = None; self.shown = 0; self.token = 0; self.from_ = 0.0
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(6)
        self.screen = QLabel(); self.screen.setAlignment(Qt.AlignCenter); self.screen.setMinimumSize(240, 135)
        self.screen.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.screen.setStyleSheet('background:#000; border-radius:8px;')
        self.screen.setAccessibleName(t('Video'))
        lay.addWidget(self.screen)
        row = QHBoxLayout(); row.setSpacing(8)
        from . import theme
        self.button = QPushButton(theme.icon('play'), t('Watch')); self.button.clicked.connect(self.toggle)
        self.bar = QSlider(Qt.Horizontal); self.bar.setRange(0, max(1, int(self.length * 10)))
        self.bar.sliderReleased.connect(self.seek); self.bar.setAccessibleName(t('Position in the video'))
        self.time = QLabel(f'0:00 / {_clock(self.length)}'); self.time.setProperty('muted', True)
        self.full = QPushButton(theme.icon('expand'), ''); self.full.setToolTip(t('Full screen'))
        self.full.setAccessibleName(t('Full screen')); self.full.clicked.connect(self.full_screen)
        self.screen.mouseDoubleClickEvent = lambda _e: self.full_screen()
        row.addWidget(self.button); row.addWidget(self.bar, 1); row.addWidget(self.time); row.addWidget(self.full)
        lay.addLayout(row)
        self.timer = QTimer(self); self.timer.setInterval(1000 // FPS); self.timer.timeout.connect(self._tick)
        pix = QPixmap(str(poster)) if poster and Path(poster).exists() else QPixmap()
        if pix.isNull():
            img = still(self.path, min(1.0, self.length / 2), self.size_)
            pix = QPixmap.fromImage(img) if img is not None else QPixmap()
        self.poster = pix; self._paint(pix)

    max_height = 0  # 0: a share of the window's height, so the whole frame (16:9 or 9:16) shows with its buttons

    def _box(self) -> tuple[int, int]:
        """The screen's size: as wide as there is room, never taller than the room left, in the video's own shape."""
        vw, vh = self.size_ if self.size_ and self.size_[0] and self.size_[1] else (16, 9)
        win = self.window()
        top = self.max_height or max(220, int((win.height() if win is not self else 720) * .45))
        if win is not self and self.isVisible():  # what is left below it in the window, keeping the controls in view
            left = win.height() - self.screen.mapTo(win, self.screen.rect().topLeft()).y() - 64
            top = min(top, max(220, left)) if not self.max_height else top
        w = max(240, self.screen.width())
        h = min(top, int(w * vh / vw))
        return w, h

    def _paint(self, pix: QPixmap):
        if pix.isNull():
            return
        w, h = self._box()
        if self.screen.height() != h:
            self.screen.setFixedHeight(h)
        self.screen.setPixmap(pix.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def full_screen(self):
        """The same video on the whole screen, from where it is; Esc or a double click comes back."""
        from PySide6.QtWidgets import QDialog
        at, was = (time.monotonic() - self.started if self.playing else self.pos), self.playing
        self.pause()
        d = QDialog(self.window()); d.setWindowTitle(self.path.stem); d.setStyleSheet('background:#000;')
        lay = QVBoxLayout(d); lay.setContentsMargins(12, 12, 12, 12)
        big = VideoPlayer(self.path, None, d); big.max_height = 10_000; big.full.hide(); big.pos = at
        big.screen.mouseDoubleClickEvent = lambda _e: d.accept()
        lay.addWidget(big)
        d.showFullScreen()
        if was:
            QTimer.singleShot(200, big.play)
        d.exec()
        self.pos = big.pos if not big.playing else time.monotonic() - big.started
        big.pause(); self._halt(t('Continue') if self.pos > .5 else t('Watch')); self.bar.setValue(int(self.pos * 10))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if not self.playing and self.screen.pixmap() is not None:
            self._paint(self.poster)

    def toggle(self):
        self.pause() if self.playing else self.play()

    def play(self):
        if self.length and self.pos >= self.length - .3:
            self.pos = 0.0
        self.token += 1; token = self.token; start = self.pos
        self.button.setEnabled(False); self.time.setText(t('Preparing...'))

        def ready(wav):
            if token != self.token:
                return
            self.button.setEnabled(True)
            self.frames = _Frames(self.path, start, self.size_)
            if wav:
                _Sound.play(wav, self)
            self.playing = True; self.started = time.monotonic() - start; self.shown = 0; self.from_ = start
            from . import theme
            self.button.setText(t('Pause')); self.button.setIcon(theme.icon('pause')); self.timer.start()

        def audio():
            try:
                return as_wav(self.path, start)
            except (OSError, subprocess.SubprocessError):
                return None  # a video with no sound plays in silence
        in_background(audio, done=ready, failed=lambda _m: ready(None))

    def _tick(self):
        if not self.playing or not self.frames:
            return
        self.pos = time.monotonic() - self.started
        due = int((self.pos - self.from_) * FPS) - self.shown
        if due > 0:
            data = self.frames.take(due)
            if data is not None:
                self.shown += due
                w, h = self.size_
                self.poster = QPixmap.fromImage(QImage(data, w, h, w * 3, QImage.Format_RGB888).copy()); self._paint(self.poster)
        if (self.length and self.pos >= self.length) or self.frames.empty:
            self.stop(); return
        if not self.bar.isSliderDown():
            self.bar.setValue(int(self.pos * 10))
        self.time.setText(f'{_clock(self.pos)} / {_clock(self.length)}')

    def pause(self):
        self.pos = time.monotonic() - self.started if self.playing else self.pos
        self._halt(t('Continue'))

    def stop(self):
        self.pos = 0.0 if self.length and self.pos >= self.length - .3 else self.pos
        self._halt(t('Watch'))

    def _stopped_by_other(self):  # another sound started somewhere in the app
        self.pause()

    def _halt(self, text):
        from . import theme
        self.token += 1
        was = self.playing; self.playing = False; self.timer.stop()
        if was:
            _Sound.stop(self)
        if self.frames:
            self.frames.stop(); self.frames = None
        self.button.setEnabled(True); self.button.setText(text); self.button.setIcon(theme.icon('play'))
        self.time.setText(f'{_clock(self.pos)} / {_clock(self.length)}')

    def seek(self):
        self.pos = self.bar.value() / 10
        if self.playing:
            self._halt(t('Pause')); self.play()
        else:
            img = still(self.path, self.pos, self.size_)
            if img is not None:
                self.poster = QPixmap.fromImage(img); self._paint(self.poster)
            self.time.setText(f'{_clock(self.pos)} / {_clock(self.length)}')

    def hideEvent(self, e):
        if self.playing:
            self.pause()
        super().hideEvent(e)
