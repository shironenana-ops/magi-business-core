@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================================
echo   MAGI Business Core v0.1 - Zero-Dependency Multi-AI Window
echo   Built by NEXDOOR Works (MIT License)
echo ============================================================
echo Starting local server on http://127.0.0.1:8787 ...
start "" http://127.0.0.1:8787
python magi_window_app.py --host 127.0.0.1 --port 8787
if errorlevel 1 (
  echo.
  echo [ERROR] Python 3.10+ not found or exited with error.
  echo Please install Python 3.10+ from https://www.python.org/
  pause
)
