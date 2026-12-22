@echo off
REM start.cmd — pokreni GAMA Harness rucno (Windows).
REM Instalater upisuje stvarne vrijednosti; ovo su sigurni defaulti.
setlocal
if not defined GAMA_HARNESS_PORT set "GAMA_HARNESS_PORT=7125"
if not defined HARNESS_PORT set "HARNESS_PORT=%GAMA_HARNESS_PORT%"
if not defined TOKEN_FILE set "TOKEN_FILE=C:\ProgramData\GamaHarness\token.txt"
if not defined GAMA_HARNESS_TOKEN (
  if exist "%TOKEN_FILE%" (
    set /p GAMA_HARNESS_TOKEN=<"%TOKEN_FILE%"
  )
)
cd /d "%~dp0"
where python >nul 2>nul
if %ERRORLEVEL%==0 (
  python "%~dp0gama_harness.py"
) else (
  python3 "%~dp0gama_harness.py"
)
