"""Unit tests for the correlation engine (no GUI required)."""
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from intune_trace.config import AppConfig
from intune_trace.engine import analyze, detect_change, detect_changes
from intune_trace.models import LogRecord

NOW = datetime.now()
failures = []


def check(name: str, cond: bool, extra: str = "") -> None:
    print(f"{'PASS' if cond else 'FAIL'}  {name}{(' :: ' + extra) if extra else ''}")
    if not cond:
        failures.append(name)


def rec(minute_offset: float, level: str, message: str, source: str = "IME.log",
        origin: str = "file", provider: str = "", eid=None) -> LogRecord:
    return LogRecord(timestamp=NOW + timedelta(minutes=minute_offset), source=source,
                     level=level, message=message, provider=provider,
                     event_id=eid, origin=origin)


# --- change detection -------------------------------------------------------
ch = detect_change(rec(0, "INFO",
    "MDM PolicyManager: Dedicated notification (WNF): (0xA3801065) published "
    "for Policy: (Defender/EnableNetworkProtection) in Area (EnableNetworkProtection).",
    origin="event", provider="Microsoft-Windows-DeviceManagement-Enterprise-Diagnostics-Provider/Operational",
    eid=800))
check("policy name extracted", ch is not None and "EnableNetworkProtection" in ch.title,
      ch.title if ch else "None")

ch = detect_change(rec(0, "INFO", "AppProvider: Win32 app 'Company Portal' install completed successfully."))
check("app deploy detected", ch is not None and ch.kind == "app_deploy"
      and ch.outcome == "success", f"{ch.kind if ch else None}/{ch.outcome if ch else None}")

ch = detect_change(rec(0, "ERROR", "Syncml: sync session failed with error 0x80072f8f."))
check("sync failure", ch is not None and ch.kind == "policy_sync" and ch.outcome == "failure",
      f"{ch.kind if ch else None}/{ch.outcome if ch else None}")

ch = detect_change(rec(0, "WARNING",
    "MDM Declared Configuration: Function (DeletePerEnrollmentScenario:GetAllRequestsPerEnrollment "
    "failed) operation failed with (The system cannot find the file specified.)",
    origin="event", provider="DeviceManagement-Enterprise-Diagnostics-Provider/Operational", eid=2545))
check("declared-config failure", ch is not None and ch.kind == "policy_apply"
      and ch.outcome == "failure", f"{ch.kind if ch else None}/{ch.outcome if ch else None}")

ch = detect_change(rec(0, "INFO", "Notification (WNF): (0xA3801065, 0x13920028) published for "
                                  "Policy: (DataProtection) in Area (EDPEnforcementLevel).",
                       origin="event", eid=829,
                       provider="DeviceManagement-Enterprise-Diagnostics-Provider/Operational"))
check("0x WNF value is not a failure", ch is not None and ch.outcome != "failure",
      ch.outcome if ch else "None")

check("plain text is not a change", detect_change(rec(0, "INFO", "Helper started, Command Line: /ArmElevate")) is None)

# --- correlation ------------------------------------------------------------
records = [
    rec(-30, "INFO", "Scheduled sync started."),
    rec(-2, "INFO", "MDM PolicyManager: published for Policy: (Defender/RealTimeProtection) "
                    "in Area (Enable).", origin="event", eid=800,
        provider="DeviceManagement-Enterprise-Diagnostics-Provider/Operational"),
    rec(-1.5, "INFO", "AppProvider: Installing Win32 app 'Contoso Agent'…"),
    rec(0, "ERROR", "AppProvider: Installation of Contoso Agent failed with 0x80070643."),
    rec(0.5, "ERROR", "AppProvider: Rollback initiated for Contoso Agent."),
    rec(1, "ERROR", "Agent: cannot start service ContosoAgent."),
    rec(2, "CRITICAL", "Agent: service ContosoAgent terminated unexpectedly."),
    rec(90, "ERROR", "Unrelated background failure."),
]
cfg = AppConfig()
analysis = analyze(records, [], cfg)

check("incidents detected", len(analysis.incidents) >= 1, str(len(analysis.incidents)))
if analysis.incidents:
    top = analysis.incidents[0]
    check("incident severity", top.severity in ("ERROR", "CRITICAL"), top.severity)
    check("cluster grouped", top.error_count == 4, str(top.error_count))
    check("cause correlated", len(top.causes) > 0,
          ", ".join(f"{c.title}={s:.2f}" for c, s in top.causes))
    if top.causes:
        best_kind = top.causes[0][0].kind
        check("best cause is the deployment", best_kind in ("app_deploy", "policy_apply"),
              best_kind)
        check("confidence is meaningful", 0.3 <= top.causes[0][1] <= 1.0,
              f"{top.causes[0][1]:.2f}")
    check("isolated error forms its own incident", len(analysis.incidents) >= 2,
          str(len(analysis.incidents)))

check("health computed", 0 <= analysis.health_score <= 100 and analysis.health_status,
      f"{analysis.health_score} {analysis.health_status}")
check("errors counted", analysis.errors_24h >= 4, str(analysis.errors_24h))

# --- health: clean device ---------------------------------------------------
clean = [rec(-10, "INFO", "Sync completed successfully."),
         rec(-9, "INFO", "Everything is fine.")]
clean_analysis = analyze(clean, [], cfg)
check("clean device healthy", clean_analysis.health_score >= 90,
      str(clean_analysis.health_score))
check("clean device no incidents", not clean_analysis.incidents)
check("clean device last sync ok", clean_analysis.last_sync_ok is True)

# --- regression: error records are symptoms, not "new changes" ---------------
check("failed install is not a change",
      detect_change(rec(0, "ERROR",
          "AppProvider: Failed to install Win32 app 'Company Portal' (0x80070643).")) is None)
check("failed CSP apply is not a change",
      detect_change(rec(0, "ERROR",
          "CSP: (Defender/AllowRealtimeMonitoring) apply failed, error 0x80070005.")) is None,
      )

scenario = [
    rec(-30, "INFO", "MDM PolicyManager: Sync completed successfully."),
    rec(-2, "INFO", "MDM PolicyManager: Set policy int, Policy: (RealTimeProtection) "
                    "Area: (RealTimeProtection) Enabled: (1).", origin="event", eid=813,
        source="Microsoft-Windows-DeviceManagement-Enterprise-Diagnostics-Provider/Operational",
        provider="Microsoft-Windows-DeviceManagement-Enterprise-Diagnostics-Provider/Operational"),
    rec(0, "ERROR", "AppProvider: Win32 app Company Portal detection failed, error 0x87D1041C."),
    rec(1, "ERROR", "AppProvider: Failed to install Win32 app 'Company Portal' (0x80070643)."),
    rec(2, "ERROR", "CSP: (Defender/AllowRealtimeMonitoring) apply failed, error 0x80070005."),
    rec(3, "ERROR", "Syncml: policy processing failed for RealTimeProtection."),
    rec(4, "CRITICAL", "IME: Script execution failed for remediation script (exit code 1)."),
]
sa = analyze(scenario, [], cfg)
check("policy scenario produces a single incident", len(sa.incidents) == 1,
      str(len(sa.incidents)))
check("policy scenario change kinds", [c.kind for c in sa.changes] ==
      ["policy_sync", "policy_apply", "policy_sync"],
      ", ".join(f"{c.title}/{c.kind}/{c.outcome}" for c in sa.changes))
if sa.incidents:
    inc = sa.incidents[0]
    check("policy scenario incident named after the change",
          "RealTimeProtection" in inc.title, inc.title)
    check("policy scenario cause is the policy, not an error",
          inc.causes and inc.causes[0][0].kind == "policy_apply"
          and not inc.causes[0][0].from_error,
          f"{inc.causes[0][0].title} ({inc.causes[0][0].outcome})" if inc.causes else "none")
    check("policy scenario high confidence",
          inc.causes and inc.causes[0][1] >= 0.9,
          f"{inc.causes[0][1]:.2f}" if inc.causes else "-")
    check("no error-derived change is cited as cause",
          all(not c.from_error for c, _ in inc.causes))
check("policy scenario last sync reflects the failing sync", sa.last_sync_ok is False)
check("policy scenario first sync was successful", sa.changes[0].outcome == "success")

print()
print("FAILURES:", failures if failures else "none")
sys.exit(1 if failures else 0)
