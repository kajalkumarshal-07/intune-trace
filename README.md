# IntuneTrace

**A smart desktop GUI for tracing Intune / MDM endpoint logs on Windows and answering the
one question every admin asks when a device breaks:**

> *"Did this happen because of a new Intune policy or deployment?"*

IntuneTrace tails the local Intune agent logs and the Windows MDM/Intune event channels,
builds a live timeline, auto-detects **incidents** (clusters of errors) and correlates each
one with the **policy / app / script change that preceded it**, with a confidence score.

Built with **Python + PySide6 (Qt)** — no Graph API, no app registration, no agent to install.
It reads only what is already on the device.

> **Created by Kajal Kumar Shal**

---

## Quick start

```powershell
cd C:\Users\SAM\intune-trace
pip install -r requirements.txt     # only PySide6
python run.py                       # or double-click Start-IntuneTrace.bat
```

---

## What you get

| Page | Purpose |
|------|---------|
| **Dashboard** | Health score (0–100), errors/warnings in the last 24 h, last policy sync status, failed installs, live status of every log source, recent changes and recent incidents. |
| **Live logs** | Streaming table of every record from every source. Filter by level chips (Debug → Critical), source, free-text search. Pause, follow-tail, clear, export to CSV. |
| **Timeline** | Visual strip of the selected range — blue = change, red dot = failed change, red tick = error — plus a merged list of changes and errors with a full detail pane. |
| **Incidents** | Auto-clustered error groups with **suspected causes**: the correlated change, its timestamp and a confidence bar, plus the contributing log records, copy/export for escalation. |
| **Diagnostics** | One-click device checks: `dsregcmd /status`, MDM diagnostics export, Intune connectivity, recent MDM errors, pending reboot, Defender state, and a **full diagnostic bundle** (agent logs + event logs + registration + policy result) for Microsoft support. |

Toolbar: **Range** (1 h / 6 h / 24 h / 7 d / All time), **Open logs folder…** (load exports
from another device), **Refresh** (restart collectors).

---

## Issue catalogue — what IntuneTrace can find and show

Everything below is derived from **local** endpoint evidence: Intune Management Extension
(IME) logs, the MDM/Intune diagnostic event channels and supporting Windows event logs.
Detected problems become **incidents** (time-clustered ERROR/CRITICAL groups) and, where a
change preceded them, get a **suspected cause with a confidence %**.

### 1. Policies, configuration profiles & settings catalog

| Issue it finds | Evidence it looks for | What you see |
|---|---|---|
| New policy / configuration profile applied or changed | `MDM PolicyManager: … published for Policy: (X)`, `Set policy int, Policy: (X)`, `published for Policy:`; or text with *policy / configuration profile / settings catalog / device configuration* + apply/process/configure/update/enforce verbs | `Policy · <name>` change in **Dashboard → Recent changes**, blue ◆ on **Timeline**, and as a **cause card** on the incident that follows (e.g. `97% · Policy · RealTimeProtection`) |
| CSP apply failure, access denied, rejected setting | `CSP: (…) apply failed`, `error 0x8007…`, `denied`, `failed` around a policy/CSP area | ERROR record in the incident's contributing records; lowers the health score |
| Policy processing / SyncML failure | `Syncml: policy processing failed`, SyncML / sync-session failure wording, `/Sync` channel events | Incident record; **Last policy sync ✗** on the dashboard; the failing sync is also a change on the Timeline |
| Declared Configuration failure | MDM Operational events **2545 / 2546** (`MDM Declared Configuration … failed`) | Failed `policy_apply` change (Recent changes / Timeline); as a failed change it adds +15% when cited as a cause; ERROR-level ones also appear in the incident |
| Compliance policy / non-compliance | `compliance policy`, `non-compliant`, `mark device non-compliant` | `Compliance change` on the Timeline / recent changes; nearby errors cluster into an incident |
| Policy-driven restart requirement | `restart required / initiated / scheduled`, `reboot required / initiated` | `Device restart` change on the Timeline (low-weight cause, 0.40) |

### 2. App deployments — Win32 apps, MSIX / App Installer, Enterprise Modern App

| Issue it finds | Evidence it looks for | What you see |
|---|---|---|
| App install success / failure | `Win32 app`, `app install(ation)`, `application deployment`, `AppProvider`, `EnterpriseModernAppManagement`, `App Installer`, `MSIX` | `App deployment · "App Name"` change (name taken from quoted names in the log); **FAILED INSTALLS** card counts failed deployments in the last 24 h |
| Detection rule failure | `detection rule`, `… detection failed`, e.g. `Win32 app Company Portal detection failed, error 0x87D1041C` | ERROR record in the incident (hex code stays visible in record detail) |
| Install / uninstall command failure | `install command`, `uninstall command`, `Failed to install Win32 app '…' (0x…)` | ERROR record; `FAILED INSTALLS` +1; health −3 per failure |
| Supersedence / upgrade problems | `supersedence` | `App deployment` change on the Timeline; surrounding errors form an incident |
| AppX / MSIX deployment errors | `Microsoft-Windows-AppXDeployment-Server/Operational` channel, `AppXDeployment` messages | ERROR records cluster into incidents; live-logs filterable by that source |
| App deployment broken by a policy | Any of the above appearing after a `Policy · …` change | Incident titled after the leading cause, e.g. *"8 errors after Policy · RealTimeProtection"* with both cause cards (policy 97%, app deployment 95%) |

### 3. Scripts & remediations

| Issue it finds | Evidence it looks for | What you see |
|---|---|---|
| PowerShell script failed / exited non-zero | `PowerShell script`, `script execution/run`, failure words, `exit code` | ERROR record in incident; script failure counts toward health |
| Remediation / proactive remediation failure | `remediation script`, `proactive remediation`, `health script` | `Script execution` change on Timeline; `97%`-style cause card when it precedes the error cluster |
| Collect-diagnostics script failure | `collect diagnostics script` | Same as above (script change) |

### 4. Sync, enrollment, Autopilot & registration

| Issue it finds | Evidence it looks for | What you see |
|---|---|---|
| Sync success / failure / timeout | `sync completed / success / failed / timeout`, `periodic sync`, `sync schedule`, `schedule … sync`, `token update`, `/Sync` channel | `Policy sync` change (green/red on Timeline); **Last policy sync** line on Dashboard (`✓` / `✗` / time & age); health −15 when last sync failed, −10 when no sync for 6 h |
| Enrollment / registration failure | `enroll(ed/ment/ing)`, `device registration`, `work account enroll`, `MDM enrollment`, `/Enrollment` channel events | `Enrollment` change on Timeline; errors cluster into incidents; failure of enrollment change adds +15% as cause |
| Autopilot issues | `autopilot enroll / profile / hash`, `/Autopilot` channel events | `Enrollment` change + related ERROR records in incident |
| Registration / MDM state (on demand) | **Diagnostics → Device registration & MDM state** (`dsregcmd /status`, MDM `InstalledApplications` registry) | Text output of join state, MDM URL, enrollment state |
| MDM diagnostics (on demand) | **Diagnostics → MDM diagnostics export** (`MdmDiagnosticsTool -area DeviceEnrollment -area DeviceProvisioning -area Autopilot`) | Zip in `%TEMP%\IntuneTrace_mdm` + file listing |

### 5. Device restart & pending reboot

| Issue it finds | Evidence it looks for | What you see |
|---|---|---|
| Restart initiated / required by a deployment | `restart device / required / initiated / scheduled`, `reboot required / initiated` | `Device restart` change on Timeline |
| Pending reboot blocking policy or installs (on demand) | **Diagnostics → Windows Update / reboot pending**: `CBS\…\RebootPending`, `WindowsUpdate\Auto Update\RebootRequired`, `PendingFileRenameOperations`, last 5 hotfixes | PENDING REBOOT line + recent updates list |

### 6. Defender, antivirus & security posture

| Issue it finds | Evidence it looks for | What you see |
|---|---|---|
| Defender operational errors | `Microsoft-Windows-Windows Defender/Operational` channel ERROR/WARNING records | Live logs (filterable by channel) + incident records when ERROR/CRITICAL |
| Defender / AV state blocking deployments (on demand) | **Diagnostics → Defender / AV status**: `Get-MpComputerStatus` (AM service, antivirus, real-time protection, signature age/last update, quick-scan age), `Get-MpThreatDetection` (last 5) | Full status output in the diagnostics pane |
| Policy changing Defender settings | `Policy: (Defender/…)` events, CSP names like `AllowRealtimeMonitoring` | `Policy · Defender/…` change + correlated failures |

### 7. Existing device state checks (Diagnostics page, on demand)

| Check | What it finds |
|---|---|
| **Intune agent & sync tasks** | IME / `dmwappushservice` service state, Intune/MDM scheduled tasks (missing or disabled ones), agent file versions |
| **Intune service connectivity** | HTTPS reachability of `manage.microsoft.com`, `graph.microsoft.com`, `login.microsoftonline.com`, `enrollment.manage.microsoft.com` with status/exception per endpoint |
| **Recent MDM errors (7 days)** | Last 150 warning-or-worse events (critical / error / warning) from the MDM Admin + Operational channels, filtered to the last 7 days (Event ID, level, time, full text) |
| **Collect full diagnostic bundle** | One folder: all IME logs, `dsregcmd /status`, `gpresult`, MDM diagnostics, 7-day exports of MDM Admin/Operational/Sync/Enrollment + System + Application with `wevtutil`, `systeminfo`, service states — ready to attach to a support case |

### 8. Windows platform symptoms (any ERROR/CRITICAL from any collected source)

Every error record from every source is clustered — even when it has nothing to do with
Intune — so the device's overall health is honest. Typical examples seen on real machines:
`Application Error`, `.NET Runtime`, `Windows Error Reporting`, `MsiInstaller`,
`RestartManager`, `Microsoft-Windows-WinREAgent`, `BTHUSB`, service crashes in `System`,
TaskScheduler / BITS / PowerShell / AppXDeployment failures, plus anything in
`C:\Windows\Temp\*.log` or a folder you opened.

- **With a preceding change** → incident titled after the leading cause, e.g.
  *"5 errors after App deployment · Contoso Agent"*, cause cards with confidence bars.
- **Without any matching change** → incident still shown, with the note *"No correlated
  change found…"* so you know it's an unrelated/background fault.
- **Warnings** (WARNING level) are counted in the dashboard's 24 h warnings card and are
  searchable/filterable in Live logs; they do not form incidents.

### 9. Failure & success vocabulary (how outcomes are decided)

| Classified as | Recognised tokens / patterns |
|---|---|
| Failure (`outcome = failure`, +15% cause bonus) | `fail(ed/ing/ure)`, `error(s)`, `denied`, `reject(ed)`, `timeout`, `timed out`, `unable to`, `cannot`, `could not`, `not found`, `not applicable`, `aborted`, and `0x…` hex codes when preceded by error/status/code/hr/result/exception/returned/win32 |
| Success (`outcome = success`) | `success(ful/fully)`, `complet(ed/ion)`, `installed`, `applied`, `succeeded`, `passed` |
| Unknown | neither — change still shown on the Timeline, just unlabelled |

### 10. Health score — what lowers it

| Deduction | Amount |
|---|---|
| ERROR records in last 24 h | −2 each, cap −40 |
| CRITICAL records in last 24 h | −5 each, cap −20 |
| Failed app deployments in last 24 h | −3 each, cap −15 |
| Last policy sync failed | −15 |
| No policy sync in the last 6 h (or none found) | −10 |

`Healthy` ≥ 80 → `Degraded` ≥ 55 → `Critical` < 55.

### Where each finding appears

| Surface | Shows |
|---|---|
| **Dashboard** | Health score + bar, 4 stat cards (errors / warnings / changes detected / failed installs), per-source status dots, recent changes list, top incident tiles with top cause & confidence |
| **Live logs** | Every raw record (time, level, source, provider/event ID, message); level chips, source filter, text search, pause/follow, CSV export |
| **Timeline** | Colour strip (blue ◆ change, red ● failed change, red tick error) + merged change/error table + full record detail pane |
| **Incidents** | Severity badge, time window, error count, sources; cause cards with confidence bar and matched text; contributing records table; Copy summary / Export CSV / Show in timeline |
| **Diagnostics** | Command output pane + bundle folder for escalation |
| **Exports** | Filtered log rows → CSV; incident report → CSV (id, severity, title, start, end, errors, sources, top cause, confidence, summary) |

### What it cannot see (by design — local sources only)

- **No cloud/Graph data**: policies assigned but never delivered, tenant policy lists, app
  inventory from the Intune console, Autopilot cloud events, wipe/retire commands.
- **Only what is written locally**: if an Intune component, CSP or app doesn't log the
  failure to these files/channels, it can't be flagged; rotated/truncated logs lose older
  lines.
- **Event history window**: each poll reads the newest `event_max_events` (default 400)
  events per channel; for longer history use the diagnostic bundle exports.
- **Pattern-based labelling**: change titles (`Policy · X`, `App deployment · "X"`) work
  from the text/event-ID rules above; unknown formats are still shown as records and
  errors, just not specially labelled — new rules go in `engine.py` (`CHANGE_RULES`,
  `EVENT_ID_KINDS`).
- **Correlation is temporal, not proof**: a cause card means "this change happened in the
  45 min before the errors and matched best" — confirm with Diagnostics before blaming a
  policy. No card means nothing matched the window or patterns.
- **Read-only**: it does not trigger sync, reinstall apps or remediate anything. The only
  actions are local diagnostic commands and copying files into a bundle.
- Single endpoint per run (this machine, or a folder exported from another one).

---

## Data sources (all local)

**Log files** (tailed continuously):

- `C:\ProgramData\Microsoft\IntuneManagementExtension\Logs\*.log` — Intune Management
  Extension agent (Win32 app deployments, scripts, detections, remediations)
- `...\IntuneManagementExtension\Win32App_Logs\*.log`, `...\Content\*.log`
- `C:\Windows\Temp\*.log` — setup/agent logs
- any extra folder you open from the UI

**Windows event channels** (polled via `Get-WinEvent`, newest first, de-duplicated):

- `Microsoft-Windows-DeviceManagement-Enterprise-Diagnostics-Provider` →
  **Operational / Admin / Sync / Enrollment / Autopilot** (MDM policy CSP, PolicyManager,
  declared configuration, sync sessions)
- Windows Defender, AppX deployment, BITS, TaskScheduler, PowerShell, System, Application

Every channel and file appears in the dashboard with its live status
(`ok` / `no recent events` / `missing` / `error`), so you always know what was traced.

---

## How the correlation works (`intune_trace/engine.py`)

1. **Change detection** — every record is matched against rules for
   `app_deploy`, `script`, `policy_apply`, `policy_sync`, `enrollment`, `compliance`,
   `restart`. MDM `PolicyManager` notifications are titled with the policy name
   (`Policy · DataProtection`), failures are detected from the message text, and terse
   events are classified by Windows event ID / channel.
   **ERROR/CRITICAL lines are never treated as changes** — a failed install or rejected
   policy is a *symptom*, so it can never be cited as the cause of the errors it belongs to.
2. **Incident clustering** — ERROR/CRITICAL records are grouped into clusters whenever the
   gap between them is smaller than *incident gap* (default 10 min).
3. **Correlation** — for each cluster, all changes in the
   *correlation window* (default 45 min) **before** it are scored:
   `score = recency × kind-weight (+0.15 if the change itself failed)`.
   The top 3 become the incident's **suspected causes** with a confidence %, and the
   incident title names the leading cause (e.g. *"8 errors after Policy · RealTimeProtection"*).
4. **Health score** — 100 minus deductions for errors, criticals, failed installs, a failing
   last sync, or no sync in 6 h → `Healthy / Degraded / Critical`.

---

## Tracing a *different* device

1. On the problem device, run **Diagnostics → Collect full diagnostic bundle**
   (or just copy `C:\ProgramData\Microsoft\IntuneManagementExtension\Logs` and export the
   event channels with `wevtutil epl <channel> file.evtx`).
2. On your admin machine, in IntuneTrace click **Open logs folder…** and select that folder —
   its files are tailed and analysed alongside the local ones.
3. For full event-log history from another machine, copy the `.evtx` files and convert them
   with `wevtutil qe file.evtx /f:text` into `.txt` files in the folder (the text parser
   handles the standard timestamp/level format).

---

## Settings (gear icon)

- Log-file glob patterns (one per line)
- Event channel names (one per line) — add/remove channels freely
- File tail interval, event poll interval
- Correlation window, incident gap, default range

Settings are stored in `%LOCALAPPDATA%\IntuneTrace\config.json`.
**Restore defaults** puts everything back.

---

## Tests

```powershell
python test_engine.py    # 29 assertions on change detection + correlation + health (no GUI)
python smoke_test.py     # boots the UI offscreen, runs collectors, exercises all pages
```

---

## Project layout

```
intune-trace/
├── run.py                     # entry point
├── Start-IntuneTrace.bat      # double-click launcher
├── requirements.txt
├── test_engine.py             # engine unit tests
├── smoke_test.py              # headless UI smoke test
└── intune_trace/
    ├── config.py              # settings + default sources
    ├── models.py              # LogRecord / ChangeEvent / Incident / Analysis
    ├── parsers.py             # text-log + event-log JSON parsers
    ├── collectors.py          # file tailer, event-log poller, diagnostics runner
    ├── engine.py              # change detection, incident correlation, health score
    └── ui/
        ├── main_window.py     # data hub (threads + analyzer) and shell
        ├── theme.py           # dark theme QSS
        ├── models_log.py      # Qt table models
        ├── dialogs.py         # settings dialog
        └── pages/             # dashboard, live logs, timeline, incidents, diagnostics
```

---

## Troubleshooting

- **"No log files matched"** — the device is not Intune-managed (no
  `IntuneManagementExtension` folder) or you're running as a non-admin user. Event-log
  channels still work; you can also open an exported log folder.
- **Some channels show "no recent events"** — healthy; the log is simply quiet.
- **Nothing appears in the first seconds** — event polling starts immediately but
  PowerShell needs a few seconds for the first snapshot; file sources update every 4 s.
- **Run as administrator** for full access to all event channels and the MDM diagnostics tool.
