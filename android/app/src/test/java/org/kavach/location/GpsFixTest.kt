package org.kavach.location

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class GpsFixTest {
    private val elapsedNow = 900_000_000_000L
    private val wallNow = 1_790_000_000_000L

    private fun fix(
        elapsedAgeSeconds: Long = 30,
        wallAgeMillis: Long = 30_000,
        lat: Double = 17.4,
        lon: Double = 78.5,
        accuracyM: Double = 8.0,
    ) = Fix(lat, lon, accuracyM, wallNow - wallAgeMillis,
        elapsedNow - elapsedAgeSeconds * 1_000_000_000L)

    @Test
    fun acceptsFreshFixAndUsesMonotonicAge() {
        val fix = fix(elapsedAgeSeconds = 45, wallAgeMillis = 45_000)
        assertTrue(fix.isFresh(elapsedNow, wallNow))
        assertEquals(45L, fix.ageSeconds(elapsedNow))
        assertEquals("2026-09-21T14:12:35Z", fix.capturedAtUtc)
    }

    @Test
    fun rejectsStaleAndFutureMonotonicFixes() {
        assertFalse(fix(elapsedAgeSeconds = 121, wallAgeMillis = 121_000).isFresh(elapsedNow, wallNow))
        assertEquals(Long.MAX_VALUE, fix(elapsedAgeSeconds = -1, wallAgeMillis = 0).ageSeconds(elapsedNow))
        assertFalse(fix(elapsedAgeSeconds = -1, wallAgeMillis = 0).isFresh(elapsedNow, wallNow))
    }

    @Test
    fun rejectsInvalidCoordinatesAccuracyAndClockSkew() {
        assertFalse(fix(lat = 91.0).isFresh(elapsedNow, wallNow))
        assertFalse(fix(lon = Double.NaN).isFresh(elapsedNow, wallNow))
        assertFalse(fix(accuracyM = Double.POSITIVE_INFINITY).isFresh(elapsedNow, wallNow))
        assertFalse(fix(wallAgeMillis = -6_000).isFresh(elapsedNow, wallNow))
        assertFalse(fix(wallAgeMillis = 121_000).isFresh(elapsedNow, wallNow))
    }

    @Test
    fun gpsFailureMessagesDistinguishProviderTimeoutAndInvalidFix() {
        assertTrue(gpsFailureMessage(FixResult.Reason.PROVIDER_DISABLED, 20_000).contains("Turn on device Location"))
        assertTrue(gpsFailureMessage(FixResult.Reason.TIMED_OUT, 20_000).contains("20s"))
        assertTrue(gpsFailureMessage(FixResult.Reason.NO_VALID_FIX, 20_000).contains("fresh, accurate"))
    }
}
