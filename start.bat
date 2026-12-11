@echo off
setlocal
set "ROOT=%~dp0"
if exist "%ROOT%.venv\Scripts\pythonw.exe" (
    start "" "%ROOT%.venv\Scripts\pythonw.exe" "%ROOT%gui\app.py"
    exit /b 0
)
if exist "%ROOT%.venv\Scripts\python.exe" (
    "%ROOT%.venv\Scripts\python.exe" "%ROOT%gui\app.py"
    exit /b 0
)
echo [ERROR] Virtual environment (.venv) not found. Run setup.bat first.
pause
exit /b 1
