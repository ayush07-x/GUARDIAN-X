# GUARDIAN-X GitHub Repository Audit
**Audit date:** 2026-11-14  
**Repository:** `ayush07-x/GUARDIAN-X`  
**Audited ref:** `main` (head `9a2fc6edd7cc6322333b6c28133bf777baf31398`)  
**Purpose:** Repository governance, source-control hygiene, CI readiness, and high-priority safety/security review.  
**Scope limitation:** This is a source/configuration review through the connected GitHub integration. No local test suite, Android build, browser session, live backend, ESP32 hardware, GSM network, or physical alarm was executed during this audit.

## Executive summary

The repository is private and contains the expected Android, web, Python backend, ESP32 firmware, tests, and documentation. The current default branch is `main`; its latest inspected commit is dated 2026-10-31. The repository has an open draft V44.1 theme pull request, but the default branch remains V43. No `.github/workflows/` files were present in the inspected recursive tree, and the repository Actions endpoint returned zero workflow runs. The `main` branch API reports protection disabled.

**Do not treat this repository snapshot as a production-ready or certified life-safety system.** The existing V43 validation document records historical test/build results, but these were not rerun in this audit and do not establish current end-to-end or hardware readiness.

## Confirmed findings

| Priority | Finding | Evidence / impact | Recommended action |
|---|---|---|---|
| P0 | Smoke-only node alarm path is disabled pending calibration | `firmware/guardian_x_node_espnow/guardian_x_node_espnow.ino` sets `SMOKE_ALARM_THRESHOLD_RAW=0`; code comments say MQ is supplementary and threshold disabled until calibrated. | Define a documented sensor calibration procedure and approved threshold; add tests for smoke-only, heat-only, flame, SOS, sensor fault and combined cases. Do not enable an arbitrary threshold. |
| P0 | ESP-NOW peer encryption is disabled | Node firmware sets `peer.encrypt=false` and comments say to pair/encrypt before production. | Specify authenticated provisioning, per-device keys, peer encryption and key rotation; verify replay/impersonation rejection on real hardware. |
| P0 | Main branch is not protected | GitHub branch metadata for `main` reports `protected=false` and protection disabled. | Enable a supported ruleset/branch protection policy: PR-only changes, required successful CI checks, no force-push, no deletion, and review requirements. Confirm plan/permissions support before configuration. |
| P1 | No repository CI workflow is present | Recursive `main` tree contains no `.github/workflows/`; Actions runs endpoint returned `total_count=0`. | Add staged CI for Python tests, Node DOM suites, Android debug build and firmware compile. Start informational; make checks required only after stable, repeatable runs. |
| P1 | Gateway firmware defaults to a LAN HTTP endpoint | Gateway source uses `http://192.168.1.50:8000/api/gateway/ingest`; comments mark this LAN-only and require verified HTTPS off-LAN. | Keep LAN pilot boundaries explicit; use verified TLS and certificate lifecycle for off-LAN deployments. Never disable certificate verification. |
| P1 | V44.1 theme PR has no verified build/test evidence in its description | Draft PR #1 explicitly marks JS tests, browser rendering/contrast, Android assembleDebug, APK visual review and physical-device behavior as NOT VERIFIED. | Keep PR draft until the stated test commands/builds and visual review have evidence attached. |
| P1 | V44.1 theme contract and test expectations disagree | PR #1 description and `tests/check_theme_v44_1.cjs` expect `#287CFF` in Android MainActivity/icon contract, while the changed Android MainActivity, icon accents and web CSS shown in the PR diff use `#3B82FF`. | Reconcile the PR description, CSS token, Android resources, icon code and test assertions to the owner-approved `#3B82FF` token, then run the theme test and Android build. |
| P1 | Optional Android push dependencies are separate from the base Docker install | `requirements-push.txt` contains `firebase-admin`; Dockerfile installs only `requirements.txt`; Android Google Services plugin is conditional on `google-services.json`. | Document and test an explicit push-enabled deployment profile; verify FCM credentials, token lifecycle, Android registration and delivery receipts. |
| P2 | README and release docs describe V43 while a V44.1 draft PR exists | Root README describes V43 development prototype; PR #1 is V44.1 theme-only and not merged. | Keep version labels tied to merged release tags; add a release checklist and update README only when the release is actually verified. |
| P2 | Requirements are not fully pinned | `requirements.txt` lists several unpinned Python dependencies. | Introduce a reproducible lock/constraints strategy and dependency update/security review process. |
| P2 | Production checklist is older than current release notes | Root checklist title says V28 while current source documentation includes V43. | Consolidate version-neutral commissioning gates and link release-specific evidence instead of carrying stale version labels. |

## Existing positive controls

- Repository visibility is private.
- `.gitignore` excludes common environment files, credential files, private keys, databases, local media, Android build outputs, Python caches and Node modules.
- `.env.example` uses replacement placeholders and warns not to commit real values.
- `SECURITY.md` explicitly warns that deleting a secret from the latest commit does not remove historical exposure.
- Root README labels the project a development prototype and says it is not a certified safety product.
- V43 validation documentation distinguishes automated/API/DOM checks from physical phone, push/SMS/call, sensor and commissioning tests.

## Existing V44.1 pull request

PR #1: [V44.1: Electric Blue primary + Guardian-X Red identity (Android & Web)](https://github.com/ayush07-x/GUARDIAN-X/pull/1)

- State: open, draft
- Base: `main`
- Head: `feature/v44-1-electric-blue-red-theme`
- Scope: theme-only, 7 changed files, 2 commits
- Verification: the PR description itself lists JS execution, browser rendering/contrast, Android build, APK visual review and physical device behavior as NOT VERIFIED.
- Recommendation: do not merge until its stated verification evidence is supplied and the blue token mismatch is resolved.

## Recommended implementation order

1. **P0 — Safety behavior and device trust:** calibrated smoke detection behavior, authenticated/encrypted ESP-NOW, replay protection, explicit event-state semantics and fault handling.
2. **P0 — Protect the source of truth:** branch protection/ruleset, backup/recovery procedure and secret scanning/rotation review.
3. **P1 — Continuous verification:** repeatable Python, Node, Android and firmware CI; publish artifacts and logs; keep hardware verification as a separate signed commissioning record.
4. **P1 — Reliable alert delivery:** durable event outbox/retry, push registration lifecycle, GSM submission versus carrier delivery versus acknowledgement semantics.
5. **P1 — Data and API hardening:** tenant isolation, database foreign keys and migrations, authentication/authorization review, production API docs policy, upload/path validation and audit logging.
6. **P2 — Release discipline:** version tags, changelog, SBOM/dependency review, reproducible builds, rollback instructions and release evidence.
7. **P2 — Product polish:** reconcile V44.1 design tokens, complete responsive/visual accessibility checks and keep all UI status values honest (unknown/stale/unverified when evidence is absent).

## Follow-up changes on the audit branch

- Added `.github/workflows/ci.yml` with separate Python backend tests, Node DOM regression suites and Android debug-build jobs, triggered for pull requests to `main`, pushes to `main`, and manual dispatch.
- The workflow file was fetched back from the branch to verify that the commit contains the intended YAML text.
- The Android runner step explicitly sets executable permission on `gradlew` because the repository stores that script with Git mode `100644`.
- GitHub Actions was subsequently triggered on the audit branch. The first observed run exposed real issues: backend tests reported 106 passed / 5 failed because the repository does not contain `assets/fonts/GuardianSans.ttf` and `GuardianSans-Bold.ttf`; the web DOM suite exposed a CSS aspect-ratio serialization assertion in `tests/check_spatial_v37.cjs`; Android initially failed because `android-app/gradlew` is stored with mode `100644` and was not executable. These findings are recorded separately; see [Issue #4](https://github.com/ayush07-x/GUARDIAN-X/issues/4) for the missing PDF font assets.
- The workflow now runs on `main`, `audit/**` and `feature/**` pushes. The Android step adds `chmod +x gradlew`, and the spatial test normalizes whitespace in the CSS aspect-ratio value. Follow-up runs are pending/in progress; until a final run completes successfully, CI remains **not green** and must not be made a required branch check.

## Verification status

- GitHub metadata, branch state, repository tree, selected source/configuration files and PR #1 inspected.
- No code was changed on `main`.
- No product behavior was modified by this audit.
- Repository documentation was refreshed on the audit branch: root README, changelog, contributor guide, documentation index, pull request template, structured bug/feature/safety issue templates and deployment/commissioning checklist.
- CI exposed the missing report font assets and a brittle DOM assertion; the DOM assertion was corrected on this branch, while the font issue remains open as Issue #4. A later Android run is required to confirm the wrapper permission correction.
- No local test/build/hardware claims are made.
- Branch protection/ruleset configuration was not changed; GitHub's rulesets read endpoint returned a plan/permission-related 403 response in this connection.
