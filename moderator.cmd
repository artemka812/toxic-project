@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Сначала запустите start.cmd для настройки окружения.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" scripts\create_moderator.py %*
pause
