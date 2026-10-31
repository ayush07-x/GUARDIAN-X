# Guardian X V42.1 — Multi-sector customer experience changelog

Based directly on the existing **Guardian X V42 Red & Blue Experience complete source archive** from the Guardian X Library, not a generated demo application. The original V42 APK was removed because it cannot represent these new changes.

## Implemented in existing source

1. The backend now stores `school`, `hospital`, `office`, `coaching`, `commercial`, `home`, and `other` as distinct facility types. Prior `other` registrations are not guessed or automatically relabeled; administrators can explicitly reclassify them using the existing authorized facility-type workflow.
2. The authenticated `/api/customer/home` endpoint supports optional `building_id` filtering; it verifies the selected site against the customer’s server-side assigned facilities. Its response contains actual registered name and `site_type` and returns only the site's devices on scoped calls. When not scoped, the prior endpoint remains compatible.
3. The `/api/safety/home` endpoint supports optional server-authorized `building_id` filtering of device diagnostics, physical safety checks, monitoring summaries and incident review items. Emergency notifications, independent local alarms and fire thresholds were not changed. A legacy incident with no recorded building might still be attributed by its current device registration; prefer verified event-time location.
4. Customer Android Home now shows dynamic headings (**My School, My Hospital, My Office, My Institute, My Home, My Building, My Facility**) and the registered property name, rather than concatenating property names or hardcoding a school.
5. Customer accounts assigned multiple sites receive a facility switcher. Visible sensor cards, device list, health summaries and trend selection follow the active property, with authentication and permissions enforced in the backend. The global incident centre remains available to review incidents across a customer's authorized sites.
6. The customer dashboard displays connected/offline/fault device counts, latest **physical** sensor timestamp, temperature/smoke/flame plus optional sensors, device health and available sensor fusion/predictive values. Missing/stale/uncalibrated measurements are not shown as normal or safe.
7. Context labels identify typical locations for schools, hospitals, offices, institutes, homes and commercial buildings. Facility map entry uses the active property; installer confirmation remains necessary.
8. Generic facility-oriented terminology replaces school-only headings in Customer safety, Admin/Team Workspace, new site entry, map empty state and the web facility-type dropdown.
9. Shared primary blue/red/dark surface palette adjusted to the requested V42 values. Existing original shield, native icons, animations, access roles, billing, support, incident evidence and PDF workflows are preserved rather than replaced.
10. Android app version bumped to **42.1-multisector**, versionCode **421**; regression tests added for supported sectors, per-property isolation, and safe absent risk indicators.

## Deliberately not claimed as completed

- A *new* compiled V42.1 APK, emulator/phone testing, actual frame timing, hardware testing, Firebase/GSM real delivery, smoke/flame calibration, safety certification or deployment.
- Full visual reimplementation of every Admin, Support, Billing and Settings screen; the existing working flows remain, and changes focused on the multi-sector customer core and facility terminology.
- A new 3D asset collection or independently measured 60/90 Hz animation results; existing V42 3D-style assets and motion components remain in place.
- Site-specific patient records, building automation, or AI-approved evacuation routes were not introduced.

## Changed files

See the exact file manifest at `docs/V42_1_CHANGED_FILES.txt`.

## Safe local deployment

1. Back up production database/media, mobile config and device credentials; never overwrite those with this source ZIP.
2. Update the Python backend together with the Android app; V42.1 customer and safety building filters require the updated backend.
3. Build and test an updated APK using `android-app/BUILD_APK.md`. Reuse the Android application ID and signing identity as appropriate to safely update an installation.
4. Verify a test customer account for each facility type and one account with multiple properties. Check 401/403 protection, stale measurements, map access and incident acknowledgement.
5. Recommission real safety systems independently. Android UI is not a certified fire-alarm system and is not the sole emergency notification channel.
