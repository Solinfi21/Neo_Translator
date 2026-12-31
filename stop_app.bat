@echo off
title Stop Neo Translator
cd /d "%~dp0"

if exist ".venv\Scripts\pythonw.exe" (
    ".venv\Scripts\pythonw.exe" scripts\stop_background.py
) else if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" scripts\stop_background.py
)
exit /b 0
