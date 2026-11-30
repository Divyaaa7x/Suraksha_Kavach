# Model download device test
Updated 30 November 2026. Research prototype. Status words: PASS, FAIL, BLOCKED, NOT RUN, PLANNED.

Samsung SM-M325F, Android 13. APK `574f916d0cbe942f85a1b60a656a3c4f1319a46a81d18ad2b07ba8408979d210` (`org.kavach.atlas` 0.3.0, local registry over `adb reverse`). Model `6af06a0b790ea051356fc27807fb10a9d264d5c1472917c52aeaba9518154c19`, 699,351 bytes.

| # | Case | Result | Evidence |
|---|---|---|---|
| 1 | Clean install on a second package | NOT RUN | updated an existing test install that had no model state |
| 2 | First launch on Wi-Fi | PASS | state READY, hash matches, 3 requests: manifest, signature, model |
| 3 | Metered network preference | NOT RUN | |
| 4 | Offline first launch, then reconnect | NOT RUN | |
| 5, 6 | Process death or reboot during download | NOT RUN | model is too small to interrupt reliably |
| 7 | HTTP errors and resume | NOT RUN on device | unit tests only |
| 8 | Corrupted model | PASS | installed file overwritten: "model unavailable", FAILED_RETRYABLE (hash mismatch), re-downloaded on relaunch |
| 9-11 | Bad signature, version incompatibility, low storage | unit tests only | |
| 12 | Pause and resume | NOT RUN | |
| 13 | Already valid: no duplicate download | PASS | force-stop and relaunch kept 3 requests |
| 14, 15 | Update and rollback | unit tests only | one model version exists |
| 16 | Offline inference | PASS | airplane mode: "STRANDED - model 0.1.0 - suggestion only" (device/24) |
| 17 | Missing model fallback | PASS | device/26, no crash |
| 18 | Model provenance in the audit trail | NOT RUN | not implemented in the audit log |

Transfer duration, cold load and inference latency were not measured.

## Download from GitHub (default registry URL)
PASS. APK `911a0da615f98b191c06abd1bbcbb44791fddb67b7b9eac3efb0b371140c118b` installed; the model file and its state record were removed from the test app to simulate a first launch; on launch the app fetched the manifest and model from this branch on GitHub and reached READY with SHA-256 `6af06a0b...` and no crash. The other cases above were run against the local registry. The default URL was changed to `main` after this run; downloading from `main` is NOT RUN until the merge.
