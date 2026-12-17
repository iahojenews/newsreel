"""Plays audio inside the app: a Listen button that turns into Pause and Continue, with the time.

The app ships Qt without its multimedia module, so the sound is played by the system itself, with no window: winsound
on Windows, afplay on a Mac, paplay or aplay on Linux. Any format is first turned into a WAV by ffmpeg (from the
paused point when continuing). One sound at a time: starting another one stops the first.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from .common import t

CACHE = Path(tempfile.gettempdir()) / 'newsreel-listen'


def _quiet():
    return {'creationflags': getattr(subprocess, 'CREATE_NO_WINDOW', 0)} if os.name == 'nt' else {}


def duration(path: Path) -> float:
    from ..util import tool
    try:
        out = subprocess.run([tool('ffprobe'), '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(path)],
                             capture_output=True, text=True, timeout=20, **_quiet()).stdout.strip()
        return float(out or 0)
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0.0


def as_wav(path: Path, start: float = 0.0) -> Path:
    """A plain 16-bit WAV of the file from `start` seconds (cached by file, date and start)."""
    from ..util import tool
    st = path.stat()
    key = hashlib.sha1(f'{path.resolve()}|{st.st_mtime_ns}|{st.st_size}|{start:.2f}'.encode()).hexdigest()[:16]
    CACHE.mkdir(parents=True, exist_ok=True)
    out = CACHE / f'{key}.wav'
    if not out.exists():
        tmp = out.with_suffix('.part.wav')
        subprocess.run([tool('ffmpeg'), '-v', 'error', '-y', '-ss', f'{start:.3f}', '-i', str(path), '-vn', '-ac', '2', '-ar', '44100',
                        '-c:a', 'pcm_s16le', str(tmp)], check=True, capture_output=True, timeout=300, **_quiet())
        tmp.replace(out)
    return out


class _Sound:
    """The one sound playing in the app."""
    proc = None
    owner = None

    @classmethod
    def play(cls, wav: Path, owner):
        cls.stop()
        cls.owner = owner
        if sys.platform == 'win32':
            import winsound
            winsound.PlaySound(str(wav), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            return
        exe = 'afplay' if sys.platform == 'darwin' else (shutil.which('paplay') or shutil.which('aplay') or 'aplay')
        cls.proc = subprocess.Popen([exe, str(wav)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    @classmethod
    def stop(cls, owner=None):
        if owner is not None and owner is not cls.owner:
            return
        if sys.platform == 'win32':
            import winsound
            winsound.PlaySound(None, 0)
        elif cls.proc and cls.proc.poll() is None:
            cls.proc.terminate()
        cls.proc = None
        prev, cls.owner = cls.owner, None
        if prev is not None and prev is not owner:
            prev._stopped_by_other()


def _clock(s: float) -> str:
    s = max(0, int(s))
    return f'{s // 60}:{s % 60:02d}'


class Player(QWidget):
    """Listen / Pause / Continue for one file (given now, or by a function asked at each click), with the time."""

    def __init__(self, source=None, label: str = 'Listen', parent=None):
        super().__init__(parent)
        self.source = source; self.label = label
        self.button = QPushButton(t(label)); self.button.clicked.connect(self.toggle)
        self.time = QLabel(''); self.time.setEnabled(False)
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(8)
        lay.addWidget(self.button); lay.addWidget(self.time)
        self.timer = QTimer(self); self.timer.timeout.connect(self._tick)
        self.file = None; self.length = 0.0; self.pos = 0.0; self.started = 0.0; self.playing = False

    def _path(self):
        src = self.source() if callable(self.source) else self.source
        return Path(src) if src else None

    def toggle(self):
        if self.playing:
            self.pause()
        else:
            self.play()

    def play(self):
        p = self._path()
        if not p or not p.exists():
            self.time.setText(t('No file to play.')); return
        if p != self.file:
            self.file, self.pos, self.length = p, 0.0, duration(p)
        if self.length and self.pos >= self.length - .2:
            self.pos = 0.0
        self.button.setEnabled(False); self.time.setText(t('Preparing...')); self.repaint()
        try:
            wav = as_wav(p, self.pos)
        except (OSError, subprocess.SubprocessError):
            self.button.setEnabled(True); self.time.setText(t('Could not play this file.')); return
        finally:
            self.button.setEnabled(True)
        _Sound.play(wav, self)
        self.playing = True; self.started = time.monotonic() - self.pos
        self.button.setText(t('Pause')); self._tick(); self.timer.start(250)

    def pause(self):
        self.pos = time.monotonic() - self.started
        _Sound.stop(self)
        self._halt(t('Continue'))

    def stop(self):
        _Sound.stop(self); self.pos = 0.0; self._halt(t(self.label))

    def _stopped_by_other(self):
        self.pos = time.monotonic() - self.started
        self._halt(t('Continue'))

    def _halt(self, text):
        self.playing = False; self.timer.stop(); self.button.setText(text); self._show()

    def _tick(self):
        if not self.playing:
            return
        self.pos = time.monotonic() - self.started
        if self.length and self.pos >= self.length:
            self.stop(); return
        self._show()

    def _show(self):
        self.time.setText(f'{_clock(self.pos)} / {_clock(self.length)}' if self.length else '')

    def hideEvent(self, e):  # leaving the screen stops the sound
        if self.playing:
            self.pause()
        super().hideEvent(e)
