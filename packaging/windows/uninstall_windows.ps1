<#
uninstall_windows.ps1 - Uninstall GAMACODE / GAMA Harness for the current user.

Usage:
  powershell -ExecutionPolicy Bypass -File packaging\windows\uninstall_windows.ps1 `
      [-Prefix "$env:LOCALAPPDATA\GAMACODE"] [-Purge]

- Stops the local GAMACODE python process started from -Prefix.
- Removes the logon Scheduled Task if present.
- Removes the Desktop shortcut and the install directory.
- Use -Purge to also remove saved configuration/data.
#>
[CmdletBinding()]
param(
  [string]$Prefix = (Join-Path $env:LOCALAPPDATA "GAMACODE"),
  [switch]$Purge
)
$ErrorActionPreference = "Continue"
function Ok([string]$msg) { Write-Host "[ok] $msg" -ForegroundColor Green }

Write-Host "Uninstalling GAMACODE from $Prefix"

try {
  $procs = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine -like "*$Prefix*" -and $_.Name -match "python" }
  foreach ($p in $procs) {
    try { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue; Ok "Stopped process $($p.ProcessId)" } catch { }
  }
} catch { }

try {
  schtasks /Query /TN "GamaHarness" >$null 2>&1
  if ($LASTEXITCODE -eq 0) {
    schtasks /Delete /TN "GamaHarness" /F | Out-Null
    Ok "Removed Scheduled Task 'GamaHarness'"
  }
} catch { }

try {
  $desktop = [Environment]::GetFolderPath("Desktop")
  $lnk = Join-Path $desktop "GAMACODE.lnk"
  if (Test-Path $lnk) { Remove-Item -Force $lnk; Ok "Removed Desktop shortcut" }
} catch { }

try {
  $envFile = Join-Path $Prefix "config.env"
  if (Test-Path $envFile) { Remove-Item -Force $envFile; Ok "Removed config.env" }
  $keep = Join-Path $Prefix "gamacode-data"
  if ((Test-Path $keep) -and (-not $Purge)) {
    Write-Host "[info] Kept runtime data in $keep (use -Purge to remove it)."
  } else {
    if (Test-Path $Prefix) { Remove-Item -Recurse -Force $Prefix -ErrorAction SilentlyContinue; Ok "Removed $Prefix" }
  }
} catch { Write-Host "[warn] Could not remove all files: $($_.Exception.Message)" }

Write-Host "Uninstall complete."
