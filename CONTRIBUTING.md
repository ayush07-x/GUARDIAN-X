# Contributing to GUARDIAN-X

Thank you for helping improve the project. The default branch is the stable source line; use pull requests for all changes.

## Before changing code

1. Read the root [README](README.md), [SECURITY.md](SECURITY.md) and relevant module documentation.
2. Confirm the actual source baseline and target behavior. Do not assume an older V26/V42 guide describes current V43 firmware or APIs.
3. Open or update an Issue for bugs, security risks or feature work. For safety-critical behavior, write acceptance criteria before implementation.
4. Create a branch such as `fix/smoke-calibration-state`, `feature/incident-retry` or `docs/repository-guide`.

## Change requirements

- Keep pull requests focused and explain affected modules, API/data changes and migration impact.
- Preserve tenant/customer authorization boundaries and emergency access behavior.
- Do not invent sensor readings, calibration values, incident evidence, GSM delivery receipts or healthy states.
- Never add real API keys, passwords, Wi-Fi credentials, device tokens, signing keys, customer data or incident media.
- Avoid arbitrary firmware thresholds or shared hard-coded device keys. Hardware changes need a documented calibration/provisioning design and physical test plan.
- Include tests for new behavior and regression tests for fixed defects.
- Update the relevant docs and changelog when behavior or setup changes.
- Keep generated APKs, databases, logs, build caches and local secrets out of commits unless a specific reviewed artifact is intentionally required.

## Local verification

Run from the repository root in an isolated development environment:

```bash
python -m pip install -r requirements.txt pytest httpx pypdf
python -m pytest tests -q
npm install --no-save jsdom
```

Run each web DOM suite:

```bash
for test_file in tests/check_*.cjs; do
  node "$test_file"
done
```

Build the Android debug variant from the Android project directory:

```bash
cd android-app
./gradlew --no-daemon assembleDebug
```

On Windows use `gradlew.bat --no-daemon assembleDebug`. See [tests/README.md](tests/README.md) and [Android build instructions](android-app/BUILD_APK.md) for environment details.

These commands are proposed local verification steps. Report actual outputs; do not copy historical pass counts as current results. DOM tests are not a browser visual review. A debug build is not a production-signed release. Firmware compilation is not hardware commissioning.

## Pull request checklist

- [ ] Scope and user-visible behavior described.
- [ ] Relevant Issue linked.
- [ ] Tests/builds actually run; exact commands and results included.
- [ ] Screenshots/video included for UI changes when available, with device/browser and viewport noted.
- [ ] API, database, migration and tenant-isolation effects reviewed.
- [ ] Security/privacy implications reviewed; no secrets or personal data committed.
- [ ] Firmware calibration, local alarm, network-loss and physical test implications described.
- [ ] Documentation and changelog updated.
- [ ] Known limitations and rollback approach stated.

## Safety and release policy

GUARDIAN-X is not a certified life-safety system. No change may imply that it replaces approved fire detection, alarms or professionally reviewed evacuation plans. Do not mark a safety feature complete from a compile or mocked test alone. Production/pilot readiness requires the appropriate qualified commissioning and independent evidence.
