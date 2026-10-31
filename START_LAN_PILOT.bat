@echo off
setlocal EnableExtensions
cd /d "%~dp0"
echo.
echo GUARDIAN-X V30 - PRIVATE LAN HARDWARE PILOT
 echo WARNING: This exposes the local dashboard to devices on reachable LAN interfaces.
echo Do not run this on a public/untrusted network or with demo credentials.
echo.
rem Refuse LAN binding until explicit safe credentials and stable signing secret are present.
powershell -NoProfile -NonInteractive -Command "$p='.env.local'; if(-not (Test-Path $p)){Write-Host '[ERROR] .env.local not found';exit 1};$settings=@{};foreach($line in Get-Content $p){if($line -match '^\s*([^#][^=]+)=(.*)$'){$settings[$matches[1].Trim()]=$matches[2].Trim()}};$pw=$settings['GUARDIAN_BOOTSTRAP_PASSWORD'];$secret=$settings['GUARDIAN_AUTH_SECRET'];if(!$pw -or $pw.Length -lt 12 -or $pw -eq 'ayush158'){Write-Host '[ERROR] Change demo admin password to 12+ characters before LAN exposure.';exit 1};if(!$secret -or $secret.Length -lt 32 -or $secret.StartsWith('REPLACE')){Write-Host '[ERROR] Set a stable random GUARDIAN_AUTH_SECRET of 32+ characters in .env.local';exit 1};Write-Host '[OK] LAN password and signing secret are configured';"
if errorlevel 1 (pause & exit /b 1)
echo.
echo [TIP] Use ipconfig to find the laptop's 192.168.x.x address.
echo [TIP] Configure the ESP32 to POST to that address, NOT 127.0.0.1.
echo [TIP] Scope the Windows Firewall inbound rule to your trusted private subnet only.
echo [TIP] Use HTTPS with a trusted certificate for any public deployment.
echo.
python -c "import fastapi, uvicorn, reportlab" >nul 2>&1
if errorlevel 1 (echo [ERROR] Run INSTALL_DEPENDENCIES.bat first. & pause & exit /b 1)
python -m uvicorn main:app --host 0.0.0.0 --port 8000
pause
