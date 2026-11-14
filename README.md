# GUARDIAN-X

**Intelligent Emergency Detection & Response System**  
*IoT-based safety monitoring, incident visibility and response coordination.*

GUARDIAN-X is a multi-layer safety technology project that connects ESP32-based sensing devices, a Python/FastAPI backend, a web dashboard and a native Android customer app. It is being developed for facilities such as schools, offices, hospitals, coaching institutes, commercial buildings and homes.

> **Safety notice:** GUARDIAN-X is a development/pilot project, not a certified fire-alarm, life-safety or evacuation system. It must not replace approved local fire detection, alarms, emergency procedures or qualified commissioning. Sensor calibration, hardware behavior, network fallback and alert delivery require independent real-world verification.

---

## Current repository status

| Area | Current source-of-truth status |
|---|---|
| Default branch | `main` |
| Latest source baseline on `main` | **V43 — Clear Customer Experience** |
| Web dashboard | Source included; visual/browser review and live deployment must be verified separately |
| Android app | Native source included; V43 debug/pilot build documented; not a production-signed release |
| Backend | Python / FastAPI source and regression tests included |
| ESP32 firmware | Firmware source included; calibration, pairing/security and physical commissioning remain open |
| Automated verification | Historical V43 evidence is documented; new GitHub Actions workflow is proposed on an open draft PR and has not yet been observed running |
| Production readiness | **Not certified / not established** |

**V44.1 is not the current `main` release.** The Electric Blue + Guardian-X Red theme work is in [draft PR #1](https://github.com/ayush07-x/GUARDIAN-X/pull/1). It is a visual-only change and its PR description lists build, browser and device checks as not yet verified. Do not treat it as released until reviewed, tested and merged.

Repository governance and CI setup are proposed separately in [draft PR #2](https://github.com/ayush07-x/GUARDIAN-X/pull/2). See the [repository audit](docs/GITHUB_REPOSITORY_AUDIT_2026-11-14.md) on that PR branch.

## Product scope

- **Sensing and device visibility:** temperature, smoke-related signal and flame inputs; device status and available readings.
- **Incident management:** incident records, timestamps, location context, response status and evidence where available.
- **Customer experience:** facility-scoped customer access, incidents, support and billing/renewal request workflows.
- **Operations:** separate customer, team and administrator experiences with role-based access.
- **Connectivity and response:** Wi-Fi/backend paths and firmware-level GSM or local-response paths where configured; actual delivery and hardware behavior must be commissioned.
- **Spatial context:** facility maps and device locations, with physical review required before a location is considered verified.
- **Reports:** incident report/PDF generation where configured.

The system must represent unavailable, stale, uncalibrated or unverified information honestly. A successful API response or software test does not prove that a physical sensor, siren, camera, GSM modem or mobile notification worked.

## Architecture

```text
ESP32 sensor nodes / gateway / optional ESP32-CAM
                    |
          local device communications
                    |
       Python + FastAPI backend
          |                 |
       Database       incident / API services
          |                 |
     Web dashboard     Android customer app
```

This is a high-level project view, not a guarantee that every path is currently enabled in every firmware variant or deployment. See the firmware and workflow documentation before wiring or commissioning hardware.

## Technology

- **Firmware:** ESP32 / Arduino-style C++
- **Backend:** Python, FastAPI
- **Android:** native Android application (Java)
- **Web:** HTML, CSS and JavaScript
- **Verification:** Python tests, Node.js DOM checks and Android Gradle build instructions

## Repository map

| Path | Purpose |
|---|---|
| `android-app/` | Native Android application and build instructions |
| `firmware/` | ESP32 node, gateway and related firmware variants |
| `assets/`, `icons/`, `index.html`, `style.css`, `script.js` | Web dashboard and static assets |
| `main.py`, `guardian_*.py` | FastAPI application and backend modules |
| `tests/` | Backend tests, web DOM regression checks and test guidance |
| `docs/` | Release notes, validation records and technical workflows |
| `START_HERE_V43.md` | Current V43 source/setup handoff |
| `SECURITY.md` | Credential, privacy and repository handling rules |
| `PRODUCTION_CHECKLIST.md` | Deployment and commissioning checks (review against current release evidence) |

## Getting started

1. Read [START_HERE_V43.md](START_HERE_V43.md) before attempting setup.
2. Review [Server setup](SERVER_SETUP.md) and [Android build instructions](android-app/BUILD_APK.md) for the component you intend to run.
3. Use a development/staging environment and a separate test database. Never point automated tests at live customer data.
4. Keep production origins, device tokens, signing keys and service credentials outside source control.
5. Treat the hardware and phone commissioning steps as mandatory before any pilot use.

The exact setup depends on Windows/Linux environment, Android SDK, network topology, device variant, sensor wiring, SIM/operator coverage and secrets supplied by the operator.

## Verification and evidence

The V43 validation record dated **30 October 2026** documents:
- 111 backend tests passed;
- 319 checks across 11 web DOM suites passed;
- Android `assembleDebug` and APK signature/package checks passed in that recorded environment.

These are **historical, release-specific results**, not a claim that the current repository has just been rebuilt. DOM/API tests do not prove browser visual quality, Android lifecycle reliability, FCM delivery, GSM carrier delivery, sensor calibration, alarm audibility or site safety. Read [V43 validation details](docs/V43_VALIDATION.md) and [development verification instructions](tests/README.md).

## Development workflow

- Keep `main` as the reviewed stable source line.
- Make changes on a short-lived feature/fix/docs branch.
- Open a pull request with scope, risk, test evidence and rollback notes.
- Never merge a safety-related change solely because it compiles.
- Keep hardware commissioning evidence separate from software CI results.
- Do not publish customer data, incident photographs, private maps, credentials or signing material.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the proposed workflow and test commands.

## Documentation index

Start at [docs/README.md](docs/README.md) for current references, release records and historical documents.

## Security and responsible use

This repository is intended to remain private. Read [SECURITY.md](SECURITY.md) before uploading, sharing or deploying anything. Report suspected exposed credentials immediately and rotate/revoke them; deleting a secret from the latest revision does not erase Git history.

**Never rely on GUARDIAN-X as the sole fire-protection or evacuation system.** Use approved independent alarms and qualified fire-safety professionals.

---

Last repository documentation review: **14 November 2026**.  
Project copyright and ownership notices remain with the project owner.
