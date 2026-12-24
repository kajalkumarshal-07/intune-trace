"""Configuration for IntuneTrace (stored as JSON in %LOCALAPPDATA%)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict

APPDATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "IntuneTrace")
CONFIG_PATH = os.path.join(APPDATA_DIR, "config.json")

# Default log-file sources (glob patterns). The Intune Management Extension
# writes its agent logs here on every Intune-managed Windows device.
DEFAULT_FILE_SOURCES = [
    r"C:\ProgramData\Microsoft\IntuneManagementExtension\Logs\*.log",
    r"C:\ProgramData\Microsoft\IntuneManagementExtension\Win32App_Logs\*.log",
    r"C:\ProgramData\Microsoft\IntuneManagementExtension\Content\*.log",
    r"C:\Windows\Temp\*.log",
]

# Default Windows event-log channels most relevant to Intune / MDM issues.
DEFAULT_EVENT_SOURCES = [
    "Microsoft-Windows-DeviceManagement-Enterprise-Diagnostics-Provider/Operational",
    "Microsoft-Windows-DeviceManagement-Enterprise-Diagnostics-Provider/Admin",
    "Microsoft-Windows-DeviceManagement-Enterprise-Diagnostics-Provider/Sync",
    "Microsoft-Windows-DeviceManagement-Enterprise-Diagnostics-Provider/Enrollment",
    "Microsoft-Windows-DeviceManagement-Enterprise-Diagnostics-Provider/Autopilot",
    "Microsoft-Windows-Windows Defender/Operational",
    "Microsoft-Windows-AppXDeployment-Server/Operational",
    "Microsoft-Windows-Bits-Client/Operational",
    "Microsoft-Windows-TaskScheduler/Operational",
    "Microsoft-Windows-PowerShell/Operational",
    "System",
    "Application",
]

# Channels that are polled for *new* records only (recent events).
DEFAULT_EVENT_MAX_EVENTS = 400


@dataclass
class AppConfig:
    file_sources: list[str] = field(default_factory=lambda: list(DEFAULT_FILE_SOURCES))
    event_sources: list[str] = field(default_factory=lambda: list(DEFAULT_EVENT_SOURCES))
    file_poll_seconds: int = 4
    event_poll_seconds: int = 20
    event_max_events: int = DEFAULT_EVENT_MAX_EVENTS
    max_records: int = 100_000
    correlation_window_minutes: int = 45
    incident_gap_minutes: int = 10
    default_range_hours: int = 24
    last_open_folder: str = ""

    def save(self) -> None:
        try:
            os.makedirs(APPDATA_DIR, exist_ok=True)
            with open(CONFIG_PATH, "w", encoding="utf-8") as fh:
                json.dump(asdict(self), fh, indent=2)
        except OSError:
            pass


def load_config() -> AppConfig:
    cfg = AppConfig()
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        for key, value in data.items():
            if hasattr(cfg, key):
                setattr(cfg, key, value)
    except (OSError, ValueError, TypeError):
        pass
    return cfg
