"""The small counters in the sidebar: what waits for the owner on each screen."""
from __future__ import annotations

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPalette
from PySide6.QtWidgets import QStyledItemDelegate

from .. import appcore
from .common import t

BADGE = Qt.UserRole + 1


def compute() -> dict[str, tuple[int, str]]:
    """{screen: (count, why)}; read off the UI thread."""
    out: dict[str, tuple[int, str]] = {}
    try:
        prod = appcore.production_state()
        rows = appcore.section(appcore.units).get('data') or []
        waiting = [u for u in rows if appcore.unit_state(u, prod) in ('Waiting for your review', 'Waiting for approval')]
        if waiting:
            out['episodes'] = (len(waiting), t('{n} waiting for you', n=len(waiting)))
    except Exception:  # noqa: BLE001 - a counter never breaks the window
        pass
    try:
        left = [i for i in appcore._home_checklist() if not i['ok']]
        if left:
            out['home'] = (len(left), t('{n} steps left to get the channel ready', n=len(left)))
        parts = [p for p in appcore._parts() if not p['ok']]
        if parts:
            out['tools'] = (len(parts), t('{n} parts not installed', n=len(parts)))
    except Exception:  # noqa: BLE001
        pass
    try:
        failed = [j for j in appcore._jobs()[:20] if j['state'] == 'failed']
        if failed and 'tools' not in out:
            out['tools'] = (len(failed), t('{n} tasks stopped with an error', n=len(failed)))
    except Exception:  # noqa: BLE001
        pass
    return out


class BadgeDelegate(QStyledItemDelegate):
    def paint(self, p: QPainter, opt, idx):
        super().paint(p, opt, idx)
        n = idx.data(BADGE) or 0
        if not n:
            return
        text = str(n) if n < 100 else '99+'
        p.save(); p.setRenderHint(QPainter.Antialiasing)
        f = p.font(); f.setPointSizeF(f.pointSizeF() * .8); f.setBold(True); p.setFont(f)
        w = max(18, p.fontMetrics().horizontalAdvance(text) + 10); h = 16
        r = opt.rect
        compact = not idx.data(Qt.DisplayRole)
        box = QRect(r.right() - w - 6, r.center().y() - h // 2, w, h) if not compact else QRect(r.right() - w + 2, r.top() + 2, w, h)
        pal = opt.palette
        bg = QColor('#E5534B') if idx.data(Qt.UserRole) in ('episodes',) else pal.color(QPalette.Highlight)
        p.setPen(Qt.NoPen); p.setBrush(bg); p.drawRoundedRect(box, h / 2, h / 2)
        p.setPen(QColor('#ffffff') if bg.lightnessF() < .6 else QColor('#000000'))
        p.drawText(box, Qt.AlignCenter, text)
        p.restore()
