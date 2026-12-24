"""Incidents page: correlated error clusters with suspected causes."""
from __future__ import annotations

import csv
from datetime import datetime
from typing import Optional

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QMessageBox,
                               QPushButton, QSplitter, QTableView, QHeaderView,
                               QVBoxLayout, QWidget)

from ...models import Analysis, Incident
from .. import theme
from ..icons import icon
from ..models_log import LogTableModel, format_dt, incident_severity_color
from ..widgets import IncidentDelegate, section_label


class IncidentsPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self._analysis: Optional[Analysis] = None
        self._incidents: list[Incident] = []
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        head = QHBoxLayout()
        title = QLabel("Detected incidents")
        title.setObjectName("h1")
        head.addWidget(title)
        head.addStretch()
        self.export_btn = QPushButton("  Export report (CSV)")
        self.export_btn.setIcon(icon("download", theme.DIM, size=16))
        self.export_btn.setIconSize(QSize(16, 16))
        self.export_btn.clicked.connect(self._export)
        head.addWidget(self.export_btn)
        root.addLayout(head)

        hint = QLabel("Clusters of errors grouped in time and correlated with the "
                      "policy / deployment changes that preceded them.")
        hint.setObjectName("dim")
        root.addWidget(hint)

        split = QSplitter(Qt.Orientation.Horizontal)

        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        self.listw = QListWidget()
        self.listw.setSpacing(6)
        self.listw.setItemDelegate(IncidentDelegate(self.listw))
        self.listw.itemSelectionChanged.connect(self._on_select)
        lv.addWidget(self.listw)

        right = QFrame()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(16, 14, 16, 14)
        rv.setSpacing(8)
        self.detail_title = QLabel("No incident selected")
        self.detail_title.setObjectName("h2")
        self.detail_title.setWordWrap(True)
        self.meta = QLabel("")
        self.meta.setObjectName("dim")
        self.meta.setWordWrap(True)
        rv.addWidget(self.detail_title)
        rv.addWidget(self.meta)

        rv.addWidget(section_label("Suspected causes · correlated changes"))
        self.causes_box = QVBoxLayout()
        self.causes_box.setSpacing(6)
        rv.addLayout(self.causes_box)

        rv.addWidget(section_label("Contributing log records"))
        self.rec_model = LogTableModel(self)
        self.rec_table = QTableView()
        self.rec_table.setModel(self.rec_model)
        self.rec_table.setAlternatingRowColors(True)
        self.rec_table.verticalHeader().setVisible(False)
        self.rec_table.verticalHeader().setDefaultSectionSize(22)
        self.rec_table.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        hdr = self.rec_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        hdr.resizeSection(0, 104)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        hdr.resizeSection(1, 84)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        hdr.resizeSection(2, 150)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        hdr.resizeSection(3, 170)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        rv.addWidget(self.rec_table, 1)

        btns = QHBoxLayout()
        self.copy_btn = QPushButton("  Copy summary")
        self.copy_btn.setIcon(icon("copy", theme.DIM, size=15))
        self.copy_btn.setIconSize(QSize(15, 15))
        self.copy_btn.clicked.connect(self._copy)
        self.jump_btn = QPushButton("  Show in timeline")
        self.jump_btn.setIcon(icon("pulse", theme.DIM, size=15))
        self.jump_btn.setIconSize(QSize(15, 15))
        self.jump_btn.clicked.connect(lambda: self._jump())
        btns.addWidget(self.copy_btn)
        btns.addWidget(self.jump_btn)
        btns.addStretch()
        rv.addLayout(btns)

        split.addWidget(left)
        split.addWidget(right)
        split.setSizes([420, 780])
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 3)
        root.addWidget(split, 1)

        left.setMinimumWidth(320)

    # ------------------------------------------------------------- updates
    def update_analysis(self, analysis: Optional[Analysis]) -> None:
        self._analysis = analysis
        self._incidents = list(analysis.incidents) if analysis else []
        self.listw.clear()
        if not self._incidents:
            item = QListWidgetItem("✓  No error clusters detected in this window")
            item.setForeground(QColor(theme.OK))
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.listw.addItem(item)
            self._show(None)
            return
        for inc in self._incidents:
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, inc)
            item.setSizeHint(QSize(380, 78))
            self.listw.addItem(item)
        self.listw.setCurrentRow(0)

    def _current(self) -> Optional[Incident]:
        row = self.listw.currentRow()
        if 0 <= row < len(self._incidents):
            return self._incidents[row]
        return None

    def _on_select(self) -> None:
        self._show(self._current())

    def _show(self, inc: Optional[Incident]) -> None:
        # clear causes
        while self.causes_box.count():
            item = self.causes_box.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        if inc is None:
            self.detail_title.setText("No incident selected")
            self.meta.setText("")
            self.rec_model.clear()
            return

        color = incident_severity_color(inc.severity)
        self.detail_title.setText(f"[{inc.severity}] {inc.title}")
        self.detail_title.setStyleSheet(f"color: {color}; font-size: 15px; font-weight: 700;")
        self.meta.setText(
            f"{inc.id} · {format_dt(inc.start)} → {inc.end:%H:%M:%S} · "
            f"{inc.error_count} errors · sources: {', '.join(inc.sources) or 'n/a'}\n"
            f"{inc.summary}")

        if not inc.causes:
            lbl = QLabel("No correlated change found in the window before this cluster "
                         "– possible causes: external factor, background task, or a "
                         "change older than the correlation window.")
            lbl.setWordWrap(True)
            lbl.setStyleSheet(f"color: {theme.DIM}; font-size: 12.5px;")
            self.causes_box.addWidget(lbl)
        for change, score in inc.causes:
            self.causes_box.addWidget(self._cause_row(change, score))

        self.rec_model.set_records(inc.records)

    @staticmethod
    def _cause_row(change, score: float) -> QWidget:
        tint = theme.ERR if change.is_failure else theme.ACCENT
        frame = QFrame()
        frame.setStyleSheet(
            f"background:#121A25; border:1px solid #253144; border-left:3px solid {tint}; "
            f"border-radius:8px;")
        v = QVBoxLayout(frame)
        v.setContentsMargins(11, 8, 11, 8)
        v.setSpacing(5)
        top = QHBoxLayout()
        kind = QLabel(f"{change.title}  ·  {change.outcome}")
        kind.setStyleSheet(f"color: {tint}; font-weight:700; font-size:12.5px;")
        when = QLabel(change.timestamp.strftime("%H:%M:%S"))
        when.setStyleSheet(f"color:{theme.DIM}; font-family:Consolas; font-size:11.5px;")
        pct = QLabel(f"{int(score * 100)}%")
        pct.setStyleSheet(
            f"color:{tint}; font-weight:700; font-size:12px; background:rgba(78,161,255,0.12); "
            f"border-radius:8px; padding:1px 8px;")
        top.addWidget(kind)
        top.addStretch()
        top.addWidget(when)
        top.addWidget(pct)
        v.addLayout(top)

        bar_bg = QFrame()
        bar_bg.setFixedHeight(6)
        bar_bg.setStyleSheet("background:#0F141B; border-radius:3px;")
        bar_layout = QHBoxLayout(bar_bg)
        bar_layout.setContentsMargins(0, 0, 0, 0)
        bar = QFrame()
        bar.setStyleSheet(f"background:{tint}; border-radius:3px;")
        bar.setFixedWidth(max(6, int(260 * score)))
        bar.setFixedHeight(6)
        bar_layout.addWidget(bar)
        bar_layout.addStretch()
        v.addWidget(bar_bg)

        detail = QLabel(change.detail[:180] + ("…" if len(change.detail) > 180 else ""))
        detail.setWordWrap(True)
        detail.setStyleSheet(f"color:{theme.DIM}; font-size:11.5px;")
        v.addWidget(detail)
        return frame

    # ------------------------------------------------------------- actions
    def _summary_text(self) -> str:
        inc = self._current()
        if not inc:
            return ""
        lines = [f"Incident {inc.id} [{inc.severity}]",
                 f"Title: {inc.title}",
                 f"Window: {format_dt(inc.start)} -> {inc.end:%H:%M:%S}",
                 f"Errors: {inc.error_count}",
                 f"Sources: {', '.join(inc.sources)}",
                 "", "Suspected causes:"]
        if not inc.causes:
            lines.append("  (none correlated)")
        for ch, score in inc.causes:
            lines.append(f"  - {ch.timestamp:%H:%M:%S} {ch.title} ({ch.outcome}) "
                         f"confidence {int(score * 100)}%")
            lines.append(f"    {ch.detail}")
        lines += ["", "Sample records:"]
        for rec in inc.records[:15]:
            lines.append(f"  {rec.timestamp:%H:%M:%S} [{rec.level}] "
                         f"{(rec.provider or rec.source)}: {rec.message[:300]}")
        return "\n".join(lines)

    def _copy(self) -> None:
        text = self._summary_text()
        if not text:
            QMessageBox.information(self, "Copy", "Select an incident first.")
            return
        self.window().clipboard().setText(text)
        self.meta.setText(self.meta.text() + "\n✓ Summary copied to clipboard")

    def _jump(self) -> None:
        # filled by main window (switches to timeline page)
        jump = getattr(self, "jump_requested", None)
        if callable(jump):
            jump()

    def _export(self) -> None:
        if not self._incidents:
            QMessageBox.information(self, "Export", "No incidents to export.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export incident report", "intunetrace_incidents.csv",
            "CSV files (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as fh:
                w = csv.writer(fh)
                w.writerow(["id", "severity", "title", "start", "end", "errors",
                            "sources", "top_cause", "confidence", "summary"])
                for inc in self._incidents:
                    cause = inc.causes[0] if inc.causes else None
                    w.writerow([
                        inc.id, inc.severity, inc.title,
                        inc.start.isoformat(sep=" "), inc.end.isoformat(sep=" "),
                        inc.error_count, "; ".join(inc.sources),
                        f"{cause[0].title} @ {cause[0].timestamp:%H:%M:%S}" if cause else "",
                        f"{int(cause[1] * 100)}%" if cause else "",
                        inc.summary.replace("\n", " | "),
                    ])
            self.meta.setText(f"Exported {len(self._incidents)} incidents → {path}")
        except OSError as exc:
            QMessageBox.warning(self, "Export failed", str(exc))
