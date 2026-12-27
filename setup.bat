@echo off
setlocal EnableExtensions
title DocMorph Setup

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"

echo ============================================================
echo   DocMorph - Smart Document Toolkit (Windows Setup)
echo ============================================================
echo.

REM --- 1. Check Python 3.12+ ---
where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not on PATH.
    echo         Install Python 3.12+ from https://www.python.org/downloads/
    exit /b 1
)
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)"
if errorlevel 1 (
    echo [ERROR] Python 3.12 or newer is required.
    python --version
    exit /b 1
)
for /f "delims=" %%V in ('python --version') do echo [OK] %%V

REM --- 2. Check Node.js 20+ & npm ---
where node >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Node.js is not installed or not on PATH.
    echo         Install Node.js 20+ LTS from https://nodejs.org/
    exit /b 1
)
node -e "process.exit(parseInt(process.versions.node.split('.')[0], 10) >= 20 ? 0 : 1)"
if errorlevel 1 (
    echo [ERROR] Node.js 20 or newer is required.
    node --version
    exit /b 1
)
for /f "delims=" %%V in ('node --version') do echo [OK] Node.js %%V

where npm >nul 2>&1
if errorlevel 1 (
    echo [ERROR] npm is not available on PATH.
    exit /b 1
)

REM --- 3. Backend virtualenv & dependencies ---
echo.
echo [1/2] Setting up backend virtual environment...
if not exist "%ROOT%\backend\.venv\Scripts\python.exe" (
    python -m venv "%ROOT%\backend\.venv"
    if errorlevel 1 (
        echo [ERROR] Failed to create Python virtual environment.
        exit /b 1
    )
)
"%ROOT%\backend\.venv\Scripts\python.exe" -m pip install --upgrade pip >nul
if errorlevel 1 (
    echo [ERROR] Failed to upgrade pip in virtual environment.
    exit /b 1
)
"%ROOT%\backend\.venv\Scripts\python.exe" -m pip install -r "%ROOT%\backend\requirements.txt"
if errorlevel 1 (
    echo [ERROR] Failed to install backend dependencies.
    exit /b 1
)
echo [OK] Backend dependencies installed.

REM --- 4. Frontend dependencies via lockfile ---
echo.
echo [2/2] Installing frontend dependencies (npm ci)...
pushd "%ROOT%\frontend"
if exist "package-lock.json" (
    call npm ci
) else (
    call npm install
)
if errorlevel 1 (
    popd
    echo [ERROR] Failed to install frontend dependencies.
    exit /b 1
)
popd
echo [OK] Frontend dependencies installed.

REM --- 5. Optional system dependency checks ---
echo.
echo Checking optional external tools...

set "LO_FOUND=0"
where soffice >nul 2>&1 && set "LO_FOUND=1"
if exist "C:\Program Files\LibreOffice\program\soffice.exe" set "LO_FOUND=1"
if exist "C:\Program Files (x86)\LibreOffice\program\soffice.exe" set "LO_FOUND=1"
if "%LO_FOUND%"=="1" (
    echo [OK] LibreOffice detected.
) else (
    echo [INFO] LibreOffice not found (optional - needed for Word preview, .doc conversion, Unicode TXT/MD-^>PDF).
    echo        Install with: winget install TheDocumentFoundation.LibreOffice
)

set "TESS_FOUND=0"
where tesseract >nul 2>&1 && set "TESS_FOUND=1"
if exist "C:\Program Files\Tesseract-OCR\tesseract.exe" set "TESS_FOUND=1"
if "%TESS_FOUND%"=="1" (
    echo [OK] Tesseract OCR detected.
    if exist "%LOCALAPPDATA%\DocMorph\tessdata\hin.traineddata" (
        echo [OK] Hindi ^(hin^) pack found in user-local tessdata.
    ) else (
        echo [INFO] Optional Hindi/Gujarati packs can be placed in %LOCALAPPDATA%\DocMorph\tessdata
    )
) else (
    echo [INFO] Tesseract OCR not found (optional - needed for OCR Scanner and Extract Text Mode B).
    echo        Install with: winget install UB-Mannheim.TesseractOCR
)

echo.
echo ============================================================
echo   Setup complete! Run start.bat to launch DocMorph.
echo ============================================================
endlocal
exit /b 0
