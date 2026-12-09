@echo off
title Gym Recommendation System Launcher
cd /d "%~dp0"

echo ========================================================
echo  Smart Adaptive Gym & Nutrition Recommendation System
echo ========================================================

netstat -ano | findstr :8000 | findstr LISTENING >nul
if %errorlevel% equ 0 (
    echo [INFO] Backend server is already running on port 8000.
) else (
    echo [INFO] Starting backend server on http://127.0.0.1:8000 ...
    start "Gym Backend Server" python -m uvicorn app.api:app --host 127.0.0.1 --port 8000 --reload
    timeout /t 3 >nul
)

echo [INFO] Opening web application in browser...
start http://127.0.0.1:8000/
echo [SUCCESS] Application opened at http://127.0.0.1:8000/
