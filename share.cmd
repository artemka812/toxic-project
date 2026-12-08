@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Сначала запустите start.cmd для подготовки окружения.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" scripts\share_chat.py %*
if errorlevel 1 pause
