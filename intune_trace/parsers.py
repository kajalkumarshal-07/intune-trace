"""Parsers: Intune agent text logs and Windows event-log JSON exports."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Iterable, Optional

from .models import LogRecord, normalize_level

# --- timestamps ---------------------------------------------------------------

_TS_PATTERNS = [
    # 2025-06-01 12:33:44.123 PM   /   2025-06-01 12:33:44,123
    re.compile(r"(?P<ts>\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}[.,]\d{1,7}(?:\s?[AP]M)?)"),
    # 2025-06-01T12:33:44.1234567Z
    re.compile(r"(?P<ts>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,7})?Z?)"),
    # 2025-06-01 12:33:44
    re.compile(r"(?P<ts>\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2})"),
    # 06/01/2025 12:33:44 PM
    re.compile(r"(?P<ts>\d{1,2}/\d{1,2}/\d{4}\s+\d{1,2}:\d{2}:\d{2}(?:\s?[AP]M)?)"),
    # 06/01/2025 12:33
    re.compile(r"(?P<ts>\d{1,2}/\d{1,2}/\d{4}\s+\d{1,2}:\d{2})"),
]

_LEVEL_TOKEN = re.compile(
    r"\[(?P<lvl>critical|fatal|error|err|warning|warn|notice|info|information|debug|trace|verbose)\]",
    re.I,
)
_LEVEL_WORD = re.compile(
    r"(?:^|[\s\-\|:])(?P<lvl>Critical|Fatal|Error|Warning|Warn|Info|Information|Debug|Trace|Verbose)(?:$|[\s\-\|:])",
)

_LEVEL_MAP = {
    "critical": "CRITICAL", "fatal": "CRITICAL", "error": "ERROR", "err": "ERROR",
    "warning": "WARNING", "warn": "WARNING", "notice": "NOTICE",
    "info": "INFO", "information": "INFO", "debug": "DEBUG",
    "trace": "DEBUG", "verbose": "DEBUG",
}


def parse_timestamp(text: str) -> Optional[datetime]:
    if not text:
        return None
    text = text.strip().rstrip(",")
    for pat in _TS_PATTERNS:
        m = pat.search(text)
        if not m:
            continue
        raw = m.group("ts").replace(",", ".")
        candidates = [raw, raw.replace(" ", "T")]
        if raw.endswith("Z"):
            candidates.append(raw[:-1])
        for cand in candidates:
            for fmt in ("%Y-%m-%dT%H:%M:%S.%f %p", "%Y-%m-%dT%H:%M:%S.%p",
                        "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S.%f %p",
                        "%Y-%m-%d %H:%M:%S %p", "%Y-%m-%d %H:%M:%S",
                        "%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y %H:%M:%S",
                        "%m/%d/%Y %H:%M", "%Y-%m-%dT%H:%M:%SZ"):
                try:
                    dt = datetime.strptime(cand, fmt)
                    return dt
                except ValueError:
                    continue
    return None


def _level_from_text(msg: str, default: str = "INFO") -> str:
    m = _LEVEL_TOKEN.search(msg)
    if m:
        return _LEVEL_MAP.get(m.group("lvl").lower(), default)
    m = _LEVEL_WORD.search(msg)
    if m:
        return _LEVEL_MAP.get(m.group("lvl").lower(), default)
    if re.search(r"\b(0x[0-9a-fA-F]{8}|access is denied|exception|stack trace)\b", msg):
        return "ERROR"
    return default


# --- text log parsing ---------------------------------------------------------

_CONTINUATION = re.compile(r"^\s{2,}\S")


def parse_text_line(line: str, source: str, origin: str = "file") -> Optional[LogRecord]:
    """Tolerant parser for IME / Win32App / generic agent text logs."""
    line = line.rstrip("\r\n")
    if not line.strip():
        return None

    ts = None
    rest = line
    m_ts = None
    for pat in _TS_PATTERNS:
        m_ts = pat.search(line)
        if m_ts:
            break
    if m_ts:
        ts = parse_timestamp(m_ts.group("ts"))
        if ts:
            rest = (line[:m_ts.start()] + line[m_ts.end():]).strip(" -\t|,:")

    level = _level_from_text(line)

    # component / tag sniffing: "[AppProvider] msg" or "AppProvider: msg"
    provider = ""
    m_prov = re.match(r"^\[([A-Za-z0-9_ .\-]{3,60})\]\s*[:\-]?\s*(.*)$", rest)
    if m_prov:
        provider, rest = m_prov.group(1).strip(), m_prov.group(2)
    else:
        m_prov = re.match(r"^([A-Za-z][A-Za-z0-9_ .]{2,50}):\s+(.*)$", rest)
        if m_prov:
            provider, rest = m_prov.group(1).strip(), m_prov.group(2)

    message = rest.strip() or line.strip()
    if not message:
        return None
    return LogRecord(
        timestamp=ts, source=source, level=level, message=message,
        raw=line, provider=provider, origin=origin,
    )


def parse_text_blob(text: str, source: str) -> list[LogRecord]:
    records: list[LogRecord] = []
    last: Optional[LogRecord] = None
    for line in text.splitlines():
        rec = parse_text_line(line, source)
        if rec is None:
            continue
        if rec.timestamp is None and last is not None and _CONTINUATION.match(line):
            # multi-line stack trace / continuation
            last.message = f"{last.message}\n{rec.message}"
            last.raw = f"{last.raw}\n{rec.raw}"
            continue
        records.append(rec)
        last = rec
    return records


# --- Windows event log JSON ---------------------------------------------------

def _ps_datetime_to_py(value: str) -> Optional[datetime]:
    """Parse ISO dates produced by PowerShell .ToString('o')."""
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt.astimezone().replace(tzinfo=None) if dt.tzinfo else dt
    except ValueError:
        return parse_timestamp(value)


def parse_event_json(payload: str) -> tuple[list[LogRecord], dict[str, str]]:
    """Parse ConvertTo-Json output from the event-log collector.

    Returns (records, {channel: error_message}).
    """
    records: list[LogRecord] = []
    errors: dict[str, str] = {}
    try:
        data = json.loads(payload)
    except ValueError:
        return records, {"?": f"invalid JSON from event log query ({len(payload)} bytes)"}
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return records, {"?": "unexpected event log payload"}

    for item in data:
        if not isinstance(item, dict):
            continue
        channel = item.get("log", "")
        if "error" in item:
            errors[channel] = str(item["error"])
            continue
        msg = item.get("msg") or ""
        level = normalize_level(item.get("level"))
        if level == "INFO" and re.search(r"\b(fail(ed|ure)?|error|denied|unable|cannot)\b", msg, re.I):
            level = "ERROR"
        records.append(LogRecord(
            timestamp=_ps_datetime_to_py(item.get("time", "")),
            source=channel,
            level=level,
            message=msg.strip() or "(no message)",
            raw=msg,
            provider=item.get("provider", ""),
            event_id=int(item["id"]) if item.get("id") is not None else None,
            origin="event",
        ))
    return records, errors
