# V6 physical device test report

Date: 2026-11-29. Device: Google Pixel 8a, Android 17, ADB serial omitted. Test build: DemoDebug APK, package `org.kavach`.

## Passed on device

- Installed the newly built APK and launched the correct package. The previously installed `.atlas` package was an older app; it was not used for final V6 validation.
- Confirmed the map UI opens and renders India-wide online vector map content. The pilot-area map detail and a candidate route preview rendered on the device.
- Briefly disabled Wi-Fi while the app was foregrounded; the offline Telangana map rendered with the statewide road network and settlements, then Wi-Fi was restored.
- Confirmed the map tool menu exposes Field Tasks in the current package.
- Connected the phone and host through the same private Wi-Fi network. Configured the app to use the host LAN address and verified event sync returned `pushed 0, pulled 0, rejected 0`.
- Created a synthetic mission on the local hub and synced assigned tasks from Android. The server recorded FORWARDED and DELIVERED receipts and changed the mission state to DELIVERED. `adb reverse --list` remained empty.
- No app crash appeared during launch or the tested map/sync/task screens.

## Not verified / failed to obtain

- Requested a fresh GNSS fix while the app was foregrounded after the device was moved outdoors. The UI continued to report no GNSS fix. No coordinates are included in this report.
- The responder then explicitly marked the assignment READ and ACKNOWLEDGED. A subsequent task sync delivered both queued receipts to the hub, which reported mission state ACKNOWLEDGED.
- Did not physically submit a signed inspection requiring a current GPS fix.
- No second Android phone was available to test Nearby Connections. The Pixel-only install does not prove peer-to-peer exchange.
- No 2 GB-class device, Android 8 target, or low-memory stress device was available.
- Did not complete a live online OSRM directions request from the device or test all map gestures/responsive layouts for every density/font-scale/accessibility setting.

## Reproduction

Build from the repository root with JDK 21, Android SDK 34, and `KAVACH_RELEASE_DATA_DIR` set to the local `release-data` directory:

```powershell
cd android
./gradlew.bat :app:testDemoDebugUnitTest :app:testProductionDebugUnitTest :app:assembleDemoDebug
```

The resulting file is `android/app/build/outputs/apk/demo/debug/app-demo-debug.apk`. It is a demo/debug APK and not a signed release build.
