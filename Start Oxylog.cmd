@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv || goto failed
)
".venv\Scripts\python.exe" -c "import serial" >nul 2>&1 || ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto failed
echo Keep this window open while monitoring. Press Ctrl+C to stop.
".venv\Scripts\python.exe" runtime.py --open --live
if errorlevel 1 goto failed
exit /b
:failed
echo Check Python 3.11 or newer is available and Oxylog is not already running.
pause
