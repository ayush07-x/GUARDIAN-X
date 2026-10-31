@echo off
setlocal
cd /d "%~dp0"
python FIRST_RUN_SETUP.py
if errorlevel 1 (
  echo [ERROR] Setup did not complete. Fix the problem shown above.
  pause
  exit /b 1
)
echo [OK] Setup finished.
pause
