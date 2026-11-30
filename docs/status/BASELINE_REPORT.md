# Baseline report, 30 November 2026

Taken before any change on `feat/predictive-flood-intelligence-adb-validation`, branched from `main` `2fb7983`.

## Verified in source
- Android: `org.kavach`, versionName 0.2.0-prototype (2), minSdk 26, compile/target 34, AGP 8.7.3, Kotlin 2.0.21, Gradle 8.11.1, JDK 21.
- Remote branches: `main`; `codex/command-hub-design` (3 commits ahead, 1 behind: dashboard and map showcase, not merged here); two older feature branches. Tags: two prototype releases.
- Existing worktrees `dev/SurakshaKavach` (main, untracked `docs/artemis/`) and `dev/sk-qa` were left in place.

## Automated-test verified (earlier the same day, `afcf208` plus the approval-order fix)
- Python 131 passed with `shapely` added. Android demo 54 passed; production 55 with 4 skipped. Dashboard browser 6 passed.
- **FAIL:** GitHub CI "Python tests" job on `main` at `afcf208` and `2fb7983`.

## Device verified
- Samsung SM-M325F, Android 13 (API 33), arm64, 1080x2400 at 450 dpi, 3,730,792 KiB RAM, 22 GB free. ADB 1.0.41 / 37.0.1.
- Only Kavach package in the main profile: `org.kavach.atlas` 0.2.0, debug signer `62054f0c...a409b8`, installed by us for testing. No `org.kavach` or `org.kavach.design` on this phone.
- No Pixel connected. No 2 GB device.
- Earlier baseline screens and results: `docs/artemis/` in the main working copy.

## User reported but not reverified
- V8 completed, V7.4 design build. **Not found** in remote branches, tags, commit messages or the local folders searched. No `D:` drive on this PC.

## Missing at baseline
- Weather pipeline, trained models, model delivery, regional route database on this PC.

## Blocked
- 2 GB-class testing; Pixel 8a testing; live IMD API (no key).
