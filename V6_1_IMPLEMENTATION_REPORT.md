# V6.1 Implementation Report

## Verified in this run

- Continued on `feat/v6-complete-directions-device-validation`; preserved pre-existing untracked Pixel screenshots and helper scripts.
- Added region selection to the OSM builder (`IN-TG`, `IN-AP`, or both), plus region metadata in map and route databases. A combined TG+AP map and route graph was built outside Git from the pinned Southern Zone extract and passed SQLite integrity checks. It contains 1,861,883 roads, 22,290 waterways, 85,242 places, 1,056 boundaries, 9,609,765 route nodes, 10,199,224 route edges, and 62,985 snapped places (of 63,642).
- Added bounded bidirectional coordinate search while retaining the 50,000 combined expansion limit and existing road/crossing policy checks.
- Added distinguishable GPS provider-disabled, timeout, and invalid-fix diagnostics, request progress/cancellation UI, and tests.
- Python suite: 128 passed in the final clean run after restoring the checked-in TG-only signed pack. This includes the regional builder/routing tests, long-edge coordinate snap regression, and event-ordering fix. Real-pack/API suite: 10 passed; dashboard browser suite: 6 passed. Regional/package-focused run: 38 passed.
- Dashboard audit: 56 backend/API tests and 6 Chromium flows passed.
- Android DemoDebug and ProductionDebug unit-test tasks passed under JDK 21; `:app:assembleDemoDebug` succeeded with combined TG+AP map/route assets. The APK installed and launched on the Pixel 8a. The signed metadata reports both regions; app storage contains the decompressed 278 MB map DB and 1.2 GB route DB.
- Pixel fresh-GPS attempt timed out; the UI remained at “Location required.” No signed on-device inspection is claimed.
- Regional package code carries signed region codes/names, derives regional map/route asset paths, validates coverage match, and exposes installed-region coverage in Android and dashboard. The combined DB integrity checks and signed TG+AP archives are complete on `D:\Suraksha_Kavach_V6_1_Data`; a 940,019,983-byte DemoDebug APK containing the refreshed long-edge route index was built and installed on the Pixel 8a. It launched to Atlas and the Directions screen displayed combined regional routing coverage. The checked-in signed pack was restored to its TG-only baseline afterward; combined APK and archives remain local artifacts, not committed.
- The device run exposed a stale “Telangana” heading inside the combined regional route screen; the heading now derives from signed installed-region metadata (and reads “Telangana + Andhra Pradesh” for this build).
- Real combined-graph coordinate probes returned `NO_ROUTE` for Hyderabad→Warangal and Hyderabad→Vijayawada after 5 and 4 expansions, and `SEARCH_LIMIT_REACHED` for Vijayawada→Guntur and Vijayawada→Visakhapatnam at the 50,000-node cap. A spatial index for long road segments now lets snapping find roads that cross a search cell even when both endpoints are far away; tests cover that regression. This fix does not solve the four observed city-pair failures. On the Pixel’s previous combined build, Hyderabad→Warangal ended `SEARCH LIMIT`; the newest archive was installed and the Directions screen was rechecked, but the city-pair route was not rerun after the index refresh. None of the combined-graph probes produced a route.

## Known blockers and scope limits

- The combined TG+AP graph has not solved real city-to-city routing: none of the four tested pairs produced a route. The previous TG-only Hyderabad→Vijayawada `DESTINATION_OUTSIDE_COVERAGE` result is superseded by the combined-graph probe.
- The combined database provides selected TG+AP source coverage, but state/district completeness and all requested route matrices remain unverified. Karnataka, Tamil Nadu, Kerala, and Puducherry packages have not been generated/validated. Regional package installation, update, and rollback management remain incomplete.
- Android build under JDK 25 failed because the project toolchain expects JDK 21. Under JDK 21 a missing Compose import was fixed and both test variants plus DemoDebug assembly passed.
- GPS remains GPS-provider based; no fresh physical location fix, signed on-device inspection, or 2GB-device test is claimed here.
- Current operational tests use synthetic/demo data. No live official-warning, production credentials, or deployment test is claimed.

## Release state

No release, deployment, or `main` update was performed. This report records a prototype branch state and identifies unverified requirements rather than describing the system as production-ready.
