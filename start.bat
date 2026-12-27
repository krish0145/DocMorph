@echo off
setlocal EnableExtensions
title DocMorph Launcher

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"

if not exist "%ROOT%\backend\.venv\Scripts\uvicorn.exe" (
    echo [ERROR] Backend environment not found. Run setup.bat first.
    exit /b 1
)
if not exist "%ROOT%\frontend\node_modules" (
    echo [ERROR] Frontend dependencies not found. Run setup.bat first.
    exit /b 1
)

REM --- Check port availability (do not kill unrelated processes) ---
netstat -ano | findstr ":8000 " | findstr "LISTENING" >nul 2>&1
if not errorlevel 1 (
    echo [WARN] Port 8000 is already in use. Backend will NOT be started twice.
) else (
    echo Starting DocMorph Backend on http://127.0.0.1:8000 ...
    start "DocMorph Backend" /D "%ROOT%\backend" "%ROOT%\backend\.venv\Scripts\uvicorn.exe" app.main:app --host 127.0.0.1 --port 8000
)

netstat -ano | findstr ":5173 " | findstr "LISTENING" >nul 2>&1
if not errorlevel 1 (
    echo [WARN] Port 5173 is already in use. Frontend will NOT be started twice.
) else (
    echo Starting DocMorph Frontend on http://127.0.0.1:5173 ...
    start "DocMorph Frontend" /D "%ROOT%\frontend" cmd /k npm run dev
)

echo.
echo ============================================================
echo   DocMorph Local URLs
echo   Frontend : http://127.0.0.1:5173/
echo   Backend  : http://127.0.0.1:8000/
echo   API Docs : http://127.0.0.1:8000/docs
echo.
echo   Close the "DocMorph Backend" and "DocMorph Frontend"
echo   windows (or press Ctrl+C inside them) to stop cleanly.
echo ============================================================
endlocal
exit /b 0
