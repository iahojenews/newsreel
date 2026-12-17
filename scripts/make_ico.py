"""Writes packaging/windows/newsreel.ico with every size Windows asks for (16 to 256). An .ico with only a 256 px
PNG inside leaves the taskbar, the title bar and Qt's small sizes without the icon. Small sizes are 32-bit DIBs,
256 stays PNG. Source: the 256 px image already in the .ico (or packaging/icon.svg). Needs only PySide6."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ICO = ROOT / 'packaging' / 'windows' / 'newsreel.ico'
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)


def source_png(data: bytes) -> bytes:
    n = struct.unpack('<HHH', data[:6])[2]
    best = max((struct.unpack('<BBBBHHII', data[6 + 16 * i:22 + 16 * i]) for i in range(n)), key=lambda e: e[0] or 256)
    return data[best[7]:best[7] + best[6]]


def dib(img) -> bytes:
    from PySide6.QtGui import QImage
    img = img.convertToFormat(QImage.Format_ARGB32); w, h = img.width(), img.height()
    rows = [bytes(img.constScanLine(y))[:w * 4] for y in range(h)]
    mask_row = ((w + 31) // 32) * 4
    head = struct.pack('<IiiHHIIiiII', 40, w, h * 2, 1, 32, 0, w * h * 4 + mask_row * h, 0, 0, 0, 0)
    return head + b''.join(reversed(rows)) + b'\0' * (mask_row * h)


def main() -> int:
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
    from PySide6.QtGui import QGuiApplication, QImage
    QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    big = QImage.fromData(source_png(ICO.read_bytes()), 'PNG')
    if big.isNull():
        raise SystemExit('no image in ' + str(ICO))
    parts = []
    for s in SIZES:
        img = big.scaled(s, s, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if s == 256:
            ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); img.save(buf, 'PNG'); parts.append((s, bytes(ba)))
        else:
            parts.append((s, dib(img)))
    off = 6 + 16 * len(parts); out = struct.pack('<HHH', 0, 1, len(parts)); body = b''
    for s, blob in parts:
        out += struct.pack('<BBBBHHII', s % 256, s % 256, 0, 0, 1, 32, len(blob), off + len(body)); body += blob
    ICO.write_bytes(out + body)
    print(f'{ICO.name}: {", ".join(str(s) for s in SIZES)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
