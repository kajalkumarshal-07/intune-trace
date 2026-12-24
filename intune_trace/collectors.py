"""Background collectors: log files (tail) and Windows event logs (polled)."""
from __future__ import annotations

import glob
import os
import re
import subprocess
import tempfile
import threading
import time
from typing import Callable, Optional

from PySide6.QtCore import QObject, Signal

from .config import AppConfig
from .models import LogRecord, SourceStatus
from .parsers import parse_event_json, parse_text_line

MAX_FILE_READ = 2_000_000        # initial read per file (last 2 MB)
MAX_LINES_PER_POLL = 20_000
DECODE = "utf-8"


def _no_window_kwargs() -> dict:
    """Prevent console windows from flashing when spawning child processes
    (powershell.exe etc.) from a windowless pythonw app."""
    if os.name != "nt":
        return {}
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = subprocess.SW_HIDE
    return {"creationflags": subprocess.CREATE_NO_WINDOW, "startupinfo": si}


class CollectorBus(QObject):
    """Thread-safe signal hub – collectors emit, UI consumes."""
    records_ready = Signal(list)        # list[LogRecord]
    status_ready = Signal(object)       # SourceStatus


# --------------------------------------------------------------------------- #
#  File collector (tails IME / Win32App / exported agent logs)
# --------------------------------------------------------------------------- #

class FileCollector(threading.Thread):
    def __init__(self, bus: CollectorBus, cfg: AppConfig, extra_folders: Optional[list[str]] = None):
        super().__init__(daemon=True, name="file-collector")
        self.bus = bus
        self.cfg = cfg
        self.extra_folders = list(extra_folders or [])
        self._stop = threading.Event()
        self._seen: dict[str, tuple[int, int]] = {}   # path -> (size, mtime)
        self._buffers: dict[str, str] = {}
        self._counts: dict[str, int] = {}
        self._states: dict[str, SourceStatus] = {}

    def stop(self) -> None:
        self._stop.set()

    def set_extra_folders(self, folders: list[str]) -> None:
        self.extra_folders = list(folders)
        self._seen.clear()
        self._buffers.clear()

    # -- helpers ------------------------------------------------------------
    def _patterns(self) -> list[str]:
        pats = list(self.cfg.file_sources)
        for folder in self.extra_folders:
            for ext in ("*.log", "*.txt", "*.csv", "*.json"):
                pats.append(os.path.join(folder, ext))
                pats.append(os.path.join(folder, "**", ext))
        return pats

    def _status(self, name: str, kind: str, state: str, detail: str = "", count: int = 0) -> None:
        prev = self._states.get(name)
        st = SourceStatus(name=name, kind=kind, state=state, detail=detail, count=count)
        if prev is None or (prev.state, prev.detail, prev.count) != (st.state, st.detail, st.count):
            self._states[name] = st
            self.bus.status_ready.emit(st)

    def _read_new(self, path: str) -> list[LogRecord]:
        try:
            size = os.path.getsize(path)
        except OSError:
            return []
        offset, mtime = self._seen.get(path, (-1, 0))
        if offset == -1:
            offset = max(0, size - MAX_FILE_READ)
            self._seen[path] = (offset, os.path.getmtime(path))
            # skip a possible partial first line
            if offset > 0:
                offset += 1
        elif size < offset:
            # file rotated / truncated -> start over
            offset = 0
            self._buffers.pop(path, None)

        if size == offset:
            return []
        try:
            with open(path, "rb") as fh:
                fh.seek(offset)
                chunk = fh.read(size - offset)
            new_offset = offset + len(chunk)
        except OSError as exc:
            self._status(path, "file", "error", str(exc), self._counts.get(path, 0))
            return []

        text = self._buffers.get(path, "") + chunk.decode(DECODE, errors="replace")
        lines = text.split("\n")
        self._buffers[path] = lines.pop() if lines and not text.endswith("\n") else ""
        self._seen[path] = (new_offset, os.path.getmtime(path))

        records: list[LogRecord] = []
        last: Optional[LogRecord] = None
        for line in lines[:MAX_LINES_PER_POLL]:
            rec = parse_text_line(line, path)
            if rec is None:
                continue
            if rec.timestamp is None and last is not None and re.match(r"^\s{2,}\S", line):
                last.message += "\n" + rec.message
                continue
            records.append(rec)
            last = rec
        self._counts[path] = self._counts.get(path, 0) + len(records)
        return records

    def run(self) -> None:
        while not self._stop.is_set():
            files: list[str] = []
            for pat in self._patterns():
                try:
                    files.extend(glob.glob(pat, recursive="**" in pat))
                except OSError:
                    pass
            files = sorted({os.path.normpath(f) for f in files if os.path.isfile(f)})

            known = {os.path.normpath(p) for p in self._seen}
            for gone in known - set(files):
                self._seen.pop(gone, None)
                self._buffers.pop(gone, None)
                self._status(gone, "file", "missing", "file not found", self._counts.get(gone, 0))

            batch: list[LogRecord] = []
            for path in files:
                if self._stop.is_set():
                    break
                new = self._read_new(path)
                if new:
                    batch.extend(new)
                    self._status(path, "file", "ok", f"{len(new)} new", self._counts.get(path, 0))

            if not files:
                self._status("(no log files matched)", "file", "missing",
                             "IntuneManagementExtension logs not found – is this device Intune-managed?")
            if batch:
                self.bus.records_ready.emit(batch)
            self._stop.wait(self.cfg.file_poll_seconds)


# --------------------------------------------------------------------------- #
#  Windows event-log collector (polled through PowerShell Get-WinEvent)
# --------------------------------------------------------------------------- #

_PS_TEMPLATE = """
$logs = @({channels})
$out = New-Object System.Collections.Generic.List[object]
foreach ($l in $logs) {{
  try {{
    $evs = Get-WinEvent -LogName $l -MaxEvents {maxevents} -ErrorAction Stop
    foreach ($e in $evs) {{
      $msg = $e.Message
      if ($null -eq $msg) {{ $msg = '' }}
      $out.Add([pscustomobject]@{{ log=$l; time=$e.TimeCreated.ToString('o'); id=$e.Id; level=$e.LevelDisplayName; provider=$e.ProviderName; msg=$msg }})
    }}
  }} catch {{
    $out.Add([pscustomobject]@{{ log=$l; error=$_.Exception.Message }})
  }}
}}
$out | ConvertTo-Json -Compress -Depth 4
"""


class EventLogCollector(threading.Thread):
    def __init__(self, bus: CollectorBus, cfg: AppConfig):
        super().__init__(daemon=True, name="event-collector")
        self.bus = bus
        self.cfg = cfg
        self._stop = threading.Event()
        self._seen: set[str] = set()
        self._states: dict[str, SourceStatus] = {}
        self._counts: dict[str, int] = {}

    def stop(self) -> None:
        self._stop.set()

    def _status(self, name: str, state: str, detail: str = "", count: int = 0) -> None:
        prev = self._states.get(name)
        st = SourceStatus(name=name, kind="event", state=state, detail=detail, count=count)
        if prev is None or (prev.state, prev.detail, prev.count) != (st.state, st.detail, st.count):
            self._states[name] = st
            self.bus.status_ready.emit(st)

    def _build_script(self) -> str:
        channels = ",".join("'" + c.replace("'", "''") + "'" for c in self.cfg.event_sources)
        return _PS_TEMPLATE.format(channels=channels, maxevents=int(self.cfg.event_max_events))

    def _query(self) -> list[LogRecord]:
        script = self._build_script()
        try:
            with tempfile.NamedTemporaryFile("w", suffix=".ps1", delete=False, encoding="utf-8") as fh:
                fh.write(script)
                script_path = fh.name
        except OSError as exc:
            self._status("(event log query)", "error", str(exc))
            return []
        try:
            proc = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-File", script_path],
                capture_output=True, text=True, encoding=DECODE, errors="replace", timeout=90,
                **_no_window_kwargs(),
            )
        except subprocess.TimeoutExpired:
            self._status("(event log query)", "error", "PowerShell query timed out")
            return []
        except OSError as exc:
            self._status("(event log query)", "error", str(exc))
            return []
        finally:
            try:
                os.unlink(script_path)
            except OSError:
                pass

        records, errors = parse_event_json(proc.stdout or "")
        for channel, err in errors.items():
            low = err.lower()
            if "no events were found" in low:
                # quiet log – that is a healthy state, not a failure
                self._status(channel, "ok", "no recent events", self._counts.get(channel, 0))
                continue
            state = "missing" if ("cannot find" in low or "does not exist" in low
                                 or "not found" in low) else "error"
            self._status(channel, state, err.strip()[:160], self._counts.get(channel, 0))

        fresh: list[LogRecord] = []
        for rec in records:
            key = rec.dedupe_key()
            if key in self._seen:
                continue
            self._seen.add(key)
            self._counts[rec.source] = self._counts.get(rec.source, 0) + 1
            fresh.append(rec)
        if len(self._seen) > 60_000:
            self._seen = set(list(self._seen)[-30_000:])
        for channel in self.cfg.event_sources:
            if channel not in errors:
                self._status(channel, "ok", "", self._counts.get(channel, 0))
        return fresh

    def run(self) -> None:
        while not self._stop.is_set():
            fresh = self._query()
            if fresh:
                self.bus.records_ready.emit(fresh)
            self._stop.wait(self.cfg.event_poll_seconds)


# --------------------------------------------------------------------------- #
#  Diagnostics runner (ad-hoc commands, streamed line by line)
# --------------------------------------------------------------------------- #

class DiagnosticsRunner:
    """Runs one-off diagnostic commands in a worker thread."""

    def __init__(self, on_line: Callable[[str], None], on_done: Callable[[str], None]):
        self.on_line = on_line
        self.on_done = on_done
        self._proc: Optional[subprocess.Popen] = None
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def cancel(self) -> None:
        with self._lock:
            if self._proc and self._proc.poll() is None:
                try:
                    self._proc.terminate()
                except OSError:
                    pass

    def run_async(self, command: list[str], label: str = "") -> bool:
        if self.running:
            return False
        self._thread = threading.Thread(target=self._run, args=(command, label), daemon=True,
                                        name="diagnostics")
        self._thread.start()
        return True

    def _run(self, command: list[str], label: str) -> None:
        try:
            proc = subprocess.Popen(
                command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding=DECODE, errors="replace", bufsize=1,
                **_no_window_kwargs(),
            )
            with self._lock:
                self._proc = proc
            assert proc.stdout is not None
            for line in proc.stdout:
                self.on_line(line.rstrip("\r\n"))
            proc.wait(timeout=300)
            self.on_done(f"[exit code {proc.returncode}]")
        except FileNotFoundError:
            self.on_done(f"[command not found: {command[0]}]")
        except subprocess.TimeoutExpired:
            self.on_done("[command timed out]")
        except Exception as exc:  # noqa: BLE001
            self.on_done(f"[error: {exc}]")
        finally:
            with self._lock:
                self._proc = None
