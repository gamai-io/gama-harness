<#
uninstall_windows.ps1 — zaustavi i ukloni GAMA Harness scheduled task.
Podaci (Prefix, token) OSTAju osim ako se zada -Purge.

  powershell -ExecutionPolicy Bypass -File uninstall_windows.ps1 [-Prefix C:\gama-harness] [-Purge]
#>
[CmdletBinding()]
param(
  [string]$Prefix = "C:\gama-harness",
  [switch]$Purge
)
$ErrorActionPreference = "Continue"

Write-Host "[1/3] gasim task GamaHarness"
schtasks /End /TN "GamaHarness" 2>$null | Out-Null
schtasks /Delete /TN "GamaHarness" /F 2>$null | Out-Null
Write-Host "[ok] task uklonjen (ako je postojao)"

Write-Host "[2/3] ostavljam podatke (Prefix, token)"
Write-Host "  $Prefix"
Write-Host "  C:\ProgramData\GamaHarness\token.txt"

if ($Purge) {
  Write-Host "[3/3] -Purge: uklanjam kod i token"
  if (Test-Path $Prefix) { Remove-Item -Recurse -Force $Prefix }
  if (Test-Path "C:\ProgramData\GamaHarness") { Remove-Item -Recurse -Force "C:\ProgramData\GamaHarness" }
} else {
  Write-Host "[3/3] podaci sacuvani (za -Purge dodaj -Purge)"
}
Write-Host "Deinstalacija zavrsena."
