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
