@echo off
title PTV Bank Reconciliation System
echo ============================================
echo   PTV Bank Reconciliation System - Starting
echo ============================================
echo.

where python >nul 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] Python is not installed or not added to PATH.
    echo Please install Python from https://www.python.org/downloads/
    echo IMPORTANT: While installing, tick "Add Python to PATH"
    pause
    exit /b
)

echo Checking / installing required packages, please wait...
python -m pip install -r requirements.txt --quiet

echo.
echo Launching application in your browser...
echo (Do NOT close this black window while using the app)
echo.
python -m streamlit run app.py

pause
