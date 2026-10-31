# Guardian X V42.1 — verification record

- Source input: existing V42 complete source ZIP from Guardian X Library, containing Java Android app, FastAPI backend, firmware/web assets, existing V42 3D-style PNGs and an older V42 debug APK.
- Environment: Python 3.13, JDK 21 present, **Android SDK/Gradle distribution not installed**; Android build was not executable here.
- Python syntax check (`python -m py_compile`): **passed**.
- Backend unit/integration tests (`python -m pytest -q`): **106 passed**, 624 FastAPI deprecation warnings, approximately 32 seconds. Includes tests on authentication, billing, incidents, response, maps, safety, existing sensor readings and newly added multi-sector authorization and isolation tests.
- `FacilityUi.java` with plain JDK javac: **compiled**. All Android Java sources were parsed by `javac` for obvious syntax errors, but type checking cannot complete without Android SDK/dependencies. This is **not** an Android APK compilation or UI test.
- Device/emulator test: **not performed**.
- Actual APK: **not built**. The old V42.0 debug APK is excluded to avoid any false new-build claim.
- Runtime limits: no real sensors, gateways, alarms, SIM800L/FCM/push transport or production tenants were used in tests.

## Build on a Windows workstation

- Install Android Studio, JDK 17 and Android SDK 35; open `android-app/` and sync Gradle 8.9 / Android Gradle Plugin 8.7.3.
- Use `android-app/BUILD_APK_WINDOWS.bat` or `gradlew.bat assembleDebug` from `android-app/`.
- Debug output: `android-app/app/build/outputs/apk/debug/app-debug.apk`.
- For a customer release, configure an actual deployed HTTPS `GUARDIAN_SERVER_URL`, build and sign with your own key; inspect `android-app/BUILD_APK.md`.
- Test on a real phone before deploying; verify that the backend is updated and all facilities are assigned by the administrator.
