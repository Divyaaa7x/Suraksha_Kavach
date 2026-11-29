# V6 feature implementation matrix

| Area | State | Evidence / remaining limit |
|---|---|---|
| Android map-first interface | Implemented; smoke-tested on Pixel 8a | India overview and pilot detail rendered. Visual density/polish still needs review. |
| Telangana offline display map | Implemented; embedded and smoke-tested with Wi-Fi disabled | Map archive 68.5 MB; generated database 131.3 MB. Offline map rendered statewide roads and settlements on Pixel 8a. |
| Statewide Telangana road graph | Packaged; automated integrity checked | Route archive 244.2 MB; expanded DB 556.1 MB. Source snapshot date 2026-11-19. |
| Pilot route preview | Implemented; manually previewed on Pixel | Candidate route/animation visible; not navigation certification. |
| Offline coordinate directions, pilot | Implemented; automated tests pass | Road snapping, vehicle/one-way/crossing policy. |
| Offline coordinate directions, statewide | Partially implemented; real long route fails bounded search | Hyderabad–Warangal returns `SEARCH_LIMIT_REACHED`; no statewide alternatives or maneuvers. |
| Online driving directions | Implemented; mocked dashboard tests and Android parser unit tests pass | Live provider requests not device-verified. Public demo is best effort and sends selected coordinates to OSRM. |
| Mission lifecycle / atomic receipts | Implemented; backend tests pass; physical loop completed | Pixel LAN sync used same Wi-Fi with ADB reverse off; FORWARDED, DELIVERED, READ, and ACKNOWLEDGED recorded by hub. |
| GPS freshness and signed timestamps | Implemented; Android unit tests pass | Fresh GNSS fix not acquired on this Pixel run; physical signed inspection not verified. |
| Browser dashboard route flow | Implemented; 6 browser E2E tests pass | External route provider mocked; deployed dashboard/backend not tested live. |
| Nearby Connections | Existing implementation retained | No second phone; peer-to-peer transfer not verified. |
| 2 GB device performance | Not verified | No representative low-memory device available. |
| Production identity/signing | Not implemented for real operations | Demo keys/identities only; production release gate remains closed. |
| Live warning agency feeds | Not implemented | Synthetic/archived fixtures only; no live feed ingestion. |
| Cloudflare full-stack hosting | Not implemented | Static Pages is suitable only for preview; FastAPI + durable authenticated backend needs separate deployment. |
| APK build artifact | Built and installed as demo/debug | `android/app/build/outputs/apk/demo/debug/app-demo-debug.apk`, 440,144,556 bytes; not a release-signed APK. |
| Automated quality | Passed with scoped caveats | 119 Python tests, 6 dashboard browser E2E, Android Demo/Production debug unit tests. Global Ruff still has legacy findings. |
