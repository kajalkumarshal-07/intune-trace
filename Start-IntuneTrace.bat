@echo off
title IntuneTrace
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo Python is not installed or not on PATH.
    echo Install it from https://www.python.org/downloads/ and re-run this file.
    pause
    exit /b 1
)

python -c "import PySide6" >nul 2>nul
if errorlevel 1 (
    echo Installing PySide6 (one-time)...
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo Failed to install PySide6. Run manually: pip install -r requirements.txt
        pause
        exit /b 1
    )
)

start "" pythonw run.py
