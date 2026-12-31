@echo off
setlocal
title Keygen Auto-Installer - vyomweb
cd /d "%~dp0"

:: Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH!
    echo Please install Python and check Add Python to PATH.
    pause
    exit /b 1
)

:: Run central install.py
python "F:\kaam\Project\Registration_Module\keygen-installer\install.py" "%CD%"

if errorlevel 1 (
    echo.
    echo [ERROR] Installation was cancelled or encountered an error.
)

pause
