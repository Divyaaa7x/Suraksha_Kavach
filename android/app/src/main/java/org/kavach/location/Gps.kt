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

object Gps {
    /**
     * Ask the GNSS receiver for one fix. Works without mobile data. Returns null if no fix arrives
     * within [timeoutMs] (e.g. indoors) rather than guessing a position.
     */
    @SuppressLint("MissingPermission") // the caller checks the location permission first
    suspend fun oneFix(context: Context, timeoutMs: Long = 20_000): Fix? {
        val lm = context.getSystemService(Context.LOCATION_SERVICE) as LocationManager
        if (!lm.isProviderEnabled(LocationManager.GPS_PROVIDER)) return null
        return withTimeoutOrNull(timeoutMs) {
            suspendCancellableCoroutine { cont ->
                val listener = object : LocationListener {
                    override fun onLocationChanged(loc: Location) {
                        if (!loc.hasAccuracy()) return
                        val fix = Fix(loc.latitude, loc.longitude, loc.accuracy.toDouble(), loc.time,
                            loc.elapsedRealtimeNanos)
                        if (!fix.isFresh()) return
                        lm.removeUpdates(this)
                        if (cont.isActive) cont.resume(fix)
                    }
                }
                lm.requestLocationUpdates(LocationManager.GPS_PROVIDER, 0L, 0f, listener, Looper.getMainLooper())
                cont.invokeOnCancellation { lm.removeUpdates(listener) }
            }
        }
    }
}
