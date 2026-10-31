> Current setup and login: `../START_HERE_V42.md` and `../android-app/BUILD_APK.md`. The hardware/phone checks below remain reference material.

# Guardian X V26.1 — Build and phone UI checks

## What was changed
The native Android UI now matches the website App Center's cyan/navy palette, section headings, cards, symbols and role-gated navigation. Native icons are rendered in `GxIconView.java` without external fonts or an icon dependency. The server and GSM firmware retain the V26 behavior.

## Windows 11: Build an APK with Android Studio
1. Download/update **Android Studio** and install Android SDK Platform **35**, Android SDK Build-Tools, and a Java 17-compatible Gradle environment via the Studio SDK Manager.
2. Extract the V26.1 ZIP, then open **`android-app`** as a project in Android Studio.
3. Allow Gradle sync. **Internet is needed for one-time Gradle/Android plugin downloads**; the distributed source intentionally does not contain a prebuilt APK.
4. Choose **Build → Build Bundle(s)/APK(s) → Build APK(s)** or run `gradlew.bat assembleDebug` from the project folder on Windows.
5. The typical output is `android-app/app/build/outputs/apk/debug/app-debug.apk` once a build has actually succeeded. Do not expect it to exist before building.
6. Install on Android phone; grant notification permission. Make your Windows server available via the computer's LAN IP (not `127.0.0.1` on the phone), or use `http://10.0.2.2:8000` in the Android Emulator.
7. Sign in with customer credentials. Open the App Center and verify **Live Dashboard, Device Health, Incident History, GSM Calling & SMS, Evacuation & Voice, and Account**. Sign in as Admin and confirm extra staff/deployment controls.

## Checklist for Android Studio profiler (real device)
- Repeat cold app start 5 times: no ANR/crash, no missing symbols, and no text clipping on small phone widths.
- Scroll App Center 10 times slowly/quickly: use Android Studio **Profiler / System Trace** to inspect missed frames, jank, long UI-thread work. Do not claim a 60fps pass without measuring.
- Open GSM page when **no modem** is attached: honest `NOT REPORTED` display, no dummy success status.
- Generate simulated incident from Admin (explicitly DEMO). Confirm customer receives notification if foreground service is enabled, opening incident details and photo (when available), then acknowledgment.
- After emergency clears, confirm pulse/overlay stop and no repeated/recycled notifications.
- Put phone in background, lock it, disconnect/reconnect Wi-Fi and test battery-saving mode. Some Android versions stop foreground services; independent local fire alarm/GSM must remain primary.
- Check font scaling 1.3× and 1.5×, screen reader labels, accessibility contrast, tapping each 72dp menu row, and Android 13+ notification permission.

## SIM800L and yearly/enterprise SIM notes
Use a voice/SMS-enabled commercial or M2M SIM with **2G GSM service** and normal outgoing calling/SMS ability. A data-only IoT SIM is **not** sufficient for calling; VoLTE on 4G does **not** make a SIM800L a 4G modem. Verify adequate 2G coverage and activation/validity throughout the year. SMS and call tariffs are operator/contract-specific; very low usage is possible but status checks and actual outbound test calls are essential. Server/App use Wi-Fi/internet independently of the GSM SIM. Field-test a real SIM and regulated ~4.0V power supply (with peaks up to ~2A) before relying on this route.

## Evidence and limitations
- `V26_1_UI_SELF_CHECK.py`: 33/33 checks in this environment (native source contracts, role guards, Java callbacks and web syntax). **Not** an Android compiler or runtime test.
- `V26_GSM_SELF_TEST.py`: existing 23/23 integration/API checks passed.
- Browser layout render: 13 web App Center cards; no horizontal overflow at tested mobile or desktop widths. Browser screenshot obtained via CSS/HTML render, not a signed-in live API browser session.
- Direct Android APK run was **blocked** because Android SDK/emulator and bundled Gradle wrapper JAR are unavailable here; network resolution also failed when the Gradle wrapper tried to bootstrap. No measured Android FPS, animation frame pacing or device crash test.
- `V26_1_ANDROID_UI_DESIGN_PREVIEW.png` is a conceptual visual preview of the native layout, **not** a screenshot from a phone/emulator.

This remains a controlled safety pilot. A certified fire safety installation requires independent local alarm hardware, approved evacuation plan, proper power/failure supervision and qualified commissioning.
