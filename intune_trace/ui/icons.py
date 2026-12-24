"""Programmatic vector icons + brand mark (crisp at any DPI, no asset files)."""
from __future__ import annotations

import math
from typing import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QIcon, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap)


def _new_pixmap(size: int, dpr: float = 2.0) -> QPixmap:
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    return pm


def _pen(color: str, width: float = 1.7) -> QPen:
    pen = QPen(QColor(color), width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _poly(p: QPainter, pts: list[tuple[float, float]]) -> None:
    p.drawPolyline([QPointF(x, y) for x, y in pts])


# --- individual glyphs, drawn on a 20 x 20 logical grid ----------------------

def _grid(p: QPainter, c: str) -> None:
    p.setPen(_pen(c, 1.7))
    p.setBrush(Qt.BrushStyle.NoBrush)
    for x, y in ((11.4, 3.0), (3.0, 11.4), (11.4, 11.4)):
        p.drawRoundedRect(QRectF(x, y, 5.6, 5.6), 1.7, 1.7)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(c))
    p.drawRoundedRect(QRectF(3.0, 3.0, 5.6, 5.6), 1.7, 1.7)


def _terminal(p: QPainter, c: str) -> None:
    p.setPen(_pen(c, 1.7))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(QRectF(2.6, 4.2, 14.8, 11.6), 2.6, 2.6)
    _poly(p, [(6.2, 8.2), (8.8, 10.3), (6.2, 12.4)])
    p.drawLine(QPointF(11.2, 12.6), QPointF(14.2, 12.6))


def _pulse(p: QPainter, c: str) -> None:
    p.setPen(_pen(c, 1.8))
    p.setBrush(Qt.BrushStyle.NoBrush)
    _poly(p, [(2.2, 10.8), (5.4, 10.8), (7.4, 5.2), (10.4, 14.9),
              (12.3, 8.4), (14.0, 10.8), (17.8, 10.8)])


def _warning(p: QPainter, c: str) -> None:
    p.setPen(_pen(c, 1.7))
    p.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath()
    path.moveTo(10.0, 3.3)
    path.lineTo(17.6, 16.4)
    path.lineTo(2.4, 16.4)
    path.closeSubpath()
    p.drawPath(path)
    p.drawLine(QPointF(10.0, 8.2), QPointF(10.0, 12.1))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(c))
    p.drawEllipse(QPointF(10.0, 14.2), 1.0, 1.0)


def _clipboard(p: QPainter, c: str) -> None:
    p.setPen(_pen(c, 1.7))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(QRectF(4.4, 4.6, 11.2, 12.8), 2.2, 2.2)
    p.setBrush(QColor(c))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(QRectF(7.2, 2.6, 5.6, 3.4), 1.4, 1.4)
    p.setPen(_pen(c, 1.8))
    _poly(p, [(7.4, 11.2), (9.4, 13.2), (13.0, 8.8)])


def _gear(p: QPainter, c: str) -> None:
    p.setPen(_pen(c, 1.7))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(10.0, 10.0), 3.9, 3.9)
    p.setPen(_pen(c, 2.2))
    for i in range(8):
        a = math.radians(i * 45 + 22.5)
        p.drawLine(QPointF(10 + 5.6 * math.cos(a), 10 + 5.6 * math.sin(a)),
                   QPointF(10 + 7.5 * math.cos(a), 10 + 7.5 * math.sin(a)))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(c))
    p.drawEllipse(QPointF(10.0, 10.0), 1.25, 1.25)


def _refresh(p: QPainter, c: str) -> None:
    p.setPen(_pen(c, 1.8))
    p.setBrush(Qt.BrushStyle.NoBrush)
    r = 6.4
    p.drawArc(QRectF(10 - r, 10 - r, 2 * r, 2 * r), 50 * 16, 280 * 16)
    # arrow head at arc end (330 deg, travelling counter-clockwise)
    th = math.radians(330)
    tip = QPointF(10 + r * math.cos(th), 10 - r * math.sin(th))
    direction = math.atan2(-math.cos(th), math.sin(th))   # screen coords (y down)
    for da in (math.radians(150), math.radians(-150)):
        p.drawLine(tip, QPointF(tip.x() + 3.4 * math.cos(direction + da),
                                tip.y() + 3.4 * math.sin(direction + da)))


def _folder(p: QPainter, c: str) -> None:
    p.setPen(_pen(c, 1.7))
    p.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath()
    path.moveTo(3.0, 15.6)
    path.lineTo(3.0, 5.4)
    path.lineTo(7.6, 5.4)
    path.lineTo(9.4, 7.6)
    path.lineTo(17.0, 7.6)
    path.lineTo(17.0, 15.6)
    path.closeSubpath()
    p.drawPath(path)
    p.drawLine(QPointF(3.0, 10.2), QPointF(17.0, 10.2))


def _download(p: QPainter, c: str) -> None:
    p.setPen(_pen(c, 1.8))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawLine(QPointF(10.0, 3.2), QPointF(10.0, 12.0))
    _poly(p, [(6.4, 8.6), (10.0, 12.2), (13.6, 8.6)])
    _poly(p, [(3.4, 13.6), (3.4, 16.4), (16.6, 16.4), (16.6, 13.6)])


def _copy(p: QPainter, c: str) -> None:
    p.setPen(_pen(c, 1.7))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(QRectF(7.2, 7.2, 9.4, 9.4), 2.0, 2.0)
    _poly(p, [(12.6, 4.2), (4.2, 4.2), (4.2, 12.6)])


def _play(p: QPainter, c: str) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(c))
    path = QPainterPath()
    path.moveTo(6.6, 4.6)
    path.lineTo(15.6, 10.0)
    path.lineTo(6.6, 15.4)
    path.closeSubpath()
    p.drawPath(path)


def _stop(p: QPainter, c: str) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(c))
    p.drawRoundedRect(QRectF(5.4, 5.4, 9.2, 9.2), 2.0, 2.0)


def _trash(p: QPainter, c: str) -> None:
    p.setPen(_pen(c, 1.7))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawLine(QPointF(3.8, 6.0), QPointF(16.2, 6.0))
    _poly(p, [(8.0, 6.0), (8.0, 4.2), (12.0, 4.2), (12.0, 6.0)])
    _poly(p, [(5.4, 6.0), (6.3, 16.2), (13.7, 16.2), (14.6, 6.0)])
    p.drawLine(QPointF(8.5, 8.8), QPointF(8.9, 13.4))
    p.drawLine(QPointF(11.5, 8.8), QPointF(11.1, 13.4))


def _search(p: QPainter, c: str) -> None:
    p.setPen(_pen(c, 1.8))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(8.6, 8.6), 4.7, 4.7)
    p.drawLine(QPointF(12.2, 12.2), QPointF(16.4, 16.4))


def _shield(p: QPainter, c: str) -> None:
    p.setPen(_pen(c, 1.7))
    p.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath()
    path.moveTo(10.0, 2.8)
    path.lineTo(16.4, 5.2)
    path.lineTo(16.4, 10.2)
    path.cubicTo(16.4, 13.8, 13.6, 15.9, 10.0, 17.2)
    path.cubicTo(6.4, 15.9, 3.6, 13.8, 3.6, 10.2)
    path.lineTo(3.6, 5.2)
    path.closeSubpath()
    p.drawPath(path)
    _poly(p, [(7.2, 10.0), (9.3, 12.1), (12.9, 8.0)])


def _globe(p: QPainter, c: str) -> None:
    p.setPen(_pen(c, 1.7))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(10.0, 10.0), 6.9, 6.9)
    p.drawEllipse(QPointF(10.0, 10.0), 3.1, 6.9)
    p.drawLine(QPointF(3.1, 10.0), QPointF(16.9, 10.0))


def _bolt(p: QPainter, c: str) -> None:
    p.setPen(_pen(c, 1.7))
    p.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath()
    path.moveTo(11.2, 2.8)
    path.lineTo(4.8, 11.2)
    path.lineTo(9.6, 11.2)
    path.lineTo(8.8, 17.2)
    path.lineTo(15.2, 8.8)
    path.lineTo(10.4, 8.8)
    path.closeSubpath()
    p.drawPath(path)


def _archive(p: QPainter, c: str) -> None:
    p.setPen(_pen(c, 1.7))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(QRectF(2.8, 3.6, 14.4, 4.2), 1.4, 1.4)
    _poly(p, [(4.4, 7.8), (4.4, 16.4), (15.6, 16.4), (15.6, 7.8)])
    p.drawLine(QPointF(8.0, 11.0), QPointF(12.0, 11.0))


def _clock(p: QPainter, c: str) -> None:
    p.setPen(_pen(c, 1.7))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(10.0, 10.0), 6.9, 6.9)
    _poly(p, [(10.0, 6.0), (10.0, 10.0), (13.2, 11.8)])


def _chip(p: QPainter, c: str) -> None:
    p.setPen(_pen(c, 1.7))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(QRectF(5.2, 5.2, 9.6, 9.6), 2.0, 2.0)
    for x in (8.6, 11.4):
        p.drawLine(QPointF(x, 2.8), QPointF(x, 5.2))
        p.drawLine(QPointF(x, 14.8), QPointF(x, 17.2))
    for y in (8.6, 11.4):
        p.drawLine(QPointF(2.8, y), QPointF(5.2, y))
        p.drawLine(QPointF(14.8, y), QPointF(17.2, y))


_DRAW: dict[str, Callable[[QPainter, str], None]] = {
    "grid": _grid, "terminal": _terminal, "pulse": _pulse, "warning": _warning,
    "clipboard": _clipboard, "gear": _gear, "refresh": _refresh, "folder": _folder,
    "download": _download, "copy": _copy, "play": _play, "stop": _stop,
    "trash": _trash, "search": _search, "shield": _shield, "globe": _globe,
    "bolt": _bolt, "archive": _archive, "clock": _clock, "chip": _chip,
}


def icon(name: str, color: str, on_color: str | None = None,
         size: int = 18) -> QIcon:
    """Return a QIcon rendered from the named vector glyph.

    `on_color` is used for the checkable/On state (e.g. selected nav buttons).
    """
    draw = _DRAW.get(name)
    if draw is None:
        raise KeyError(f"unknown icon {name!r}")

    def render(col: str) -> QPixmap:
        pm = _new_pixmap(size)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(size / 20.0, size / 20.0)
        draw(p, col)
        p.end()
        return pm

    ic = QIcon()
    off = render(color)
    on = render(on_color or color)
    for mode in (QIcon.Mode.Normal, QIcon.Mode.Active, QIcon.Mode.Selected):
        ic.addPixmap(off, mode, QIcon.State.Off)
        ic.addPixmap(on, mode, QIcon.State.On)
    return ic


def logo_pixmap(size: int = 64) -> QPixmap:
    """Brand mark: rounded gradient square with a heartbeat trace."""
    pm = _new_pixmap(size, 2.0)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0.0, QColor("#4EA1FF"))
    grad.setColorAt(1.0, QColor("#7C5CFF"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(grad))
    p.drawRoundedRect(QRectF(0.5, 0.5, size - 1, size - 1), size * 0.28, size * 0.28)

    pen = QPen(QColor("#FFFFFF"), size * 0.075)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    pts = [(0.20, 0.55), (0.36, 0.55), (0.46, 0.31), (0.60, 0.75),
           (0.70, 0.44), (0.78, 0.55), (0.84, 0.55)]
    p.drawPolyline([QPointF(x * size, y * size) for x, y in pts])
    p.end()
    return pm


def logo_icon(size: int = 64) -> QIcon:
    return QIcon(logo_pixmap(size))
