@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if not errorlevel 1 (
  py -3 -c "import sys; raise SystemExit(sys.version_info < (3, 11))" >nul 2>&1
  if not errorlevel 1 goto use_py
)
where python >nul 2>&1
if not errorlevel 1 (
  python -c "import sys; raise SystemExit(sys.version_info < (3, 11))" >nul 2>&1
  if not errorlevel 1 goto use_python
)
echo Modu requires Python 3.11 or later.
pause
exit /b 1

:use_py
py -3 "%~dp0modu_sync.py"
goto finished

:use_python
python "%~dp0modu_sync.py"

:finished
if errorlevel 1 pause
