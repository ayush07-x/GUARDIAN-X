# Guardian X V41 — Verified School Safety

Build: `GUARDIAN-X V41 VERIFIED SCHOOL SAFETY`. Prepared 22 October 2026. Extends the existing V40 authenticated backend, Android/web clients, gateway and local node architecture.

## Delivered changes

- Action-first Home with physical-device freshness, pending incidents, faults, overdue maintenance, inspections/system tests and drill readiness. No fabricated last test or healthy status for unknown components. Danger is red; faults/overdue work amber. Five customer navigation destinations remain.
- Guardian Spatial: administrator installer review of the exact uploaded map file/version/page, actual point and floor/room. Explicit physical confirmation required. Map edits invalidate current verification. Incident owner and location/file/hash snapshot remain fixed for historical evidence. API/client guards reject stale map version/file pairs, including upload races.
- Clear explanations from recorded sensor facts. Optional AI can select known fact keys; generated route instructions/prose are discarded. Missing/failed channels do not become normal readings. Generic reviewed voice drafts replace automatic named-exit/stair/all-clear scripts. No automatic route recommendation from a published map.
- Durable native notification queue: frozen incident recipient plan, explicit responder grants, scheduled backup escalation, bounded retries and leases for concurrent workers. Backup jobs stop after acknowledgement; registration/session/access is rechecked. An unconfigured transport remains queued. Late receipts after ambiguous send outcomes are accepted only with matching authenticated recipient/binding/nonce. A receipt is not acknowledgement.
- Gateway `.sms` audit outbox records QUEUED, SUBMITTED with modem `+CMGS` reference, FAILED before attempted sending, or UNKNOWN without a reference. Uploaded under the node credential, idempotently bound to the node/local event/attempt. Timestamps are labelled server observed. Local alarm activation remains independent of this audit path and billing.
- Browser push records submission/outcome, with no delivery claim. It remains an optional best-effort channel; durable retries/escalation apply to native push. Existing foreground polling can show incident alerts but does not manufacture a push/SMS receipt.
- Separate commercial and essential service policies: repeated in-app notices, explicit seven-day grace and human-reviewed handover record. Expiry does not gate authorised emergency evidence, acknowledgement, verified locations or diagnostics. Device reassignment does not transfer older incidents to the new customer. Local firmware contains no subscription dependency.
- Web and native Android safety workspaces: verified map viewing, diagnostics, contacts and policy; customer can record completed inspections/tests natively or on web. Installer physical verification, recipient editing and handover review use the web admin workflow. Emergency acknowledgement is placed before long evidence sections. Renewal modal and decorative emergency motion removed.
- Startup remains login-first: a customer release uses the real build-time HTTPS origin; development setup is under Connection help. No fictional public server is supplied.

## Verification on this source

| Check | Result |
| --- | --- |
| Existing backend regression suite | 87 passed |
| V41 safety semantics/regressions | 16 passed |
| Existing web DOM interaction checks | 249 passed across eight suites |
| New integrated safety DOM checks | 24 passed |
| Android origin-validation checks | 13 passed |
| Android `assembleDebug`, version 41.0 / code 410 | Passed |
| ESP32 gateway compile, ESP32 core 3.3.0, ArduinoJson 7.4.2 | Passed; 1,111,383 bytes flash (84%), 48,244 bytes globals (14%) |

The safety suite covers tenant isolation, expiry/grace, immutable owner/map, physical confirmation, map-file races, stale/demo diagnostics, real checks/idempotency, submission versus receipt versus acknowledgement, invalid/revoked receipts, late registration, escalation cancellation, concurrent workers, retry/lease exhaustion, SMS idempotency, notices/handover, one-time migration and constrained AI facts.

DOM checks verify working flows, state and authorization handling; they are not a browser screenshot or Android emulator/device visual review. Builds do not verify a real modem, SIM carrier receipt, push provider, phone permissions, power monitoring, sensors, camera alignment, local alarm wiring or commissioning. No live alerts, calls, SMS, production deployment or hardware flashing were performed.

## Operational boundaries

- SMS delivery receipts and browser delivery receipts are unavailable in the included implementation. Native Delivered means app data received, not notification displayed/read. Explicit acknowledgement records the person and time.
- Native retry policy is bounded to eight send attempts, with backoff up to five minutes; transport configuration missing does not consume attempts. Unknown final outcomes need manual contact. A retry may duplicate a received message.
- Only the ESP-NOW gateway firmware gains per-event SMS audit. Legacy all-in-one firmware retains its existing modem diagnostics; absence of audit is shown as no attempt record, not success. Power and battery remain Unknown unless a suitable monitored device reports them.
- Renewal notices are recorded/displayed on policy access in app/web. No email or SMS renewal campaign is claimed. No online payment gateway is added. Grace affects commercial access only.
- System-test and inspection entries are staff records, not certification. Map points require a qualified on-site human review. Existing uploaded/generated voice packs are not silently changed; replace obsolete route packs with reviewed generic audio during commissioning.
- Default native escalation: customer immediately, explicitly granted responders after two minutes without acknowledgement. An admin can set a reviewed immediate/backup plan for new incidents. Staff need active registered phones. Missing registrations are visible for manual follow-up.
- The included APK is an unconfigured debug/pilot build. A customer release still needs your actual HTTPS service origin, signing key and optional matching Firebase configuration.

## Cleanup and upgrade

Removed superseded V28/V40 startup/build guides, the old V40 APK, duplicate root workflow guide and the blocking billing-reminder flow. Retained active version-suffixed JS/CSS, supported firmware variants, historical database migration logic, branded sample PDF and meaningful tests. `CLEANUP_MANIFEST.json` records removals.

Back up the existing database, configuration, maps, incident media and signing keys. Use a separate extracted folder and a staging data copy first. The additive schema migration preserves incident evidence. Legacy wrongly labelled push delivery timestamps become submission timestamps once; real V41 receipt timestamps survive later restarts. Existing map suggestions require new physical verification. Do not restore an old schema over live V41 data; rollback from a coordinated backup if necessary.
