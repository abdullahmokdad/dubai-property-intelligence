@echo off
setlocal
cd /d "%~dp0"
echo Dubai Property Intelligence
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv 2>nul
  if errorlevel 1 py -3.11 -m venv .venv 2>nul
  if errorlevel 1 python -m venv .venv
  if errorlevel 1 goto fail
)
if not exist ".venv\installed.ok" (
  echo Installing free dependencies. This may take several minutes the first time.
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto fail
  echo ready>".venv\installed.ok"
)
".venv\Scripts\python.exe" run.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Setup failed. Install Python 3.12 and run this file again. See README.md.
pause
exit /b 1
