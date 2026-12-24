"""Core data models for IntuneTrace."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

LEVEL_ORDER = {"DEBUG": 0, "INFO": 1, "NOTICE": 2, "WARNING": 3, "ERROR": 4, "CRITICAL": 5}
LEVEL_STYLE = {
    "DEBUG": "#7A869A",
    "INFO": "#4EA1FF",
    "NOTICE": "#4EA1FF",
    "WARNING": "#F5A623",
    "ERROR": "#FF5C6C",
    "CRITICAL": "#FF3B5C",
}


def normalize_level(raw: object) -> str:
    """Map arbitrary level strings / ints to a canonical level name."""
    if raw is None:
        return "INFO"
    s = str(raw).strip().upper()
    aliases = {
        "INFORMATION": "INFO", "INFORMATIONAL": "INFO", "INFO": "INFO", "LOG": "INFO",
        "VERBOSE": "DEBUG", "DEBUG": "DEBUG", "TRACE": "DEBUG",
        "NOTICE": "NOTICE", "WARN": "WARNING", "WARNING": "WARNING",
        "ERR": "ERROR", "ERROR": "ERROR", "FAILURE": "ERROR", "FAILED": "ERROR",
        "CRITICAL": "CRITICAL", "FATAL": "CRITICAL", "ALERT": "CRITICAL",
        "1": "INFO", "2": "INFO", "3": "WARNING", "4": "ERROR", "5": "CRITICAL", "0": "DEBUG",
    }
    return aliases.get(s, "INFO" if s.isdigit() and int(s) > 5 else s if s in LEVEL_ORDER else "INFO")


@dataclass(slots=True)
class LogRecord:
    timestamp: Optional[datetime]
    source: str            # file path or event-log channel
    level: str             # canonical level name
    message: str
    raw: str = ""
    provider: str = ""     # event provider / component
    event_id: Optional[int] = None
    tag: str = ""          # parsed category: sync, app, script, enrollment...
    origin: str = "file"   # "file" | "event" | "system"

    @property
    def sort_key(self) -> datetime:
        return self.timestamp or datetime.min

    def dedupe_key(self) -> str:
        base = f"{self.source}|{self.event_id}|{self.message[:160]}"
        return hashlib.md5(base.encode("utf-8", "ignore")).hexdigest()


# --- change / incident models -------------------------------------------------

@dataclass(slots=True)
class ChangeEvent:
    """A policy, app, script or enrollment change observed on the device."""
    timestamp: datetime
    kind: str              # policy_apply | policy_sync | app_deploy | script | enrollment | compliance | restart
    title: str
    detail: str
    outcome: str = "unknown"   # success | failure | unknown
    source: str = ""
    from_error: bool = False   # derived from an ERROR/CRITICAL record (symptom, not a trigger)

    @property
    def is_failure(self) -> bool:
        return self.outcome == "failure"


@dataclass(slots=True)
class Incident:
    """A cluster of errors correlated to a suspected change."""
    id: str
    start: datetime
    end: datetime
    severity: str          # CRITICAL | ERROR | WARNING
    title: str
    summary: str
    error_count: int
    sources: list[str] = field(default_factory=list)
    causes: list[tuple[ChangeEvent, float]] = field(default_factory=list)  # change, confidence 0..1
    records: list[LogRecord] = field(default_factory=list)

    @property
    def confidence(self) -> float:
        return max((c for _, c in self.causes), default=0.0)


@dataclass(slots=True)
class SourceStatus:
    name: str
    kind: str              # file | event
    state: str             # ok | missing | error | disabled
    detail: str = ""
    count: int = 0


@dataclass(slots=True)
class Analysis:
    """Snapshot produced by the analyzer for the UI."""
    health_score: int = 100
    health_status: str = "Unknown"
    records_total: int = 0
    errors_24h: int = 0
    warnings_24h: int = 0
    last_sync: Optional[datetime] = None
    last_sync_ok: Optional[bool] = None
    failed_installs: int = 0
    changes: list[ChangeEvent] = field(default_factory=list)
    incidents: list[Incident] = field(default_factory=list)
    sources: list[SourceStatus] = field(default_factory=list)
