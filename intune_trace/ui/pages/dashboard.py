"""Dashboard page – health score, stats, sources, recent changes/incidents."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QScrollArea, QVBoxLayout, QWidget)

from ...models import Analysis, ChangeEvent, Incident, LogRecord
from .. import theme
from ..models_log import format_dt, incident_severity_color
from ..widgets import (ActivityChart, HealthGauge, StatCard, badge,
                       section_label)


def _card() -> QFrame:
    frame = QFrame()
    frame.setProperty("class", "card")
    frame.setObjectName("card")
    return frame


class DashboardPage(QWidget):
    open_incidents = Signal()
    run_diagnostics = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self._build_ui()
        self.update_analysis(None)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(16)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        t1 = QLabel("Device health overview")
        t1.setObjectName("h1")
        t2 = QLabel(f"Local endpoint · {self._hostname()} · IntuneTrace")
        t2.setObjectName("dim")
        titles.addWidget(t1)
        titles.addWidget(t2)
        header.addLayout(titles)
        header.addStretch()
        root.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        scroll.setWidget(body)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 8, 8)
        layout.setSpacing(14)

        # --- health + stats row ---
        row = QHBoxLayout()
        row.setSpacing(14)

        self.health_card = _card()
        hv = QVBoxLayout(self.health_card)
        hv.setContentsMargins(16, 14, 16, 14)
        hv.setSpacing(2)
        hv.addWidget(section_label("Health score"), alignment=Qt.AlignmentFlag.AlignHCenter)
        self.gauge = HealthGauge(128)
        hv.addWidget(self.gauge, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.status_lbl = QLabel("Collecting logs…")
        self.status_lbl.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.status_lbl.setStyleSheet(f"color: {theme.DIM}; font-size: 13px;")
        self.sync_lbl = QLabel("Last policy sync: —")
        self.sync_lbl.setObjectName("dim")
        self.sync_lbl.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        hv.addWidget(self.status_lbl)
        hv.addSpacing(2)
        hv.addWidget(self.sync_lbl)
        self.health_card.setFixedWidth(250)
        row.addWidget(self.health_card)

        stats = QGridLayout()
        stats.setSpacing(14)
        self.stat_errors = StatCard("warning", "Errors (24h)", theme.ERR)
        self.stat_warnings = StatCard("bolt", "Warnings (24h)", theme.WARN)
        self.stat_changes = StatCard("pulse", "Changes detected", theme.ACCENT)
        self.stat_installs = StatCard("archive", "Failed installs", theme.CRIT)
        stats.addWidget(self.stat_errors, 0, 0)
        stats.addWidget(self.stat_warnings, 0, 1)
        stats.addWidget(self.stat_changes, 1, 0)
        stats.addWidget(self.stat_installs, 1, 1)
        row.addLayout(stats, 1)
        layout.addLayout(row)

        # --- activity chart ---
        act_card = _card()
        av = QVBoxLayout(act_card)
        av.setContentsMargins(18, 12, 18, 10)
        av.setSpacing(2)
        act_head = QHBoxLayout()
        av.addLayout(act_head)
        act_head.addWidget(section_label("Error & warning activity · last 24 hours"))
        act_head.addStretch()
        legend = QLabel(f"● <span style='color:{theme.ERR}'>errors</span>    "
                        f"● <span style='color:{theme.WARN}'>warnings</span>")
        legend.setStyleSheet("font-size: 11px;")
        act_head.addWidget(legend)
        self.chart = ActivityChart()
        av.addWidget(self.chart)
        layout.addWidget(act_card)

        # --- sources + changes row ---
        mid = QHBoxLayout()
        mid.setSpacing(14)

        self.sources_card = _card()
        sv = QVBoxLayout(self.sources_card)
        sv.setContentsMargins(18, 14, 18, 14)
        sv.setSpacing(8)
        sv.addWidget(section_label("Log sources"))
        self.sources_box = QVBoxLayout()
        self.sources_box.setSpacing(6)
        sv.addLayout(self.sources_box)
        sv.addStretch()
        self.sources_card.setMinimumWidth(420)
        mid.addWidget(self.sources_card, 3)

        changes_card = _card()
        cv = QVBoxLayout(changes_card)
        cv.setContentsMargins(18, 14, 18, 14)
        cv.setSpacing(7)
        cv.addWidget(section_label("Recent changes · policy / deployment"))
        self.changes_box = QVBoxLayout()
        self.changes_box.setSpacing(6)
        cv.addLayout(self.changes_box)
        cv.addStretch()
        mid.addWidget(changes_card, 4)
        layout.addLayout(mid)

        # --- incidents card ---
        inc_card = _card()
        iv = QVBoxLayout(inc_card)
        iv.setContentsMargins(18, 14, 18, 14)
        iv.setSpacing(10)
        inc_head = QHBoxLayout()
        inc_head.addWidget(section_label("Detected incidents"))
        inc_head.addStretch()
        self.all_incidents_btn = QLabel("View all →")
        self.all_incidents_btn.setStyleSheet(
            f"color: {theme.ACCENT}; font-weight: 700; cursor: pointer;")
        self.all_incidents_btn.mousePressEvent = lambda e: self.open_incidents.emit()
        inc_head.addWidget(self.all_incidents_btn)
        iv.addLayout(inc_head)
        self.incidents_box = QHBoxLayout()
        self.incidents_box.setSpacing(12)
        iv.addLayout(self.incidents_box, 1)
        layout.addWidget(inc_card)

        root.addWidget(scroll, 1)

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _hostname() -> str:
        import platform
        return platform.node() or "unknown-device"

    def set_records(self, records: list[LogRecord]) -> None:
        self.chart.set_data(records, 24)

    @staticmethod
    def _clear(box) -> None:
        while box.count():
            item = box.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    # ------------------------------------------------------------- updates
    def update_analysis(self, analysis: Analysis | None) -> None:
        if analysis is None:
            return

        color = (theme.OK if analysis.health_score >= 80 else
                 theme.WARN if analysis.health_score >= 55 else theme.CRIT)
        self.gauge.set_score(analysis.health_score)
        self.status_lbl.setText(analysis.health_status)
        self.status_lbl.setStyleSheet(f"color: {color}; font-size: 14px; font-weight: 700;")

        if analysis.last_sync:
            mark = "✓" if analysis.last_sync_ok else "✗"
            mark_color = theme.OK if analysis.last_sync_ok else theme.CRIT
            ago = datetime.now() - analysis.last_sync
            hours = ago.total_seconds() / 3600
            age = f"{hours:.1f}h ago" if hours < 48 else f"{days(ago)}d ago"
            self.sync_lbl.setText(f"Last policy sync: {mark} {analysis.last_sync:%H:%M:%S} ({age})")
            self.sync_lbl.setStyleSheet(f"color: {mark_color}; font-size: 11.5px;")
        else:
            self.sync_lbl.setText("Last policy sync: no sync events found")
            self.sync_lbl.setStyleSheet(f"color: {theme.DIM}; font-size: 11.5px;")

        self.stat_errors.set(str(analysis.errors_24h),
                             theme.ERR if analysis.errors_24h else theme.OK,
                             f"of {analysis.records_total:,} records scanned")
        self.stat_warnings.set(str(analysis.warnings_24h))
        self.stat_changes.set(str(len(analysis.changes)), sub="policy / app / script / sync")
        self.stat_installs.set(str(analysis.failed_installs),
                               theme.ERR if analysis.failed_installs else theme.OK)

        # sources
        self._clear(self.sources_box)
        if not analysis.sources:
            lbl = QLabel("No sources registered yet…")
            lbl.setObjectName("dim")
            self.sources_box.addWidget(lbl)
        for src in analysis.sources[:16]:
            dot_color = {"ok": theme.OK, "missing": theme.DIM,
                         "error": theme.ERR, "disabled": theme.DIM}.get(src.state, theme.DIM)
            row = QHBoxLayout()
            row.setSpacing(9)
            dot = QLabel("●")
            dot.setStyleSheet(f"color: {dot_color}; font-size: 11px;")
            name = QLabel(src.name.split("\\")[-1].split("/")[-1])
            name.setToolTip(src.name)
            name.setStyleSheet("font-size: 12.5px;")
            detail = QLabel(src.detail or src.state)
            detail.setObjectName("dim")
            detail.setStyleSheet(f"color: {theme.DIM}; font-size: 11.5px;")
            detail.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(dot)
            row.addWidget(name, 1)
            row.addWidget(detail, 2)
            wrap = QWidget()
            wrap.setLayout(row)
            self.sources_box.addWidget(wrap)

        # changes
        self._clear(self.changes_box)
        recent = analysis.changes[-9:][::-1]
        if not recent:
            lbl = QLabel("No policy / deployment changes detected in this window.")
            lbl.setObjectName("dim")
            self.changes_box.addWidget(lbl)
        for ch in recent[:9]:
            self.changes_box.addWidget(self._change_row(ch))

        # incidents
        self._clear(self.incidents_box)
        if not analysis.incidents:
            lbl = QLabel("No error clusters detected – device looks clean ✓")
            lbl.setStyleSheet(f"color: {theme.OK}; font-size: 13px;")
            self.incidents_box.addWidget(lbl)
        for inc in analysis.incidents[:3]:
            self.incidents_box.addWidget(self._incident_tile(inc), 1)

    @staticmethod
    def _change_row(ch: ChangeEvent) -> QWidget:
        frame = QFrame()
        frame.setStyleSheet(
            "background: #12171F; border: 1px solid #212836; border-radius: 7px;")
        h = QHBoxLayout(frame)
        h.setContentsMargins(10, 6, 10, 6)
        time_lbl = QLabel(ch.timestamp.strftime("%H:%M:%S"))
        time_lbl.setStyleSheet(f"color: {theme.DIM}; font-family: Consolas; font-size: 12px;")
        color = theme.ERR if ch.is_failure else theme.ACCENT
        kind = QLabel(ch.title)
        kind.setStyleSheet(f"color: {color}; font-weight: 600; font-size: 12.5px;")
        outcome = QLabel(ch.outcome.upper() if ch.outcome != "unknown" else "")
        outcome.setStyleSheet(
            f"color: {theme.ERR if ch.is_failure else theme.OK}; font-size: 11px;")
        detail = QLabel(ch.detail[:90] + ("…" if len(ch.detail) > 90 else ""))
        detail.setObjectName("dim")
        detail.setStyleSheet(f"color: {theme.DIM}; font-size: 11.5px;")
        detail.setToolTip(ch.detail)
        h.addWidget(time_lbl)
        h.addWidget(kind)
        h.addWidget(outcome)
        h.addWidget(detail, 1)
        return frame

    def _incident_tile(self, inc: Incident) -> QWidget:
        color = incident_severity_color(inc.severity)
        frame = QFrame()
        frame.setCursor(Qt.CursorShape.PointingHandCursor)
        frame.setStyleSheet(
            f"background: #121A25; border: 1px solid #263244; border-left: 3px solid {color}; "
            f"border-radius: 9px;")
        frame.mousePressEvent = lambda e: self.open_incidents.emit()
        v = QVBoxLayout(frame)
        v.setContentsMargins(12, 10, 12, 10)
        v.setSpacing(4)
        top = QHBoxLayout()
        top.addWidget(badge(inc.severity, color))
        iid = QLabel(inc.id)
        iid.setStyleSheet(f"color: {theme.DIM}; font-size: 10.5px;")
        top.addWidget(iid)
        top.addStretch()
        v.addLayout(top)
        title = QLabel(inc.title)
        title.setWordWrap(True)
        title.setStyleSheet("font-size: 12.5px; font-weight: 700;")
        v.addWidget(title)
        when = QLabel(f"{inc.start:%H:%M:%S} → {inc.end:%H:%M:%S} · {inc.error_count} errors")
        when.setStyleSheet(f"color: {theme.DIM}; font-size: 11px;")
        v.addWidget(when)
        if inc.causes:
            cause = inc.causes[0][0]
            conf = int(inc.causes[0][1] * 100)
            c = QLabel(f"⟲ {cause.title} @{cause.timestamp:%H:%M}  ·  {conf}% confidence")
            c.setStyleSheet(
                f"color: {theme.ACCENT}; font-size: 11.5px; font-weight: 600; "
                f"background: rgba(78,161,255,0.10); border-radius: 6px; padding: 3px 6px;")
            c.setToolTip(inc.summary)
            v.addWidget(c)
        v.addStretch()
        return frame


def days(delta) -> str:
    return str(int(delta.total_seconds() // 86400))
