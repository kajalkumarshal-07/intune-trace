"""Settings and About dialogs."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QGroupBox,
                               QHBoxLayout, QLabel, QSpinBox, QTextEdit,
                               QVBoxLayout)

from ..config import AppConfig, DEFAULT_EVENT_SOURCES, DEFAULT_FILE_SOURCES
from . import theme
from .icons import logo_pixmap

CREATOR = "Kajal Kumar Shal"


class SettingsDialog(QDialog):
    config_changed = Signal()

    def __init__(self, cfg: AppConfig, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("IntuneTrace settings")
        self.setMinimumSize(640, 560)

        root = QVBoxLayout(self)

        file_group = QGroupBox("Log file sources (glob patterns, one per line)")
        fv = QVBoxLayout(file_group)
        self.files = QTextEdit()
        self.files.setPlainText("\n".join(cfg.file_sources))
        self.files.setFontFamily("Consolas")
        fv.addWidget(self.files)
        fv.addWidget(QLabel("Tip: point at a folder copied from another device "
                            "(e.g. exported IntuneManagementExtension\\Logs) to "
                            "analyse that endpoint here."))
        root.addWidget(file_group)

        ev_group = QGroupBox("Windows event log channels (one per line)")
        ev = QVBoxLayout(ev_group)
        self.events = QTextEdit()
        self.events.setPlainText("\n".join(cfg.event_sources))
        self.events.setFontFamily("Consolas")
        ev.addWidget(self.events)
        root.addWidget(ev_group)

        form = QFormLayout()
        self.file_poll = self._spin(1, 120, cfg.file_poll_seconds, "s")
        self.event_poll = self._spin(5, 600, cfg.event_poll_seconds, "s")
        self.window_min = self._spin(5, 240, cfg.correlation_window_minutes, "min")
        self.gap_min = self._spin(1, 120, cfg.incident_gap_minutes, "min")
        self.range_hours = self._spin(1, 720, cfg.default_range_hours, "h")
        form.addRow("File tail interval", self.file_poll)
        form.addRow("Event log poll interval", self.event_poll)
        form.addRow("Correlation window (change → error)", self.window_min)
        form.addRow("Gap that splits incidents", self.gap_min)
        form.addRow("Default time range", self.range_hours)
        root.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save |
                                   QDialogButtonBox.StandardButton.Cancel)
        defaults = buttons.addButton("Restore defaults",
                                     QDialogButtonBox.ButtonRole.ResetRole)
        defaults.clicked.connect(self._restore_defaults)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    @staticmethod
    def _spin(lo: int, hi: int, value: int, suffix: str) -> QSpinBox:
        box = QSpinBox()
        box.setRange(lo, hi)
        box.setValue(value)
        box.setSuffix(f" {suffix}")
        return box

    def _restore_defaults(self) -> None:
        self.files.setPlainText("\n".join(DEFAULT_FILE_SOURCES))
        self.events.setPlainText("\n".join(DEFAULT_EVENT_SOURCES))
        defaults = AppConfig()
        self.file_poll.setValue(defaults.file_poll_seconds)
        self.event_poll.setValue(defaults.event_poll_seconds)
        self.window_min.setValue(defaults.correlation_window_minutes)
        self.gap_min.setValue(defaults.incident_gap_minutes)
        self.range_hours.setValue(defaults.default_range_hours)

    def _save(self) -> None:
        files = [ln.strip() for ln in self.files.toPlainText().splitlines() if ln.strip()]
        events = [ln.strip() for ln in self.events.toPlainText().splitlines() if ln.strip()]
        if files:
            self.cfg.file_sources = files
        if events:
            self.cfg.event_sources = events
        self.cfg.file_poll_seconds = self.file_poll.value()
        self.cfg.event_poll_seconds = self.event_poll.value()
        self.cfg.correlation_window_minutes = self.window_min.value()
        self.cfg.incident_gap_minutes = self.gap_min.value()
        self.cfg.default_range_hours = self.range_hours.value()
        self.cfg.save()
        self.config_changed.emit()
        self.accept()


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("About IntuneTrace")
        self.setFixedWidth(440)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(10)

        header = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(logo_pixmap(52))
        logo.setFixedSize(52, 52)
        title_box = QVBoxLayout()
        title = QLabel("IntuneTrace")
        title.setStyleSheet("font-size: 20px; font-weight: 700;")
        sub = QLabel("Intune endpoint log tracer")
        sub.setStyleSheet(f"color: {theme.DIM}; font-size: 12px;")
        title_box.addWidget(title)
        title_box.addWidget(sub)
        header.addWidget(logo)
        header.addLayout(title_box)
        header.addStretch()
        root.addLayout(header)

        credit = QLabel(f"Created by {CREATOR}")
        credit.setStyleSheet(
            f"color: {theme.ACCENT}; font-size: 13px; font-weight: 700; "
            f"background: rgba(78,161,255,0.12); border-radius: 8px; padding: 8px 12px;")
        root.addWidget(credit)

        desc = QLabel(
            "A local-only desktop GUI for tracing Intune / MDM endpoint logs and "
            "correlating device errors with newly applied policies, configuration "
            "profiles, app deployments and scripts.\n\n"
            "Reads only files and Windows event logs already on this device — no "
            "Graph API, no app registration, no agent to install.")
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {theme.TEXT}; font-size: 12.5px; line-height: 150%;")
        root.addWidget(desc)

        foot = QHBoxLayout()
        hint = QLabel("Python · PySide6 (Qt)")
        hint.setStyleSheet(f"color: {theme.DIM}; font-size: 11.5px;")
        foot.addWidget(hint)
        foot.addStretch()
        ok = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        ok.rejected.connect(self.reject)
        ok.accepted.connect(self.accept)
        foot.addWidget(ok)
        root.addLayout(foot)
