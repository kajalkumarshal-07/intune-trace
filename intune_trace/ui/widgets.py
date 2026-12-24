"""Enhanced reusable widgets: health gauge, activity chart, stat cards,
painted list delegates and small badge helpers."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QLinearGradient, QPainter,
                           QPen)
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel,
                               QSizePolicy, QStyle, QStyledItemDelegate,
                               QVBoxLayout, QWidget)

from ..models import Incident
from . import theme
from .icons import icon


# --- colour helpers ---------------------------------------------------------

def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgba(hex_color: str, alpha: float) -> str:
    r, g, b = hex_to_rgb(hex_color)
    return f"rgba({r},{g},{b},{alpha})"


def qcolor(hex_color: str, alpha: int = 255) -> QColor:
    r, g, b = hex_to_rgb(hex_color)
    return QColor(r, g, b, alpha)


def badge(text: str, color: str, size: int = 11) -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet(
        f"color: {color}; background: {rgba(color, 0.16)}; border-radius: 9px; "
        f"padding: 2px 9px; font-size: {size}px; font-weight: 700;")
    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lbl.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    return lbl


def dot(color: str, size: int = 8) -> QLabel:
    lbl = QLabel("●")
    lbl.setStyleSheet(f"color: {color}; font-size: {size}px;")
    return lbl


def section_label(text: str) -> QLabel:
    lbl = QLabel(text.upper())
    lbl.setStyleSheet(
        f"color: {theme.DIM}; font-size: 10.5px; font-weight: 700; letter-spacing: 1.2px;")
    return lbl


# --- health gauge -----------------------------------------------------------

class HealthGauge(QWidget):
    """Circular 270° gauge with the score in the middle."""

    def __init__(self, size: int = 156, parent=None):
        super().__init__(parent)
        self._score: Optional[int] = None
        self.setFixedSize(size, size)

    def set_score(self, score: Optional[int]) -> None:
        self._score = None if score is None else max(0, min(100, int(score)))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        size = min(self.width(), self.height())
        thickness = max(9.0, size * 0.075)
        pad = thickness / 2 + 2
        rect = QRectF((self.width() - size) / 2 + pad, (self.height() - size) / 2 + pad,
                      size - 2 * pad, size - 2 * pad)

        # track
        track = QPen(QColor("#1A2432"), thickness)
        track.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(track)
        p.drawArc(rect, 225 * 16, -270 * 16)

        score = self._score
        if score is not None:
            color = (theme.OK if score >= 80 else
                     theme.WARN if score >= 55 else theme.CRIT)
            pen = QPen(QColor(color), thickness)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            span = max(4.0, 270.0 * score / 100.0)
            p.drawArc(rect, 225 * 16, int(-span * 16))

        # number
        number = QFont(self.font())
        number.setPixelSize(int(size * 0.27))
        number.setWeight(QFont.Weight.Bold)
        p.setFont(number)
        p.setPen(QColor(theme.TEXT if score is not None else theme.DIM))
        num_rect = QRectF(rect.left(), rect.top() - size * 0.015, rect.width(), rect.height())
        p.drawText(num_rect, Qt.AlignmentFlag.AlignCenter,
                   str(score) if score is not None else "—")

        caption = QFont(self.font())
        caption.setPixelSize(max(9, int(size * 0.068)))
        caption.setWeight(QFont.Weight.DemiBold)
        caption.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.1)
        p.setFont(caption)
        p.setPen(QColor(theme.DIM))
        cap_rect = QRectF(rect.left(), rect.top() + size * 0.115, rect.width(), size * 0.12)
        p.drawText(cap_rect, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                   "OF 100")
        p.end()


# --- activity chart ---------------------------------------------------------

class ActivityChart(QWidget):
    """Stacked hourly bars: errors (red) + warnings (amber) for the last 24 h."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(118)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._errors: list[int] = []
        self._warns: list[int] = []
        self._hours = 24
        self._start: Optional[datetime] = None
        self._hover = -1
        self.setMouseTracking(True)

    def set_data(self, records: list, hours: int = 24) -> None:
        now = datetime.now()
        start = now - timedelta(hours=hours)
        errs = [0] * hours
        warns = [0] * hours
        for rec in records:
            ts = getattr(rec, "timestamp", None)
            if not ts or ts < start or ts > now:
                continue
            idx = int((ts - start).total_seconds() // 3600)
            if 0 <= idx < hours:
                if rec.level in ("ERROR", "CRITICAL"):
                    errs[idx] += 1
                elif rec.level == "WARNING":
                    warns[idx] += 1
        self._errors, self._warns = errs, warns
        self._hours, self._start = hours, start
        self._hover = -1
        self.update()

    # geometry helpers
    def _plot(self) -> tuple[QRectF, float]:
        left, right, top, bottom = 10.0, 10.0, 26.0, 22.0
        w = max(10.0, self.width() - left - right)
        h = max(10.0, self.height() - top - bottom)
        return QRectF(left, top, w, h), w / self._hours

    def _slot_at(self, x: float) -> int:
        plot, slot = self._plot()
        if x < plot.left() or x > plot.right():
            return -1
        idx = int((x - plot.left()) / slot)
        return idx if 0 <= idx < self._hours else -1

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        idx = self._slot_at(event.position().x())
        if idx != self._hover:
            self._hover = idx
            self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._hover != -1:
            self._hover = -1
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        plot, slot = self._plot()
        base_y = plot.bottom()

        if not self._errors or not any(self._errors) and not any(self._warns):
            f = QFont(self.font())
            f.setPixelSize(12)
            p.setFont(f)
            p.setPen(QColor(theme.DIM))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                       "No errors or warnings in the last 24 hours  ✓")
            p.end()
            return

        max_v = max(1, max(e + w for e, w in zip(self._errors, self._warns)))
        # horizontal grid
        p.setPen(QPen(QColor("#1B2533"), 1, Qt.PenStyle.DotLine))
        for frac in (0.5, 1.0):
            y = base_y - (plot.height() - 4) * frac
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
        p.setPen(QPen(QColor("#263144"), 1))
        p.drawLine(QPointF(plot.left(), base_y), QPointF(plot.right(), base_y))

        bar_w = max(3.0, min(14.0, slot * 0.56))
        avail = plot.height() - 4
        for i in range(self._hours):
            e, w = self._errors[i], self._warns[i]
            total = e + w
            if total == 0:
                continue
            cx = plot.left() + slot * (i + 0.5)
            x = cx - bar_w / 2
            e_h = max(2.0, avail * e / max_v) if e else 0.0
            w_h = max(2.0, avail * w / max_v) if w else 0.0
            y = base_y
            if e:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(qcolor(theme.ERR, 225))
                p.drawRoundedRect(QRectF(x, y - e_h, bar_w, e_h), 2.2, 2.2)
                y -= e_h
            if w:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(qcolor(theme.WARN, 170))
                p.drawRoundedRect(QRectF(x, y - w_h, bar_w, w_h), 2.2, 2.2)

        # hover column + tooltip
        if 0 <= self._hover < self._hours:
            cx = plot.left() + slot * (self._hover + 0.5)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 12))
            p.drawRoundedRect(QRectF(cx - slot / 2 + 1, plot.top() - 4, slot - 2,
                                     plot.height() + 4), 5, 5)
            e, w = self._errors[self._hover], self._warns[self._hover]
            when = (self._start + timedelta(hours=self._hover)) if self._start else None
            label = (f"{when:%H:%M}–{(when + timedelta(hours=1)):%H:%M} · "
                     f"{e} error{'s' if e != 1 else ''} · {w} warning{'s' if w != 1 else ''}"
                     if when else f"{e} errors · {w} warnings")
            f = QFont(self.font())
            f.setPixelSize(11)
            p.setFont(f)
            fm = QFontMetrics(f)
            tw = fm.horizontalAdvance(label) + 18
            tx = min(max(plot.left(), cx - tw / 2), plot.right() - tw)
            p.setBrush(QColor("#1C2839"))
            p.setPen(QPen(QColor(theme.ACCENT), 1))
            p.drawRoundedRect(QRectF(tx, 1, tw, 20), 6, 6)
            p.setPen(QColor(theme.TEXT))
            p.drawText(QRectF(tx, 1, tw, 20), Qt.AlignmentFlag.AlignCenter, label)

        # x labels every 6 h
        f = QFont(self.font())
        f.setPixelSize(10)
        p.setFont(f)
        p.setPen(QColor(theme.DIM))
        if self._start:
            for i in range(0, self._hours, 6):
                cx = plot.left() + slot * (i + 0.5)
                t = self._start + timedelta(hours=i)
                p.drawText(QRectF(cx - 26, base_y + 4, 52, 14),
                           Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                           t.strftime("%H:%M"))
            p.drawText(QRectF(plot.right() - 60, base_y + 4, 60, 14),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop, "now")
        p.end()


# --- stat card --------------------------------------------------------------

class StatCard(QFrame):
    def __init__(self, icon_name: str, title: str, tint: str, parent=None):
        super().__init__(parent)
        self.setObjectName("statCard")
        self.setMinimumHeight(98)
        self._tint = tint
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(2)

        top = QHBoxLayout()
        top.setSpacing(8)
        chip = QLabel()
        chip.setFixedSize(28, 28)
        chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        chip.setPixmap(icon(icon_name, tint, size=15).pixmap(15, 15))
        chip.setStyleSheet(f"background: {rgba(tint, 0.15)}; border-radius: 8px;")
        lbl = QLabel(title.upper())
        lbl.setStyleSheet(
            f"color: {theme.DIM}; font-size: 10.5px; font-weight: 700; letter-spacing: 1.1px;")
        top.addWidget(chip)
        top.addWidget(lbl)
        top.addStretch()
        v.addLayout(top)

        self.value = QLabel("—")
        self.value.setStyleSheet(f"font-size: 25px; font-weight: 700; color: {theme.TEXT};")
        self.sub = QLabel("")
        self.sub.setStyleSheet(f"color: {theme.DIM}; font-size: 11.5px;")
        v.addWidget(self.value)
        v.addWidget(self.sub)

    def set(self, value: str, color: Optional[str] = None, sub: Optional[str] = None) -> None:
        self.value.setText(value)
        self.value.setStyleSheet(
            f"font-size: 25px; font-weight: 700; color: {color or theme.TEXT};")
        if sub is not None:
            self.sub.setText(sub)


# --- combo box with painted chevron -----------------------------------------

class AccentCombo(QComboBox):
    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(theme.DIM), 1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        x = self.width() - 17.0
        y = self.height() / 2.0 - 1.0
        p.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2.4), QPointF(x + 4, y - 2)])
        p.end()


# --- painted list delegates -------------------------------------------------

class IncidentDelegate(QStyledItemDelegate):
    """Card-style incident list rows with severity bar, chip and confidence."""

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        return QSize(380, 78)

    def paint(self, p: QPainter, option, index) -> None:
        inc = index.data(Qt.ItemDataRole.UserRole)
        if not isinstance(inc, Incident):
            super().paint(p, option, index)
            return
        from .models_log import incident_severity_color

        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(option.rect).adjusted(2, 3, -2, -3)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)

        p.setPen(QPen(QColor(theme.ACCENT) if selected else QColor("#1E2A3A"), 1))
        p.setBrush(QColor("#162133") if selected else
                   QColor("#141C29") if hover else QColor("#111927"))
        p.drawRoundedRect(rect, 10, 10)

        sev = qcolor(incident_severity_color(inc.severity))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(sev)
        p.drawRoundedRect(QRectF(rect.left() + 8, rect.top() + 11, 3.5,
                                 rect.height() - 22), 1.75, 1.75)

        # severity chip
        chip_font = QFont(option.font)
        chip_font.setPixelSize(9)
        chip_font.setWeight(QFont.Weight.Bold)
        p.setFont(chip_font)
        chip = QRectF(rect.left() + 20, rect.top() + 10, 64, 16)
        p.setBrush(QColor(sev.red(), sev.green(), sev.blue(), 40))
        p.drawRoundedRect(chip, 8, 8)
        p.setPen(sev)
        p.drawText(chip, Qt.AlignmentFlag.AlignCenter, inc.severity)

        # time + count on the right
        meta_font = QFont(option.font)
        meta_font.setPixelSize(11)
        p.setFont(meta_font)
        p.setPen(QColor(theme.DIM))
        meta = f"{inc.start:%H:%M}–{inc.end:%H:%M} · {inc.error_count} errors"
        p.drawText(QRectF(rect.left() + 92, rect.top() + 10, rect.width() - 112, 16),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, meta)

        # title
        title_font = QFont(option.font)
        title_font.setPixelSize(13)
        title_font.setWeight(QFont.Weight.DemiBold)
        p.setFont(title_font)
        p.setPen(QColor(theme.TEXT))
        tr = QRectF(rect.left() + 20, rect.top() + 30, rect.width() - 40, 18)
        p.drawText(tr, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   QFontMetrics(title_font).elidedText(inc.title, Qt.TextElideMode.ElideRight,
                                                       int(tr.width())))

        # cause / confidence line
        small_font = QFont(option.font)
        small_font.setPixelSize(11)
        p.setFont(small_font)
        if inc.causes:
            ch, score = inc.causes[0]
            p.setPen(qcolor(theme.ACCENT))
            cause = f"Likely trigger: {ch.title}  ·  {int(score * 100)}%"
        else:
            p.setPen(QColor(theme.DIM))
            cause = "No correlated change found"
        cr = QRectF(rect.left() + 20, rect.top() + 50, rect.width() - 40, 15)
        p.drawText(cr, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   QFontMetrics(small_font).elidedText(cause, Qt.TextElideMode.ElideRight,
                                                       int(cr.width())))
        p.restore()


class CommandDelegate(QStyledItemDelegate):
    """Card rows for the diagnostics command list."""

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        return QSize(360, 62)

    def paint(self, p: QPainter, option, index) -> None:
        data = index.data(Qt.ItemDataRole.UserRole)
        if not isinstance(data, dict):
            super().paint(p, option, index)
            return
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(option.rect).adjusted(2, 3, -2, -3)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        tint = data.get("tint", theme.ACCENT)

        p.setPen(QPen(QColor(theme.ACCENT) if selected else QColor("#1E2A3A"), 1))
        p.setBrush(QColor("#162133") if selected else
                   QColor("#141C29") if hover else QColor("#111927"))
        p.drawRoundedRect(rect, 10, 10)

        # icon chip
        chip = QRectF(rect.left() + 10, rect.top() + (rect.height() - 30) / 2, 30, 30)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcolor(tint, 34))
        p.drawRoundedRect(chip, 8, 8)
        ico = icon(data.get("icon", "chip"), tint, size=16)
        ico.paint(p, chip.adjusted(7, 7, -7, -7).toRect(),
                  Qt.AlignmentFlag.AlignCenter)

        # name + description
        name_font = QFont(option.font)
        name_font.setPixelSize(12.5)
        name_font.setWeight(QFont.Weight.DemiBold)
        p.setFont(name_font)
        p.setPen(QColor(theme.TEXT))
        nr = QRectF(rect.left() + 50, rect.top() + 10, rect.width() - 62, 17)
        p.drawText(nr, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   QFontMetrics(name_font).elidedText(data.get("name", ""),
                                                      Qt.TextElideMode.ElideRight, int(nr.width())))
        desc_font = QFont(option.font)
        desc_font.setPixelSize(11)
        p.setFont(desc_font)
        p.setPen(QColor(theme.DIM))
        dr = QRectF(rect.left() + 50, rect.top() + 28, rect.width() - 62, 22)
        p.drawText(dr, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                   QFontMetrics(desc_font).elidedText(data.get("desc", ""),
                                                      Qt.TextElideMode.ElideRight, int(dr.width())))
        p.restore()
