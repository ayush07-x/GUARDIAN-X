@echo off
setlocal
set APP_HOME=%~dp0
if "%JAVA_HOME%"=="" (
  if exist "%ProgramFiles%\Android\Android Studio\jbr\bin\java.exe" set "JAVA_HOME=%ProgramFiles%\Android\Android Studio\jbr"
)
if "%JAVA_HOME%"=="" (
  echo [GUARDIAN-X] Java not found. Install/open Android Studio first.
  exit /b 1
)
set WRAPPER_JAR=%APP_HOME%gradle\wrapper\gradle-wrapper.jar
if not exist "%WRAPPER_JAR%" (
  echo [GUARDIAN-X] Preparing Gradle Wrapper 8.9...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$u='https://raw.githubusercontent.com/gradle/gradle/v8.9.0/gradle/wrapper/gradle-wrapper.jar'; Invoke-WebRequest -UseBasicParsing -Uri $u -OutFile '%WRAPPER_JAR%'"
  if errorlevel 1 (
    echo [GUARDIAN-X] Could not download Gradle Wrapper. Android Studio can still build after Gradle sync.
    exit /b 1
  )
)
"%JAVA_HOME%\bin\java.exe" -classpath "%WRAPPER_JAR%" org.gradle.wrapper.GradleWrapperMain %*
endlocal
