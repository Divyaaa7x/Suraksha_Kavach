package org.kavach.ui

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class WeatherAgeTest {
    @Test fun chipShowsAgeOnlyWhenStaleOrOffline() {
        assertNull(weatherAgeNote(29, true))
        assertEquals("Old · 2 h 5 min", weatherAgeNote(125, true))
        assertEquals("Offline · 3 min old", weatherAgeNote(3, false))
        assertEquals("Offline · 2 d old", weatherAgeNote(2900, false))
    }
}
