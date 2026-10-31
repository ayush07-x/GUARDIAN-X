# Guardian X V42 — Red & Blue Experience

Build: `GUARDIAN-X V42 RED BLUE EXPERIENCE`. Prepared 29 October 2026. Extends V41; sensor, incident, subscription and gateway safety contracts are retained.

## Customer dashboard

Temperature, flame and smoke are the three primary sensor cards. A device selector sits directly above them; humidity, motion and SOS are available through More sensors. Current live/fault state is preserved: unknown, missing, stale or failed readings are not fabricated as healthy values. Smoke is labelled as a raw sensor value, not a calibrated concentration.

Trend charts use a quiet area fill, a selectable 15-minute/1-hour/6-hour/24-hour window, labelled values and gaps where samples are absent. Binary channels use steps rather than interpolated curves. The chart shows per-interval peaks; web retains its exact-data table. Urgent safety actions remain above routine telemetry. Map/check/contact shortcuts sit in a compact disclosure, with further native readiness tools below readings. Customer navigation remains Home, Incidents, Support, Billing, Settings.

## Workspace and visual system

Web Workspace replaces the old flat launcher with a red-blue hero, school setup shortcuts, search, result counts and four internal task groups. Native Android gains a searchable full-screen Workspace with grouped, role-aware tools. Existing account, device, map, response, billing and support actions are reused. Advanced administration remains accessible. Installer physical placement verification still uses the web workflow; native verified-map viewing does not claim to edit or confirm placement.

Twenty-one original editable SVG icons use metal-like blue/red/silver shading; matching raster resources serve native Android. Home, navigation, sensor and workspace icons share the same visual language. The existing Guardian X app shield is retained. Neutral panels and red-blue accents replace the blue-only presentation. Danger stays red, faults amber, normal/unknown monitoring uses its semantic labels.

Brief entry/press/hover transitions are limited to ordinary interaction. Legacy travelling border and ambient loops are retired. Emergency and reduced-motion states suppress decorative motion. Responsive web layouts were checked down to 320 px; native sensor cards stack on narrow screens or large font settings.

## Verification on this source

| Check | Result |
| --- | --- |
| Ten web DOM suites (including 26 new experience checks) | 299 passed |
| Targeted Python customer-home and V41 safety regression suites | 26 passed |
| Chromium layout/interaction assertions, mock API fixtures | 24 passed; no page errors |
| Customer and admin viewport widths | 320, 390, 768, 1024, 1440 px; no horizontal page overflow |
| Android `assembleDebug`, version 42.0 / code 420 | Build successful |

Browser inspection covered customer/admin desktop and mobile, primary cards, step chart, extra sensors, search recovery, reduced motion and emergency animation suppression. These screens used development fixtures, not real school data. Android was compiled but was not visually tested on an emulator or physical phone. No frame-rate, live push/SMS, carrier receipt, sensor, battery, camera, alarm wiring or commissioning results are claimed. The broader backend/firmware results in V41 notes are historical; they were not rerun for this UI release. Python tests emitted existing FastAPI lifecycle deprecation warnings.

## Preserved safety and deployment boundaries

- Queued, Submitted, authenticated app receipt (Delivered) and explicit Acknowledged remain separate. SMS/browser delivery receipts are unavailable in the included implementation; accepted submission is not called delivered.
- Physical location verification, original incident map snapshots, access isolation and constrained AI explanation remain. No generated route or all-clear instruction is introduced.
- Seven-day commercial grace, repeated in-app renewal notices and reviewed handover remain separate from essential emergency access. Local alarms have no subscription dependency.
- Normal customer startup remains login-first. The included APK is an unconfigured debug/pilot build; use Connection help → Installer setup for a trusted local pilot. A customer release needs the actual deployed HTTPS origin, your signing key and optional matching Firebase configuration. No real server, payment or notification transport is invented.

## Cleanup and upgrade

Removed the superseded V41 packaged APK, V41 start guide and V41 build verification text; replaced them with current equivalents. Removed duplicate launcher presentation and the redundant customer guide block. Kept active version-suffixed dependencies, supported firmware variants, safety migrations, historical V41 architecture notes and regression tests. Build caches, local SDK settings, credentials, runtime databases and QA screenshots are excluded from the archive. See `CLEANUP_MANIFEST.json`.

Back up database/configuration, maps, incident media, device credentials and Android signing keys before testing in a separate extracted folder. This release changes presentation and the build label, not the established V41 data migration. Reload the web app to activate the V42 service-worker shell cache. Complete physical-phone and on-site checks before customer distribution.
