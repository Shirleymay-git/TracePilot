
@echo off
title TracePilot - Local API
cd /d "%~dp0"

set "PYTHON=%~dp0.venv\Scripts\python.exe"

if not exist "%PYTHON%" (
    set "PYTHON=%~dp0..\.venv\Scripts\python.exe"
)

if not exist "%PYTHON%" (
    echo ERROR: TracePilot virtual environment was not found.
    echo.
    echo Create it inside the project folder with:
    echo py -m venv .venv
    echo.
    echo Then install the dependencies:
    echo .venv\Scripts\python.exe -m pip install -r requirements.txt
    echo.
    pause
    exit /b 1
)

echo Starting TracePilot...
echo API: http://127.0.0.1:8000
echo Swagger documentation: http://127.0.0.1:8000/docs
echo.
echo Keep this window open while using TracePilot.
echo Press Ctrl+C to stop the server.
echo.

"%PYTHON%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000

echo.
echo TracePilot has stopped.
pause
