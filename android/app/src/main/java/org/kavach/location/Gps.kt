package org.kavach.location

import android.annotation.SuppressLint
import android.content.Context
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.os.Looper
import android.os.SystemClock
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlin.coroutines.resume
import java.time.Instant

/** A GNSS fix with its age. The UI must never show an old fix as live (dossier T-02). */
data class Fix(
    val lat: Double,
    val lon: Double,
    val accuracyM: Double,
    val timeMs: Long,
    val elapsedRealtimeNanos: Long,
) {
    /** Monotonic age is immune to wall-clock changes while the phone is running. */
    fun ageSeconds(nowElapsedRealtimeNanos: Long): Long =
        if (elapsedRealtimeNanos <= 0L || nowElapsedRealtimeNanos < elapsedRealtimeNanos) Long.MAX_VALUE
        else (nowElapsedRealtimeNanos - elapsedRealtimeNanos) / 1_000_000_000L

    val ageS: Long get() = ageSeconds(SystemClock.elapsedRealtimeNanos())
    val capturedAtUtc: String get() = Instant.ofEpochMilli(timeMs).toString()

    fun isFresh(
        nowElapsedRealtimeNanos: Long = SystemClock.elapsedRealtimeNanos(),
        nowWallTimeMs: Long = System.currentTimeMillis(),
        maxAgeSeconds: Long = 120L,
    ): Boolean {
        val wallAgeMs = nowWallTimeMs - timeMs
        return lat.isFinite() && lat in -90.0..90.0 &&
            lon.isFinite() && lon in -180.0..180.0 &&
            accuracyM.isFinite() && accuracyM >= 0.0 && timeMs > 0L &&
            ageSeconds(nowElapsedRealtimeNanos) <= maxAgeSeconds &&
            wallAgeMs in -5_000L..(maxAgeSeconds * 1_000L)
    }
}

sealed interface FixResult {
    data class Acquired(val fix: Fix) : FixResult
    data class Failed(val reason: Reason) : FixResult

    enum class Reason { PROVIDER_DISABLED, TIMED_OUT, NO_VALID_FIX }
}

internal fun gpsFailureMessage(reason: FixResult.Reason, timeoutMs: Long): String = when (reason) {
    FixResult.Reason.PROVIDER_DISABLED -> "Turn on device Location and retry GPS."
    FixResult.Reason.TIMED_OUT -> "No GPS fix within ${timeoutMs / 1_000}s. Move outdoors and retry."
    FixResult.Reason.NO_VALID_FIX -> "GPS returned no fresh, accurate fix. Wait outdoors and retry."
}

object Gps {
    /**
     * Ask the GNSS receiver for one fix. Works without mobile data. Returns null if no fix arrives
     * within [timeoutMs] (e.g. indoors) rather than guessing a position.
     */
    @SuppressLint("MissingPermission") // the caller checks the location permission first
    suspend fun requestOneFix(context: Context, timeoutMs: Long = 20_000): FixResult {
        val lm = context.getSystemService(Context.LOCATION_SERVICE) as LocationManager
        if (!lm.isProviderEnabled(LocationManager.GPS_PROVIDER))
            return FixResult.Failed(FixResult.Reason.PROVIDER_DISABLED)
        var invalidFixSeen = false
        val result = withTimeoutOrNull(timeoutMs) {
            suspendCancellableCoroutine { cont ->
                val listener = object : LocationListener {
                    override fun onLocationChanged(loc: Location) {
                        if (!loc.hasAccuracy()) { invalidFixSeen = true; return }
                        val fix = Fix(loc.latitude, loc.longitude, loc.accuracy.toDouble(), loc.time,
                            loc.elapsedRealtimeNanos)
                        if (!fix.isFresh()) { invalidFixSeen = true; return }
                        lm.removeUpdates(this)
                        if (cont.isActive) cont.resume(FixResult.Acquired(fix))
                    }
                }
                lm.requestLocationUpdates(LocationManager.GPS_PROVIDER, 0L, 0f, listener, Looper.getMainLooper())
                cont.invokeOnCancellation { lm.removeUpdates(listener) }
            }
        }
        return result ?: FixResult.Failed(
            if (invalidFixSeen) FixResult.Reason.NO_VALID_FIX else FixResult.Reason.TIMED_OUT,
        )
    }

    /** Compatibility helper for callers that only need a nullable fresh fix. */
    suspend fun oneFix(context: Context, timeoutMs: Long = 20_000): Fix? =
        (requestOneFix(context, timeoutMs) as? FixResult.Acquired)?.fix
}
