@echo off
title Neo Translator
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment .venv not found in %~dp0
    pause
    exit /b 1
)

if not exist "models\nllb-200-distilled-600M-int8\model.bin" (
    echo [INFO] Offline models not found. Running setup_models.py...
    ".venv\Scripts\python.exe" scripts\setup_models.py
    if errorlevel 1 (
        echo [ERROR] Model setup failed.
        pause
        exit /b 1
    )
)

if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" scripts\launch_background.py
) else (
    start "" /B ".venv\Scripts\python.exe" scripts\launch_background.py
)
exit /b 0
