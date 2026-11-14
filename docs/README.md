# GUARDIAN-X documentation

Use this page as the documentation entry point. Prefer the current V43 handoff and release record for the current default-branch baseline. Older versioned documents are retained as historical/reference material unless explicitly marked current.

## Start here

| Document | Purpose |
|---|---|
| [Project README](../README.md) | Product overview, architecture, status and repository map |
| [START_HERE_V43.md](../START_HERE_V43.md) | Current V43 source handoff and setup notes |
| [Server setup](../SERVER_SETUP.md) | Python/server prerequisites and LAN pilot notes |
| [Android build guide](../android-app/BUILD_APK.md) | Native Android build and configuration |
| [Tests README](../tests/README.md) | Backend and web DOM test commands and limitations |
| [Security policy](../SECURITY.md) | Secrets, private data and safe repository handling |
| [Production checklist](../PRODUCTION_CHECKLIST.md) | Deployment and commissioning items; review against current release evidence |

## Current release evidence

- [V43 release notes](RELEASE_NOTES_V43.md) — scope and known product limitations.
- [V43 validation](V43_VALIDATION.md) — recorded backend, web DOM and Android checks, plus items not verified.
- [V43 source upload status](V43_SOURCE_UPLOAD_STATUS.md) — sanitized source snapshot note.

## Architecture and user workflows

- [Incident workflow (Hindi)](INCIDENT_WORKFLOW_HI.md) — event/photo/PDF flow reference. Its version-specific setup references may be older than V43; verify against current code before following hardware steps.
- [End-to-end workflow (Hindi)](END_TO_END_WORKFLOW_HI.md) — historical integration reference. It contains V26-specific wiring and firmware descriptions and must not be treated as current wiring instructions.
- [Android Studio and phone testing](ANDROID_STUDIO_AND_PHONE_TESTING.md) — historical V26.1 testing guide; use the current Android build guide for build configuration.
- [V42 build verification](BUILD_VERIFICATION_V42.txt) — historical V42 verification record.

## Release history

- [V41 release notes](RELEASE_NOTES_V41.md)
- [V42 release notes](RELEASE_NOTES_V42.md)
- [V43 release notes](RELEASE_NOTES_V43.md)

## Audit and governance

The 14 November 2026 repository audit and initial CI workflow are proposed on [draft PR #2](https://github.com/ayush07-x/GUARDIAN-X/pull/2). The audit report is available at [GITHUB_REPOSITORY_AUDIT_2026-11-14.md](GITHUB_REPOSITORY_AUDIT_2026-11-14.md) on that PR branch; it is not yet part of `main`.

## Document maintenance rules

1. Put the current version, date and source commit/tag in release evidence.
2. Mark historical guides clearly; do not silently reuse old pinouts, endpoint names or setup commands.
3. Separate source-code inspection, automated tests, browser review, Android device tests and physical hardware commissioning.
4. Never write "verified", "delivered", "healthy" or "production-ready" without the evidence appropriate to that claim.
5. Do not commit live credentials, customer records, incident photos, production databases or private signing keys.
