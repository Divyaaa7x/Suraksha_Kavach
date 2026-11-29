package org.kavach.ui

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class OnlineRoutingTest {
    @Test fun parsesGeoJsonOrderAndTurnInstructions() {
        val routes = parseOnlineRoutes("""{"code":"Ok","routes":[{"distance":1200,"duration":180,
            "geometry":{"type":"LineString","coordinates":[[78.0,17.0],[78.01,17.01]]},
            "legs":[{"steps":[{"distance":1200,"maneuver":{"type":"turn","modifier":"left"},"name":"NH 44"}]}]}]}""")
        assertEquals(1, routes.size)
        assertEquals(17.0, routes[0].geometry[0].first, 0.0)
        assertEquals(78.01, routes[0].geometry[1].second, 0.0)
        assertEquals("Turn left onto NH 44", routes[0].maneuvers.single().instruction)
        assertTrue(routes[0].distanceM > 1000)
    }

    @Test(expected = IllegalStateException::class)
    fun rejectsProviderNoRoute() {
        parseOnlineRoutes("""{"code":"NoRoute","routes":[]}""")
    }
}
