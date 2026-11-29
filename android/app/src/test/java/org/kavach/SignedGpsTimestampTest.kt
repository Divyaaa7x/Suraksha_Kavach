package org.kavach

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.kavach.core.Signed

class SignedGpsTimestampTest {
    @Test
    fun locationFixTimestampIsCoveredBySignedObservation() {
        assumeTrue("synthetic signing is demo-only", BuildConfig.DEMO_MODE)
        val fixTimeMs = 1_790_000_000_000L
        val event = Signed.observation("crossing-1", "OPEN", 17.4, 78.5, 8.0,
            "test fixture", "pack-1", locationFixTimeMs = fixTimeMs)
        val position = event["position"] as Map<*, *>
        assertEquals("2026-09-21T14:13:20Z", position["location_fix_at"])
        assertNotNull(event["signature"])
    }
}
