@echo off
REM GAMACODE / GAMA Harness launcher (Windows).
REM Loads config.env next to this script if present, then starts the server.
setlocal
set "GAMACODE_HOME=%~dp0"
set "GAMACODE_ENV=%~dp0config.env"
if exist "%GAMACODE_ENV%" (
  for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%GAMACODE_ENV%") do (
    if not "%%A"=="" set "%%A=%%B"
  )
)
if not defined GAMA_HARNESS_PORT set "GAMA_HARNESS_PORT=7125"
if not defined HARNESS_PORT set "HARNESS_PORT=%GAMA_HARNESS_PORT%"
if not defined GAMA_HOST set "GAMA_HOST=127.0.0.1"
if not defined GAMA_PROFILE set "GAMA_PROFILE=external"
cd /d "%GAMACODE_HOME%"
where python >nul 2>nul
if %ERRORLEVEL%==0 (
  python "%~dp0gama_harness.py"
) else (
  py -3 "%~dp0gama_harness.py"
)
