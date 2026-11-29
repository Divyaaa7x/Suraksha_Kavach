package org.kavach.graph

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class OfflineCoordinateRoutingTest {
    @Test fun projectsCoordinateToRoadSegmentAndKeepsRoadSnapSeparate() {
        val projected = projectToRouteSegment(17.001, 78.005, 17.0, 78.0, 17.0, 78.01)
        assertEquals(0.5, projected.fraction, 0.002)
        assertEquals(17.0, projected.lat, 1e-9)
        assertEquals(78.005, projected.lon, 1e-9)
        assertTrue(projected.distanceM in 110.0..112.5)
    }

    @Test fun projectionClampsToSegmentEnds() {
        val projected = projectToRouteSegment(17.0, 77.99, 17.0, 78.0, 17.0, 78.01)
        assertEquals(0.0, projected.fraction, 0.0)
        assertEquals(78.0, projected.lon, 1e-9)
    }

    @Test fun forwardOneWayHasCorrectOriginAndDestinationPartials() {
        val from = segmentPartials(10, 20, 0.25, oneway = 1, fromPoint = true)
        val to = segmentPartials(10, 20, 0.25, oneway = 1, fromPoint = false)
        assertEquals(listOf(PartialAccess(20, 0.75, true)), from)
        assertEquals(listOf(PartialAccess(10, 0.25, true)), to)
        assertTrue(canUseRouteEdge(1, "light", 1, forward = true))
        assertFalse(canUseRouteEdge(1, "light", 1, forward = false))
    }

    @Test fun reverseOneWayHasCorrectOriginAndDestinationPartials() {
        val from = segmentPartials(10, 20, 0.25, oneway = -1, fromPoint = true)
        val to = segmentPartials(10, 20, 0.25, oneway = -1, fromPoint = false)
        assertEquals(listOf(PartialAccess(10, 0.25, false)), from)
        assertEquals(listOf(PartialAccess(20, 0.75, false)), to)
        assertTrue(canUseRouteEdge(1, "light", -1, forward = false))
        assertFalse(canUseRouteEdge(1, "light", -1, forward = true))
    }

    @Test fun bidirectionalSegmentCanStartOrFinishAtEitherEndpoint() {
        assertEquals(listOf(PartialAccess(20, 0.75, true), PartialAccess(10, 0.25, false)),
            segmentPartials(10, 20, 0.25, oneway = 0, fromPoint = true))
        assertEquals(listOf(PartialAccess(10, 0.25, true), PartialAccess(20, 0.75, false)),
            segmentPartials(10, 20, 0.25, oneway = 0, fromPoint = false))
    }

    @Test fun vehicleMaskRejectsIneligibleEdgeBeforeRouting() {
        assertTrue(canUseRouteEdge(1, "light", 0, true))
        assertFalse(canUseRouteEdge(1, "heavy", 0, true))
    }
}
