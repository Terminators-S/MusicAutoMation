@echo off
title AutoMaster Pro
cd /d "%~dp0"
set "VENV_PY=%~dp0venv\Scripts\python.exe"

if exist "%VENV_PY%" (
  "%VENV_PY%" qt_gui.py
  if errorlevel 1 (
    echo Qt frontend failed in venv. Launching legacy interface...
    "%VENV_PY%" gui.py
  )
) else (
  python qt_gui.py
  if errorlevel 1 (
    echo Qt frontend failed. Launching legacy interface...
    python gui.py
  )
)
pause
