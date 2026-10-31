# Development verification

Run from the project root in an isolated development environment:

```sh
python -m pip install -r requirements.txt pytest httpx pypdf
python -m pytest tests -q
npm install --no-save jsdom
```

Run each `tests/check_*.cjs` with Node.js. These DOM tests mock network data. `check_safety_v41.cjs` exercises the integrated action-first Home, map confirmation, receipt presentation and logout isolation; `check_customer_home_v39.cjs` exercises sensor selection/history; `check_billing_v38.cjs` checks the single billing workspace. Old version suffixes identify when a regression suite was introduced, not obsolete product features.

Python tests use temporary databases and media folders. Do not point them at a live customer database. Android build instructions are in `android-app/BUILD_APK.md`. DOM and API checks do not establish rendering, frame rate, phone lifecycle, push delivery or physical hardware operation.

## Historical V42 experience checks

`check_experience_v42.cjs` adds 26 checks for primary sensor order, extra sensor disclosure, device selection, stale/fault masking, discrete flame charts, missing intervals, exact web data, workspace grouping/search/routing and role/logout isolation.

For this release all ten web DOM suites passed (299 checks). The targeted customer-home and safety Python suites passed (26 tests). Chromium visual/interaction checks used labelled mock API fixtures at widths 320, 390, 768, 1024 and 1440, with 24 assertions and no page errors. Browser fixtures are development-only and are not bundled as live product data. Native Android compiled successfully; physical phone visual/performance and hardware checks remain required. See `docs/BUILD_VERIFICATION_V42.txt` for the release record.

## Current V43 verification

`test_customer_ux_v43.py` covers reading meaning, raw-input preservation, calibration evidence, 15-second expiry, diagnostics, contact ownership, emergency contact access after commercial expiry and static path containment. `check_customer_ux_v43.cjs` adds 20 DOM interaction checks for labels, Hindi/English restoration, contrast preference, offline guidance, support draft context, 24-hour history, validated dialer links, floor filtering and late-response isolation.

Current results are 111 backend tests and 319 checks across eleven web DOM suites. These are API/DOM tests, not a browser visual or physical phone test. See `docs/V43_VALIDATION.md`.
