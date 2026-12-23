<#
install_windows.ps1 - GAMACODE / GAMA Harness installer for Windows (per-user).

Usage:
  powershell -ExecutionPolicy Bypass -File packaging\windows\install_windows.ps1 `
      [-Prefix "$env:LOCALAPPDATA\GAMACODE"] [-Port 7125] `
      [-ApiBase "https://api.openai.com/v1"] [-ApiKey ""] [-Model "gpt-4o-mini"] `
      [-NoShortcut] [-NoStart] [-NoPrompt] [-InstallTask]

- Requires Python 3.10+ on PATH (python or py launcher).
- Installs per-user by default (no Administrator required).
- Writes config.env with a generated token; never prints API keys.
- Creates start.cmd and a Desktop shortcut.
- Optional -InstallTask registers a Scheduled Task at logon (requires Administrator).
#>
[CmdletBinding()]
param(
  [string]$Prefix = (Join-Path $env:LOCALAPPDATA "GAMACODE"),
  [int]$Port = 7125,
  [string]$ApiBase = "https://api.openai.com/v1",
  [string]$ApiKey = "",
  [string]$Model = "gpt-4o-mini",
  [switch]$NoShortcut,
  [switch]$NoStart,
  [switch]$NoPrompt,
  [switch]$InstallTask
)

$ErrorActionPreference = "Stop"
function Fail([string]$msg) { Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }
function Ok([string]$msg) { Write-Host "[ok] $msg" -ForegroundColor Green }

if ($Port -lt 1 -or $Port -gt 65535) { Fail "Port must be between 1 and 65535." }

$pyExe = $null
$pyPre = @()
$cand = Get-Command python -ErrorAction SilentlyContinue
if ($cand) { $pyExe = $cand.Source }
if (-not $pyExe) {
  $cand = Get-Command py -ErrorAction SilentlyContinue
  if ($cand) { $pyExe = $cand.Source; $pyPre = @("-3") }
}
if (-not $pyExe) {
  Fail "Python 3.10+ was not found. Install it from https://www.python.org/downloads/ and enable 'Add Python to PATH', then run this installer again."
}
& $pyExe @pyPre -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
if ($LASTEXITCODE -ne 0) { Fail "Python 3.10+ is required (found older version)." }
Ok "Python $(& $pyExe @pyPre -c 'import sys; print(sys.version.split()[0])')"

$Src = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSCommandPath))
if (-not (Test-Path (Join-Path $Src "gama_harness.py"))) { Fail "Cannot find gama_harness.py next to the installer package." }

if (-not $NoPrompt -and -not $ApiKey) {
  $ApiKey = Read-Host "Paste your OpenAI-compatible API key (leave blank to configure later)"
  if ($ApiKey) {
    $inBase = Read-Host "API base URL [$ApiBase]"
    if ($inBase) { $ApiBase = $inBase }
    $inModel = Read-Host "Model [$Model]"
    if ($inModel) { $Model = $inModel }
  }
}

Write-Host "[1/6] Copying GAMACODE to $Prefix"
New-Item -ItemType Directory -Force -Path $Prefix | Out-Null
$exclude = @("__pycache__", ".git", ".venv", "venv", ".pytest_cache", ".ruff_cache", "dist", "build", "out", "reports", "checkpoints", "snapshots", "_rewind", "_journal", "tests", "ide", "harness.log")
$srcFull = [System.IO.Path]::GetFullPath($Src)
$dstFull = [System.IO.Path]::GetFullPath($Prefix)
if ($srcFull -ne $dstFull) {
  Get-ChildItem -Force -Path $Src | Where-Object { $exclude -notcontains $_.Name } | ForEach-Object {
    Copy-Item -Recurse -Force $_.FullName -Destination $Prefix
  }
}

Write-Host "[2/6] Writing configuration"
$EnvFile = Join-Path $Prefix "config.env"
$oldToken = ""
if (Test-Path $EnvFile) {
  $m = Select-String -Path $EnvFile -Pattern '^GAMA_HARNESS_TOKEN=(.+)$' | Select-Object -First 1
  if ($m) { $oldToken = $m.Matches[0].Groups[1].Value.Trim() }
}
if (-not $oldToken -or $oldToken -eq "replace-with-a-long-random-token") {
  $oldToken = (& $pyExe @pyPre -c "import secrets; print(secrets.token_urlsafe(32))").Trim()
}
if (-not $ApiKey) {
  $ApiKey = "replace-with-your-api-key"
  if (Test-Path $EnvFile) {
    $mk = Select-String -Path $EnvFile -Pattern '^HARNESS_LLM_KEY=(.+)$' | Select-Object -First 1
    if ($mk -and $mk.Matches[0].Groups[1].Value.Trim() -ne "replace-with-your-api-key") {
      $ApiKey = $mk.Matches[0].Groups[1].Value.Trim()
    }
  }
}
$lines = @(
  "# GAMACODE / GAMA Harness configuration (keep private)",
  "HARNESS_PORT=$Port",
  "GAMA_HARNESS_PORT=$Port",
  "GAMA_HOST=127.0.0.1",
  "GAMA_PROFILE=external",
  "GAMA_HARNESS_TOKEN=$oldToken",
  "GAMA_REQUIRE_TOKEN_LOOPBACK=1",
  "GAMA_AUTH_TOKENS=1",
  "GAMA_SESS_ISOLATION=1",
  "GAMA_APPROVALS_FLOW=1",
  "GAMA_REDACT_OUT=1",
  "GAMA_FASTPATH=0",
  "HARNESS_LLM_BASE=$ApiBase",
  "HARNESS_LLM_KEY=$ApiKey",
  "HARNESS_MODEL=$Model",
  "GAMA_EXTRA_MCP="
)
Set-Content -Path $EnvFile -Value $lines -Encoding ASCII
try {
  $me = "$env:USERDOMAIN\$env:USERNAME"
  icacls $EnvFile /inheritance:r /grant:r "${me}:(R,W)" "SYSTEM:(F)" | Out-Null
} catch { }
Ok "Config written: $EnvFile"

Write-Host "[3/6] Creating launchers"
$StartCmd = Join-Path $Prefix "start.cmd"
$startBody = @"
@echo off
setlocal
set "GAMACODE_HOME=%~dp0"
set "GAMACODE_ENV=%~dp0config.env"
if exist "%GAMACODE_ENV%" (
  for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%GAMACODE_ENV%") do (
    if not "%%A"=="" set "%%A=%%B"
  )
)
cd /d "%GAMACODE_HOME%"
"$pyExe" $($pyPre -join ' ') "%~dp0gama_harness.py"
"@
Set-Content -Path $StartCmd -Value $startBody -Encoding ASCII
$LaunchCmd = Join-Path $Prefix "GAMACODE.cmd"
$launchBody = @"
@echo off
start "GAMACODE" /min cmd /c "%~dp0start.cmd"
timeout /t 3 /nobreak >nul
start "" "http://127.0.0.1:$Port/ui"
"@
Set-Content -Path $LaunchCmd -Value $launchBody -Encoding ASCII
Ok "Launchers: $StartCmd, $LaunchCmd"

if (-not $NoShortcut) {
  try {
    $ws = New-Object -ComObject WScript.Shell
    $desktop = [Environment]::GetFolderPath("Desktop")
    $lnk = $ws.CreateShortcut((Join-Path $desktop "GAMACODE.lnk"))
    $lnk.TargetPath = $LaunchCmd
    $lnk.WorkingDirectory = $Prefix
    $lnk.Description = "GAMACODE - GAMA Harness"
    $ico = Join-Path $Prefix "favicon.ico"
    if (Test-Path $ico) { $lnk.IconLocation = "$ico,0" }
    $lnk.Save()
    Ok "Desktop shortcut created: GAMACODE.lnk"
  } catch { Write-Host "[warn] Desktop shortcut was not created: $($_.Exception.Message)" }
}

if ($InstallTask) {
  try {
    schtasks /Create /TN "GamaHarness" /TR "`"$StartCmd`"" /SC ONLOGON /RL LIMITED /F | Out-Null
    Ok "Scheduled Task 'GamaHarness' registered (on logon)"
  } catch { Write-Host "[warn] Scheduled Task was not created (run as Administrator for logon auto-start)." }
}

if ($NoStart) {
  Write-Host "Installation complete. Run $LaunchCmd to start."
  exit 0
}

Write-Host "[4/6] Starting server"
foreach ($ln in $lines) {
  if ($ln -match '^([A-Za-z_][A-Za-z0-9_]*)=(.*)$') { [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2], "Process") }
}
$proc = Start-Process -FilePath $pyExe -ArgumentList ($pyPre + @("gama_harness.py")) -WorkingDirectory $Prefix -WindowStyle Hidden -PassThru
Set-Content -Path (Join-Path $Prefix "gamacode.pid") -Value $proc.Id -Encoding ASCII

Write-Host "[5/6] Health check on port $Port"
$ok = $false
for ($i = 0; $i -lt 30; $i++) {
  try {
    $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 "http://127.0.0.1:$Port/health"
    if ($r.StatusCode -eq 200) { $ok = $true; break }
  } catch { Start-Sleep -Milliseconds 700 }
}
if (-not $ok) {
  Write-Host "[warn] Health check did not pass yet. Check $Prefix\harness.log or run $StartCmd in a terminal." -ForegroundColor Yellow
} else { Ok "GAMACODE is running on http://127.0.0.1:$Port/ui" }

Write-Host "[6/6] Opening browser"
if ($ok) { try { Start-Process "http://127.0.0.1:$Port/ui" } catch { } }

Write-Host ""
Write-Host "Installed: $Prefix"
Write-Host "Config:    $EnvFile (contains token and API key - keep private)"
Write-Host "Launch:    $LaunchCmd"
Write-Host "Uninstall: packaging\windows\uninstall_windows.ps1 -Prefix `"$Prefix`""
if ($ApiKey -eq "replace-with-your-api-key") {
  Write-Host "NOTE: you can add your API key and provider later in the web UI: Settings (gear) -> AI provider & API key." -ForegroundColor Yellow
}
