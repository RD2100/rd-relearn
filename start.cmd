@echo off
setlocal
cd /d "%~dp0" || exit /b 1
python -E -s -S -B app.py
if errorlevel 1 (
  echo Please install Python 3.10+ with Tk and enable python on PATH.
  pause
  exit /b 1
)
