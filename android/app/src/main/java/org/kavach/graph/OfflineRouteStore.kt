package org.kavach.graph

import android.database.sqlite.SQLiteDatabase
import java.io.File
import java.util.PriorityQueue
import android.os.SystemClock
import kotlin.math.abs
import kotlin.math.asin
import kotlin.math.cos
import kotlin.math.sin
import kotlin.math.sqrt

data class OfflineRoutePlace(val id: Long, val name: String, val kind: String, val nodeId: Long?)

data class OfflineCoordinateRoute(
    val result: String,
    val path: List<String>,
    val edges: List<String>,
    val travelTimeS: Double?,
    val distanceM: Double?,
    val coordinates: List<Pair<Double, Double>>,
    val originSnapDistanceM: Double?,
    val destinationSnapDistanceM: Double?,
    val uncertain: List<Excluded>,
    val caveat: String,
)

internal enum class RouteCrossingDisposition { OPEN, BLOCK, UNCERTAIN }

internal fun crossingDisposition(status: String, policy: String): RouteCrossingDisposition = when {
    status == Status.VERIFIED_OPEN -> RouteCrossingDisposition.OPEN
    status == Status.VERIFIED_CLOSED || status == Status.RESTRICTED -> RouteCrossingDisposition.BLOCK
    policy == Policy.UNVERIFIED_WARNING -> RouteCrossingDisposition.UNCERTAIN
    else -> RouteCrossingDisposition.BLOCK
}

internal fun canUseRouteEdge(vehicleMask: Int, vehicle: String, oneway: Int, forward: Boolean): Boolean {
    val bit = when (vehicle) { "light" -> 1; "medium" -> 2; "heavy" -> 4; else -> return false }
    return (vehicleMask and bit) != 0 && !(if (forward) oneway == -1 else oneway == 1)
}

internal fun routeHeuristicSeconds(lat1: Double, lon1: Double, lat2: Double, lon2: Double, speedKmh: Double): Double {
    require(speedKmh.isFinite() && speedKmh > 0.0)
    val p1 = Math.toRadians(lat1); val p2 = Math.toRadians(lat2)
    val dp = p2 - p1; val dl = Math.toRadians(lon2 - lon1)
    val h = sin(dp / 2) * sin(dp / 2) + cos(p1) * cos(p2) * sin(dl / 2) * sin(dl / 2)
    val distance = 2 * 6_371_000.0 * asin(sqrt(h.coerceIn(0.0, 1.0)))
    return distance / (speedKmh / 3.6)
}

internal data class SegmentProjection(val fraction: Double, val lat: Double, val lon: Double, val distanceM: Double)

/** Project a coordinate onto a road segment using a local metric plane. */
internal fun projectToRouteSegment(lat: Double, lon: Double, aLat: Double, aLon: Double,
                                   bLat: Double, bLon: Double): SegmentProjection {
    val scaleY = Math.PI / 180.0 * 6_371_000.0
    val scaleX = scaleY * cos(Math.toRadians(lat))
    val ax = (aLon - lon) * scaleX
    val ay = (aLat - lat) * scaleY
    val bx = (bLon - lon) * scaleX
    val by = (bLat - lat) * scaleY
    val dx = bx - ax
    val dy = by - ay
    val denominator = dx * dx + dy * dy
    val fraction = if (denominator == 0.0) 0.0 else (-(ax * dx + ay * dy) / denominator).coerceIn(0.0, 1.0)
    val projectedLat = aLat + fraction * (bLat - aLat)
    val projectedLon = aLon + fraction * (bLon - aLon)
    val px = ax + fraction * dx
    val py = ay + fraction * dy
    return SegmentProjection(fraction, projectedLat, projectedLon, sqrt(px * px + py * py))
}

internal data class PartialAccess(val nodeId: Long, val fraction: Double, val forward: Boolean)

/** Return reachable endpoint partials for travel from a snapped point or toward one. */
internal fun segmentPartials(u: Long, v: Long, fraction: Double, oneway: Int,
                             fromPoint: Boolean): List<PartialAccess> = buildList {
    if (fromPoint) {
        if (oneway != -1) add(PartialAccess(v, 1.0 - fraction, true))
        if (oneway != 1) add(PartialAccess(u, fraction, false))
    } else {
        if (oneway != -1) add(PartialAccess(u, fraction, true))
        if (oneway != 1) add(PartialAccess(v, 1.0 - fraction, false))
    }
}

/** Reads the separately hash-verified OSM route database. OSM crossing tags never imply passability. */
class OfflineRouteStore(private val file: File) {
    private data class QueueNode(val estimate: Double, val cost: Double, val id: Long)
    fun searchPlaces(query: String, limit: Int = 20): List<OfflineRoutePlace> {
        val prefix = query.trim().take(100)
        if (prefix.length < 2) return emptyList()
        val db = open()
        return try {
            db.rawQuery(
                "SELECT place_id,name,kind,node_id FROM route_places " +
                    "WHERE node_id IS NOT NULL AND name>=? COLLATE NOCASE AND name<? COLLATE NOCASE " +
                    "ORDER BY name COLLATE NOCASE LIMIT ?",
                arrayOf(prefix, "$prefix\uFFFF", limit.coerceIn(1, 50).toString()),
            ).use { cursor ->
                buildList {
                    while (cursor.moveToNext()) add(
                        OfflineRoutePlace(cursor.getLong(0), cursor.getString(1), cursor.getString(2),
                            if (cursor.isNull(3)) null else cursor.getLong(3)),
                    )
                }
            }
        } finally {
            db.close()
        }
    }

    fun coordinates(nodeIds: List<String>): List<Pair<Double, Double>> {
        val ids = nodeIds.mapNotNull { it.toLongOrNull() }
        if (ids.isEmpty()) return emptyList()
        val db = open()
        return try {
            ids.chunked(500).flatMap { chunk ->
                val marks = chunk.joinToString(",") { "?" }
                val coordinates = HashMap<Long, Pair<Double, Double>>()
                db.rawQuery("SELECT osm_id,lat,lon FROM route_nodes WHERE osm_id IN ($marks)",
                    chunk.map(Long::toString).toTypedArray()).use { cursor ->
                    while (cursor.moveToNext()) coordinates[cursor.getLong(0)] = cursor.getDouble(1) to cursor.getDouble(2)
                }
                chunk.mapNotNull(coordinates::get)
            }
        } finally {
            db.close()
        }
    }

    fun route(origin: OfflineRoutePlace, destination: OfflineRoutePlace, vehicle: String, policy: String,
              statuses: Map<String, String>): RouteResult {
        require(vehicle in VEHICLES) { "Unsupported vehicle class" }
        require(policy == Policy.STRICT || policy == Policy.UNVERIFIED_WARNING) { "Unsupported route policy" }
        val start = requireNotNull(origin.nodeId) { "Origin is not connected to the road graph" }
        val goal = requireNotNull(destination.nodeId) { "Destination is not connected to the road graph" }
        require(start != goal) { "Choose different origins and destinations" }
        val db = open()
        try {
            val best = HashMap<Long, Double>()
            val previous = HashMap<Long, Previous>()
            val excluded = linkedMapOf<String, Excluded>()
            val target = nodeCoordinates(db, goal) ?: throw IllegalStateException("Destination road node is missing")
            val maximumSpeed = MAX_ROUTE_SPEED_KMH
            val queue = PriorityQueue<QueueNode>(compareBy<QueueNode> { it.estimate }.thenBy { it.cost }.thenBy { it.id })
            best[start] = 0.0
            val startCoordinate = nodeCoordinates(db, start) ?: throw IllegalStateException("Origin road node is missing")
            queue.add(QueueNode(routeHeuristicSeconds(startCoordinate.first, startCoordinate.second,
                target.first, target.second, maximumSpeed), 0.0, start))
            var expanded = 0
            val searchStartedAt = SystemClock.elapsedRealtime()
            while (queue.isNotEmpty()) {
                val (_, cost, node) = queue.remove()
                if (cost != best[node]) continue
                if (node == goal) break
                if (++expanded > MAX_EXPANSIONS || SystemClock.elapsedRealtime() - searchStartedAt > MAX_SEARCH_MILLIS) {
                    return RouteResult("SEARCH_LIMIT", emptyList(), emptyList(), null,
                        excluded.values.toList(), emptyList(), "osm-statewide", policy,
                        "Search reached its safe time or work limit. No route result was produced; try a closer destination or request field verification.")
                }
                visit(db, "e.u=?", node, reverse = false, vehicle, policy, statuses, excluded) { next, edge, seconds, crossingId, status, lat, lon ->
                    relax(node, next, edge, seconds, crossingId, status, lat, lon, target, maximumSpeed, cost, best, previous, queue)
                }
                visit(db, "e.v=?", node, reverse = true, vehicle, policy, statuses, excluded) { next, edge, seconds, crossingId, status, lat, lon ->
                    relax(node, next, edge, seconds, crossingId, status, lat, lon, target, maximumSpeed, cost, best, previous, queue)
                }
            }
            if (goal !in best) return RouteResult(
                "NO_VERIFIED_ROUTE", emptyList(), emptyList(), null,
                excluded.values.toList(), emptyList(), "osm-statewide", policy,
                if (policy == Policy.STRICT) "No route satisfies the crossing policy. Request field verification; do not navigate."
                else "No route found in the OSM road graph. OSM coverage may be incomplete; do not navigate.",
            )

            val edges = ArrayList<String>()
            val path = ArrayList<String>()
            val routeUncertain = linkedMapOf<String, Excluded>()
            var current = goal
            path.add(current.toString())
            while (current != start) {
                val step = previous[current] ?: error("Route predecessor chain is incomplete")
                edges.add(step.edgeId)
                if (step.crossingId != null && step.status != Status.VERIFIED_OPEN) {
                    routeUncertain.putIfAbsent(step.edgeId,
                        Excluded(step.edgeId, step.crossingId, "unverified (${step.status}): included with warning"))
                }
                current = step.from
                path.add(current.toString())
            }
            edges.reverse()
            path.reverse()
            val caveat = if (routeUncertain.isNotEmpty())
                "Candidate includes crossings without verified-open status. Human review and field verification required; not navigation guidance."
            else "Mapped tagged crossings on this candidate are verified open. OSM completeness and structural safety remain unverified; this is not navigation guidance."
            return RouteResult("ROUTE_CANDIDATE", path, edges, best.getValue(goal), excluded.values.toList(),
                routeUncertain.values.take(MAX_RECORDED_EDGES).toList(), "osm-statewide", policy, caveat)
        } finally {
            db.close()
        }
    }

    /** Route arbitrary latitude/longitude points over the installed Telangana road graph. */
    fun routeCoordinates(originLat: Double, originLon: Double, destinationLat: Double, destinationLon: Double,
                         vehicle: String, policy: String, statuses: Map<String, String>,
                         maxSnapM: Double = 500.0): OfflineCoordinateRoute {
        require(originLat.isFinite() && originLat in -90.0..90.0 && originLon.isFinite() && originLon in -180.0..180.0)
        require(destinationLat.isFinite() && destinationLat in -90.0..90.0 && destinationLon.isFinite() && destinationLon in -180.0..180.0)
        require(vehicle in VEHICLES) { "Unsupported vehicle class" }
        require(policy == Policy.STRICT || policy == Policy.UNVERIFIED_WARNING) { "Unsupported route policy" }
        require(maxSnapM.isFinite() && maxSnapM in 0.0..5_000.0) { "Snap distance must be 0–5000 metres" }

        val db = open()
        try {
            val origin = nearestSegment(db, originLat, originLon, maxSnapM, vehicle, policy, statuses)
                ?: return coordinateFailure("ORIGIN_OUTSIDE_COVERAGE",
                    "Origin is outside the installed road graph or too far from an eligible road.")
            val destination = nearestSegment(db, destinationLat, destinationLon, maxSnapM, vehicle, policy, statuses)
                ?: return coordinateFailure("DESTINATION_OUTSIDE_COVERAGE",
                    "Destination is outside the installed road graph or too far from an eligible road.")

            val origins = segmentPartials(origin.u, origin.v, origin.fraction, origin.oneway, fromPoint = true)
                .filter { canUseRouteEdge(origin.vehicleMask, vehicle, origin.oneway, it.forward) }
            val goals = segmentPartials(destination.u, destination.v, destination.fraction, destination.oneway, fromPoint = false)
                .filter { canUseRouteEdge(destination.vehicleMask, vehicle, destination.oneway, it.forward) }
            if (origins.isEmpty() || goals.isEmpty()) return coordinateFailure("NO_VERIFIED_ROUTE",
                "No route satisfies the road direction, vehicle and crossing policy.")

            val best = HashMap<Long, Double>()
            val previous = HashMap<Long, Previous>()
            val startByNode = HashMap<Long, PartialAccess>()
            val excluded = linkedMapOf<String, Excluded>()
            val uncertainEdges = linkedMapOf<String, Excluded>()
            val destinationCosts = goals.associate { it.nodeId to it.fraction * destination.edgeTravelTimeS }
            val maximumSpeed = MAX_ROUTE_SPEED_KMH
            val queue = PriorityQueue<QueueNode>(compareBy<QueueNode> { it.estimate }.thenBy { it.cost }.thenBy { it.id })
            val targetLat = destination.lat
            val targetLon = destination.lon
            origins.forEach { partial ->
                val cost = partial.fraction * origin.edgeTravelTimeS
                if (cost < (best[partial.nodeId] ?: Double.POSITIVE_INFINITY)) {
                    best[partial.nodeId] = cost
                    startByNode[partial.nodeId] = partial
                    val at = nodeCoordinates(db, partial.nodeId) ?: return@forEach
                    queue.add(QueueNode(routeHeuristicSeconds(at.first, at.second, targetLat, targetLon, maximumSpeed) * ROUTE_SEARCH_HEURISTIC_WEIGHT,
                        cost, partial.nodeId))
                }
            }
            val startedAt = SystemClock.elapsedRealtime()
            var expanded = 0
            var bestCost = Double.POSITIVE_INFINITY
            var terminalNode: Long? = null
            var direct = false
            val sameEdgeDirect = if (origin.edgeId == destination.edgeId) {
                val delta = destination.fraction - origin.fraction
                val seconds = when {
                    delta >= 0 && canUseRouteEdge(origin.vehicleMask, vehicle, origin.oneway, true) -> delta * origin.edgeTravelTimeS
                    delta < 0 && canUseRouteEdge(origin.vehicleMask, vehicle, origin.oneway, false) -> -delta * origin.edgeTravelTimeS
                    else -> Double.POSITIVE_INFINITY
                }
                seconds.takeIf { it.isFinite() }
            } else null
            if (sameEdgeDirect != null) { bestCost = sameEdgeDirect; direct = true }

            while (queue.isNotEmpty()) {
                if ((queue.peek()?.estimate ?: break) >= bestCost) break
                val (_, cost, node) = queue.remove()
                if (cost != best[node]) continue
                val terminal = destinationCosts[node]
                if (terminal != null && cost + terminal < bestCost) {
                    bestCost = cost + terminal
                    terminalNode = node
                    direct = false
                }
                if (++expanded > MAX_EXPANSIONS || SystemClock.elapsedRealtime() - startedAt > MAX_SEARCH_MILLIS) {
                    return coordinateFailure("SEARCH_LIMIT",
                        "Search reached its safe time or work limit. No route result was produced; try a closer destination.")
                }
                visit(db, "e.u=?", node, reverse = false, vehicle, policy, statuses, excluded) { next, edge, seconds, crossingId, status, lat, lon ->
                    relax(node, next, edge, seconds, crossingId, status, lat, lon, targetLat to targetLon,
                        maximumSpeed, cost, best, previous, queue)
                }
                visit(db, "e.v=?", node, reverse = true, vehicle, policy, statuses, excluded) { next, edge, seconds, crossingId, status, lat, lon ->
                    relax(node, next, edge, seconds, crossingId, status, lat, lon, targetLat to targetLon,
                        maximumSpeed, cost, best, previous, queue)
                }
            }
            if (bestCost == Double.POSITIVE_INFINITY) return coordinateFailure(
                if (policy == Policy.STRICT) "NO_VERIFIED_ROUTE" else "NO_ROUTE",
                "No road route satisfies the direction, vehicle and crossing policy.")

            val routeNodes = ArrayList<Long>()
            val routeEdges = ArrayList<String>()
            var networkEdges = emptyList<String>()
            if (!direct) {
                var node = requireNotNull(terminalNode)
                routeNodes.add(node)
                while (node !in startByNode) {
                    val step = previous[node] ?: error("Coordinate route predecessor chain is incomplete")
                    routeEdges.add(step.edgeId)
                    node = step.from
                    routeNodes.add(node)
                }
                routeNodes.reverse()
                routeEdges.reverse()
                networkEdges = routeEdges.toList()
                val startEdge = origin.edgeId
                if (startEdge !in routeEdges) routeEdges.add(0, startEdge)
                if (destination.edgeId !in routeEdges) routeEdges.add(destination.edgeId)
            } else {
                routeEdges.add(origin.edgeId)
            }
            routeEdges.forEach { edgeId ->
                val crossingId = crossingForEdge(db, edgeId) ?: return@forEach
                val status = statuses[crossingId] ?: Status.UNKNOWN
                if (status != Status.VERIFIED_OPEN) uncertainEdges.putIfAbsent(edgeId,
                    Excluded(edgeId, crossingId, "unverified ($status): included with warning"))
            }

            val originPartial = if (direct) 0.0 else origin.lengthM * startByNode[routeNodes.first()]!!.fraction
            val destinationPartial = if (direct) 0.0 else destination.lengthM *
                (destinationCosts[requireNotNull(terminalNode)]!! / destination.edgeTravelTimeS)
            val geometry = ArrayList<Pair<Double, Double>>()
            geometry.add(origin.lat to origin.lon)
            routeNodes.forEach { id -> nodeCoordinates(db, id)?.let { if (geometry.last() != it) geometry.add(it) } }
            if (geometry.last() != (destination.lat to destination.lon)) geometry.add(destination.lat to destination.lon)
            val distance = if (direct) {
                abs(destination.fraction - origin.fraction) * origin.lengthM
            } else {
                originPartial + networkEdges.sumOf { edgeLength(db, it) } + destinationPartial
            }
            val caveat = buildString {
                append("Candidate follows the installed Telangana road graph. Estimated time uses OSM road-class speeds; ")
                append("no live traffic or turn-by-turn maneuver data is included. Corridor-prioritized search may not find the fastest route. OSM completeness and structural safety are unverified; this is not navigation guidance.")
                if (uncertainEdges.isNotEmpty()) append(" Candidate includes unverified crossing segments.")
            }
            return OfflineCoordinateRoute("ROUTE_CANDIDATE", routeNodes.map(Long::toString), routeEdges.distinct(),
                bestCost, distance, geometry, origin.distanceM, destination.distanceM,
                uncertainEdges.values.take(MAX_RECORDED_EDGES).toList(), caveat)
        } finally {
            db.close()
        }
    }

    private data class Snap(val edgeId: String, val wayId: Long, val segmentIndex: Int, val u: Long, val v: Long,
                            val uLat: Double, val uLon: Double, val vLat: Double, val vLon: Double,
                            val fraction: Double, val lat: Double, val lon: Double, val distanceM: Double,
                            val lengthM: Double, val edgeTravelTimeS: Double, val oneway: Int,
                            val vehicleMask: Int, val crossingId: String?)

    private fun nearestSegment(db: SQLiteDatabase, lat: Double, lon: Double, maxSnapM: Double,
                                vehicle: String, policy: String, statuses: Map<String, String>): Snap? {
        val cells = kotlin.math.ceil(maxSnapM / 1_000.0).toInt() + 1 // route_node_cells uses 0.01° (~1.1 km) cells
        val x = kotlin.math.floor(lon / 0.01).toInt()
        val y = kotlin.math.floor(lat / 0.01).toInt()
        val sql = "SELECT DISTINCT e.way_id,e.segment_index,e.u,e.v,e.length_m,e.speed_kmh,e.oneway,e.vehicle_mask,e.crossing_way_id," +
            "u.lat,u.lon,v.lat,v.lon FROM route_edges e " +
            "JOIN route_nodes u ON u.osm_id=e.u JOIN route_nodes v ON v.osm_id=e.v " +
            "WHERE e.u IN (SELECT osm_id FROM route_node_cells WHERE cell_x BETWEEN ? AND ? AND cell_y BETWEEN ? AND ?) " +
            "OR e.v IN (SELECT osm_id FROM route_node_cells WHERE cell_x BETWEEN ? AND ? AND cell_y BETWEEN ? AND ?)"
        val bounds = arrayOf((x - cells).toString(), (x + cells).toString(),
            (y - cells).toString(), (y + cells).toString())
        val hasEdgeCells = db.rawQuery(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='route_edge_cells'", null,
        ).use { it.moveToFirst() }
        val candidateSql = if (hasEdgeCells) sql +
            " OR EXISTS (SELECT 1 FROM route_edge_cells s WHERE s.way_id=e.way_id AND " +
            "s.segment_index=e.segment_index AND s.cell_x BETWEEN ? AND ? AND s.cell_y BETWEEN ? AND ?)" else sql
        val args = if (hasEdgeCells) bounds + bounds + bounds else bounds + bounds
        var nearest: Snap? = null
        db.rawQuery(candidateSql, args).use { rows ->
            while (rows.moveToNext()) {
                val way = rows.getLong(0)
                val segment = rows.getInt(1)
                val u = rows.getLong(2)
                val v = rows.getLong(3)
                val length = rows.getDouble(4)
                val speed = rows.getDouble(5)
                val oneway = rows.getInt(6)
                val mask = rows.getInt(7)
                if (!length.isFinite() || length <= 0 || !speed.isFinite() || speed <= 0 || speed > MAX_ROUTE_SPEED_KMH ||
                    (mask and vehicleBit(vehicle)) == 0 || (!canUseRouteEdge(mask, vehicle, oneway, true) &&
                        !canUseRouteEdge(mask, vehicle, oneway, false))) continue
                val crossingId = if (rows.isNull(8)) null else "OSM-W${rows.getLong(8)}"
                if (crossingId != null && crossingDisposition(statuses[crossingId] ?: Status.UNKNOWN, policy) == RouteCrossingDisposition.BLOCK) continue
                val uLat = rows.getDouble(9); val uLon = rows.getDouble(10)
                val vLat = rows.getDouble(11); val vLon = rows.getDouble(12)
                val projection = projectToRouteSegment(lat, lon, uLat, uLon, vLat, vLon)
                if (projection.distanceM > maxSnapM) continue
                if (nearest == null || projection.distanceM < nearest.distanceM) {
                    nearest = Snap("R$way.$segment", way, segment, u, v, uLat, uLon, vLat, vLon,
                        projection.fraction, projection.lat, projection.lon, projection.distanceM,
                        length, length / speed * 3.6, oneway, mask, crossingId)
                }
            }
        }
        return nearest
    }

    private fun vehicleBit(vehicle: String) = when (vehicle) { "light" -> 1; "medium" -> 2; else -> 4 }

    private fun edgeLength(db: SQLiteDatabase, edgeId: String): Double {
        val parts = edgeId.removePrefix("R").split('.')
        if (parts.size != 2) return 0.0
        return db.rawQuery("SELECT length_m FROM route_edges WHERE way_id=? AND segment_index=?",
            arrayOf(parts[0], parts[1])).use { if (it.moveToFirst()) it.getDouble(0) else 0.0 }
    }

    private fun crossingForEdge(db: SQLiteDatabase, edgeId: String): String? {
        val parts = edgeId.removePrefix("R").split('.')
        if (parts.size != 2) return null
        return db.rawQuery("SELECT crossing_way_id FROM route_edges WHERE way_id=? AND segment_index=?",
            arrayOf(parts[0], parts[1])).use {
            if (!it.moveToFirst() || it.isNull(0)) null else "OSM-W${it.getLong(0)}"
        }
    }

    private fun coordinateFailure(result: String, caveat: String) = OfflineCoordinateRoute(
        result, emptyList(), emptyList(), null, null, emptyList(), null, null, emptyList(), caveat)

    private data class Previous(val from: Long, val edgeId: String, val crossingId: String?, val status: String?)

    private fun nodeCoordinates(db: SQLiteDatabase, id: Long): Pair<Double, Double>? =
        db.rawQuery("SELECT lat,lon FROM route_nodes WHERE osm_id=?", arrayOf(id.toString())).use { cursor ->
            if (cursor.moveToFirst()) cursor.getDouble(0) to cursor.getDouble(1) else null
        }

    private fun visit(db: SQLiteDatabase, where: String, node: Long, reverse: Boolean, vehicle: String, policy: String,
                      statuses: Map<String, String>, excluded: MutableMap<String, Excluded>,
                      consume: (Long, String, Double, String?, String?, Double, Double) -> Unit) {
        val nextNode = if (reverse) "e.u" else "e.v"
        val sql = "SELECT e.way_id,e.segment_index,e.u,e.v,e.length_m,e.speed_kmh,e.oneway,e.vehicle_mask,e.crossing_way_id,n.lat,n.lon " +
            "FROM route_edges e JOIN route_nodes n ON n.osm_id=$nextNode WHERE $where"
        db.rawQuery(sql, arrayOf(node.toString())).use { rows ->
            while (rows.moveToNext()) {
                val u = rows.getLong(2)
                val v = rows.getLong(3)
                val oneway = rows.getInt(6)
                if (!canUseRouteEdge(rows.getInt(7), vehicle, oneway, forward = !reverse)) continue
                val edgeId = "R${rows.getLong(0)}.${rows.getInt(1)}"
                val crossingId = if (rows.isNull(8)) null else "OSM-W${rows.getLong(8)}"
                var crossingStatus: String? = null
                if (crossingId != null) {
                    val status = statuses[crossingId] ?: Status.UNKNOWN
                    crossingStatus = status
                    if (crossingDisposition(status, policy) == RouteCrossingDisposition.BLOCK) {
                        if (excluded.size < MAX_RECORDED_EDGES) excluded.putIfAbsent(edgeId,
                            Excluded(edgeId, crossingId, when (status) {
                                Status.VERIFIED_CLOSED -> "HARD: verified closed"
                                Status.RESTRICTED -> "HARD: restriction is not modeled for this vehicle"
                                else -> "CONSERVATIVE: status $status is not verified"
                            }))
                        continue
                    }
                }
                val length = rows.getDouble(4)
                val speed = rows.getDouble(5)
                if (!length.isFinite() || length <= 0 || !speed.isFinite() || speed <= 0) continue
                if (speed > MAX_ROUTE_SPEED_KMH) throw IllegalStateException("Route database speed exceeds the signed routing profile")
                consume(if (reverse) u else v, edgeId, length / speed * 3.6, crossingId, crossingStatus,
                    rows.getDouble(9), rows.getDouble(10))
            }
        }
    }

    private fun relax(from: Long, to: Long, edge: String, seconds: Double, crossingId: String?, status: String?,
                      lat: Double, lon: Double, target: Pair<Double, Double>, maximumSpeed: Double, cost: Double,
                      best: MutableMap<Long, Double>, previous: MutableMap<Long, Previous>,
                      queue: PriorityQueue<QueueNode>) {
        val next = cost + seconds
        if (next >= (best[to] ?: Double.POSITIVE_INFINITY)) return
        best[to] = next
        previous[to] = Previous(from, edge, crossingId, status)
        queue.add(QueueNode(next + ROUTE_SEARCH_HEURISTIC_WEIGHT *
            routeHeuristicSeconds(lat, lon, target.first, target.second, maximumSpeed), next, to))
    }

    private fun open() = SQLiteDatabase.openDatabase(file.absolutePath, null, SQLiteDatabase.OPEN_READONLY)

    companion object {
        private const val MAX_EXPANSIONS = 1_000_000
        private const val MAX_SEARCH_MILLIS = 15_000L
        private const val MAX_RECORDED_EDGES = 200
        // The statewide builder's fastest emitted road profile is 90 km/h; this scales the
        // geometric base estimate before the explicitly weighted corridor priority is applied.
        private const val MAX_ROUTE_SPEED_KMH = 90.0
        // Weighted A* prioritizes a useful corridor on the multi-million-edge regional graph.
        // The result is a valid graph path, but is not guaranteed to be the fastest one.
        private const val ROUTE_SEARCH_HEURISTIC_WEIGHT = 2.0
        private val VEHICLES = setOf("light", "medium", "heavy")
    }
}
