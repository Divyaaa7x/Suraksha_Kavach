package org.kavach.ui

import android.os.SystemClock
import org.kavach.core.Json
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.atomic.AtomicLong

internal data class OnlineManeuver(val instruction: String, val distanceM: Double)
internal data class OnlineRoute(
    val distanceM: Double,
    val durationS: Double,
    val geometry: List<Pair<Double, Double>>,
    val maneuvers: List<OnlineManeuver>,
)

/** OSRM public demo client. It is general driving guidance and never a rescue-access route. */
internal object OnlineRouting {
    private const val ENDPOINT = "https://router.project-osrm.org/route/v1/driving/"
    private val lastRequest = AtomicLong(0)

    fun route(origin: Pair<Double, Double>, destination: Pair<Double, Double>): List<OnlineRoute> {
        require(valid(origin) && valid(destination)) { "Choose valid map coordinates" }
        synchronized(lastRequest) {
            val wait = 1_000L - (SystemClock.elapsedRealtime() - lastRequest.get())
            if (wait > 0) Thread.sleep(wait)
            lastRequest.set(SystemClock.elapsedRealtime())
        }
        val coords = "${origin.second},${origin.first};${destination.second},${destination.first}"
        val url = URL("$ENDPOINT$coords?alternatives=2&steps=true&overview=full&geometries=geojson")
        val connection = (url.openConnection() as HttpURLConnection).apply {
            connectTimeout = 8_000
            readTimeout = 12_000
            setRequestProperty("User-Agent", "SurakshaKavach/0.6 (prototype directions)")
        }
        try {
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val body = stream.bufferedReader().use { it.readText() }
            if (code !in 200..299) error("Online routing unavailable (HTTP $code)")
            return parseOnlineRoutes(body)
        } finally {
            connection.disconnect()
        }
    }

    private fun valid(p: Pair<Double, Double>) = p.first.isFinite() && p.second.isFinite()
        && p.first in -90.0..90.0 && p.second in -180.0..180.0
}

internal fun parseOnlineRoutes(body: String): List<OnlineRoute> {
    fun objectMap(value: Any?): Map<*, *> = value as? Map<*, *> ?: error("Invalid routing provider response")
    fun array(value: Any?): List<*> = value as? List<*> ?: emptyList<Any?>()
    fun number(value: Any?, fallback: Double = 0.0) = (value as? Number)?.toDouble() ?: fallback
    val response = objectMap(Json.parse(body))
    if (response["code"] != "Ok") error("No online driving route is available")
    val routes = response["routes"] as? List<*> ?: error("Routing provider returned no routes")
    return routes.mapNotNull { raw ->
        val route = objectMap(raw)
        val geometryData = objectMap(route["geometry"])
        val geometry = array(geometryData["coordinates"]).mapNotNull { pointValue ->
            val point = array(pointValue)
            if (point.size < 2) null else number(point[1]) to number(point[0])
        }
        val legs = array(route["legs"])
        val steps = legs.firstOrNull()?.let { array(objectMap(it)["steps"]) }.orEmpty()
        val maneuvers = steps.map { stepValue ->
            val step = objectMap(stepValue)
            val maneuver = step["maneuver"]?.let(::objectMap)
            val type = maneuver?.get("type")?.toString().orEmpty()
            val modifier = maneuver?.get("modifier")?.toString().orEmpty()
            val road = step["name"]?.toString()?.takeIf { it.isNotBlank() }
            val words = when (type) {
                "depart" -> "Start"
                "arrive" -> "Arrive"
                "turn" -> "Turn ${modifier.ifBlank { "ahead" }}"
                "continue" -> "Continue"
                "merge" -> "Merge ${modifier.ifBlank { "ahead" }}"
                "roundabout", "rotary" -> "Enter roundabout"
                "fork" -> "Keep ${modifier.ifBlank { "ahead" }}"
                "new name" -> "Continue"
                else -> type.replaceFirstChar(Char::uppercase).ifBlank { "Continue" }
            }
            OnlineManeuver(if (road == null) words else "$words onto $road", number(step["distance"]))
        }
        if (geometry.size < 2) null else OnlineRoute(number(route["distance"]), number(route["duration"]), geometry, maneuvers)
    }
}
