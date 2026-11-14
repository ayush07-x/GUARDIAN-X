# Changelog

This file tracks repository source/release status. A pull request, branch or draft feature is not a released version.

## [Unreleased] — repository maintenance

- Refresh the root README to describe the actual V43 baseline on `main`, the multi-surface architecture and safety limitations.
- Add a documentation index, contributor workflow and release/status changelog.
- Add pull request guidance for implementation scope, evidence, security and safety impact.
- Add an initial GitHub Actions workflow. Its first execution exposed missing PDF font assets, a brittle spatial DOM assertion and a Gradle wrapper permission issue; follow-up runs are pending and CI is not green yet.
- Record V44.1 theme work as draft/unreleased until its tests, browser review and Android build are evidenced and the PR is merged.

## V43 — Clear Customer Experience

**Source baseline:** `main` as inspected on 14 November 2026.  
**Release record:** [V43 release notes](docs/RELEASE_NOTES_V43.md) · [V43 validation](docs/V43_VALIDATION.md).

The V43 documentation records customer-facing sensor-reading clarity, freshness/unknown states, reviewed floor and room context, incident actions, support and renewal request workflows, Android navigation/accessibility work, and the limits listed in the validation record.

**Recorded verification (30 October 2026):** 111 backend tests, 319 web DOM checks across 11 suites, Android debug build and APK signature/package checks. These are historical results from the recorded V43 validation run, not a fresh run performed by this changelog update.

## Versioning policy

- Use a release entry only after the relevant changes are merged and release evidence is available.
- Keep draft work under `Unreleased`; do not label a draft PR as shipped.
- Record exact test counts, environment, commit/tag and known limitations.
- Keep hardware commissioning and carrier-delivery evidence distinct from software test results.
