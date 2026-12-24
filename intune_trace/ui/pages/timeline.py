"""Timeline page: visual strip + merged change/error list + detail pane."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from PySide6.QtCore import Qt, QRectF, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QSplitter, QTableView,
                               QHeaderView, QTextBrowser, QVBoxLayout, QWidget)

from ...models import Analysis, ChangeEvent, LogRecord
from .. import theme
from ..models_log import TimelineModel, format_dt, incident_severity_color


class TimelineStrip(QWidget):
    """Compact visual band: blue = change, red/amber = error, over the range."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(86)
        self.setMaximumHeight(110)
        self._since: Optional[datetime] = None
        self._points: list[tuple[datetime, str, str]] = []  # time, kind, label
        self._hover: Optional[int] = None
        self.setMouseTracking(True)
        self._font = QFont("Segoe UI", 8)

    def set_data(self, since: Optional[datetime], changes: list[ChangeEvent],
                 records: list[LogRecord]) -> None:
        self._since = since or (datetime.now() - timedelta(hours=24))
        pts: list[tuple[datetime, str, str]] = []
        for ch in changes:
            if ch.timestamp >= self._since:
                pts.append((ch.timestamp, "change_fail" if ch.is_failure else "change",
                            f"{ch.timestamp:%H:%M} · {ch.title}"))
        for rec in records:
            if not rec.timestamp or rec.timestamp < self._since:
                continue
            if rec.level in ("ERROR", "CRITICAL"):
                pts.append((rec.timestamp, "error",
                            f"{rec.timestamp:%H:%M} · {rec.level}: {rec.message[:80]}"))
        pts.sort(key=lambda p: p[0])
        self._points = pts
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(14, 10, -14, -10)
        painter.setPen(QPen(QColor(theme.BORDER), 1))
        painter.setBrush(QColor("#10151C"))
        painter.drawRoundedRect(rect, 8, 8)

        if not self._points or not self._since:
            painter.setPen(QColor(theme.DIM))
            painter.setFont(self._font)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter,
                             "No events in the selected time range")
            painter.end()
            return

        now = datetime.now()
        span = max((now - self._since).total_seconds(), 60)
        axis_y = rect.center().y() + 16

        # baseline
        painter.setPen(QPen(QColor("#2A3342"), 1))
        painter.drawLine(int(rect.left() + 8), int(axis_y),
                         int(rect.right() - 8), int(axis_y))

        # time ticks
        painter.setFont(self._font)
        hours = span / 3600
        step = 1 if hours <= 6 else (6 if hours <= 24 else 24)
        t = self._since.replace(second=0, microsecond=0)
        t = t.replace(minute=(t.minute // step) * step if step < 60 else 0)
        while t <= now:
            frac = (t - self._since).total_seconds() / span
            x = rect.left() + 8 + frac * (rect.width() - 16)
            painter.setPen(QColor(theme.DIM))
            painter.drawText(QRectF(x - 30, rect.top() + 4, 60, 14),
                             Qt.AlignmentFlag.AlignCenter, t.strftime("%H:%M"))
            painter.setPen(QPen(QColor("#232B37"), 1))
            painter.drawLine(int(x), int(rect.top() + 20), int(x), int(axis_y))
            t += timedelta(hours=step)

        # events
        for i, (ts, kind, label) in enumerate(self._points):
            frac = (ts - self._since).total_seconds() / span
            if frac < 0 or frac > 1.02:
                continue
            x = rect.left() + 8 + min(frac, 1.0) * (rect.width() - 16)
            if kind == "change":
                color = QColor(theme.ACCENT)
                painter.setPen(QPen(color, 2))
                painter.drawLine(int(x), int(axis_y - 20), int(x), int(axis_y + 4))
                painter.setBrush(color)
                painter.drawEllipse(QRectF(x - 3, axis_y - 25, 6, 6))
            elif kind == "change_fail":
                color = QColor(theme.ERR)
                painter.setPen(QPen(color, 2))
                painter.drawLine(int(x), int(axis_y - 20), int(x), int(axis_y + 4))
                painter.setBrush(color)
                painter.drawEllipse(QRectF(x - 3.5, axis_y - 26, 7, 7))
            else:
                color = QColor(theme.CRIT if "CRITICAL" in label else theme.ERR)
                painter.setPen(QPen(color, 1))
                painter.drawLine(int(x), int(axis_y + 4), int(x), int(axis_y + 18))
            if self._hover == i:
                painter.setBrush(QColor("#1E2A3D"))
                painter.setPen(QPen(QColor(theme.ACCENT), 1))
                w = min(420, painter.fontMetrics().horizontalAdvance(label) + 16)
                bx = min(max(x - w / 2, rect.left()), rect.right() - w)
                painter.drawRoundedRect(QRectF(bx, rect.top() + 24, w, 18), 5, 5)
                painter.setPen(QColor(theme.TEXT))
                painter.drawText(QRectF(bx + 8, rect.top() + 24, w - 16, 18),
                                 Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                                 label)
        painter.end()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if not self._points or not self._since:
            return
        now = datetime.now()
        span = max((now - self._since).total_seconds(), 60)
        rect = self.rect().adjusted(14, 10, -14, -10)
        x = event.position().x()
        best, best_d = None, 12.0
        for i, (ts, _, _) in enumerate(self._points):
            frac = (ts - self._since).total_seconds() / span
            px = rect.left() + 8 + min(max(frac, 0), 1.0) * (rect.width() - 16)
            d = abs(px - x)
            if d < best_d:
                best, best_d = i, d
        if best != self._hover:
            self._hover = best
            self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = None
        self.update()


class TimelinePage(QWidget):
    open_incident = Signal(str)   # incident id

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self._analysis: Optional[Analysis] = None
        self._since: Optional[datetime] = None
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        head = QHBoxLayout()
        title = QLabel("Event timeline")
        title.setObjectName("h1")
        head.addWidget(title)
        head.addStretch()
        legend = QLabel(
            f"<span style='color:{theme.ACCENT}'>◆</span> policy / deployment  &nbsp; "
            f"<span style='color:{theme.ERR}'>●</span> failed change  &nbsp; "
            f"<span style='color:{theme.CRIT}'>▲</span> error")
        legend.setStyleSheet("font-size: 12px;")
        head.addWidget(legend)
        root.addLayout(head)

        self.strip = TimelineStrip()
        root.addWidget(self.strip)

        split = QSplitter(Qt.Orientation.Horizontal)

        left = QFrame()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        self.model = TimelineModel(self)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(24)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        hdr.resizeSection(0, 92)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        hdr.resizeSection(1, 260)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.selectionModel().selectionChanged.connect(self._on_select)
        lv.addWidget(self.table)

        self.detail = QTextBrowser()
        self.detail.setOpenExternalLinks(True)
        self.detail.setHtml("<p style='color:#98A2B3'>Select a timeline entry to inspect "
                            "the full record, its source and related context.</p>")

        split.addWidget(left)
        split.addWidget(self.detail)
        split.setSizes([640, 420])
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        root.addWidget(split, 1)

    # ------------------------------------------------------------- updates
    def update_analysis(self, analysis: Optional[Analysis], since: Optional[datetime],
                        all_records: list[LogRecord]) -> None:
        self._analysis = analysis
        self._since = since
        if analysis is None:
            return
        in_range = [r for r in all_records
                    if (since is None or (r.timestamp and r.timestamp >= since))]
        self.strip.set_data(since, analysis.changes, in_range)
        self.model.set_items(analysis.changes, in_range, since)
        if self.model.rowCount() and not self.table.currentIndex().isValid():
            self.table.selectRow(0)

    def _on_select(self, *_args) -> None:
        index = self.table.currentIndex()
        payload = self.model.payload_at(index)
        if payload is None:
            return
        if isinstance(payload, ChangeEvent):
            ch = payload
            color = theme.ERR if ch.is_failure else theme.ACCENT
            html = f"""
            <h3 style="color:{color}">{ch.title}
              <span style="color:{theme.DIM};font-size:12px">· {ch.outcome}</span></h3>
            <p style="color:{theme.DIM}"><b>Time:</b> {format_dt(ch.timestamp)}<br>
               <b>Kind:</b> {ch.kind}<br>
               <b>Source:</b> {ch.source}</p>
            <hr style="border-color:{theme.BORDER}">
            <p style="font-family:Consolas">{escape(ch.detail)}</p>
            """
            self.detail.setHtml(html)
        else:
            rec: LogRecord = payload
            color = theme.level_color(rec.level)
            html = f"""
            <h3 style="color:{color}">{rec.level}
              <span style="color:{theme.DIM};font-size:12px">· record</span></h3>
            <p style="color:{theme.DIM}"><b>Time:</b> {format_dt(rec.timestamp)}<br>
               <b>Source:</b> {escape(rec.source)}<br>
               <b>Provider:</b> {escape(rec.provider) or '—'}<br>
               <b>Event ID:</b> {rec.event_id if rec.event_id is not None else '—'}</p>
            <hr style="border-color:{theme.BORDER}">
            <p style="font-family:Consolas; white-space:pre-wrap">{escape(rec.message)}</p>
            """
            self.detail.setHtml(html)


def escape(text: str) -> str:
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
