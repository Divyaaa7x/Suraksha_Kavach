package org.kavach.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.animation.core.tween
import androidx.compose.animation.animateContentSize
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AddCircle
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Place
import org.kavach.PackState
import org.kavach.BuildConfig
import org.kavach.graph.Policy
import org.kavach.graph.OfflineRoutePlace
import org.kavach.graph.RoadGraph
import org.kavach.graph.Status
import org.kavach.sync.NearbyRelay
import kotlinx.coroutines.delay
import java.time.OffsetDateTime
import java.time.ZoneOffset


/** Status colours. Colour is never the only signal: every status also has a text label. */
fun statusColor(status: String): Color = when (status) {
    Status.VERIFIED_OPEN -> Color(0xFF1B7F3B)
    Status.VERIFIED_CLOSED -> Color(0xFFB3261E)
    Status.REPORTED_OPEN, Status.REPORTED_CLOSED, Status.RESTRICTED -> Color(0xFFA15C00)
    Status.DISPUTED -> Color(0xFF8A2BE2)
    Status.STALE -> Color(0xFF5B6470)
    Status.PREDICTED_RISK -> Color(0xFF0B6E99)
    else -> Color(0xFF6B4FBB) // UNKNOWN
}

@Composable
fun AppScreen(vm: KavachViewModel, onRequestLocation: () -> Unit, onStartNearby: () -> Unit) {
    val state by vm.packState.collectAsState()
    when (val s = state) {
        is PackState.Loading -> Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally) {
            CircularProgressIndicator()
            Text("Verifying the offline map pack…", Modifier.padding(top = 12.dp))
        }
        is PackState.Failed -> Column(Modifier.padding(16.dp)) {
            Text("Pack failed verification", fontWeight = FontWeight.Bold, color = Color(0xFFB3261E))
            Text(s.message)
            Text("The app will not show routes from an unverified pack.")
        }
        is PackState.Ready -> AtlasHome(vm, onRequestLocation, onStartNearby)
    }
}

@Composable
private fun Section(title: String, content: @Composable () -> Unit) {
    Card(
        Modifier.fillMaxWidth().padding(vertical = 6.dp).animateContentSize(tween(180)),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    ) {
        Column(Modifier.padding(12.dp)) {
            Text(title, fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.titleMedium)
            Column(Modifier.padding(top = 6.dp)) { content() }
        }
    }
}

@Composable
internal fun HomeScreen(vm: KavachViewModel, onGo: (Int) -> Unit) {
    val packState by vm.packState.collectAsState()
    val detailReady = (packState as? PackState.Ready)?.offlineMapDatabase != null
    val graph = vm.graph() ?: return
    val (packVersion, packCreated) = vm.packInfo()
    Section("Ready for the field") {
        Text(if (detailReady) "Offline map available" else "Pilot map ready · preparing detailed map",
            color = MaterialTheme.colorScheme.primary,
            fontWeight = FontWeight.SemiBold)
        Text("Route graph · ${graph.edges.size} segments · ${graph.crossings.size} crossings")
        Text("Map updated ${ageText(packCreated)} ago")
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 10.dp)) {
            Button(onClick = { onGo(1) }) { Text("Open map") }
            OutlinedButton(onClick = { onGo(2) }) { Text("Report") }
        }
    }
    val counts = vm.statuses.values.groupingBy { it.status }.eachCount()
    Section("Crossing status") {
        Text("${counts[Status.UNKNOWN] ?: graph.crossings.size} awaiting field verification",
            color = statusColor(Status.UNKNOWN), fontWeight = FontWeight.SemiBold)
        Text("OSM bridge and ford tags are not safety checks.",
            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        val other = counts.filterKeys { it != Status.UNKNOWN }
        if (other.isNotEmpty()) {
            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(other.entries.toList()) { (status, count) ->
                    Text("$status · $count", color = statusColor(status),
                        style = MaterialTheme.typography.labelMedium)
                }
            }
        }
    }
    Section("This device") {
        Text("Field responder · demo key", style = MaterialTheme.typography.bodyMedium)
        Text("${vm.counts.first} reports · ${vm.counts.second} approvals on this phone",
            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text("Pack $packVersion", style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
    Text("Decision support only · human review required",
        style = MaterialTheme.typography.labelSmall,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.padding(horizontal = 8.dp, vertical = 12.dp))
}

private fun ageText(createdAt: String): String = try {
    val secs = OffsetDateTime.now(ZoneOffset.UTC).toEpochSecond() - OffsetDateTime.parse(createdAt).toEpochSecond()
    when {
        secs < 3600 -> "${secs / 60} min"
        secs < 86400 -> "${secs / 3600} h"
        else -> "${secs / 86400} days"
    }
} catch (e: Exception) {
    "unknown"
}

@Composable
internal fun MapScreen(vm: KavachViewModel) {
    val packState by vm.packState.collectAsState()
    val graph = vm.graph() ?: return
    val areas = vm.indiaAreas()
    val selectedArea = areas.firstOrNull { it.code == vm.selectedMapArea }
    val offlineRegions = vm.offlineMapRegions()
    val offlineCodes = offlineRegions.map { it.first }.toSet()
    val offlineAreas = areas.filter { it.code in offlineCodes }
    val activeMapArea = selectedArea?.takeIf { it.code in offlineCodes } ?: offlineAreas.firstOrNull()
    val mapHeight = (LocalConfiguration.current.screenHeightDp * .45f).coerceIn(280f, 420f).dp
    val crossingOptions = remember(graph) {
        graph.crossings.keys.sorted().map { id -> id to "$id · ${graph.crossings[id]?.kind ?: "crossing"}" }
    }
    var focusLocation by remember { mutableStateOf<Pair<Double, Double>?>(null) }
    if (!vm.showLocalDetail) {
        Section("India · ${areas.size} states and union territories") {
            IndiaOverviewMap(areas, vm.selectedMapArea, onSelect = { vm.selectedMapArea = it })
            if (areas.isNotEmpty()) {
                NodePicker("State or UT", areas.map { it.code to it.name },
                    vm.selectedMapArea) { vm.selectedMapArea = it }
            }
            Text(if (selectedArea != null && selectedArea.code in offlineCodes) "${selectedArea.name} offline road map · ${vm.offlineCoverageLabel()} coverage"
                else "Reference boundary only · no local road map installed",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
    if (vm.showLocalDetail) {
        Section("${activeMapArea?.name ?: "Regional"} · offline map") {
            OutlinedButton(onClick = { vm.showLocalDetail = false }) { Text("India") }
            val ready = packState as? PackState.Ready
            val mapDatabase = ready?.offlineMapDatabase
            if (offlineAreas.size > 1) {
                NodePicker("Offline region", offlineAreas.map { it.code to it.name },
                    activeMapArea?.code.orEmpty()) { vm.selectedMapArea = it }
            }
            if (mapDatabase != null && activeMapArea != null) {
                TelanganaOfflineMap(
                    database = mapDatabase,
                    state = activeMapArea,
                    graph = graph,
                    statuses = vm.statuses,
                    selectedCrossing = vm.selectedCrossing,
                    highlightedEdges = vm.highlightedRouteEdges,
                    onSelectCrossing = { vm.selectedCrossing = it },
                    mapHeight = mapHeight,
                    focusLocation = focusLocation,
                    highlightedRouteCoordinates = vm.highlightedRouteCoordinates,
                )
                NodePicker("Pilot crossing", crossingOptions, vm.selectedCrossing.orEmpty()) {
                    vm.selectedCrossing = it
                }
                var query by remember { mutableStateOf("") }
                val searchPlaces = remember(graph) {
                    graph.nodes.values.filter { it.kind != "junction" }
                        .sortedBy { it.name.ifBlank { it.id } }
                }
                OutlinedTextField(
                    value = query,
                    onValueChange = { query = it },
                    label = { Text("Search crossings and places") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth().padding(top = 8.dp),
                )
                val searchCrossings = remember(query, graph) {
                    if (query.isBlank()) emptyList() else graph.crossings.values.filter {
                        it.id.contains(query, true) || it.kind.contains(query, true)
                    }.take(8).map { it.id to "${it.id} · ${it.kind}" }
                }
                val searchResults = remember(query, graph) {
                    if (query.isBlank()) emptyList() else {
                        searchPlaces.filter { it.name.contains(query, true) || it.id.contains(query, true) }.take(8)
                    }
                }
                if (searchResults.isNotEmpty() || searchCrossings.isNotEmpty()) {
                    LazyColumn(Modifier.fillMaxWidth().heightIn(max = 220.dp)) {
                        items(searchCrossings, key = { it.first }) { (id, label) ->
                            Text(label, Modifier.fillMaxWidth().clickable {
                                vm.selectedCrossing = id
                                val edge = graph.edges.values.firstOrNull { it.crossingId == id }
                                val a = edge?.let { graph.nodes[it.u] }; val b = edge?.let { graph.nodes[it.v] }
                                if (a != null && b != null) focusLocation = (a.lat + b.lat) / 2 to (a.lon + b.lon) / 2
                                query = label
                            }
                                .padding(vertical = 10.dp, horizontal = 8.dp))
                        }
                        items(searchResults, key = { it.id }) { node ->
                            Text(
                                "${node.name.ifBlank { node.id }} · ${node.kind}",
                                Modifier.fillMaxWidth().clickable {
                                    query = node.name.ifBlank { node.id }
                                    val crossing = node.id.takeIf { it in graph.crossings }
                                    if (crossing != null) vm.selectedCrossing = crossing
                                    focusLocation = node.lat to node.lon
                                }.padding(vertical = 10.dp, horizontal = 8.dp),
                            )
                        }
                    }
                }
                Text("Pinch to zoom · drag to explore · OSM map",
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(top = 6.dp))
                Text(if (vm.hasOfflineStatewideRoutes()) "Offline route graph: ${vm.offlineCoverageLabel()} · OSM"
                    else "Route analysis: Medak and Kamareddy",
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
            } else {
                Text(ready?.offlineMapError?.let { "Regional detail map unavailable · pilot map shown" }
                    ?: "Preparing regional detail map · pilot map available",
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
                RealMap(graph, vm.features(), vm.statuses, vm.selectedCrossing,
                    onSelect = { vm.selectedCrossing = it }, highlightedEdges = vm.highlightedRouteEdges,
                    mapHeight = mapHeight)
            }
            if (vm.highlightedRouteEdges.isNotEmpty()) {
                val matched = vm.highlightedRouteEdges.count { it in graph.edges }
                Text(
                    if (vm.route?.graphVersion == "osm-statewide")
                        "Statewide route candidate · ${vm.highlightedRouteEdges.size} road segments"
                    else if (matched == vm.highlightedRouteEdges.size)
                        "Candidate route · $matched segments"
                    else "Map mismatch · $matched of ${vm.highlightedRouteEdges.size} segments",
                    style = MaterialTheme.typography.labelSmall,
                    color = if (matched == vm.highlightedRouteEdges.size) Color(0xFF00695C) else Color(0xFFB3261E),
                )
            }
        }
    }
    val sel = vm.selectedCrossing
    if (vm.showLocalDetail && sel != null) {
        val st = vm.statuses[sel]
        val dep = vm.inspection.firstOrNull { it.crossingId == sel }
        Section("Selected crossing · $sel") {
            OutlinedButton(onClick = { vm.selectedCrossing = null }) { Text("Clear selection") }
            Text("Kind: ${graph.crossings[sel]?.kind ?: "unknown"} (from the OpenStreetMap tag, not an inspection)")
            Text("Status: ${st?.status ?: "UNKNOWN"}", color = statusColor(st?.status ?: Status.UNKNOWN),
                fontWeight = FontWeight.SemiBold)
            if (st?.conflictWithReports == true) Text("Conflicting reports exist. Shown, not auto-resolved.")
            Text(if (dep != null) "${dep.cutOff} settlement(s) lose facility access if this is closed (structural)."
                 else "No settlement depends on this crossing alone.", fontSize = 13.sp)
        }
    }
    if (vm.showLocalDetail) Section("Map key") {
        LazyRow(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            items(listOf(Status.UNKNOWN, Status.REPORTED_CLOSED, Status.VERIFIED_OPEN, Status.VERIFIED_CLOSED)) {
                Text(it.replace("_", " "), color = statusColor(it),
                    style = MaterialTheme.typography.labelSmall)
            }
        }
        Text("Blue · water   □ facility   ○ settlement", style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
internal fun ReportScreen(vm: KavachViewModel, onRequestLocation: () -> Unit) {
    val graph = vm.graph() ?: return
    val crossings = remember(graph) { graph.crossings.keys.sorted() }
    val crossingOptions = remember(graph) {
        crossings.map { id -> id to "$id · ${graph.crossings[id]?.kind ?: "crossing"}" }
    }
    var type by remember { mutableStateOf("CLOSED") }
    var note by remember { mutableStateOf("") }
    val asset = vm.selectedCrossing ?: crossings.firstOrNull() ?: ""
    Section("New report") {
        Text("Saved as an unverified field claim.", style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant)
        NodePicker("Crossing", crossingOptions, asset) {
            vm.selectedCrossing = it
        }
        Text("Observed", Modifier.padding(top = 8.dp))
        LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            items(listOf("WATER", "BLOCKAGE", "CLOSED", "OPEN", "UNKNOWN")) { t ->
                FilterChip(selected = type == t, onClick = { type = t }, label = { Text(t) })
            }
        }
        OutlinedTextField(
            value = note, onValueChange = { note = it.take(200) },
            label = { Text("Note (optional)") }, modifier = Modifier.fillMaxWidth(),
        )
        CategorySuggestion(note)
        val f = vm.fix
        Text(
            if (f == null) "Location not added"
            else "Location · ±${f.accuracyM.toInt()} m · ${f.ageS}s ago",
            Modifier.padding(top = 6.dp),
        )
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 6.dp)) {
            Button(onClick = onRequestLocation, enabled = !vm.gpsRequestActive) {
                Text(if (vm.gpsRequestActive) "Acquiring GPS…" else "Get GPS fix")
            }
            if (vm.gpsRequestActive) TextButton(onClick = vm::cancelFixRequest) { Text("Cancel") }
            Button(onClick = { vm.submitObservation(asset, type, note) }, enabled = asset.isNotBlank()) {
                Text("Save report")
            }
        }
        if (vm.message.isNotEmpty()) Text(vm.message, Modifier.padding(top = 8.dp))
    }
}

@Composable
internal fun NodePicker(label: String, nodes: List<Pair<String, String>>, selected: String, onPick: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Text(label, Modifier.padding(top = 6.dp))
    OutlinedButton(onClick = { open = !open }, modifier = Modifier.fillMaxWidth()) {
        Text(nodes.firstOrNull { it.first == selected }?.second ?: selected.ifBlank { "Choose a crossing" })
    }
    if (open) {
        LazyColumn(Modifier.fillMaxWidth().height(200.dp).border(1.dp, Color(0xFFC9CED6), RoundedCornerShape(8.dp))) {
            items(nodes) { (id, name) ->
                Text(name, Modifier.fillMaxWidth().clickable { onPick(id); open = false }.padding(10.dp))
            }
        }
    }
}

@Composable
internal fun RoutesScreen(vm: KavachViewModel, destinationId: String? = null, onShowMap: () -> Unit) {
    val graph = vm.graph() ?: return
    val hasStatewideRoutes = vm.hasOfflineStatewideRoutes()
    var statewideMode by remember(graph) { mutableStateOf(hasStatewideRoutes) }
    if (hasStatewideRoutes) Section("Routing coverage") {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(selected = statewideMode, onClick = { statewideMode = true }, label = { Text("${vm.offlineCoverageLabel()} offline") })
            FilterChip(selected = !statewideMode, onClick = { statewideMode = false }, label = { Text("Pilot") })
        }
    }
    if (hasStatewideRoutes && statewideMode) {
        StatewideRoutesScreen(vm, onShowMap)
        return
    }
    val places = remember(graph) {
        graph.nodes.values.filter { it.kind != "junction" }
            .map { it.id to (it.name.ifEmpty { it.id }) }
            .sortedBy { it.second }
    }
    if (places.isEmpty()) {
        Section("Route planning unavailable") { Text("This pack has no routable settlements or facilities.") }
        return
    }
    var origin by remember(graph) { mutableStateOf(places.firstOrNull { it.second.startsWith("Kamareddy") }?.first ?: places.first().first) }
    var dest by remember(graph, destinationId) {
        mutableStateOf(places.firstOrNull { it.first == destinationId }?.first
            ?: places.firstOrNull { it.second.contains("Hospital") }?.first ?: places.first().first)
    }
    var vehicle by remember { mutableStateOf("light") }
    var policy by remember { mutableStateOf(Policy.STRICT) }
    Section("Compare routes") {
        NodePicker("From", places, origin) { origin = it }
        NodePicker("To (hospital or settlement)", places, dest) { dest = it }
        Text("Vehicle", Modifier.padding(top = 6.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf("light", "medium", "heavy").forEach { v ->
                FilterChip(selected = vehicle == v, onClick = { vehicle = v }, label = { Text(v) })
            }
        }
        Text("Policy", Modifier.padding(top = 6.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            FilterChip(selected = policy == Policy.STRICT, onClick = { policy = Policy.STRICT }, label = { Text("strict") })
            FilterChip(selected = policy == Policy.UNVERIFIED_WARNING, onClick = { policy = Policy.UNVERIFIED_WARNING },
                label = { Text("unverified + warning") })
        }
        OutlinedTextField(
            value = vm.scenario, onValueChange = { vm.scenario = it },
            label = { Text("Scenario overlay: crossings at risk (demo, e.g. OSM-W123,OSM-W456)") },
            modifier = Modifier.fillMaxWidth().padding(top = 6.dp),
        )
        Button(onClick = { vm.computeRoute(origin, dest, vehicle, policy) }, modifier = Modifier.padding(top = 8.dp)) {
            Text("Compute route")
        }
        if (vm.message.startsWith("Route could not")) Text(vm.message, color = Color(0xFFB3261E))
    }
    vm.route?.takeIf { it.graphVersion != "osm-statewide" }?.let { r ->
        Section("Result: ${r.result}") {
            if (r.path.isNotEmpty()) Text("Road nodes on route: ${r.path.size}; segments: ${r.edges.size}")
            if (r.path.isNotEmpty()) OutlinedButton(onClick = onShowMap) { Text("Show route on map") }
            r.travelTimeS?.let { Text("Estimated travel time: ${it.toInt()} s at class speeds (not measured)") }
            Text(r.caveat, fontSize = 13.sp)
            Text("Graph ${r.graphVersion} · policy ${r.policy}", fontSize = 12.sp)
            if (r.excluded.isNotEmpty()) {
                Text("Excluded (${r.excluded.size} segments):", fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 6.dp))
                r.excluded.take(15).forEach { Text("• ${it.crossingId}: ${it.reason}", fontSize = 13.sp) }
            }
            if (r.uncertain.isNotEmpty()) {
                Text("Uncertain (included with warning):", fontWeight = FontWeight.SemiBold)
                r.uncertain.take(15).forEach { Text("• ${it.crossingId}: ${it.reason}", fontSize = 13.sp) }
            }
        }
    }
    vm.shortest?.let { s ->
        Section("Baseline: plain shortest path (ignores crossing status)") {
            if (s.path.isEmpty()) Text("No path")
            else Text("${s.path.size} road nodes · ${s.travelTimeS?.toInt()} s. Compare with the constrained route above.")
        }
    }
}

@Composable
private fun StatewideRoutesScreen(vm: KavachViewModel, onShowMap: () -> Unit) {
    var originQuery by remember { mutableStateOf(vm.statewideOrigin?.name.orEmpty()) }
    var destinationQuery by remember { mutableStateOf(vm.statewideDestination?.name.orEmpty()) }
    var vehicle by remember { mutableStateOf("light") }
    var policy by remember { mutableStateOf(Policy.STRICT) }
    Section("${vm.offlineCoverageLabel()} · offline route planning") {
        Text("Search mapped places. Unknown crossings are blocked in strict mode; warning routes include uncertain crossings and require human review.",
            style = MaterialTheme.typography.bodySmall)
        RoutePlaceSearch("From", originQuery, vm.statewideOriginSearchResults, vm.statewideOrigin,
            onQuery = { originQuery = it; vm.searchStatewidePlaces(it, true) },
            onSelect = { originQuery = it.name; vm.selectStatewidePlace(it, true) })
        RoutePlaceSearch("To", destinationQuery, vm.statewideDestinationSearchResults, vm.statewideDestination,
            onQuery = { destinationQuery = it; vm.searchStatewidePlaces(it, false) },
            onSelect = { destinationQuery = it.name; vm.selectStatewidePlace(it, false) })
        Text("Vehicle", Modifier.padding(top = 6.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf("light", "medium", "heavy").forEach { v ->
                FilterChip(selected = vehicle == v, onClick = { vehicle = v }, label = { Text(v) })
            }
        }
        Text("Crossing policy", Modifier.padding(top = 6.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            FilterChip(selected = policy == Policy.STRICT, onClick = { policy = Policy.STRICT }, label = { Text("Strict") })
            FilterChip(selected = policy == Policy.UNVERIFIED_WARNING,
                onClick = { policy = Policy.UNVERIFIED_WARNING }, label = { Text("Warning") })
        }
        Button(onClick = { vm.computeStatewideRoute(vehicle, policy) }, enabled = !vm.statewideRouteBusy,
            modifier = Modifier.padding(top = 8.dp)) { Text("Plan offline route") }
        if (vm.statewideRouteBusy) CircularProgressIndicator(Modifier.padding(8.dp))
        if (vm.message.startsWith("Statewide route") || vm.message.startsWith("Choose both"))
            Text(vm.message, color = Color(0xFFB3261E), modifier = Modifier.padding(top = 6.dp))
    }
    if (!vm.statewideRouteBusy) vm.route?.takeIf { it.graphVersion == "osm-statewide" }?.let { route ->
        Section("Result · ${route.result.replace('_', ' ')}") {
            if (route.path.isNotEmpty()) {
                Text("${route.edges.size} road segments · ${route.travelTimeS?.toInt()} s estimated")
                OutlinedButton(onClick = onShowMap, modifier = Modifier.padding(top = 6.dp)) { Text("Show on map") }
            }
            Text(route.caveat, style = MaterialTheme.typography.bodySmall)
            if (route.uncertain.isNotEmpty()) Text("${route.uncertain.size} uncertain crossing segment(s) included",
                color = Color(0xFFA15C00))
        }
    }
}

@Composable
private fun RoutePlaceSearch(label: String, query: String, results: List<OfflineRoutePlace>,
                             selected: OfflineRoutePlace?, onQuery: (String) -> Unit,
                             onSelect: (OfflineRoutePlace) -> Unit) {
    OutlinedTextField(value = query, onValueChange = onQuery, label = { Text(label) }, singleLine = true,
        supportingText = { selected?.let { Text("${it.kind} · offline OSM") } },
        modifier = Modifier.fillMaxWidth().padding(top = 6.dp))
    if (results.isNotEmpty()) LazyColumn(Modifier.fillMaxWidth().heightIn(max = 180.dp)) {
        items(results, key = { it.id }) { place ->
            Text("${place.name} · ${place.kind}", Modifier.fillMaxWidth()
                .clickable { onSelect(place) }.padding(horizontal = 10.dp, vertical = 10.dp))
        }
    }
}

@Composable
internal fun AnalysisScreen(vm: KavachViewModel) {
    Section("Settlements with no verified path to a facility (strict)") {
        if (vm.isolated.isEmpty()) Text("None under the current statuses.")
        vm.isolated.take(60).forEach { s ->
            Text("• ${s.name} (population estimate ${s.population ?: "unknown"})")
        }
        if (vm.isolated.size > 60) Text("… and ${vm.isolated.size - 60} more")
    }
    Section("Inspect first (ranked by what depends on each crossing)") {
        if (vm.inspection.isEmpty()) Text("No unverified crossings.")
        vm.inspection.take(60).forEach { r ->
            Text("${r.crossingId}: ${r.status}, ${r.cutOff} settlement(s) cut off if closed")
        }
    }
    Text("Scores are structural, not proof of flooding. Verify in the field before acting.",
        fontSize = 12.sp, modifier = Modifier.padding(top = 8.dp))
}

@Composable
internal fun SyncScreen(vm: KavachViewModel, onStartNearby: () -> Unit) {
    Section("Local hub (Wi-Fi hotspot / router LAN)") {
        OutlinedTextField(
            value = vm.hubUrl, onValueChange = { vm.hubUrl = it },
            label = { Text("Hub address (private LAN only)") }, modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = vm.hubToken, onValueChange = { vm.hubToken = it },
            label = { Text("Hub access token (if configured)") }, modifier = Modifier.fillMaxWidth(),
            visualTransformation = PasswordVisualTransformation(),
        )
        Button(onClick = { vm.syncHub() }, modifier = Modifier.padding(top = 8.dp)) { Text("Sync with hub now") }
        if (vm.message.isNotEmpty()) Text(vm.message, Modifier.padding(top = 6.dp), fontSize = 13.sp)
    }
    Section("Nearby phones (no internet, needs Play services)") {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = onStartNearby) { Text("Start") }
            Button(onClick = { vm.stopNearby() }) { Text("Stop") }
        }
        val relay = vm.nearby
        if (relay != null) NearbyPanel(relay)
    }
}

@Composable
internal fun FieldTasksScreen(vm: KavachViewModel, onRequestLocation: () -> Unit) {
    val demoEnabled = BuildConfig.DEMO_MODE
    val fix = vm.fix
    var fixAgeS by remember(fix?.elapsedRealtimeNanos) { mutableLongStateOf(fix?.ageS ?: 0L) }
    LaunchedEffect(fix?.elapsedRealtimeNanos) {
        val acquired = fix ?: return@LaunchedEffect
        while (true) {
            delay(1_000)
            fixAgeS = acquired.ageS
        }
    }
    val hasFreshFix = fix?.isFresh() == true
    Section("Responder identity") {
        Text("SYNTHETIC · competition demo", color = MaterialTheme.colorScheme.tertiary,
            fontWeight = FontWeight.SemiBold)
        OutlinedTextField(
            value = vm.responderId, onValueChange = vm::updateResponderId,
            label = { Text("Responder ID") }, singleLine = true, modifier = Modifier.fillMaxWidth(),
        )
        Text("Default: demo-responder-01 · squad: SYN-SQUAD-01 when assigned. Configure provisioned responder credentials before operational use.",
            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Button(onClick = { vm.syncFieldTasks() }, modifier = Modifier.padding(top = 8.dp)) {
            Text("Sync assigned tasks")
        }
        Text("Tasks and responses stay on this phone when the hub is offline. Hub sync is not human acknowledgement or supervisor verification.",
            Modifier.padding(top = 6.dp), style = MaterialTheme.typography.bodySmall)
    }
    if (vm.assignedTasks.isEmpty()) {
        Section("Assigned inspections") {
            Text("No tasks cached. Connect to the local hub and sync assigned tasks.")
        }
    }
    vm.assignedTasks.forEach { task ->
        val actions = vm.taskActions.filter { it.missionId == task.missionId }
        val ackSaved = actions.any { it.operation == "receipt:ACKNOWLEDGED" }
        val deliveredSaved = actions.any { it.operation == "receipt:DELIVERED" }
        val deliveryKnown = deliveredSaved || task.state in setOf("DELIVERED", "READ", "ACKNOWLEDGED", "IN_PROGRESS", "SUBMITTED", "VERIFIED", "REJECTED")
        val submitted = actions.any { it.operation == "observation" } || task.state in setOf("SUBMITTED", "VERIFIED", "REJECTED", "EXPIRED")
        val sent = task.state in setOf("SENT", "FORWARDED", "DELIVERED", "READ", "ACKNOWLEDGED", "IN_PROGRESS")
        var observed by remember(task.missionId) { mutableStateOf("UNKNOWN") }
        var notes by remember(task.missionId) { mutableStateOf("") }
        Section("${task.crossingId} · ${task.priority}") {
            Text("Mission ${task.missionId}", style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            Text("Squad ${task.squadId} · ${task.state}", fontWeight = FontWeight.SemiBold,
                modifier = Modifier.padding(top = 3.dp))
            if (!task.warningId.isNullOrBlank()) Text("Warning ${task.warningId}")
            Text("Created ${task.createdAt}", style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant)

            Text("Receipt and acknowledgement", Modifier.padding(top = 10.dp), fontWeight = FontWeight.Medium)
            Text("Delivery is recorded after this phone saves the assignment. Read and acknowledgement remain responder actions.",
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (deliveryKnown) Text(if (actions.any { it.operation == "receipt:DELIVERED" && !it.synced })
                "DELIVERED · waiting for hub sync" else "DELIVERED · stored on this phone",
                style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.tertiary)
            Column(verticalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.padding(top = 4.dp)) {
                val readSaved = actions.any { it.operation == "receipt:READ" }
                OutlinedButton(onClick = { vm.recordTaskReceipt(task.missionId, "READ") },
                    enabled = demoEnabled && sent && deliveryKnown && !readSaved, modifier = Modifier.fillMaxWidth()) {
                    Text(if (readSaved) "READ · saved" else "Mark instruction as read", fontSize = 11.sp)
                }
                val type = "ACKNOWLEDGED"
                val saved = actions.any { it.operation == "receipt:$type" }
                OutlinedButton(onClick = { vm.recordTaskReceipt(task.missionId, type) },
                    enabled = demoEnabled && sent && deliveryKnown && !saved, modifier = Modifier.fillMaxWidth()) {
                    Text(if (saved) "$type · saved" else type, fontSize = 11.sp, maxLines = 1)
                }
            }
            if (!actions.all { it.synced }) {
                Text("${actions.count { !it.synced }} response(s) waiting for hub sync",
                    Modifier.padding(top = 4.dp), style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.tertiary)
            }
            if (!submitted) {
                Button(onClick = { vm.startTask(task.missionId) }, enabled = demoEnabled && ackSaved && sent && !actions.any { it.operation == "transition:IN_PROGRESS" },
                    modifier = Modifier.padding(top = 8.dp)) { Text("Start inspection") }
                Text("Acknowledge the assignment before starting.", style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
                Text("Observed crossing status", Modifier.padding(top = 8.dp), fontWeight = FontWeight.Medium)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    OutlinedButton(onClick = onRequestLocation, enabled = !vm.gpsRequestActive) {
                        Text(if (vm.gpsRequestActive) "Acquiring GPS…" else "Add GPS location")
                    }
                    if (vm.gpsRequestActive) TextButton(onClick = vm::cancelFixRequest) { Text("Cancel") }
                    Text(if (fix == null) "Location required" else if (hasFreshFix)
                        "±${fix.accuracyM.toInt()} m · ${fixAgeS}s old" else "GPS fix expired",
                        style = MaterialTheme.typography.labelSmall)
                }
                fix?.let { Text("GNSS captured ${it.capturedAtUtc} UTC", style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant) }
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    listOf("OPEN", "CLOSED", "UNKNOWN").forEach { option ->
                        FilterChip(selected = observed == option, onClick = { observed = option },
                            label = { Text(option, fontSize = 10.sp) })
                    }
                }
                OutlinedTextField(value = notes, onValueChange = { notes = it.take(1000) },
                    label = { Text("Inspection notes") }, modifier = Modifier.fillMaxWidth(), minLines = 2)
                Button(onClick = { vm.submitTaskInspection(task.missionId, observed, notes) },
                    enabled = demoEnabled && ackSaved && sent && notes.isNotBlank() && hasFreshFix,
                    modifier = Modifier.padding(top = 6.dp)) {
                    Text("Save inspection offline")
                }
                if (!hasFreshFix) Text("A fresh GPS fix is required for the signed inspection record.",
                    style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            } else {
                Text("Inspection saved${if (actions.any { it.operation == "observation" && it.synced }) " · hub recorded" else " · pending sync"}. Awaiting supervisor review.",
                    Modifier.padding(top = 8.dp), color = MaterialTheme.colorScheme.tertiary)
            }
        }
    }
    if (vm.message.isNotEmpty()) Text(vm.message, Modifier.padding(vertical = 8.dp), fontSize = 13.sp)
}

@Composable
private fun NearbyPanel(relay: NearbyRelay) {
    val peers by relay.peers.collectAsState()
    val log by relay.log.collectAsState()
    Text(log, Modifier.padding(top = 8.dp), fontSize = 13.sp)
    peers.forEach { p ->
        Card(Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
            Column(Modifier.padding(10.dp)) {
                Text("${p.name}${if (p.connected) " · connected" else ""}", fontWeight = FontWeight.SemiBold)
                p.code?.let { Text("Pairing code: $it. Confirm it matches the other phone before accepting.") }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (!p.connected && p.code != null) {
                        Button(onClick = { relay.confirmPeer(p.endpointId) }) { Text("Codes match") }
                        Button(onClick = { relay.rejectPeer(p.endpointId) }) { Text("Reject") }
                    } else if (!p.connected) {
                        Button(onClick = { relay.requestConnection(p.endpointId) }) { Text("Connect") }
                    }
                }
            }
        }
    }
}

@Composable
internal fun AuditScreen(vm: KavachViewModel) {
    Section("Event log (append-only; newest first)") {
        if (vm.events.isEmpty()) Text("No events yet.")
        vm.events.take(200).forEach { e ->
            Column(Modifier.fillMaxWidth().padding(vertical = 4.dp)
                .border(1.dp, Color(0xFFC9CED6), RoundedCornerShape(8.dp)).padding(8.dp)) {
                Text("${e.kind} · ${e.assetId}", fontWeight = FontWeight.SemiBold)
                Text("received ${e.receivedAt}", fontSize = 12.sp)
                Text("signed by ${e.keyId}", fontSize = 12.sp)
                Text(if (e.synced) "synced" else "pending sync", fontSize = 12.sp,
                    color = if (e.synced) Color(0xFF1B7F3B) else Color(0xFFA15C00))
            }
        }
    }
}
