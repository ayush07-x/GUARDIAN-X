@echo off
setlocal
echo ================================================
echo GUARDIAN-X ANDROID ENVIRONMENT CHECK
ECHO ================================================
echo.
where java >nul 2>&1 && (java -version) || echo [ERROR] Java not found.
if exist "%LOCALAPPDATA%\Android\Sdk" (
  echo [OK] Android SDK candidate: %LOCALAPPDATA%\Android\Sdk
) else if exist "%ANDROID_HOME%" (
  echo [OK] ANDROID_HOME: %ANDROID_HOME%
) else (
  echo [WARN] Android SDK path not detected. Open Android Studio ^> Tools ^> SDK Manager.
)
if exist "%ProgramFiles%\Android\Android Studio\jbr\bin\java.exe" echo [OK] Android Studio bundled JDK found.
if exist "%LOCALAPPDATA%\Android\Sdk\platforms\android-35" echo [OK] Android SDK Platform 35 found.
if exist "%LOCALAPPDATA%\Android\Sdk\build-tools" echo [OK] Android Build Tools directory found.
if exist "%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe" echo [OK] ADB found.
echo.
echo Required project settings: compileSdk 35, targetSdk 35, Java 17 language level.
echo Open the android-app folder in Android Studio and run the Debug build.
pause
