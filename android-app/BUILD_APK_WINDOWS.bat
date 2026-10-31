@echo off
setlocal
cd /d "%~dp0"
call CHECK_ANDROID_ENV.bat
if errorlevel 1 exit /b 1
if not exist "gradlew.bat" (
  echo [ERROR] gradlew.bat missing.
  exit /b 1
)
call gradlew.bat assembleDebug
if errorlevel 1 (
  echo.
  echo [GUARDIAN-X] Build failed. Re-run from Android Studio and use Build > Make Project to see the full Gradle error.
  exit /b 1
)
echo.
echo [SUCCESS] APK: app\build\outputs\apk\debug\app-debug.apk
pause
