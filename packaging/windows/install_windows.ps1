<#
install_windows.ps1 — GAMA Harness installer za Windows.

  powershell -ExecutionPolicy Bypass -File install_windows.ps1 `
      [-Prefix C:\gama-harness] [-Port 7125] [-NoTask]

Radi:
  - provjeri Python 3.10+
  - kopira harness u -Prefix
  - napravi token fajl (C:\ProgramData\GamaHarness\token.txt) sa slucajnim tokenom
  - napravi start.cmd
  - registruje scheduled task "GamaHarness" (ONSTART, SYSTEM)
  - pokrene i provjeri /health
#>
[CmdletBinding()]
param(
  [string]$Prefix = "C:\gama-harness",
  [int]$Port = 7125,
  [switch]$NoTask
)

$ErrorActionPreference = "Stop"
function Die($msg) { Write-Host "GRESKA: $msg" -ForegroundColor Red; exit 1 }

$Src = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSCommandPath))

$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { $py = Get-Command python3 -ErrorAction SilentlyContinue }
if (-not $py) { Die "Python 3.10+ nije instaliran (python u PATH)." }
$pyExe = $py.Source
& $pyExe -c "import sys; raise SystemExit(0 if sys.version_info>=(3,10) else 1)" 2>$null
if ($LASTEXITCODE -ne 0) { Die "Potreban Python 3.10+." }
Write-Host "[ok] $(& $pyExe -V)"

Write-Host "[1/6] kopiram u $Prefix"
New-Item -ItemType Directory -Force -Path $Prefix | Out-Null
$exclude = @("__pycache__", ".git", ".venv", ".pytest_cache", ".ruff_cache", "dist", "out", "reports", "checkpoints", "snapshots", "_rewind", "_journal")
Get-ChildItem -Force -Path $Src | Where-Object { $exclude -notcontains $_.Name } | ForEach-Object {
  Copy-Item -Recurse -Force $_.FullName -Destination $Prefix
}

Write-Host "[2/6] token fajl"
$StateDir = "C:\ProgramData\GamaHarness"
New-Item -ItemType Directory -Force -Path $StateDir | Out-Null
$TokenFile = Join-Path $StateDir "token.txt"
if (-not (Test-Path $TokenFile) -or ((Get-Content $TokenFile -Raw).Trim().Length -lt 16)) {
  $tok = & $pyExe -c "import secrets; print(secrets.token_urlsafe(32))"
  Set-Content -Path $TokenFile -Value $tok -Encoding ASCII -NoNewline
  Write-Host "[ok] generisan token: $TokenFile"
} else {
  Write-Host "[skip] token vec postoji: $TokenFile"
}
# Ogranici prava na SYSTEM + Administrators
icacls $TokenFile /inheritance:r /grant:r "SYSTEM:(R)" "Administrators:(F)" | Out-Null

Write-Host "[3/6] start.cmd"
$StartCmd = Join-Path $Prefix "start.cmd"
$body = @"
@echo off
setlocal
set "GAMA_HARNESS_PORT=$Port"
set "HARNESS_PORT=$Port"
set /p GAMA_HARNESS_TOKEN=<"$TokenFile"
cd /d "$Prefix"
"$pyExe" "$Prefix\gama_harness.py"
"@
Set-Content -Path $StartCmd -Value $body -Encoding ASCII
Write-Host "[ok] $StartCmd"

if ($NoTask) {
  Write-Host "[skip] -NoTask: scheduled task nije registrovan."
  Write-Host "Pokreni rucno: $StartCmd"
  exit 0
}

Write-Host "[4/6] scheduled task GamaHarness"
schtasks /Create /TN "GamaHarness" /TR "`"$StartCmd`"" /SC ONSTART /RU SYSTEM /RL HIGHEST /F | Out-Null
if ($LASTEXITCODE -ne 0) { Die "schtasks /Create nije uspio (treba admin?)." }
Write-Host "[ok] scheduled task registrovan"

Write-Host "[5/6] start task"
schtasks /Run /TN "GamaHarness" | Out-Null
Write-Host "[ok] pokrenut"

Write-Host "[6/6] health check :$Port"
$ok = $false
for ($i = 0; $i -lt 20; $i++) {
  try {
    $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 "http://127.0.0.1:$Port/health"
    if ($r.StatusCode -eq 200) { $ok = $true; break }
  } catch { Start-Sleep -Seconds 1 }
}
if ($ok) {
  Write-Host "[ok] health prosao — GAMA Harness radi na :$Port" -ForegroundColor Green
} else {
  Write-Host "[warn] health nije prosao; provjeri: schtasks /Query /TN GamaHarness" -ForegroundColor Yellow
}
Write-Host ""
Write-Host "Instalirano u: $Prefix"
Write-Host "Token:        $TokenFile"
Write-Host "Deinstalacija: uninstall_windows.ps1"
