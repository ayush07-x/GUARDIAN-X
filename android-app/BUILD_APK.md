# Android V43 build and connection

Open this `android-app` folder in Android Studio. Use JDK 17, Android SDK 35 and the included Gradle 8.9 wrapper. The wrapper downloads dependencies when needed. Never copy machine-specific SDK paths into a distributed source archive.

## Customer release

Deploy the backend at your real HTTPS origin first. Put this property in your local `~/.gradle/gradle.properties`, or pass it with `-P`:

```properties
GUARDIAN_SERVER_URL=https://YOUR_REAL_SERVICE_HOST
```

Replace the placeholder with a real service. No trailing path, `/api`, query, credentials or fragment is accepted. This address is public app configuration, not an API key. Keep credentials out of it.

```sh
./gradlew assembleRelease -PGUARDIAN_SERVER_URL=https://YOUR_REAL_SERVICE_HOST
```

The release gate rejects a missing or non-HTTPS origin. Configure your own signing key in Android Studio for an installable signed release. The packaged endpoint takes priority over old saved setup; changing it invalidates the saved app session. The normal customer flow is open → login → assigned customer home, or saved-session validation → home.

## Local development / pilot

```sh
./gradlew assembleDebug
```

Windows: `BUILD_APK_WINDOWS.bat`.

Without a configured origin the login page says setup is pending. Tap **Connection help → Installer setup**, enter the trusted local server address and Test & Save. Local HTTP is allowed only for private/loopback addresses in debug builds. Auto Discover and Emulator Host are restricted to these installer debug tools. No credentials are sent during connection testing.

A configured origin locks the app to that service. Unconfigured builds require signing out before changing service. Session data and background monitoring are cleared when setup changes.

**V43 packaged build:** `APK/GUARDIAN_X_V43_DEBUG.apk` was freshly compiled from this source with JDK 17, SDK 35 and Gradle 8.9. It is versionName **43.0**, versionCode **430**. It has no default server origin and is a test/pilot debug build. Build your own signed release for customer distribution.

Build output: `app/build/outputs/apk/debug/app-debug.apk`. Install it on a test phone. A debug build is not a signed customer release.

## Notifications and phone checks

Supply your own `app/google-services.json` plus matching backend Firebase configuration for native push. Without that configuration, do not assume Firebase delivery works. Test any enabled foreground polling monitor separately.

Verify fresh install, saved login, wrong password, server unavailable, two customer accounts, plan expiry, node/sensor selection, graph gaps, notification permissions, incident/photo/PDF opening and font scaling. The server remains authoritative for roles and customer access. A phone check and physical hardware commissioning are separate from compilation.
