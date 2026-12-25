@echo off
cd /d "%~dp0"
if exist ".venv\portable\pythonw.exe" (
    start "" ".venv\portable\pythonw.exe" -m app.main %*
    exit /b
)
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" -m app.main %*
    exit /b
)
echo Python environment missing. See README.md for setup instructions.
pause
