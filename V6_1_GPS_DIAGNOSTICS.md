# V6.1 GPS Diagnostics

Added typed outcomes for provider disabled, timeout, and no valid fresh fix. The Android UI now shows acquisition state, disables duplicate requests, permits cancellation, and gives a specific next step. Cancellation removes the location listener through the cancellable coroutine; no location is fabricated. Existing freshness and accuracy validation remains in place.

Automated GPS fix tests include reason-specific messaging and both Android unit-test variants pass. The implementation still uses Android `GPS_PROVIDER`, not fused location; permission/provider-status diagnostics beyond that provider are not comprehensive. On the connected Pixel 8a, the V6.1 app was foregrounded and a request allowed to time out; no fix was obtained, and the inspection form remained blocked as intended. A fresh physical outdoor fix and signed submission remain unverified.
