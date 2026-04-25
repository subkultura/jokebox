@echo off
REM Jokebox Startup Script for Windows
REM This script starts the Jokebox server

setlocal EnableDelayedExpansion

set "SCRIPT_DIR=%~dp0"
cd /d "%SCRIPT_DIR%"

REM Configuration
set "PORT=%JOKEBOX_PORT:8000%"
set "HOST=%JOKEBOX_HOST:0.0.0.0%"

echo 🎵 Starting Jokebox...

REM Check if virtual environment exists
if exist ".venv\Scripts\activate.bat" (
    echo Activating virtual environment...
    call .venv\Scripts\activate.bat
) else if exist "venv\Scripts\activate.bat" (
    echo Activating virtual environment...
    call venv\Scripts\activate.bat
)

REM Install dependencies if needed
python -c "import fastapi" 2>NUL
if errorlevel 1 (
    echo Installing dependencies...
    uv sync
)

REM Create music directory if it doesn't exist
if not exist "music" mkdir music
if not exist "frontend\assets\covers" mkdir frontend\assets\covers

REM Start the server
echo 🚀 Starting server on http://%HOST%:%PORT%
start "Jokebox Server" python -m uvicorn backend.app.main:app --host %HOST% --port %PORT% --reload

echo.
echo ✅ Jokebox is running!
echo    Web Interface: http://localhost:%PORT%
echo    Admin Panel:   http://localhost:%PORT%/admin
echo.
echo Press any key to stop...
pause > nul

echo 🛑 Stopping Jokebox...
taskkill /F /FI "WINDOWTITLE eq Jokebox Server" >NUL 2>&1

endlocal
