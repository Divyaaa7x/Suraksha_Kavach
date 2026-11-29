package org.kavach.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.kavach.graph.Policy
import org.kavach.graph.haversineM
import kotlin.math.roundToInt
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private val VEHICLES = listOf(Triple("light", "🚗", "Car"), Triple("medium", "🚐", "Van"), Triple("heavy", "🚚", "Truck"))

/** General online directions plus the conservative, crossing-aware pilot graph route. */
@Composable
fun DirectionsPanel(
    vm: KavachViewModel,
    destinationId: String?,
    previewing: Boolean,
    currentLocation: Pair<Double, Double>? = null,
    initialDestination: Pair<Double, Double>? = null,
    pickedOrigin: Pair<Double, Double>? = null,
    pickedDestination: Pair<Double, Double>? = null,
    isOnline: Boolean = false,
    includePilotRoute: Boolean = true,
    mapPickTarget: String? = null,
    onRequestLocation: () -> Unit = {},
    onPickMap: (String) -> Unit = {},
    onCancelMapPick: () -> Unit = {},
    onOnlineRoute: (List<Pair<Double, Double>>) -> Unit = {},
    onPreview: (Boolean) -> Unit,
) {
    val graph = vm.graph() ?: return
    val places = remember(graph) {
        graph.nodes.values.filter { it.kind != "junction" }.map { it.id to it.name.ifEmpty { it.id } }.sortedBy { it.second }
    }
    if (places.isEmpty()) {
        Text("This pack has no places to route between.")
        return
    }
    var origin by remember(graph) {
        mutableStateOf(places.firstOrNull { it.second.startsWith("Kamareddy") }?.first ?: places.first().first)
    }
    var dest by remember(graph, destinationId) {
        mutableStateOf(places.firstOrNull { it.first == destinationId }?.first
            ?: places.firstOrNull { it.second.contains("Hospital") }?.first ?: places.first().first)
    }
    var vehicle by remember { mutableStateOf("light") }
    var allowUnverified by remember { mutableStateOf(false) }
    var showScenario by remember { mutableStateOf(false) }
    var anywhereOrigin by remember { mutableStateOf(currentLocation) }
    var anywhereDestination by remember { mutableStateOf(initialDestination) }
    var onlineRoutes by remember { mutableStateOf<List<OnlineRoute>>(emptyList()) }
    var selectedOnlineRoute by remember { mutableIntStateOf(0) }
    var onlineError by remember { mutableStateOf("") }
    var onlineLoading by remember { mutableStateOf(false) }
    var awaitingCurrent by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()

    fun clearComputedRoute() {
        onlineRoutes = emptyList()
        onlineError = ""
        selectedOnlineRoute = 0
        vm.clearRoute()
        onOnlineRoute(emptyList())
    }

    LaunchedEffect(currentLocation) { if (anywhereOrigin == null && currentLocation != null) anywhereOrigin = currentLocation }
    LaunchedEffect(initialDestination) {
        if (initialDestination != null) {
            anywhereDestination = initialDestination
            clearComputedRoute()
        }
    }
    LaunchedEffect(pickedOrigin) {
        if (pickedOrigin != null) {
            anywhereOrigin = pickedOrigin
            clearComputedRoute()
        }
    }
    LaunchedEffect(pickedDestination) {
        if (pickedDestination != null) anywhereDestination = pickedDestination
        if (pickedDestination != null) clearComputedRoute()
    }
    LaunchedEffect(currentLocation, awaitingCurrent) {
        if (awaitingCurrent && currentLocation != null) {
            anywhereOrigin = currentLocation
            awaitingCurrent = false
            clearComputedRoute()
        }
    }
    LaunchedEffect(onlineRoutes, selectedOnlineRoute) {
        onOnlineRoute(onlineRoutes.getOrNull(selectedOnlineRoute)?.geometry.orEmpty())
    }

    Card {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(9.dp)) {
            Text("Anywhere directions", fontSize = 18.sp, fontWeight = FontWeight.Bold)
            Text("General driving route · online", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Text("From  ${anywhereOrigin?.let(::coordinateLabel) ?: "Choose current location or map point"}", fontSize = 14.sp)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                TextButton(onClick = {
                    if (currentLocation != null) {
                        anywhereOrigin = currentLocation
                        clearComputedRoute()
                    }
                    else { awaitingCurrent = true; onRequestLocation() }
                }) { Text(if (awaitingCurrent) "Locating…" else "My location") }
                TextButton(onClick = { clearComputedRoute(); onPickMap("origin") }) { Text("Pick start") }
            }
            Text("To  ${anywhereDestination?.let(::coordinateLabel) ?: "Choose a place or map point"}", fontSize = 14.sp)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                TextButton(onClick = { clearComputedRoute(); onPickMap("destination") }) { Text("Pick destination") }
                TextButton(onClick = {
                    val previous = anywhereOrigin
                    anywhereOrigin = anywhereDestination
                    anywhereDestination = previous
                    clearComputedRoute()
                }) { Text("Swap") }
            }
            if (onlineRoutes.isEmpty() && onlineError.isNotBlank()) Text(onlineError, color = Color(0xFFFF6B61))
            Button(
                enabled = isOnline && !onlineLoading && anywhereOrigin != null && anywhereDestination != null,
                onClick = {
                    val from = anywhereOrigin
                    val to = anywhereDestination
                    if (from != null && to != null) scope.launch {
                        onlineLoading = true
                        onlineError = ""
                        clearComputedRoute()
                        try {
                            onlineRoutes = withContext(Dispatchers.IO) { OnlineRouting.route(from, to) }
                            selectedOnlineRoute = 0
                            if (onlineRoutes.isEmpty()) onlineError = "No driving route found"
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                            onlineError = e.message ?: "Online routing is unavailable"
                            onlineRoutes = emptyList()
                        } finally {
                            onlineLoading = false
                        }
                    }
                },
                modifier = Modifier.fillMaxWidth(),
            ) { Text(when {
                onlineLoading -> "Finding route…"
                !isOnline -> "Online routing unavailable offline"
                else -> "Find online route"
            }) }
            if (onlineRoutes.isNotEmpty()) {
                val route = onlineRoutes[selectedOnlineRoute.coerceIn(0, onlineRoutes.lastIndex)]
                Text("${(route.distanceM / 1000).let { "%.1f".format(it) }} km · ${(route.durationS / 60).roundToInt()} min",
                    fontSize = 18.sp, fontWeight = FontWeight.SemiBold)
                if (onlineRoutes.size > 1) Column {
                    onlineRoutes.forEachIndexed { i, alternative ->
                        TextButton(onClick = { selectedOnlineRoute = i }) {
                            Text("${if (i == selectedOnlineRoute) "✓ " else ""}Route ${i + 1} · ${(alternative.distanceM / 1000).let { "%.1f".format(it) }} km")
                        }
                    }
                }
                route.maneuvers.take(5).forEach { step ->
                    Text("${step.instruction} · ${(step.distanceM / 1000).let { "%.1f".format(it) }} km",
                        fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            Text("Online requests send these coordinates to the public OSRM demo. Driving only; no live traffic or emergency access verification.",
                fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (mapPickTarget != null) Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Long press the map to set ${mapPickTarget}.", Modifier.weight(1f), fontSize = 13.sp)
                TextButton(onClick = onCancelMapPick) { Text("Cancel") }
            }
            Text("Rescue route profile", fontWeight = FontWeight.SemiBold)
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                VEHICLES.forEach { (id, icon, label) ->
                    val on = vehicle == id
                    Text("$icon $label", Modifier.weight(1f)
                        .background(if (on) MaterialTheme.colorScheme.onSurface.copy(alpha = 0.16f) else Color.Transparent,
                            RoundedCornerShape(50))
                        .clickable { vehicle = id }.padding(vertical = 8.dp),
                        textAlign = TextAlign.Center, fontSize = 12.sp,
                        fontWeight = if (on) FontWeight.SemiBold else FontWeight.Normal)
                }
            }
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween) {
                Text("Include unverified crossings", fontSize = 13.sp)
                Switch(checked = allowUnverified, onCheckedChange = { allowUnverified = it })
            }
            if (vm.hasOfflineStatewideRoutes()) {
                Button(
                    enabled = !vm.coordinateRouteBusy && anywhereOrigin != null && anywhereDestination != null,
                    onClick = {
                        val from = anywhereOrigin
                        val to = anywhereDestination
                        if (from != null && to != null) {
                            onlineRoutes = emptyList()
                            onOnlineRoute(emptyList())
                            vm.computeCoordinateRoute(from, to, vehicle,
                                if (allowUnverified) Policy.UNVERIFIED_WARNING else Policy.STRICT)
                        }
                    },
                    modifier = Modifier.fillMaxWidth(),
                ) { Text(if (vm.coordinateRouteBusy) "Finding offline route…" else "Find offline Telangana route") }
                vm.coordinateRoute?.let { result ->
                    if (result.result == "ROUTE_CANDIDATE") {
                        Text("Offline route · ${((result.distanceM ?: 0.0) / 1000).let { "%.1f".format(it) }} km · ${((result.travelTimeS ?: 0.0) / 60).roundToInt()} min",
                            fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
                        Text("Road snap: ${result.originSnapDistanceM?.let { "%.0f m".format(it) } ?: "—"} / ${result.destinationSnapDistanceM?.let { "%.0f m".format(it) } ?: "—"}",
                            fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    } else Text(result.caveat, fontSize = 13.sp, color = Color(0xFFFF6B61))
                    Text(result.caveat, fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
    }

    if (!includePilotRoute) {
        Spacer(Modifier.height(12.dp))
        return
    }

    LaunchedEffect(origin, dest, vehicle, allowUnverified, vm.scenario) {
        onPreview(false)
        vm.computeRoute(origin, dest, vehicle, if (allowUnverified) Policy.UNVERIFIED_WARNING else Policy.STRICT)
    }

    Card {
        Column(Modifier.padding(horizontal = 14.dp, vertical = 8.dp)) {
            NodePicker("From", places, origin) { origin = it }
            NodePicker("To", places, dest) { dest = it }
        }
    }
    val route = vm.route?.takeIf { it.graphVersion != "osm-statewide" }
    when {
        route == null -> Text(if (vm.message.startsWith("Route could not")) vm.message else "Finding a route…",
            Modifier.padding(8.dp))
        route.path.isEmpty() -> Card {
            Column(Modifier.padding(16.dp)) {
                Text("No verified route", color = Color(0xFFFF6B61), fontSize = 22.sp, fontWeight = FontWeight.Bold)
                Text("Ask for verification. Do not navigate on an unchecked road.", fontSize = 13.sp)
            }
        }
        else -> Card {
            Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    val km = remember(route) {
                        route.path.zipWithNext { a, b ->
                            val from = graph.nodes[a]
                            val to = graph.nodes[b]
                            if (from == null || to == null) 0.0 else haversineM(from, to)
                        }.sum() / 1000.0
                    }
                    val minutes = ((route.travelTimeS ?: 0.0) / 60.0).roundToInt()
                    Text(if (minutes >= 60) "${minutes / 60} hr ${minutes % 60} min" else "$minutes min",
                        fontSize = 28.sp, fontWeight = FontWeight.Bold)
                    Text("%.1f km · class speeds, not live traffic".format(km), fontSize = 13.sp,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                    val skipped = route.excluded.mapNotNull { it.crossingId }.distinct().size
                    if (skipped > 0) Text("$skipped unverified crossings in the area are not used", fontSize = 13.sp,
                        color = Color(0xFFE8A33D))
                }
                Button(
                    onClick = { onPreview(!previewing) },
                    colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF2FBF4F), contentColor = Color.White),
                    shape = RoundedCornerShape(16.dp),
                ) {
                    Text(if (previewing) "Stop" else "Preview", fontSize = 18.sp, fontWeight = FontWeight.Bold,
                        modifier = Modifier.padding(vertical = 8.dp))
                }
            }
        }
    }
    route?.let { Text(it.caveat, Modifier.padding(top = 8.dp), fontSize = 12.sp,
        color = MaterialTheme.colorScheme.onSurfaceVariant) }
    vm.shortest?.travelTimeS?.let {
        Text("Shortest path ignoring crossing status: ${(it / 60).roundToInt()} min (comparison only)",
            fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
    TextButton(onClick = { showScenario = !showScenario }) { Text("Flood scenario (demo)") }
    if (showScenario) OutlinedTextField(
        value = vm.scenario, onValueChange = { vm.scenario = it },
        label = { Text("Crossings at risk, e.g. OSM-W123,OSM-W456") }, modifier = Modifier.fillMaxWidth(),
    )
}

private fun coordinateLabel(point: Pair<Double, Double>) = "%.5f, %.5f".format(point.first, point.second)

@Composable
private fun Card(content: @Composable () -> Unit) {
    Surface(Modifier.fillMaxWidth(), shape = RoundedCornerShape(18.dp), color = MaterialTheme.colorScheme.surfaceVariant,
        contentColor = MaterialTheme.colorScheme.onSurface,
        content = content)
}
