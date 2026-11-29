# V6.1 Feature Matrix

| Area | Status | Evidence / limit |
|---|---|---|
| Atlas visual preservation | Source-audited; device smoke captured | Existing components and motion timings retained; no screenshot-diff sign-off |
| Dashboard | Automated flows pass | 6 Chromium tests including mobile viewport |
| Backend disaster workflow | Demo workflow tests pass | 56 backend/API tests; synthetic data and credentials |
| Python suite | Pass | 128 tests |
| Regional builder/package metadata | Code and focused tests pass; combined map/route DB generated and integrity-checked | Selects IN-TG/IN-AP/combined; signed TG+AP archives generated outside Git and installed through a 940 MB prototype APK |
| Telangana map | Combined TG+AP source graph generated; four city-pair warning-policy candidates returned | Hyderabad→Warangal candidate includes 55 unknown crossings; requested locality matrix incomplete |
| Andhra Pradesh map/routes | AP source coverage generated in combined graph; warning-policy candidates returned | Vijayawada→Guntur: 38.8 km; Vijayawada→Visakhapatnam: 350.1 km; 31/104 crossings unverified |
| Interstate routing | Hyderabad→Vijayawada warning-policy candidate returned | 273.6 km; 78 crossings unverified; no field passability or fastest-route claim |
| South India routing | Not verified | No generated/tested state packages |
| GPS diagnostics | Code changed; unit tests included | Physical fresh fix not obtained; GPS provider only |
| Offline package management | Partial | Pack builder/loader exist; no regional package manager/update/rollback workflow verified |
| Pixel 8a V6.1 | Weighted-search TG+AP APK installed over wireless ADB; Atlas, Directions, and Analysis opened; user confirmed route works | User-confirmed route uses unverified map crossings; fresh GPS and signed inspection unverified |
| Production release/deployment | Not done | Feature branch only; no release or live deployment |
