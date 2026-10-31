# V43 — Clear customer experience

Built on V42.1 multi-sector source. This release applies the supplied review recommendations while retaining account authorization, multiple facilities, incident ownership history, escalation records, independent local alarms and existing detection thresholds.

- Added `guardian_reading_ux.py`: per-channel measurement, unit, self-reported condition, calibration evidence, timestamp and English/Hindi explanation. Unknown diagnostics are not treated as healthy. Flame absence is not a safety conclusion.
- Persisted only explicitly supplied `smoke_raw` in an additive nullable database column. The existing normalized 0–100 smoke index and detection algorithm remain unchanged; historical raw values are not reconstructed.
- Web and native Home age readings using the server snapshot plus monotonic elapsed time. Readings expire after 15 seconds even if a subsequent request stalls. Connectivity remains a distinct 30-second window. Unknown values stay unavailable; trends preserve gaps.
- Added owner-scoped `/api/safety/contact`, available for authorised incident access after commercial expiry. Customer UI opens a validated telephone dialer; it never places a call automatically. The existing readiness profile is the contact source.
- Added floor filters using physically reviewed locations and room labels in web and Android. Incident actions retain existing optimistic acknowledgement rules and historical map snapshots.
- Added prefilled support issue forms, contact access, invoice requests with an explicit unissued state, language and contrast preferences, larger Android navigation and sensor cards. No invoice generation or payment integration is claimed.
- Fixed nested `/assets/...` delivery with a resolved-path containment check; updated shell cache, backend version and Windows launcher build checks together.

The APK is an unconfigured debug/pilot build, not a signed production customer release. Core customer labels and reading explanations support Hindi; advanced technical workflows and some detailed records remain English. See `V43_VALIDATION.md` for the actual checks and remaining limits.
