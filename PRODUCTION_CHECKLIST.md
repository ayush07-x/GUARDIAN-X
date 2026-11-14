# GUARDIAN-X — Deployment & Commissioning Checklist

**Status:** Planning/checklist reference, not a declaration of production readiness.  
**Baseline:** Review against the current source and release evidence before every deployment.

This checklist consolidates deployment and field-verification items. A checked software build does not replace professional fire-safety commissioning. Do not deploy GUARDIAN-X as the sole fire detection, alarm or evacuation system.

## 1. Backup, environment and access

- [ ] Back up and rehearse restoring environment configuration, database, incident media, deployment maps and required device credentials.
- [ ] Use a separate staging environment and test database; validate restore and rollback.
- [ ] Confirm role/tenant isolation with separate customer, team and administrator accounts.
- [ ] Replace development origins and HTTP with authenticated HTTPS for any off-LAN deployment.
- [ ] Rotate any credential that may have been exposed; review repository history and embedded firmware/app constants.
- [ ] Define data retention, audit logging, access revocation and incident-photo privacy controls.

## 2. Android and web

- [ ] Build and sign the intended release using owner-controlled signing material.
- [ ] Verify the configured HTTPS backend origin and push configuration.
- [ ] Test supported Android versions, font scaling, notification permissions, background/Doze behavior and app restart.
- [ ] Verify customer/team/admin role boundaries and logout/session isolation.
- [ ] Review browser layout, keyboard access, screen reader labels, contrast and responsive widths.
- [ ] Test offline, stale, unknown, expired and sensor-fault states; ensure no stale reading appears live.

## 3. Backend and data

- [ ] Run the full backend regression suite against temporary test databases.
- [ ] Verify API authentication, authorization, tenant isolation, rate limits and audit trails.
- [ ] Verify database migrations, constraints, backup/restore and concurrent event handling.
- [ ] Verify event idempotency, durable retry/outbox behavior and explicit delivery-state semantics.
- [ ] Confirm secrets, logs, uploads and report files are protected and correctly retained/deleted.

## 4. Sensors, local alarms and firmware

- [ ] Document the exact board, firmware revision, wiring, power supply and sensor/module model at each site.
- [ ] Calibrate each sensor using an approved, repeatable procedure and record evidence; do not use guessed thresholds.
- [ ] Test smoke-only, heat-only, flame, SOS, combined triggers, sensor disconnect/fault and recovery behavior.
- [ ] Verify local audible/visual alarm operation independently of Wi-Fi, backend, camera and mobile app.
- [ ] Verify watchdog, power-loss, brownout, restart and alarm-latch/reset behavior.
- [ ] Provision unique device identity/keys; verify authenticated pairing, encryption, replay rejection and key rotation.
- [ ] Confirm camera capture is event-linked and failure cannot delay/suppress a local alarm.

## 5. GSM and alert delivery

- [ ] Confirm the modem model, supported network bands, active SIM plan, coverage, antenna and power budget at the site.
- [ ] Test actual SMS submission and carrier delivery receipts where available; distinguish submitted from delivered.
- [ ] Test actual call attempt, ringing/answer outcome and contact escalation; do not equate dial command acceptance with answered call.
- [ ] Test Wi-Fi loss, server loss, GSM loss, queue/retry, duplicate suppression and recovery.
- [ ] Verify Android push registration, expiry, delivery, tap-through and acknowledgement on real devices.

## 6. Facility map and evacuation

- [ ] Confirm facility/floor/room/device locations by physical inspection.
- [ ] Have a qualified responsible person review exits, stairs, assembly points and evacuation instructions.
- [ ] Keep AI/map extraction as draft assistance only; never auto-publish an unreviewed evacuation route.
- [ ] Test approved voice messages, languages, speaker coverage and intelligibility in occupied areas.
- [ ] Ensure staff training and independent approved emergency procedures are in place.

## 7. Release sign-off

- [ ] Attach source commit/tag, build artifacts, exact test commands and logs.
- [ ] Attach browser/Android evidence and separate hardware commissioning records.
- [ ] Record open issues, known limitations, owner approvals and rollback plan.
- [ ] Confirm the deployment is labelled prototype/pilot unless all applicable legal, technical and professional certification requirements have been met.

**Important:** GUARDIAN-X is a development project and is not represented as a certified life-safety product.
