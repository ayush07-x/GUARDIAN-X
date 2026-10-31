# V43 validation — 30 October 2026

Source base: `GUARDIAN_X_V42_1_MULTI_SECTOR_UPDATED_SOURCE.zip`.

## Completed

- Backend regression suite: **106 passed**; new V43 tests: **5 passed** (**111 total**). FastAPI lifecycle deprecation warnings remain; no test failures.
- Web DOM interaction suites: **319 passed** across 11 suites. The customer-home, safety and V43 suites were rerun after the final freshness/facility changes and passed. These use mocked network responses.
- Android: `assembleDebug` **BUILD SUCCESSFUL**, JDK 17 / Gradle 8.9 / compile SDK 35. Final build: 35 actionable tasks, 4 executed and 31 up-to-date.
- APK signature verification passed with `apksigner verify`. Manifest verified with `aapt`: `com.guardianx.mobile`, version **43.0 (430)**, min SDK **26**, target SDK **35**. Hindi labels are packaged in APK assets.
- Delivery archive integrity checked; no build caches, customer database, private signing key, live credentials or obsolete APK included.

| DOM suite | Passed checks |
|---|---:|
| `check_billing_v38.cjs` | 33 |
| `check_command_ui.cjs` | 20 |
| `check_customer_home_v39.cjs` | 41 |
| `check_customer_ux_v43.cjs` | 20 |
| `check_experience_v42.cjs` | 26 |
| `check_fleet_ui.cjs` | 31 |
| `check_operations_ui.cjs` | 29 |
| `check_overview_v36.cjs` | 27 |
| `check_response_ui.cjs` | 22 |
| `check_safety_v41.cjs` | 24 |
| `check_spatial_v37.cjs` | 46 |

## Coverage of new behavior

Fresh/expired/absent/fault sensor values, unknown self-diagnostics, calibration evidence, normalized smoke versus explicitly supplied raw input, preserved zero readings, bilingual explanation and label restoration, contrast persistence, support draft selection, 24-hour history requests, reviewed floor/room selection, validated dialer links, incident-owner authorization, emergency contact after commercial expiry, nested assets, path containment, late-response and logout isolation.

## Not verified in this run

- Final browser visual refresh: automatic approval review rejected the action because of a usage limit. Current V43 layout has DOM checks; a completed visual browser review is not claimed.
- No physical phone/emulator UI test, assistive technology test, installed sensor calibration, live local alarm, push/SMS/call delivery or site commissioning test.
- APK is an unconfigured **debug/pilot build**. A production HTTPS origin, production signing and any Firebase configuration must be supplied by the owner.
- Core customer labels and reading explanations support Hindi. Advanced technical screens and some detailed records remain English.
- Invoice issuance and online payment integration are not implemented. Invoice and renewal actions create/request follow-up only.

## APK integrity

`android-app/APK/GUARDIAN_X_V43_DEBUG.apk`

SHA-256: `39b9ae0783262094733bf0a113d2816d66e4a583473ccc4b4ddf95f7d9280a90`
