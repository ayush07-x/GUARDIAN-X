@echo off
rem GUARDIAN-X V43 CLEAR CUSTOMER EXPERIENCE
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
if not exist ".env.local" (
  echo [ERROR] Run FIRST_RUN_SETUP.bat to choose a strong Admin password first.
  pause
  exit /b 1
)

rem V30: Configuration comes from .env.local (loaded by main.py) or shell variables.
rem Never override production secrets with hardcoded local credentials here.
rem For real deployment use HTTPS/Caddy and GUARDIAN_PRODUCTION=true.

for /f "usebackq delims=" %%B in (`powershell -NoProfile -Command "try { (Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/system/contract' -TimeoutSec 2).build } catch { '' }"`) do set "RUNNING_BUILD=%%B"
if /I "!RUNNING_BUILD!"=="GUARDIAN-X V43 CLEAR CUSTOMER EXPERIENCE" (
  echo.
  echo [OK] GUARDIAN-X V43 CLEAR CUSTOMER EXPERIENCE is already running on port 8000.
  start "" "http://127.0.0.1:8000/"
  exit /b 0
)
if defined RUNNING_BUILD (
  echo.
  echo [ERROR] Another GUARDIAN-X backend is already using port 8000.
  echo         Detected build: !RUNNING_BUILD!
  echo.
  echo Stop the older Uvicorn window with CTRL+C, then run this file again.
  echo Do NOT start a second Uvicorn server on port 8000.
  pause
  exit /b 1
)

echo.
echo ================================================================
echo   GUARDIAN-X V43 CLEAR CUSTOMER EXPERIENCE CURRENT SERVER
echo   Folder: %CD%
echo   Local API: http://127.0.0.1:8000
echo   Website:   http://127.0.0.1:8000/
echo ================================================================
echo.
python -c "import fastapi, uvicorn, reportlab, PIL" >nul 2>&1
if errorlevel 1 (
  echo [SETUP] Required Python packages are missing. Installing from requirements.txt...
  python -m pip install -r requirements.txt
  if errorlevel 1 (
    echo [ERROR] Dependency installation failed. Run INSTALL_DEPENDENCIES.bat and review the output.
    pause
    exit /b 1
  )
)
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
pause
