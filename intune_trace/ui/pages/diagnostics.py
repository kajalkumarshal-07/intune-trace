"""Diagnostics page: run local diagnostic commands and collect a bundle."""
from __future__ import annotations

import os
import tempfile
from typing import Callable, Optional

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton,
                               QSplitter, QTextBrowser, QVBoxLayout, QWidget)

from ...collectors import DiagnosticsRunner
from .. import theme
from ..icons import icon
from ..widgets import CommandDelegate

COMMAND_STYLE = {
    "Device registration & MDM state": ("shield", theme.ACCENT),
    "MDM diagnostics export (zip)": ("archive", theme.ACCENT),
    "Intune agent & sync tasks": ("chip", theme.OK),
    "Intune service connectivity": ("globe", theme.OK),
    "Recent MDM errors (7 days)": ("warning", theme.ERR),
    "Windows Update / reboot pending": ("refresh", theme.WARN),
    "Defender / AV status": ("shield", theme.WARN),
    "Collect full diagnostic bundle": ("folder", theme.ACCENT),
}

BUNDLE_SCRIPT = r"""
param([string]$OutDir)
$ErrorActionPreference = 'Continue'
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
Write-Output "Bundle folder: $OutDir"

# 1. Intune agent logs
$ime = "$env:ProgramData\Microsoft\IntuneManagementExtension"
if (Test-Path $ime) {
  Copy-Item "$ime\Logs\*" $OutDir -Recurse -Force -ErrorAction SilentlyContinue
  Copy-Item "$ime\Win32App_Logs\*" $OutDir -Recurse -Force -ErrorAction SilentlyContinue
  Write-Output "Copied IntuneManagementExtension logs."
} else { Write-Output "IntuneManagementExtension folder not found." }

# 2. Registration / MDM state
dsregcmd /status > "$OutDir\dsregcmd_status.txt" 2>&1
Write-Output "Collected dsregcmd /status."

# 3. Policy result
gpresult /scope computer /r > "$OutDir\gpresult.txt" 2>&1
Write-Output "Collected gpresult."

# 4. MDM diagnostics zip
$mdm = "$env:TEMP\IntuneTrace_mdm_diag"
Remove-Item $mdm -Recurse -Force -ErrorAction SilentlyContinue
MdmDiagnosticsTool.exe -area DeviceEnrollment -area DeviceProvisioning -area Autopilot -outdir $mdm | Out-Null
if (Test-Path $mdm) { Copy-Item "$mdm\*" $OutDir -Recurse -Force; Write-Output "Collected MDM diagnostics." }

# 5. Key event logs (last 7 days)
$channels = @(
  'Microsoft-Windows-DeviceManagement-Enterprise-Diagnostics-Provider/Admin',
  'Microsoft-Windows-DeviceManagement-Enterprise-Diagnostics-Provider/Operational',
  'Microsoft-Windows-DeviceManagement-Enterprise-Diagnostics-Provider/Sync',
  'Microsoft-Windows-DeviceManagement-Enterprise-Diagnostics-Provider/Enrollment',
  'System','Application'
)
foreach ($c in $channels) {
  $safe = ($c -replace '[\\/]', '_')
  try { wevtutil qe $c "/q:*[System[TimeCreated[timediff(@SystemTime)<=604800000]]]" /f:text /rd:true > "$OutDir\evt_$safe.txt" 2>$null } catch {}
}
Write-Output "Exported event logs (7 days)."

# 6. Environment snapshot
systeminfo > "$OutDir\systeminfo.txt" 2>&1
Get-Service IntuneManagementExtension, dmwappushservice, Netlogon -ErrorAction SilentlyContinue |
  Format-Table -AutoSize | Out-String | Set-Content "$OutDir\services.txt"
Write-Output "Done. Share this folder when escalating to Microsoft support."
"""


class DiagnosticsPage(QWidget):
    status = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self._runner: Optional[DiagnosticsRunner] = None
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        title = QLabel("Device diagnostics")
        title.setObjectName("h1")
        root.addWidget(title)

        hint = QLabel("One-click checks against this endpoint. Use these to confirm "
                      "whether an issue is caused by an Intune policy, a deployment, "
                      "or the device itself.")
        hint.setObjectName("dim")
        hint.setWordWrap(True)
        root.addWidget(hint)

        split = QSplitter(Qt.Orientation.Horizontal)

        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        self.cmd_list = QListWidget()
        self.cmd_list.setSpacing(5)
        self.cmd_list.setItemDelegate(CommandDelegate(self.cmd_list))
        for name, desc, _cmd in COMMANDS:
            glyph, tint = COMMAND_STYLE.get(name, ("chip", theme.ACCENT))
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole,
                         {"name": name, "desc": desc, "icon": glyph, "tint": tint})
            item.setSizeHint(QSize(360, 62))
            item.setToolTip(desc)
            self.cmd_list.addItem(item)
        if self.cmd_list.count():
            self.cmd_list.setCurrentRow(0)
        lv.addWidget(self.cmd_list)

        btns = QHBoxLayout()
        self.run_btn = QPushButton("  Run selected")
        self.run_btn.setObjectName("primary")
        self.run_btn.setIcon(icon("play", "#071018", size=15))
        self.run_btn.setIconSize(QSize(15, 15))
        self.run_btn.clicked.connect(self._run_selected)
        self.cancel_btn = QPushButton("  Cancel")
        self.cancel_btn.setIcon(icon("stop", theme.DIM, size=14))
        self.cancel_btn.setIconSize(QSize(14, 14))
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._cancel)
        btns.addWidget(self.run_btn)
        btns.addWidget(self.cancel_btn)
        lv.addLayout(btns)

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        out_bar = QHBoxLayout()
        self.out_title = QLabel("Output")
        self.out_title.setObjectName("h2")
        out_bar.addWidget(self.out_title)
        out_bar.addStretch()
        copy_btn = QPushButton("  Copy")
        copy_btn.setIcon(icon("copy", theme.DIM, size=15))
        copy_btn.setIconSize(QSize(15, 15))
        copy_btn.clicked.connect(self._copy_output)
        save_btn = QPushButton("  Save output…")
        save_btn.setIcon(icon("download", theme.DIM, size=15))
        save_btn.setIconSize(QSize(15, 15))
        save_btn.clicked.connect(self._save)
        out_bar.addWidget(copy_btn)
        out_bar.addWidget(save_btn)
        rv.addLayout(out_bar)

        self.output = QTextBrowser()
        self.output.setFont(QFont("Cascadia Mono", 10))
        rv.addWidget(self.output, 1)

        split.addWidget(left)
        split.addWidget(right)
        split.setSizes([380, 720])
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 3)
        root.addWidget(split, 1)
        left.setMinimumWidth(320)

    # ------------------------------------------------------------- actions
    def _copy_output(self) -> None:
        text = self.output.toPlainText()
        if text:
            self.window().clipboard().setText(text)
            self.status.emit("Output copied to clipboard")

    def _append(self, line: str) -> None:
        self.output.append(line)
        sb = self.output.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _done(self, line: str) -> None:
        self._append(line)
        self.run_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.status.emit("Diagnostics finished")

    def _run_selected(self) -> None:
        row = self.cmd_list.currentRow()
        if row < 0 or row >= len(COMMANDS):
            return
        name, _desc, cmd = COMMANDS[row]
        if name.startswith("Collect"):
            self._run_bundle()
            return
        self.output.clear()
        self._append(f"── {name} " + "─" * max(0, 60 - len(name)))
        self.run_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.status.emit(f"Running: {name}")
        if self._runner is None:
            self._runner = DiagnosticsRunner(self._append, self._done)
        ok = self._runner.run_async(cmd, name)
        if not ok:
            self._append("[another command is still running]")
            self.run_btn.setEnabled(True)
            self.cancel_btn.setEnabled(False)

    def _run_bundle(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose folder for the bundle")
        if not folder:
            return
        stamp = __import__("datetime").datetime.now().strftime("%Y%m%d_%H%M%S")
        out_dir = os.path.join(folder, f"IntuneTrace_Bundle_{stamp}")
        script_path = os.path.join(tempfile.gettempdir(), "intunetrace_bundle.ps1")
        try:
            with open(script_path, "w", encoding="utf-8") as fh:
                fh.write(BUNDLE_SCRIPT)
        except OSError as exc:
            QMessageBox.warning(self, "Bundle", str(exc))
            return
        self.output.clear()
        self._append(f"── Collecting diagnostic bundle → {out_dir} " + "─" * 10)
        self.run_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        cmd = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
               "-File", script_path, "-OutDir", out_dir]
        if self._runner is None:
            self._runner = DiagnosticsRunner(self._append, self._done)
        self._runner.run_async(cmd, "bundle")
        self.status.emit("Collecting diagnostic bundle…")

    def _cancel(self) -> None:
        if self._runner:
            self._runner.cancel()
            self._append("[cancelling…]")

    def _save(self) -> None:
        text = self.output.toPlainText()
        if not text.strip():
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save output", "intunetrace_diagnostics.txt", "Text files (*.txt)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
            self.status.emit(f"Saved → {path}")
        except OSError as exc:
            QMessageBox.warning(self, "Save failed", str(exc))


COMMANDS: list[tuple[str, str, list[str]]] = [
    ("Device registration & MDM state",
     "dsregcmd /status – confirms Entra join + MDM (Intune) enrollment",
     ["powershell.exe", "-NoProfile", "-Command", "dsregcmd /status; Write-Output '---- MDM ----'; (Get-Item 'HKLM:\\SOFTWARE\\Microsoft\\Provisioning\\OM\\ADM\\InstalledApplications\\EnterpriseMgmt' -ErrorAction SilentlyContinue).Property -join \"`n\""]),

    ("MDM diagnostics export (zip)",
     "MdmDiagnosticsTool – enrollment + provisioning + Autopilot report",
     ["powershell.exe", "-NoProfile", "-Command",
      "$d=\"$env:TEMP\\IntuneTrace_mdm\"; Remove-Item $d -Recurse -Force -EA SilentlyContinue; "
      "MdmDiagnosticsTool.exe -area DeviceEnrollment -area DeviceProvisioning -area Autopilot -outdir $d; "
      "Get-ChildItem $d -Recurse | Select-Object FullName,Length | Format-Table -AutoSize | Out-String -Width 250"]),

    ("Intune agent & sync tasks",
     "IME service, scheduled sync tasks, and agent version",
     ["powershell.exe", "-NoProfile", "-Command",
      "Get-Service IntuneManagementExtension,dmwappushservice -EA SilentlyContinue | Format-Table Name,Status,StartType -AutoSize | Out-String; "
      "Get-ScheduledTask -EA SilentlyContinue | Where-Object {$_.TaskPath -like '*Intune*' -or $_.TaskName -like '*Intune*' -or $_.TaskName -like '*MDM*'} | "
      "Sort-Object TaskName | Format-Table TaskName,State -AutoSize | Out-String; "
      "Get-ChildItem \"$env:ProgramFiles\\Microsoft Intune Management Extension\\*\" -Include *.exe,*.dll -Recurse -EA SilentlyContinue | "
      "Select-Object -First 8 Name,@{n='Ver';e={$_.VersionInfo.FileVersion}} | Format-Table -AutoSize | Out-String"]),

    ("Intune service connectivity",
     "Tests HTTPS reachability of the Intune / AAD endpoints",
     ["powershell.exe", "-NoProfile", "-Command",
      "$urls='manage.microsoft.com','graph.microsoft.com','login.microsoftonline.com','enrollment.manage.microsoft.com'; "
      "foreach($u in $urls){ try { $r=Invoke-WebRequest -Uri \"https://$u\" -Method Head -UseBasicParsing -TimeoutSec 10; "
      "Write-Output \"$u -> OK ($($r.StatusCode))\" } catch { Write-Output \"$u -> FAIL: $($_.Exception.Message)\" } }"]),

    ("Recent MDM errors (7 days)",
     "Last 150 warning-or-worse events from the MDM Admin + Operational channels",
     ["powershell.exe", "-NoProfile", "-Command",
      "$c='Microsoft-Windows-DeviceManagement-Enterprise-Diagnostics-Provider/Admin','Microsoft-Windows-DeviceManagement-Enterprise-Diagnostics-Provider/Operational'; "
      "foreach($l in $c){ Write-Output \"==== $l ====\"; "
      "Get-WinEvent -FilterHashtable @{LogName=$l; Level=1,2,3; StartTime=(Get-Date).AddDays(-7)} -MaxEvents 150 -EA SilentlyContinue | "
      "ForEach-Object { '{0} [{1}] id={2} {3}' -f $_.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss'),$_.LevelDisplayName,$_.Id,$_.Message } }"]),

    ("Windows Update / reboot pending",
     "Pending reboot + last update – frequent hidden cause of policy failures",
     ["powershell.exe", "-NoProfile", "-Command",
      "$p=@(); if(Test-Path 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Component Based Servicing\\RebootPending'){$p+='CBS RebootPending'}; "
      "if((Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\WindowsUpdate\\Auto Update\\RebootRequired' -EA SilentlyContinue)){$p+='WU RebootRequired'}; "
      "if((Get-ItemProperty 'HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Session Manager' -Name PendingFileRenameOperations -EA SilentlyContinue)){$p+='PendingFileRename'}; "
      "if($p){'PENDING REBOOT: '+$p -join ', '}else{'No pending reboot detected.'}; "
      "Get-HotFix -EA SilentlyContinue | Sort-Object InstalledOn -Desc | Select-Object -First 5 | Format-Table -AutoSize | Out-String"]),

    ("Defender / AV status",
     "Security product state – can block deployments and scripts",
     ["powershell.exe", "-NoProfile", "-Command",
      "Get-MpComputerStatus -EA SilentlyContinue | Select-Object AMServiceEnabled,AntivirusEnabled,RealTimeProtectionEnabled,QuickScanAge,AntivirusSignatureLastUpdated | Format-List | Out-String; "
      "Get-MpThreatDetection -EA SilentlyContinue | Select-Object -First 5 | Format-Table -AutoSize | Out-String"]),

    ("Collect full diagnostic bundle",
     "Zips agent logs + event logs + registration + policy results for escalation",
     ["powershell.exe", "-NoProfile", "-Command", ""]),
]
