package org.kavach.ui

import org.junit.Assert.assertEquals
import org.junit.Test

class TiltZoomTest {
    @Test
    fun threeDimensionalViewZoomsInOnlyFromTownLevel() {
        assertEquals(3.7, tiltedZoom(3.7, true), 0.0)    // all-India view: tilt where you are
        assertEquals(11.9, tiltedZoom(11.9, true), 0.0)
        assertEquals(15.5, tiltedZoom(14.0, true), 0.0)  // town in view: close enough for buildings
        assertEquals(17.0, tiltedZoom(17.0, true), 0.0)
        assertEquals(14.0, tiltedZoom(14.0, false), 0.0)
    }
}
