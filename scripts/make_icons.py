"""Draws the app icons from packaging/icon.svg (the "Estúdio" mark): packaging/windows/newsreel.ico with every size
Windows asks for (16 to 256; small sizes as 32-bit DIBs, 256 as PNG, or the taskbar shows no icon) and
packaging/mac/newsreel.icns (PNG entries 16 to 1024, inside the macOS icon grid: 824 of 1024 px). Needs only PySide6.

    python scripts/make_icons.py
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SVG = ROOT / 'packaging' / 'icon.svg'
ICO = ROOT / 'packaging' / 'windows' / 'newsreel.ico'
ICNS = ROOT / 'packaging' / 'mac' / 'newsreel.icns'
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
ICNS_TYPES = (('icp4', 16), ('icp5', 32), ('icp6', 64), ('ic07', 128), ('ic08', 256), ('ic09', 512), ('ic10', 1024))


def render(size: int, inset: float = 0.0):
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied); img.fill(Qt.transparent)
    p = QPainter(img); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
    m = size * inset
    QSvgRenderer(str(SVG)).render(p, QRectF(m, m, size - 2 * m, size - 2 * m)); p.end()
    return img


def png(img) -> bytes:
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.WriteOnly); img.save(buf, 'PNG')
    return bytes(ba)


def dib(img) -> bytes:
    from PySide6.QtGui import QImage
    img = img.convertToFormat(QImage.Format_ARGB32); w, h = img.width(), img.height()
    rows = [bytes(img.constScanLine(y))[:w * 4] for y in range(h)]
    mask_row = ((w + 31) // 32) * 4
    head = struct.pack('<IiiHHIIiiII', 40, w, h * 2, 1, 32, 0, w * h * 4 + mask_row * h, 0, 0, 0, 0)
    return head + b''.join(reversed(rows)) + b'\0' * (mask_row * h)


def ico() -> bytes:
    parts = [(s, png(render(s)) if s == 256 else dib(render(s))) for s in ICO_SIZES]
    out = struct.pack('<HHH', 0, 1, len(parts)); off = 6 + 16 * len(parts); body = b''
    for s, blob in parts:
        out += struct.pack('<BBBBHHII', s % 256, s % 256, 0, 0, 1, 32, len(blob), off + len(body)); body += blob
    return out + body


def icns() -> bytes:
    inset = (1024 - 824) / 2 / 1024  # the macOS icon grid leaves a margin around the rounded square
    body = b''.join(k.encode() + struct.pack('>I', 8 + len(b)) + b for k, b in ((k, png(render(s, inset))) for k, s in ICNS_TYPES))
    return b'icns' + struct.pack('>I', 8 + len(body)) + body


def main() -> int:
    from PySide6.QtGui import QGuiApplication
    QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    ICO.write_bytes(ico()); ICNS.write_bytes(icns())
    print(f'{ICO.relative_to(ROOT)}: {", ".join(map(str, ICO_SIZES))}\n{ICNS.relative_to(ROOT)}: {", ".join(str(s) for _, s in ICNS_TYPES)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
