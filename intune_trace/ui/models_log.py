"""Qt item models for log records, changes and incidents."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QWidget

from ..models import ChangeEvent, Incident, LogRecord, LEVEL_ORDER
from . import theme

MAX_ROWS = 20_000


class LogTableModel(QAbstractTableModel):
    HEADERS = ["Time", "Level", "Source", "Provider / Event", "Message"]

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._all: list[LogRecord] = []
        self._view: list[LogRecord] = []
        self._levels: set[str] = set()
        self._needle: str = ""
        self._source: str = ""
        self._since: Optional[datetime] = None

    # -- data ---------------------------------------------------------------
    def rowCount(self, parent=QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self._view)

    def columnCount(self, parent=QModelIndex()) -> int:  # noqa: N802
        return len(self.HEADERS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return self.HEADERS[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if not index.isValid():
            return None
        rec = self._view[index.row()]
        col = index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0:
                return rec.timestamp.strftime("%H:%M:%S.%f")[:-3] if rec.timestamp else "—"
            if col == 1:
                return rec.level
            if col == 2:
                return rec.source.split("\\")[-1].split("/")[-1]
            if col == 3:
                if rec.event_id is not None:
                    return f"{rec.provider} #{rec.event_id}"
                return rec.provider or "—"
            return rec.message
        if role == Qt.ItemDataRole.ForegroundRole:
            if col == 1:
                return QColor(theme.level_color(rec.level))
            if LEVEL_ORDER.get(rec.level, 1) >= LEVEL_ORDER["ERROR"]:
                return QColor("#FFD7DB" if col == 4 else theme.TEXT)
            if rec.level == "WARNING" and col == 4:
                return QColor("#FFE7C2")
            return QColor(theme.TEXT)
        if role == Qt.ItemDataRole.ToolTipRole:
            return f"{rec.source}\n{rec.timestamp}\n\n{rec.message}"
        if role == Qt.ItemDataRole.FontRole and col == 4:
            return QFont("Segoe UI", 10)
        return None

    # -- mutation -----------------------------------------------------------
    def set_records(self, records: list[LogRecord]) -> None:
        self.beginResetModel()
        self._all = records[-MAX_ROWS:]
        self._apply()
        self.endResetModel()

    def append_records(self, records: list[LogRecord]) -> None:
        if not records:
            return
        self.beginResetModel()
        self._all = (self._all + records)[-MAX_ROWS:]
        self._apply()
        self.endResetModel()

    def clear(self) -> None:
        self.beginResetModel()
        self._all = []
        self._view = []
        self.endResetModel()

    # -- filtering ----------------------------------------------------------
    def set_filters(self, levels: Optional[set[str]] = None, needle: str = "",
                    source: str = "", since: Optional[datetime] = None) -> None:
        self._levels = levels if levels is not None else set()
        self._needle = needle.strip().lower()
        self._source = source
        self._since = since
        self.beginResetModel()
        self._apply()
        self.endResetModel()

    def _apply(self) -> None:
        rows = self._all
        if self._levels:
            rows = [r for r in rows if r.level in self._levels]
        if self._source:
            rows = [r for r in rows if r.source == self._source]
        if self._since:
            rows = [r for r in rows if r.timestamp and r.timestamp >= self._since]
        if self._needle:
            n = self._needle
            rows = [r for r in rows
                    if n in r.message.lower() or n in r.source.lower()
                    or n in r.provider.lower() or n in r.level.lower()]
        self._view = rows[-MAX_ROWS:]

    def record_at(self, index: QModelIndex) -> Optional[LogRecord]:
        if not index.isValid() or index.row() >= len(self._view):
            return None
        return self._view[index.row()]

    @property
    def view_records(self) -> list[LogRecord]:
        return self._view


class TimelineModel(QAbstractTableModel):
    """Merged view of changes and notable records, newest first."""
    HEADERS = ["Time", "Type", "Detail"]

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._rows: list[tuple[str, str, str, QColor, object]] = []

    def rowCount(self, parent=QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent=QModelIndex()) -> int:  # noqa: N802
        return len(self.HEADERS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return self.HEADERS[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if not index.isValid() or index.row() >= len(self._rows):
            return None
        time_s, type_s, detail, color, payload = self._rows[index.row()]
        col = index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            return (time_s, type_s, detail)[col]
        if role == Qt.ItemDataRole.ForegroundRole:
            return color if col in (1, 2) else QColor(theme.TEXT)
        if role == Qt.ItemDataRole.FontRole and col == 1:
            f = QFont("Segoe UI", 10)
            f.setBold(True)
            return f
        if role == Qt.ItemDataRole.ToolTipRole:
            return detail
        if role == Qt.ItemDataRole.UserRole:
            return payload
        return None

    def payload_at(self, index: QModelIndex):
        if not index.isValid() or index.row() >= len(self._rows):
            return None
        return self._rows[index.row()][4]

    def set_items(self, changes: list[ChangeEvent], records: list[LogRecord],
                  since: Optional[datetime]) -> None:
        rows: list[tuple[str, str, str, QColor, object]] = []
        for ch in changes:
            if since and ch.timestamp < since:
                continue
            sym = {"app_deploy": "⬢", "script": "⌁", "policy_apply": "◆",
                   "policy_sync": "↻", "enrollment": "✦", "compliance": "✔",
                   "restart": "⟳"}.get(ch.kind, "◆")
            color = QColor(theme.ERR if ch.is_failure else theme.ACCENT)
            label = f"{sym} {ch.title}"
            if ch.outcome == "failure":
                label += " · FAILED"
            elif ch.outcome == "success":
                label += " · ok"
            detail = ch.detail
            rows.append((ch.timestamp.strftime("%H:%M:%S"), label, detail, color, ch))

        for rec in records:
            if LEVEL_ORDER.get(rec.level, 1) < LEVEL_ORDER["ERROR"]:
                continue
            if since and rec.timestamp and rec.timestamp < since:
                continue
            if not rec.timestamp:
                continue
            sym = "▲" if rec.level == "CRITICAL" else "!"
            color = QColor(theme.level_color(rec.level))
            detail = rec.message.replace("\n", " ")
            rows.append((rec.timestamp.strftime("%H:%M:%S"),
                         f"{sym} {rec.level} · {(rec.provider or rec.source).split(chr(92))[-1].split('/')[-1]}",
                         detail, color, rec))

        rows.sort(key=lambda r: r[0], reverse=True)
        self.beginResetModel()
        self._rows = rows[:MAX_ROWS]
        self.endResetModel()


def incident_severity_color(sev: str) -> str:
    return {"CRITICAL": theme.CRIT, "ERROR": theme.ERR, "WARNING": theme.WARN}.get(sev, theme.DIM)


def format_dt(dt: Optional[datetime]) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S") if dt else "—"
