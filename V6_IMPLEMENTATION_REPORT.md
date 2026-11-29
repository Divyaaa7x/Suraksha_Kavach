# Suraksha Kavach V6 implementation report

Date: 2026-11-29
Branch: `feat/v6-complete-directions-device-validation`

## Delivered in this branch

- Universal coordinate directions in the Android map and coordinator dashboard. Online driving directions use the public OSRM demo only after the user requests a route; the UI discloses that coordinates go to that service. Online results include route alternatives (bounded by the client), geometry, distance, ETA, and maneuver text.
- Offline coordinate snapping and road-following routes on the pilot graph and optional statewide Telangana graph. Routing validates coordinates, vehicle access, one-way edges, crossing policy, snap radius, output size, and search expansion budget. Statewide coordinate routing uses A* with an admissible 90 km/h lower-bound heuristic and caches node coordinates per search.
- Atomic mission receipts: durable assignment persistence, event, receipt, and lifecycle state are committed together. Hub polling records forwarding; the Android app queues delivery only after saving the task in Room. READ and ACKNOWLEDGED remain explicit responder actions.
- GPS fixes now validate finite/ranged coordinates, accuracy, monotonic age, freshness, and UTC time. Signed observation events include the fix timestamp separately from the report timestamp.
- The offline map pack builder preserves the spatial node-cell index needed for coordinate snapping. The Android app verifies the signed metadata and pack hashes.
- The current demo APK embeds the statewide map and route archives. It was installed and opened on the Pixel 8a as package `org.kavach`.
- Documentation is updated with reproducible build/test steps and explicit prototype boundaries.

## Data package

The bundled OSM Southern Zone snapshot is dated `2026-11-19T21:22:20Z` (source SHA-256 `b49dd0ff7f7c2052edac2b36a7f7bb4580a9fb55055445d3e054301a3d78c9db`). The generated map database is 131,264,512 bytes; compressed map archive 68,455,334 bytes. Route DB is 556,146,688 bytes; compressed route archive 244,215,335 bytes. The debug APK is 440,144,556 bytes. The raw PBF, expanded SQLite DB, route archive under `release-data/`, and APK are build artifacts and are not committed to Git. The APK source set includes the archives for this local build.

## Verification performed

- Python full suite: 119 passed.
- Dashboard browser E2E: 6 passed.
- Android DemoDebug and ProductionDebug unit test tasks passed; DemoDebug APK assembled.
- Ruff passed on the new routing modules/tests. Repository-wide Ruff still reports legacy style findings outside the new routing modules; see the frontend/regression report.
- Pixel 8a: latest demo APK launched, online vector map rendered, pilot route preview rendered, local Wi-Fi sync succeeded, and a demo mission advanced from SENT through FORWARDED, DELIVERED, READ, and ACKNOWLEDGED. ADB reverse was empty during LAN validation.

## Not production-complete

The statewide offline coordinate search does not yet find a tested Hyderabad-to-Warangal route within its 50,000-node cap (57.06 seconds on this host). The offline statewide result currently has one candidate and no turn-by-turn instructions or route alternatives. A fresh GNSS fix was not obtained during this device pass. Nearby Connections was not tested with a second phone. No 2 GB Android device was available. Production credentials, signing keys, authenticated deployment, live agency feeds, and production hosting are not configured. This branch is a verified demo prototype, not an operational rescue or navigation service.
