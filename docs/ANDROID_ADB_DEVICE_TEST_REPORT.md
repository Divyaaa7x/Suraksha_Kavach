# Android ADB device test
Updated 30 November 2026. Research prototype. Status words: PASS, FAIL, BLOCKED, NOT RUN, PLANNED.

ADB 1.0.41 / 37.0.1. Samsung SM-M325F, API 33, 1080x2400, about 4 GB RAM. `org.kavach.atlas` updated in place from 0.2.0 to 0.3.0 with the same debug signer `62054f0c...a409b8`. Nothing was uninstalled or cleared. No `org.kavach` install on this phone.

| Check | Result |
|---|---|
| Cold start | PASS, 1,886 ms |
| Map credit visible | PASS |
| Regions shows model status, size, Wi-Fi only, Check now | PASS (device/21) |
| Offline relaunch and report form | PASS |
| Category suggestion offline | PASS |
| Save report, hub sync, mission, acknowledge, inspect, verify on the phone | BLOCKED: saving needs a GPS fix; location permission was not granted without the owner's approval |
| Directions, search | NOT RUN on 0.3.0 (passed on 0.2.0 earlier the same day) |
| Crash buffer | PASS, no entries for the app |
| Connectivity restored after tests | PASS |

Unit tests on the merged code: demo 70/70; production 71 with 4 skipped, 0 failures.

## Full pass, 1 December 2026
Same phone, latest branch build, model registry pointed at the branch on GitHub. Location permission was already granted on the phone.
- PASS: fresh model download (hash matches); suggestions for 8 typed sentences, 6 right, 1 debatable, "nobody is stranded here all fine" wrongly STRANDED (device/full/ml-sheet.png).
- PASS: GPS fix, report, hub sync, mission delivery, read, acknowledge, inspection, supervisor approval, phone shows VERIFIED_CLOSED. Hub ran on the PC over `adb reverse`.
- PASS: Field status, Audit, Analysis, Regions, search, place card, nearby, my location, weather, pilot route and preview, online route.
- FIXED and rechecked: 3D from the all-India view jumped to an arbitrary spot; hub address was forgotten on restart.
- NOT RUN: Share, Nearby phone-to-phone, India offline download, flood scenario.
- Total PSS 370 to 420 MB. No crashes or ANRs.

