@echo off
setlocal
cd /d "%~dp0" || exit /b 1
python -E -s -S -B -X utf8 bridge.py check
if errorlevel 1 (
  echo Check Python 3.10+ and Tk. See README.md.
  pause
  exit /b 1
)
python -E -s -S -B -X utf8 bridge.py review
if errorlevel 1 pause
