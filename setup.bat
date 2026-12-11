@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" %*
if errorlevel 1 (
    echo.
    echo [ERROR] Setup failed. Review the messages above.
    pause
    exit /b 1
)
echo.
pause
