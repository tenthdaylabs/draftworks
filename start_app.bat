@echo off
rem Draftworks launcher for Windows. Keep this window open while you use the app.
setlocal
cd /d "%~dp0"
title Draftworks
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY ( where python >nul 2>nul && set "PY=python" )
if not defined PY (
  echo Python 3.10 or newer was not found.
  echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
  pause
  exit /b 1
)
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 (
  echo Draftworks needs Python 3.10 or newer.
  %PY% --version
  pause
  exit /b 1
)
%PY% "%~dp0server\server.py" %*
pause
