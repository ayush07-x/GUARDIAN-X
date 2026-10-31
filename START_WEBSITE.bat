@echo off
rem GUARDIAN-X V43 CLEAR CUSTOMER EXPERIENCE
setlocal
cd /d "%~dp0"
if not exist ".env.local" (
  echo [FIRST RUN] Create a secure local Admin configuration first.
  call "%~dp0FIRST_RUN_SETUP.bat"
  if errorlevel 1 exit /b 1
)
start "GUARDIAN-X SERVER" cmd /k ""%~dp0RUN_LOCAL_SERVER.bat""
rem Wait until FastAPI answers /health before opening the browser.
powershell -NoProfile -Command "$ok=$false;for($i=0;$i -lt 40;$i++){try{$r=Invoke-RestMethod 'http://127.0.0.1:8000/api/system/contract' -TimeoutSec 1;if($r.build -eq 'GUARDIAN-X V43 CLEAR CUSTOMER EXPERIENCE' -and $r.frontend_contract -eq 26){$ok=$true;break}}catch{};Start-Sleep -Milliseconds 500};if(-not $ok){exit 1}"
if errorlevel 1 (
  echo [ERROR] V43 backend did not become ready. Stop any older Uvicorn server on 8000.
  pause
  exit /b 1
)
start "GUARDIAN-X WEBSITE" "http://127.0.0.1:8000/"
