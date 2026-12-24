"""Main window: data hub (collectors + analyzer) and navigation shell."""
from __future__ import annotations

import threading
from datetime import datetime, timedelta
from typing import Optional

from PySide6.QtCore import QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel,
                               QMainWindow, QPushButton, QSizePolicy,
                               QStackedWidget, QVBoxLayout, QWidget,
                               QFileDialog, QMessageBox)

from ..config import AppConfig
from ..collectors import CollectorBus, EventLogCollector, FileCollector
from ..engine import analyze
from ..models import Analysis, LogRecord, SourceStatus
from . import theme
from .dialogs import CREATOR, AboutDialog, SettingsDialog
from .icons import icon, logo_pixmap
from .pages.dashboard import DashboardPage
from .pages.diagnostics import DiagnosticsPage
from .pages.incidents import IncidentsPage
from .pages.live_logs import LiveLogsPage
from .pages.timeline import TimelinePage
from .widgets import AccentCombo

NAV_ITEMS = [
    ("dashboard", "Dashboard", "grid"),
    ("live", "Live logs", "terminal"),
    ("timeline", "Timeline", "pulse"),
    ("incidents", "Incidents", "warning"),
    ("diagnostics", "Diagnostics", "clipboard"),
]

PAGE_TITLES = {
    "dashboard": "Dashboard",
    "live": "Live logs",
    "timeline": "Timeline",
    "incidents": "Incidents",
    "diagnostics": "Diagnostics",
}


class Analyzer(QObject):
    """Runs engine.analyze() off the UI thread."""
    ready = Signal(object)

    def __init__(self, cfg: AppConfig, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self._lock = threading.Lock()
        self._snapshot = None
        self._wake = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="analyzer")
        self._thread.start()

    def request(self, records: list[LogRecord], sources: list[SourceStatus]) -> None:
        with self._lock:
            self._snapshot = (list(records), list(sources))
        self._wake.set()

    def _loop(self) -> None:
        while True:
            self._wake.wait()
            self._wake.clear()
            with self._lock:
                snapshot, self._snapshot = self._snapshot, None
            if snapshot is None:
                continue
            try:
                result = analyze(snapshot[0], snapshot[1], self.cfg)
            except Exception as exc:  # noqa: BLE001
                print(f"[analyzer] {exc!r}")
                continue
            self.ready.emit(result)


class DataHub(QObject):
    """Owns collectors, the record buffer and the analysis cycle."""
    analysis_ready = Signal(object)
    records_changed = Signal(int)
    records_batch = Signal(list)

    def __init__(self, cfg: AppConfig, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.bus = CollectorBus(self)
        self.records: list[LogRecord] = []
        self._seen: set[str] = set()
        self._statuses: dict[str, SourceStatus] = {}
        self._file_collector: Optional[FileCollector] = None
        self._event_collector: Optional[EventLogCollector] = None
        self.analyzer = Analyzer(cfg, self)
        self.analyzer.ready.connect(self.analysis_ready)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(1200)
        self._debounce.timeout.connect(self._run_analysis)

        self.bus.records_ready.connect(self._on_records)
        self.bus.status_ready.connect(self._on_status)

    # ---------------------------------------------------------- lifecycle
    def start(self) -> None:
        self.stop()
        self._file_collector = FileCollector(self.bus, self.cfg)
        self._event_collector = EventLogCollector(self.bus, self.cfg)
        self._file_collector.start()
        self._event_collector.start()
        self._debounce.start()

    def stop(self) -> None:
        for collector in (self._file_collector, self._event_collector):
            if collector is not None:
                collector.stop()
                collector.join(timeout=3)
        self._file_collector = None
        self._event_collector = None

    def restart(self) -> None:
        self.records.clear()
        self._seen.clear()
        self._statuses.clear()
        self.records_changed.emit(0)
        self.start()

    def set_extra_folders(self, folders: list[str]) -> None:
        if self._file_collector is not None:
            self._file_collector.set_extra_folders(folders)

    # ------------------------------------------------------------- ingest
    def _on_records(self, batch: list) -> None:
        if not batch:
            return
        fresh: list[LogRecord] = []
        for rec in batch:
            ts = rec.timestamp.isoformat(sep=" ") if rec.timestamp else "-"
            key = f"{rec.source}|{ts}|{rec.level}|{rec.message[:140]}"
            if key in self._seen:
                continue
            self._seen.add(key)
            fresh.append(rec)
        if not fresh:
            return
        fresh.sort(key=lambda r: (r.timestamp is not None, r.timestamp or datetime.min))
        self.records.extend(fresh)
        overflow = len(self.records) - self.cfg.max_records
        if overflow > 0:
            dropped = self.records[overflow:]
            self.records = self.records[overflow:]
            for rec in dropped:
                ts = rec.timestamp.isoformat(sep=" ") if rec.timestamp else "-"
                self._seen.discard(f"{rec.source}|{ts}|{rec.level}|{rec.message[:140]}")
        self.records_changed.emit(len(self.records))
        self.records_batch.emit(fresh)
        self._debounce.start()

    def _on_status(self, status: SourceStatus) -> None:
        self._statuses[status.name] = status

    # ----------------------------------------------------------- analysis
    def _since(self, hours: int) -> Optional[datetime]:
        if hours <= 0:
            return None
        return datetime.now() - timedelta(hours=hours)

    def request_analysis(self, hours: int) -> None:
        self._pending_hours = hours
        self._debounce.start()

    def _run_analysis(self) -> None:
        hours = getattr(self, "_pending_hours", self.cfg.default_range_hours)
        since = self._since(hours)
        snapshot = [r for r in self.records
                    if since is None or (r.timestamp and r.timestamp >= since)]
        self.analyzer.request(snapshot, list(self._statuses.values()))


class MainWindow(QMainWindow):
    def __init__(self, cfg: AppConfig):
        super().__init__()
        self.cfg = cfg
        self.setWindowTitle("IntuneTrace – Intune endpoint log tracer")
        self.resize(1440, 900)
        self.setMinimumSize(1100, 700)

        self.hub = DataHub(cfg, self)
        self.hub.analysis_ready.connect(self._on_analysis)
        self.hub.records_changed.connect(self._on_records_count)

        self._build_ui()
        self.hub.start()
        self._set_page("dashboard")

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # --- nav rail ---
        rail = QFrame()
        rail.setFixedWidth(224)
        rail.setStyleSheet(f"background: {theme.PANEL}; border-right: 1px solid {theme.BORDER};")
        rv = QVBoxLayout(rail)
        rv.setContentsMargins(14, 18, 14, 14)
        rv.setSpacing(5)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        brand_logo = QLabel()
        brand_logo.setPixmap(logo_pixmap(38))
        brand_logo.setFixedSize(38, 38)
        brand_box = QVBoxLayout()
        brand_box.setSpacing(0)
        brand = QLabel("IntuneTrace")
        brand.setStyleSheet("font-size: 16px; font-weight: 700; color: #E7ECF3;")
        sub = QLabel("endpoint log tracer")
        sub.setStyleSheet(f"color: {theme.DIM}; font-size: 10.5px;")
        brand_box.addWidget(brand)
        brand_box.addWidget(sub)
        brand_row.addWidget(brand_logo)
        brand_row.addLayout(brand_box)
        rv.addLayout(brand_row)
        rv.addSpacing(16)

        self.nav_buttons: dict[str, QPushButton] = {}
        for key, label, glyph in NAV_ITEMS:
            btn = QPushButton(f"  {label}")
            btn.setObjectName("nav")
            btn.setCheckable(True)
            btn.setFixedHeight(40)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setIcon(icon(glyph, theme.DIM, theme.ACCENT, size=18))
            btn.setIconSize(QSize(18, 18))
            btn.clicked.connect(lambda _=False, k=key: self._set_page(k))
            self.nav_buttons[key] = btn
            rv.addWidget(btn)
        rv.addStretch()

        self.source_summary = QLabel("Starting collectors…")
        self.source_summary.setWordWrap(True)
        self.source_summary.setStyleSheet(
            f"color: {theme.DIM}; font-size: 11px; border-top: 1px solid {theme.BORDER}; "
            f"padding-top: 10px; line-height: 145%;")
        rv.addWidget(self.source_summary)

        credit = QLabel(f"Created by {CREATOR}")
        credit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        credit.setStyleSheet(
            f"color: {theme.ACCENT}; font-size: 10.5px; font-weight: 600; "
            f"padding: 8px 2px 2px 2px;")
        rv.addWidget(credit)

        about = QPushButton("About IntuneTrace")
        about.setObjectName("navSub")
        about.setCursor(Qt.CursorShape.PointingHandCursor)
        about.clicked.connect(self._open_about)
        rv.addWidget(about)

        gear = QPushButton("  Settings")
        gear.setObjectName("nav")
        gear.setFixedHeight(34)
        gear.setCursor(Qt.CursorShape.PointingHandCursor)
        gear.setIcon(icon("gear", theme.DIM, size=16))
        gear.setIconSize(QSize(16, 16))
        gear.clicked.connect(self._open_settings)
        rv.addWidget(gear)

        outer.addWidget(rail)

        # --- right side ---
        right = QWidget()
        rv2 = QVBoxLayout(right)
        rv2.setContentsMargins(0, 0, 0, 0)
        rv2.setSpacing(0)

        toolbar = QFrame()
        toolbar.setFixedHeight(60)
        toolbar.setStyleSheet(f"background: {theme.PANEL}; border-bottom: 1px solid {theme.BORDER};")
        tb = QHBoxLayout(toolbar)
        tb.setContentsMargins(22, 0, 22, 0)
        tb.setSpacing(10)

        self.page_icon = QLabel()
        self.page_icon.setFixedSize(20, 20)
        tb.addWidget(self.page_icon)
        self.page_title = QLabel("Dashboard")
        self.page_title.setStyleSheet("font-size: 15px; font-weight: 700;")
        tb.addWidget(self.page_title)
        tb.addStretch()

        range_lbl = QLabel("Range")
        range_lbl.setStyleSheet(f"color: {theme.DIM}; font-size: 12px;")
        tb.addWidget(range_lbl)
        self.range_box = AccentCombo()
        for text, hours in (("Last hour", 1), ("Last 6 hours", 6),
                            ("Last 24 hours", 24), ("Last 7 days", 168),
                            ("All time", 0)):
            self.range_box.addItem(text, hours)
        self.range_box.setCurrentIndex(2)
        self.range_box.currentIndexChanged.connect(self._on_range_changed)
        tb.addWidget(self.range_box)

        open_btn = QPushButton("  Open logs folder…")
        open_btn.setToolTip("Load IME / event-log exports copied from another device")
        open_btn.setIcon(icon("folder", theme.DIM, size=16))
        open_btn.setIconSize(QSize(16, 16))
        open_btn.clicked.connect(self._open_folder)
        tb.addWidget(open_btn)

        refresh_btn = QPushButton("  Refresh")
        refresh_btn.setObjectName("primary")
        refresh_btn.setIcon(icon("refresh", "#071018", size=16))
        refresh_btn.setIconSize(QSize(16, 16))
        refresh_btn.clicked.connect(self._refresh)
        tb.addWidget(refresh_btn)

        rv2.addWidget(toolbar)

        self.stack = QStackedWidget()
        self.pages: dict[str, QWidget] = {}
        self.pages["dashboard"] = DashboardPage()
        self.pages["live"] = LiveLogsPage()
        self.pages["timeline"] = TimelinePage()
        self.pages["incidents"] = IncidentsPage()
        self.pages["diagnostics"] = DiagnosticsPage()
        for key in ("dashboard", "live", "timeline", "incidents", "diagnostics"):
            self.stack.addWidget(self.pages[key])
        rv2.addWidget(self.stack, 1)

        outer.addWidget(right, 1)

        # --- wiring ---
        dash: DashboardPage = self.pages["dashboard"]
        dash.open_incidents.connect(lambda: self._set_page("incidents"))
        dash.run_diagnostics.connect(lambda: self._set_page("diagnostics"))
        inc: IncidentsPage = self.pages["incidents"]
        inc.jump_requested = lambda: self._set_page("timeline")
        diag: DiagnosticsPage = self.pages["diagnostics"]
        diag.status.connect(self._show_status)
        self.hub.records_batch.connect(self.pages["live"].append_records)

        # --- status bar ---
        sb = self.statusBar()
        self.record_status = QLabel("0 records")
        self.health_status = QLabel("health: —")
        self.health_status.setStyleSheet(f"color: {theme.DIM};")
        sb.addWidget(self.record_status)
        sb.addPermanentWidget(self.health_status)
        sb.showMessage("Collecting Intune / MDM logs from this device…", 8000)

    # ------------------------------------------------------------ navigation
    def _set_page(self, key: str) -> None:
        self.stack.setCurrentWidget(self.pages[key])
        self.page_title.setText(PAGE_TITLES.get(key, key))
        glyph = next((g for k, _t, g in NAV_ITEMS if k == key), "grid")
        self.page_icon.setPixmap(icon(glyph, theme.ACCENT, size=18).pixmap(18, 18))
        for name, btn in self.nav_buttons.items():
            btn.setChecked(name == key)
        if key == "timeline" or key == "incidents":
            self.hub.request_analysis(self._hours())

    def _hours(self) -> int:
        return int(self.range_box.currentData())

    def _since(self) -> Optional[datetime]:
        hours = self._hours()
        return None if hours <= 0 else datetime.now() - timedelta(hours=hours)

    def _on_range_changed(self, *_args) -> None:
        since = self._since()
        live: LiveLogsPage = self.pages["live"]
        live.set_since(since)
        self.hub.request_analysis(self._hours())

    # -------------------------------------------------------------- actions
    def _refresh(self) -> None:
        self._show_status("Restarting collectors…")
        self.hub.restart()
        self.hub.request_analysis(self._hours())
        live: LiveLogsPage = self.pages["live"]
        live._clear()
        self._show_status("Refreshed")

    def _open_folder(self) -> None:
        start = self.cfg.last_open_folder or ""
        folder = QFileDialog.getExistingDirectory(
            self, "Open exported log folder (from this or another device)", start)
        if not folder:
            return
        self.cfg.last_open_folder = folder
        self.cfg.save()
        self.hub.set_extra_folders([folder])
        self._show_status(f"Tailing extra folder: {folder}")

    def _open_settings(self) -> None:
        dialog = SettingsDialog(self.cfg, self)
        dialog.config_changed.connect(self._apply_settings)
        dialog.exec()

    def _open_about(self) -> None:
        AboutDialog(self).exec()

    def _apply_settings(self) -> None:
        self.hub.restart()
        self.hub.request_analysis(self._hours())
        self._show_status("Settings applied – collectors restarted")

    def closeEvent(self, event) -> None:  # noqa: N802
        self.hub.stop()
        self.cfg.save()
        super().closeEvent(event)

    # -------------------------------------------------------------- updates
    def _on_records_count(self, count: int) -> None:
        self.record_status.setText(f"{count:,} records buffered")

    def _on_analysis(self, analysis: Analysis) -> None:
        self._analysis = analysis
        self.pages["dashboard"].set_records(self.hub.records)
        self.pages["dashboard"].update_analysis(analysis)
        self.pages["incidents"].update_analysis(analysis)
        self.pages["timeline"].update_analysis(analysis, self._since(), self.hub.records)

        color = (theme.OK if analysis.health_score >= 80 else
                 theme.WARN if analysis.health_score >= 55 else theme.CRIT)
        self.health_status.setText(f"health {analysis.health_score} · {analysis.health_status}")
        self.health_status.setStyleSheet(f"color: {color}; font-weight: 600;")

        ok = sum(1 for s in analysis.sources if s.state == "ok")
        bad = sum(1 for s in analysis.sources if s.state in ("error", "missing"))
        self.source_summary.setText(
            f"{ok} source(s) active · {bad} unavailable\n"
            f"{len(analysis.changes)} changes · {len(analysis.incidents)} incident(s)")

    def _show_status(self, message: str) -> None:
        self.statusBar().showMessage(message, 6000)
