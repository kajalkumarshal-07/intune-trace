"""Live log stream page with level / source / text filtering."""
from __future__ import annotations

import csv
from datetime import datetime, timedelta
from typing import Optional

from PySide6.QtCore import QItemSelectionModel, QSize, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QMessageBox, QPushButton,
                               QTableView, QVBoxLayout, QWidget)

from ...models import LEVEL_ORDER, LogRecord
from .. import theme
from ..icons import icon
from ..models_log import LogTableModel
from ..widgets import AccentCombo

ALL_LEVELS = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class LiveLogsPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self._paused = False
        self._follow = True
        self._pending: list[LogRecord] = []
        self._total = 0
        self._since: Optional[datetime] = None
        self._build_ui()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        title = QLabel("Live log stream")
        title.setObjectName("h1")
        root.addWidget(title)

        bar = QHBoxLayout()
        bar.setSpacing(8)

        self.chips: dict[str, QPushButton] = {}
        for lvl in ALL_LEVELS:
            btn = QPushButton(lvl.capitalize())
            btn.setObjectName("chip")
            btn.setCheckable(True)
            btn.setChecked(lvl != "DEBUG")
            btn.setStyleSheet(
                f"QPushButton:checked {{ color: {theme.level_color(lvl)}; "
                f"border-color: {theme.level_color(lvl)}; background: #1B222C; }}")
            btn.toggled.connect(self._apply_filters)
            self.chips[lvl] = btn
            bar.addWidget(btn)

        self.source_box = AccentCombo()
        self.source_box.setMinimumWidth(210)
        self.source_box.addItem("All sources")
        self.source_box.currentTextChanged.connect(lambda _: self._apply_filters())
        bar.addWidget(self.source_box)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search messages, providers, event IDs…")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(260)
        self.search.addAction(icon("search", theme.DIM, size=15),
                              QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(lambda _: self._apply_filters())
        bar.addWidget(self.search, 1)

        self.pause_btn = QPushButton("  Pause")
        self.pause_btn.setCheckable(True)
        self.pause_btn.setIcon(icon("play", theme.DIM, size=14))
        self.pause_btn.setIconSize(QSize(14, 14))
        self.pause_btn.toggled.connect(self._toggle_pause)
        bar.addWidget(self.pause_btn)

        self.follow_btn = QPushButton("  Follow tail")
        self.follow_btn.setCheckable(True)
        self.follow_btn.setChecked(True)
        self.follow_btn.setIcon(icon("pulse", theme.ACCENT, size=15))
        self.follow_btn.setIconSize(QSize(15, 15))
        self.follow_btn.toggled.connect(lambda v: setattr(self, "_follow", v))
        bar.addWidget(self.follow_btn)

        export_btn = QPushButton("  Export CSV")
        export_btn.setIcon(icon("download", theme.DIM, size=15))
        export_btn.setIconSize(QSize(15, 15))
        export_btn.clicked.connect(self._export)
        bar.addWidget(export_btn)

        clear_btn = QPushButton("  Clear")
        clear_btn.setIcon(icon("trash", theme.DIM, size=15))
        clear_btn.setIconSize(QSize(15, 15))
        clear_btn.clicked.connect(self._clear)
        bar.addWidget(clear_btn)

        root.addLayout(bar)

        self.model = LogTableModel(self)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(22)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        hdr.resizeSection(0, 110)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        hdr.resizeSection(1, 84)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        hdr.resizeSection(2, 190)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        hdr.resizeSection(3, 230)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        root.addWidget(self.table, 1)

        self.status = QLabel("Waiting for records…")
        self.status.setObjectName("dim")
        root.addWidget(self.status)

    # ------------------------------------------------------------- filters
    def _active_levels(self) -> set[str]:
        return {lvl for lvl, btn in self.chips.items() if btn.isChecked()}

    def _apply_filters(self) -> None:
        source = self.source_box.currentText()
        self.model.set_filters(
            levels=self._active_levels(),
            needle=self.search.text(),
            source="" if source == "All sources" else source,
            since=self._since,
        )
        self._update_status()

    def set_since(self, since: Optional[datetime]) -> None:
        self._since = since
        self._apply_filters()

    # --------------------------------------------------------------- data
    def set_records(self, records: list[LogRecord]) -> None:
        self.model.set_records(records)
        self._refresh_sources(records)
        self._apply_filters()
        self._scroll_if_following()

    def append_records(self, records: list[LogRecord]) -> None:
        self._total += len(records)
        if self._paused:
            self._pending.extend(records)
            self.status.setText(f"Paused · {len(self._pending)} buffered · "
                                f"{self.model.rowCount()} shown")
            return
        # quick source refresh (cheap: only when a new source appears)
        known = set(self.source_box.itemText(i) for i in range(self.source_box.count()))
        for rec in records:
            if rec.source not in known:
                known.add(rec.source)
                self.source_box.addItem(rec.source)
        self.model.append_records(records)
        self._update_status()
        self._scroll_if_following()

    def _scroll_if_following(self) -> None:
        if self._follow and self.model.rowCount():
            idx = self.model.index(self.model.rowCount() - 1, 0)
            self.table.scrollTo(idx, QTableView.ScrollHint.PositionAtBottom)

    def _refresh_sources(self, records: list[LogRecord]) -> None:
        current = self.source_box.currentText()
        self.source_box.blockSignals(True)
        self.source_box.clear()
        self.source_box.addItem("All sources")
        for src in sorted({r.source for r in records}):
            self.source_box.addItem(src)
        idx = self.source_box.findText(current)
        self.source_box.setCurrentIndex(idx if idx >= 0 else 0)
        self.source_box.blockSignals(False)

    def _update_status(self) -> None:
        shown = self.model.rowCount()
        srcs = self.source_box.count() - 1
        paused = "  · PAUSED" if self._paused else ""
        self.status.setText(
            f"{shown:,} records shown · {self._total:,} collected · {srcs} source(s){paused}")

    # ------------------------------------------------------------- actions
    def _toggle_pause(self, paused: bool) -> None:
        self._paused = paused
        self.pause_btn.setText("  Resume" if paused else "  Pause")
        self.pause_btn.setIcon(icon("play" if paused else "stop",
                                   theme.OK if paused else theme.DIM, size=14))
        if not paused and self._pending:
            batch, self._pending = self._pending, []
            self.model.append_records(batch)
        self._update_status()

    def _clear(self) -> None:
        self.model.clear()
        self._pending.clear()
        self._total = 0
        self._update_status()

    def _export(self) -> None:
        rows = self.model.view_records
        if not rows:
            QMessageBox.information(self, "Export", "Nothing to export yet.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export filtered logs", "intunetrace_logs.csv", "CSV files (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as fh:
                writer = csv.writer(fh)
                writer.writerow(["timestamp", "level", "source", "provider",
                                 "event_id", "message"])
                for r in rows:
                    writer.writerow([
                        r.timestamp.isoformat(sep=" ") if r.timestamp else "",
                        r.level, r.source, r.provider, r.event_id or "",
                        r.message.replace("\n", " ⏎ "),
                    ])
            self.status.setText(f"Exported {len(rows):,} records → {path}")
        except OSError as exc:
            QMessageBox.warning(self, "Export failed", str(exc))
