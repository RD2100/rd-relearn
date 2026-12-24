@echo off
setlocal
cd /d "%~dp0" || exit /b 1
chcp 65001 >nul
python -E -s -S -B -X utf8 -c "import sys,tkinter,sqlite3;sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 goto verify
echo Python 3.10+ with Tk is required.
echo Optional download: Python 3.13 for your Windows account via WinGet.
echo To stay offline, close this window.
choice /C YN /M "Download and install Python now"
if errorlevel 2 exit /b 1
if not errorlevel 1 exit /b 1
winget install --id Python.Python.3.13 --exact --source winget --scope user --interactive
echo Reopen this folder and run setup.cmd again. See README.md for help.
pause
exit /b 1
:verify
python -E -s -S -B -X utf8 bridge.py check || goto failed
python -E -s -S -B -X utf8 -m unittest test_memory test_bridge || goto failed
echo Local tests passed. No AI client has been configured.
call agent.cmd
exit /b %errorlevel%
:failed
echo Local check failed. See README.md.
pause
exit /b 1
