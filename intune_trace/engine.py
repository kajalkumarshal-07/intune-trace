"""Analysis engine: change detection, incident correlation, health scoring."""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Iterable, Optional

from .config import AppConfig
from .models import (Analysis, ChangeEvent, Incident, LogRecord, SourceStatus,
                     LEVEL_ORDER)

# --------------------------------------------------------------------------- #
#  Change detection (what was deployed / applied / synced on this device)
# --------------------------------------------------------------------------- #

CHANGE_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("app_deploy", re.compile(
        r"\b(win32\s*app|app\s*(install(ing|ation)?|deployment|detector|detection)|"
        r"install(ing|ation)?\s+of\s+app|application\s+deployment|appprovider|"
        r"install\s+command|uninstall\s+command|detection\s+rule|supersedence|"
        r"EnterpriseModernAppManagement|App\s*Installer|MSIX)\b", re.I)),
    ("script", re.compile(
        r"\b(powershell\s*script|script\s*(execution|execut|run|running|policy)|"
        r"remediation\s*script|proactive\s*remediation|health\s+script|"
        r"collect\s+diagnostics\s+script)\b", re.I)),
    ("policy_sync", re.compile(
        r"\b(sync(hroniz(ing|ation|e)?|ml|ing)?|periodic\s*sync|sync\s*schedule|"
        r"schedule\s*(a\s*)?sync|token\s*update|schedule\s+event)\b.{0,60}\b"
        r"(complet|success|finish|initiat|start|request|response|fail|error|timeout|schedul|receiv)", re.I)),
    ("policy_apply", re.compile(
        r"(MDM\s+PolicyManager|MDM\s*Declared\s*Configuration|MDM\s*Enterprise\s*ModernApp|"
        r"published\s+for\s+Policy:)|"
        r"\b(csp|policy|policies|configuration\s*profile|settings\s*catalog|"
        r"device\s+configuration|configuration\s+polic)\w*\b.{0,80}\b"
        r"(appl(y|ied|ication)|process(ing|ed)?|set|configur|update(d|s)?|enforc|writ(e|ten))", re.I)),
    ("enrollment", re.compile(
        r"\b(enroll(ing|ment|ed)?|device\s+registration|autopilot\s*(enroll|profile|hash)|"
        r"mdm\s+enrollment|work\s+account\s+enroll|EnterpriseEnrollment)\b", re.I)),
    ("compliance", re.compile(
        r"\b(compliance\s*polic|non[-\s]?compliant|device\s+compliance|"
        r"mark\s+device\s+non[-\s]?compliant)\b", re.I)),
    ("restart", re.compile(
        r"\b(restart\s*(device|required|initiated|schedule)|reboot\s+(required|initiated|device))\b", re.I)),
]

# Windows event IDs that represent a change (even when the text is terse).
EVENT_ID_KINDS: dict[int, str] = {
    800: "policy_apply", 801: "policy_apply", 802: "policy_apply",
    813: "policy_apply", 829: "policy_apply", 833: "policy_apply",
    839: "policy_apply", 844: "policy_apply", 1700: "policy_apply",
    1708: "policy_apply", 2545: "policy_apply", 2546: "policy_apply",
}

CHANGE_LABELS = {
    "app_deploy": "App deployment",
    "script": "Script execution",
    "policy_apply": "Policy applied",
    "policy_sync": "Policy sync",
    "enrollment": "Enrollment",
    "compliance": "Compliance change",
    "restart": "Device restart",
}

# how strongly each change kind explains a following failure (0..1)
CHANGE_WEIGHT = {
    "policy_apply": 1.00,
    "app_deploy": 1.00,
    "script": 0.90,
    "policy_sync": 0.70,
    "enrollment": 0.60,
    "compliance": 0.50,
    "restart": 0.40,
}

FAIL_RE = re.compile(
    r"\b(fail(ed|ing|ure)?|error(s)?|denied|reject(ed)?|timeout|timed\s*out|"
    r"unable\s+to|cannot|could\s+not|not\s+found|not\s+applicable|abort(ed)?)\b"
    r"|(?:(?:error|status|code|hr|result|exception|returned|win32)\W{0,12})0x[0-9a-fA-F]{8}",
    re.I)
OK_RE = re.compile(r"\b(success(ful(ly)?)?|complet(ed|ion)|installed|applied|succeeded|passed)\b", re.I)


def _short_name(text: str) -> str:
    text = text.strip().strip("(")
    text = text.split("/")[-1]
    return text[:42]


def detect_change(rec: LogRecord) -> Optional[ChangeEvent]:
    text = rec.message
    kind: Optional[str] = None
    for rule_kind, pat in CHANGE_RULES:
        if pat.search(text):
            kind = rule_kind
            break

    if kind is None and rec.origin == "event" and LEVEL_ORDER.get(rec.level, 1) <= LEVEL_ORDER["WARNING"]:
        # fall back to event-id / channel context for terse MDM events
        if rec.event_id is not None and rec.event_id in EVENT_ID_KINDS:
            kind = EVENT_ID_KINDS[rec.event_id]
        else:
            low = rec.source.lower()
            if low.endswith("/sync"):
                kind = "policy_sync"
            elif "enrollment" in low or "autopilot" in low:
                kind = "enrollment"
    if kind is None:
        return None

    # ERROR/CRITICAL records are symptoms, not triggers: a failed install or a
    # rejected policy apply must never be cited as the *cause* of the errors it
    # itself is part of. Only sync failures stay as changes (for "last sync"
    # health tracking) and are marked `from_error` so correlation skips them.
    is_error = LEVEL_ORDER.get(rec.level, 1) >= LEVEL_ORDER["ERROR"]
    if is_error and kind != "policy_sync":
        return None

    if FAIL_RE.search(text):
        outcome = "failure"
    elif OK_RE.search(text):
        outcome = "success"
    else:
        outcome = "unknown"

    ts = rec.timestamp or datetime.now()
    snippet = text.strip().replace("\n", " ")
    if len(snippet) > 220:
        snippet = snippet[:220] + "…"

    title = CHANGE_LABELS[kind]
    if kind == "policy_apply":
        m_policy = re.search(r"Policy:\s*\(([^)]{1,80})", text)
        m_area = re.search(r"Area\s*\(([^)]{1,80})", text)
        name = _short_name(m_policy.group(1)) if m_policy else ""
        if not name or re.fullmatch(r"[0-9a-fA-F-]{30,}", name):
            name = _short_name(m_area.group(1)) if m_area else name
        if name and not re.fullmatch(r"[0-9a-fA-F-]{30,}", name):
            title = f"Policy · {name}"
    elif kind == "app_deploy":
        # only trust an explicit quoted app name – avoids garbage like "Failed to"
        m_app = re.search(
            r"(?:win32\s+app|application|app)\s*[:']?\s*['\"]([^'\"]{2,60})['\"]", text, re.I)
        if m_app:
            title = f"App deployment · {_short_name(m_app.group(1))}"

    return ChangeEvent(
        timestamp=ts, kind=kind, title=title,
        detail=snippet, outcome=outcome, source=rec.source, from_error=is_error,
    )


def detect_changes(records: Iterable[LogRecord]) -> list[ChangeEvent]:
    changes: list[ChangeEvent] = []
    for rec in records:
        ch = detect_change(rec)
        if ch is not None:
            changes.append(ch)
    changes.sort(key=lambda c: c.timestamp)
    return changes


# --------------------------------------------------------------------------- #
#  Incident correlation
# --------------------------------------------------------------------------- #

def _dominant(texts: list[str]) -> str:
    best_kind, best_hits = "", 0
    for kind, pat in CHANGE_RULES:
        hits = sum(1 for t in texts if pat.search(t))
        if hits > best_hits:
            best_kind, best_hits = kind, hits
    return best_kind


def cluster_incidents(records: list[LogRecord], changes: list[ChangeEvent],
                      cfg: AppConfig) -> list[Incident]:
    now = datetime.now()
    errors = [r for r in records
              if r.timestamp and LEVEL_ORDER.get(r.level, 1) >= LEVEL_ORDER["ERROR"]]
    errors.sort(key=lambda r: r.timestamp)

    gap = timedelta(minutes=max(1, cfg.incident_gap_minutes))
    window = timedelta(minutes=max(1, cfg.correlation_window_minutes))
    clusters: list[list[LogRecord]] = []
    for rec in errors:
        if not clusters or (rec.timestamp - clusters[-1][-1].timestamp) > gap:
            clusters.append([rec])
        else:
            clusters[-1].append(rec)

    incidents: list[Incident] = []
    for idx, cluster in enumerate(clusters, start=1):
        start, end = cluster[0].timestamp, cluster[-1].timestamp
        n_crit = sum(1 for r in cluster if r.level == "CRITICAL")
        sources = sorted({(r.provider or r.source).split("\\")[-1] for r in cluster})[:6]
        dominant = _dominant([r.message for r in cluster])

        if n_crit or len(cluster) >= 10:
            severity = "CRITICAL"
        elif len(cluster) >= 3:
            severity = "ERROR"
        else:
            severity = "WARNING"

        # correlate to preceding changes
        causes: list[tuple[ChangeEvent, float]] = []
        for ch in changes:
            # a change derived from an error record can never be the cause of the
            # cluster it starts – it must lie strictly before the first error
            upper = start - timedelta(microseconds=1) if ch.from_error else start
            if not (start - window) <= ch.timestamp <= upper:
                continue
            age = (start - ch.timestamp).total_seconds()
            if age < 0:
                age = 0
            recency = 1.0 - (age / window.total_seconds())
            score = max(0.0, recency) * CHANGE_WEIGHT.get(ch.kind, 0.5)
            if ch.is_failure:
                score = min(1.0, score + 0.15)
            if score >= 0.15:
                causes.append((ch, round(score, 3)))
        causes.sort(key=lambda pair: -pair[1])
        causes = causes[:3]

        n_err = len(cluster)
        noun = "error" if n_err == 1 else "errors"
        if causes:
            top = causes[0]
            title = f"{n_err} {noun} after {top[0].title}"
        elif dominant:
            title = f"{n_err} {noun} after {CHANGE_LABELS[dominant].lower()} activity"
        else:
            title = f"{n_err} {noun} from {sources[0] if sources else 'device'}"

        first_msg = cluster[0].message.strip().replace("\n", " ")
        if len(first_msg) > 160:
            first_msg = first_msg[:160] + "…"
        summary = (f"{len(cluster)} error(s) between "
                   f"{start:%H:%M:%S} and {end:%H:%M:%S} · sources: "
                   f"{', '.join(sources) or 'n/a'}\nFirst: {first_msg}")
        if causes:
            top = causes[0]
            summary += (f"\nLikely trigger: {top[0].title} at {top[0].timestamp:%H:%M:%S} "
                        f"({int(top[1] * 100)}% confidence)")

        incidents.append(Incident(
            id=f"INC-{start:%Y%m%d}-{idx:03d}",
            start=start, end=end, severity=severity, title=title,
            summary=summary, error_count=len(cluster), sources=sources,
            causes=causes, records=cluster,
        ))

    # keep only recent, most severe first
    cutoff = now - timedelta(hours=max(cfg.default_range_hours, 24))
    incidents = [i for i in incidents if i.end >= cutoff]
    incidents.sort(key=lambda i: (-LEVEL_ORDER.get(i.severity, 0), -i.start.timestamp()))
    return incidents


# --------------------------------------------------------------------------- #
#  Health scoring
# --------------------------------------------------------------------------- #

def _health(records: list[LogRecord], changes: list[ChangeEvent], cfg: AppConfig) -> dict:
    now = datetime.now()
    day_ago = now - timedelta(hours=24)
    recent = [r for r in records if r.timestamp and r.timestamp >= day_ago]

    errors = sum(1 for r in recent if LEVEL_ORDER.get(r.level, 1) >= LEVEL_ORDER["ERROR"])
    warnings = sum(1 for r in recent if r.level == "WARNING")
    criticals = sum(1 for r in recent if r.level == "CRITICAL")

    syncs = [c for c in changes if c.kind == "policy_sync"]
    last_sync = syncs[-1].timestamp if syncs else None
    last_sync_ok = (not syncs[-1].is_failure) if syncs else None

    failed_installs = sum(1 for c in changes
                          if c.kind == "app_deploy" and c.is_failure
                          and c.timestamp >= day_ago)

    score = 100
    score -= min(40, errors * 2)
    score -= min(20, criticals * 5)
    score -= min(15, failed_installs * 3)
    if last_sync_ok is False:
        score -= 15
    if last_sync is None or (now - last_sync) > timedelta(hours=6):
        score -= 10
    score = max(0, min(100, score))

    status = "Healthy" if score >= 80 else ("Degraded" if score >= 55 else "Critical")
    return dict(score=score, status=status, errors=errors, warnings=warnings,
                last_sync=last_sync, last_sync_ok=last_sync_ok,
                failed_installs=failed_installs)


def analyze(records: list[LogRecord], sources: list[SourceStatus], cfg: AppConfig) -> Analysis:
    """Produce a full analysis snapshot (called from a worker thread)."""
    records = [r for r in records if r.timestamp] or records
    changes = detect_changes(records)
    incidents = cluster_incidents(records, changes, cfg)
    health = _health(records, changes, cfg)
    return Analysis(
        health_score=health["score"],
        health_status=health["status"],
        records_total=len(records),
        errors_24h=health["errors"],
        warnings_24h=health["warnings"],
        last_sync=health["last_sync"],
        last_sync_ok=health["last_sync_ok"],
        failed_installs=health["failed_installs"],
        changes=changes,
        incidents=incidents,
        sources=list(sources),
    )
