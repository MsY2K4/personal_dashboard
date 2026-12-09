@echo off
cd /d "%~dp0"
start "" cmd /c "timeout /t 3 >nul & start http://localhost:8000"
.venv\Scripts\python.exe run.py
pause