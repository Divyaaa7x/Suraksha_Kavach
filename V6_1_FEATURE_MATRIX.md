# V6.1 Feature Matrix

| Area | Status | Evidence / limit |
|---|---|---|
| Atlas visual preservation | Source-audited; device smoke captured | Existing components and motion timings retained; no screenshot-diff sign-off |
| Dashboard | Automated flows pass | 6 Chromium tests including mobile viewport |
| Backend disaster workflow | Demo workflow tests pass | 56 backend/API tests; synthetic data and credentials |
| Python suite | Pass | 128 tests |
| Regional builder/package metadata | Code and focused tests pass; combined map/route DB generated and integrity-checked | Selects IN-TG/IN-AP/combined; signed TG+AP archives generated outside Git and installed through a 940 MB prototype APK |
| Telangana map | Combined TG+AP source graph generated | District route matrix incomplete; Hyderabad→Warangal returns `NO_ROUTE` after 5 expansions |
| Andhra Pradesh map/routes | AP source coverage generated in combined graph; routing unverified | Vijayawada→Guntur and Vijayawada→Visakhapatnam hit 50,000 expansions; district matrix incomplete |
| Interstate routing | Fails current real-graph probes | Hyderabad→Vijayawada returns `NO_ROUTE` after 4 expansions; no successful interstate route validated |
| South India routing | Not verified | No generated/tested state packages |
| GPS diagnostics | Code changed; unit tests included | Physical fresh fix not obtained; GPS provider only |
| Offline package management | Partial | Pack builder/loader exist; no regional package manager/update/rollback workflow verified |
| Pixel 8a V6.1 | Refreshed regional APK installed over wireless ADB; Atlas, Directions, and Analysis launched | City-pair route not rerun after the route-index refresh; prior Hyderabad→Warangal attempt returned `SEARCH LIMIT`; fresh GPS and signed inspection unverified |
| Production release/deployment | Not done | Feature branch only; no release or live deployment |
