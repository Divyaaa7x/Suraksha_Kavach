package org.kavach.ui

import android.app.Application
import android.content.Context
import androidx.room.withTransaction
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.kavach.KavachApp
import org.kavach.BuildConfig
import org.kavach.PackState
import org.kavach.core.Signed
import org.kavach.data.EventEntity
import org.kavach.data.AssignedTaskEntity
import org.kavach.data.OpsTaskAction
import org.kavach.data.TaskOutboxEntity
import org.kavach.graph.InspectionRow
import org.kavach.graph.Isolated
import org.kavach.graph.OfflineRoutePlace
import org.kavach.graph.OfflineCoordinateRoute
import org.kavach.graph.OfflineRouteStore
import org.kavach.graph.Policy
import org.kavach.graph.RoadGraph
import org.kavach.graph.RouteResult
import org.kavach.graph.ShortestPath
import org.kavach.graph.StatusView
import org.kavach.location.Fix
import org.kavach.location.FixResult
import org.kavach.location.Gps
import org.kavach.location.gpsFailureMessage
import org.kavach.service.KavachNode
import org.kavach.sync.NearbyRelay
import java.io.File
import java.time.OffsetDateTime
import java.time.ZoneOffset

/** Screen state and actions. Heavy work runs on Dispatchers.IO; screens only read plain state. */
class KavachViewModel(application: Application) : AndroidViewModel(application) {

    private data class RefreshSnapshot(
        val statuses: Map<String, StatusView>,
        val counts: Pair<Int, Int>,
        val events: List<EventEntity>,
        val isolated: List<Isolated>,
        val inspection: List<InspectionRow>,
        val tasks: List<AssignedTaskEntity>,
        val taskActions: List<TaskOutboxEntity>,
    )

    private val app = application as KavachApp
    val packState: kotlinx.coroutines.flow.StateFlow<PackState> = app.packState

    private val ready: PackState.Ready? get() = app.packState.value as? PackState.Ready
    val node: KavachNode? get() = ready?.node
    private val lanSync get() = ready?.sync

    var statuses by mutableStateOf<Map<String, StatusView>>(emptyMap())
        private set
    var counts by mutableStateOf(0 to 0)
        private set
    var events by mutableStateOf<List<EventEntity>>(emptyList())
        private set
    var assignedTasks by mutableStateOf<List<AssignedTaskEntity>>(emptyList())
        private set
    var taskActions by mutableStateOf<List<TaskOutboxEntity>>(emptyList())
        private set
    var route by mutableStateOf<RouteResult?>(null)
        private set
    var shortest by mutableStateOf<ShortestPath?>(null)
        private set
    var highlightedRouteEdges by mutableStateOf<Set<String>>(emptySet())
        private set
    var highlightedRouteCoordinates by mutableStateOf<List<Pair<Double, Double>>>(emptyList())
        private set
    var statewideOriginSearchResults by mutableStateOf<List<OfflineRoutePlace>>(emptyList())
        private set
    var statewideDestinationSearchResults by mutableStateOf<List<OfflineRoutePlace>>(emptyList())
        private set
    var statewideOrigin by mutableStateOf<OfflineRoutePlace?>(null)
        private set
    var statewideDestination by mutableStateOf<OfflineRoutePlace?>(null)
        private set
    var statewideRouteBusy by mutableStateOf(false)
        private set
    var coordinateRoute by mutableStateOf<OfflineCoordinateRoute?>(null)
        private set
    var coordinateRouteBusy by mutableStateOf(false)
        private set
    private var originSearchJob: Job? = null
    private var destinationSearchJob: Job? = null
    var showLocalDetail by mutableStateOf(true)
    var isolated by mutableStateOf<List<Isolated>>(emptyList())
        private set
    var inspection by mutableStateOf<List<InspectionRow>>(emptyList())
        private set
    var message by mutableStateOf("")
        private set
    var fix by mutableStateOf<Fix?>(null)
        private set
    var gpsRequestActive by mutableStateOf(false)
        private set
    private var gpsRequestJob: Job? = null
    var selectedCrossing by mutableStateOf<String?>(null)
    var selectedMapArea by mutableStateOf("IN-TG")
    var scenario by mutableStateOf("")
    private val fieldPrefs = application.getSharedPreferences("field", Context.MODE_PRIVATE)
    private var savedHubUrl by mutableStateOf(fieldPrefs.getString("hub_url", null) ?: "http://192.168.1.1:8000")
    /** Remembered across restarts. The access token deliberately is not. */
    var hubUrl: String
        get() = savedHubUrl
        set(value) {
            savedHubUrl = value
            fieldPrefs.edit().putString("hub_url", value).apply()
        }
    var hubToken by mutableStateOf("")
    var responderId by mutableStateOf(application.getSharedPreferences("field", Context.MODE_PRIVATE)
        .getString("responder_id", "demo-responder-01") ?: "demo-responder-01")
    var nearby by mutableStateOf<NearbyRelay?>(null)
        private set

    fun graph(): RoadGraph? = ready?.pack?.graph

    fun features(): List<org.kavach.pack.MapFeature> = ready?.pack?.features ?: emptyList()

    fun indiaAreas(): List<org.kavach.pack.IndiaAdminArea> = ready?.pack?.indiaAreas ?: emptyList()

    fun offlineMapDatabase(): File? = ready?.offlineMapDatabase

    fun hasOfflineStatewideRoutes(): Boolean = ready?.offlineRouteDatabase?.isFile == true

    fun offlineMapRegions(): List<Pair<String, String>> {
        val metadata = ready?.pack?.offlineMap ?: return emptyList()
        return metadata.regionCodes.zip(metadata.regionNames)
    }

    fun offlineCoverageLabel(): String = offlineMapRegions().joinToString(" + ") { it.second }

    fun searchStatewidePlaces(query: String, forOrigin: Boolean) {
        val db = ready?.offlineRouteDatabase ?: return
        val selected = if (forOrigin) statewideOrigin else statewideDestination
        if (selected?.name != query) {
            if (forOrigin) statewideOrigin = null else statewideDestination = null
            route = null
            shortest = null
            highlightedRouteEdges = emptySet()
            highlightedRouteCoordinates = emptyList()
        }
        val job = if (forOrigin) originSearchJob else destinationSearchJob
        job?.cancel()
        if (forOrigin) statewideOriginSearchResults = emptyList() else statewideDestinationSearchResults = emptyList()
        val search = viewModelScope.launch {
            delay(180)
            val results = try {
                withContext(Dispatchers.IO) { OfflineRouteStore(db).searchPlaces(query) }
            } catch (e: Exception) {
                message = "Offline place search failed: ${e.message ?: e.javaClass.simpleName}"
                emptyList()
            }
            if (forOrigin) statewideOriginSearchResults = results else statewideDestinationSearchResults = results
        }
        if (forOrigin) originSearchJob = search else destinationSearchJob = search
    }

    fun selectStatewidePlace(place: OfflineRoutePlace, forOrigin: Boolean) {
        if (forOrigin) statewideOrigin = place else statewideDestination = place
        if (forOrigin) statewideOriginSearchResults = emptyList() else statewideDestinationSearchResults = emptyList()
    }

    fun computeStatewideRoute(vehicle: String, policy: String) {
        val db = ready?.offlineRouteDatabase ?: return
        val origin = statewideOrigin
        val destination = statewideDestination
        if (origin == null || destination == null) {
            message = "Choose both an origin and destination."
            return
        }
        val n = node ?: return
        statewideRouteBusy = true
        viewModelScope.launch {
            try {
                val result = withContext(Dispatchers.IO) {
                    val trustedStatuses = n.statuses().mapValues { it.value.status }
                    val store = OfflineRouteStore(db)
                    store.route(origin, destination, vehicle, policy, trustedStatuses) to store
                }
                route = result.first
                shortest = null
                highlightedRouteEdges = result.first.edges.toSet()
                highlightedRouteCoordinates = withContext(Dispatchers.IO) { result.second.coordinates(result.first.path) }
                message = ""
            } catch (e: Exception) {
                route = null
                shortest = null
                highlightedRouteEdges = emptySet()
                highlightedRouteCoordinates = emptyList()
                message = "Statewide route could not be computed: ${e.message ?: e.javaClass.simpleName}"
            } finally {
                statewideRouteBusy = false
            }
        }
    }

    fun computeCoordinateRoute(origin: Pair<Double, Double>, destination: Pair<Double, Double>,
                               vehicle: String, policy: String) {
        val db = ready?.offlineRouteDatabase ?: run {
            message = "The offline regional route pack is not installed."
            return
        }
        val n = node ?: return
        coordinateRouteBusy = true
        viewModelScope.launch {
            try {
                val statuses = withContext(Dispatchers.IO) { n.statuses().mapValues { it.value.status } }
                val result = withContext(Dispatchers.IO) {
                    OfflineRouteStore(db).routeCoordinates(origin.first, origin.second,
                        destination.first, destination.second, vehicle, policy, statuses)
                }
                coordinateRoute = result
                highlightedRouteEdges = result.edges.toSet()
                highlightedRouteCoordinates = result.coordinates
                message = result.caveat
            } catch (e: Exception) {
                coordinateRoute = null
                highlightedRouteEdges = emptySet()
                highlightedRouteCoordinates = emptyList()
                message = "Offline coordinate route failed: ${e.message ?: e.javaClass.simpleName}"
            } finally {
                coordinateRouteBusy = false
            }
        }
    }

    fun clearRoute() {
        coordinateRoute = null
        route = null
        shortest = null
        highlightedRouteEdges = emptySet()
        highlightedRouteCoordinates = emptyList()
    }

    fun packInfo(): Pair<String, String> = ready?.pack?.let { it.packVersion to it.createdAt } ?: ("none" to "")

    private fun scenarioSet(): Set<String> =
        scenario.split(',').map { it.trim() }.filter { it.isNotEmpty() }.toSet()

    fun refresh() {
        val n = node ?: return
        val scen = scenarioSet()
        viewModelScope.launch {
            try {
                val snapshot = withContext(Dispatchers.IO) {
                    RefreshSnapshot(
                        n.statuses(scen), n.counts(), n.allEvents(),
                        n.isolated("light", Policy.STRICT, scen), n.inspection(scen),
                        app.db.tasks().tasks(), app.db.tasks().allActions(),
                    )
                }
                statuses = snapshot.statuses
                counts = snapshot.counts
                events = snapshot.events.asReversed()
                isolated = snapshot.isolated
                inspection = snapshot.inspection
                assignedTasks = snapshot.tasks
                taskActions = snapshot.taskActions
            } catch (e: Exception) {
                message = "Could not refresh local data: ${e.message ?: e.javaClass.simpleName}"
            }
        }
    }

    fun computeRoute(origin: String, dest: String, vehicle: String, policy: String) {
        val n = node ?: return
        val scen = scenarioSet()
        viewModelScope.launch {
            try {
                val results = withContext(Dispatchers.IO) {
                    n.route(origin, dest, vehicle, policy, scen) to n.shortest(origin, dest)
                }
                route = results.first
                shortest = results.second
                highlightedRouteEdges = results.first.edges.toSet()
                highlightedRouteCoordinates = emptyList()
                message = ""
            } catch (e: Exception) {
                route = null
                shortest = null
                message = "Route could not be computed: ${e.message ?: e.javaClass.simpleName}"
            }
        }
    }

    fun requestFix(context: Context) {
        if (gpsRequestActive) return
        gpsRequestJob = viewModelScope.launch {
            gpsRequestActive = true
            message = "Requesting a fresh GPS-provider fix…"
            try {
                val result = try { Gps.requestOneFix(context) } catch (_: SecurityException) {
                    fix = null
                    message = "Precise location permission is required. Allow it, then retry."
                    return@launch
                }
                when (result) {
                    is FixResult.Acquired -> {
                        val accepted = result.fix.takeIf { it.isFresh() }
                        fix = accepted
                        message = accepted?.let {
                            "GPS fix · ±${it.accuracyM.toInt()} m · ${it.capturedAtUtc} UTC"
                        } ?: "GPS fix expired before it could be used. Retry."
                    }
                    is FixResult.Failed -> {
                        fix = null
                        message = gpsFailureMessage(result.reason, 20_000)
                    }
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: SecurityException) {
                fix = null
                message = "Precise location permission is required. Allow it, then retry."
            } catch (e: Exception) {
                fix = null
                message = "GPS request failed: ${e.message ?: e.javaClass.simpleName}"
            } finally {
                gpsRequestActive = false
                gpsRequestJob = null
            }
        }
    }

    fun cancelFixRequest() {
        if (!gpsRequestActive) return
        gpsRequestJob?.cancel()
        gpsRequestJob = null
        gpsRequestActive = false
        message = "GPS request cancelled. You can retry when ready."
    }

    /** Stores a signed observation locally. Refuses a stale fix (dossier T-02). */
    fun submitObservation(assetId: String, type: String, note: String) {
        val n = node ?: return
        val f = fix
        if (f == null) {
            message = "Get a GPS fix first."
            return
        }
        if (!f.isFresh()) {
            message = "GPS fix is stale or its timestamp is invalid. Get a fresh fix."
            return
        }
        viewModelScope.launch {
            try {
                val wire = Signed.observation(assetId, type, f.lat, f.lon, f.accuracyM, note,
                    n.packVersion, locationFixTimeMs = f.timeMs)
                val res = withContext(Dispatchers.IO) { n.submit(wire) }
                message = when (res.status) {
                    "accepted" -> "Saved on this phone as a signed claim. It syncs later and is not verified."
                    "duplicate" -> "Already saved."
                    else -> "Rejected: ${res.reason}"
                }
                refresh()
            } catch (e: Exception) {
                message = "Could not save report: ${e.message ?: e.javaClass.simpleName}"
            }
        }
    }

    fun syncHub() {
        val sync = lanSync ?: return
        val url = hubUrl
        viewModelScope.launch {
            message = "Syncing with hub..."
            message = try {
                withContext(Dispatchers.IO) { sync.sync(url, hubToken).message }
            } catch (e: Exception) {
                "Hub not reachable on this LAN: ${e.message}"
            }
            refresh()
        }
    }

    fun updateResponderId(value: String) {
        responderId = value.trim().take(64)
        getApplication<Application>().getSharedPreferences("field", Context.MODE_PRIVATE)
            .edit().putString("responder_id", responderId).apply()
    }

    fun recordTaskReceipt(taskId: String, type: String) {
        if (!BuildConfig.DEMO_MODE) { message = "Responder enrollment is not provisioned in this build."; return }
        enqueueTaskAction(taskId, "receipt:$type") {
            OpsTaskAction.receipt(taskId, responderId, type, now())
        }
    }

    fun startTask(taskId: String) {
        if (!BuildConfig.DEMO_MODE) { message = "Responder enrollment is not provisioned in this build."; return }
        enqueueTaskAction(taskId, "transition:IN_PROGRESS") {
            OpsTaskAction.transition(taskId, "IN_PROGRESS", responderId, now())
        }
    }

    fun submitTaskInspection(taskId: String, status: String, notes: String) {
        if (!BuildConfig.DEMO_MODE) { message = "Signed responder enrollment is not provisioned in this build."; return }
        val actor = responderId
        if (actor.isBlank()) { message = "Set a responder ID first."; return }
        val location = fix?.takeIf { it.isFresh() }
        if (location == null) { message = "Get a fresh GPS fix before saving the signed inspection."; return }
        val n = node ?: return
        viewModelScope.launch {
            try {
                val dao = app.db.tasks()
                val now = now()
                val crossingId = withContext(Dispatchers.IO) { dao.task(taskId)?.crossingId }
                    ?: error("mission is no longer in the local task cache")
                val signed = Signed.observation(crossingId, status, location.lat, location.lon,
                    location.accuracyM, notes, n.packVersion, locationFixTimeMs = location.timeMs)
                val signedEventId = signed["event_id"] as String
                val result = withContext(Dispatchers.IO) {
                    app.db.withTransaction {
                        val accepted = n.submit(signed)
                        check(accepted.status == "accepted") { accepted.reason ?: "signed event was not accepted" }
                        val coords = mapOf("lat" to location.lat, "lon" to location.lon, "accuracy_m" to location.accuracyM)
                        dao.enqueue(OpsTaskAction.observation(taskId, actor, status,
                            signed["observed_at"] as String, notes, coords, signed, now))
                        if (!dao.hasAction(taskId, "transition:IN_PROGRESS"))
                            dao.enqueue(OpsTaskAction.transition(taskId, "IN_PROGRESS", actor, now))
                        signedEventId
                    }
                }
                message = "Signed inspection $result saved on this phone. It is queued for hub sync and awaits supervisor verification."
                refresh()
            } catch (e: Exception) {
                message = "Could not save inspection: ${e.message ?: e.javaClass.simpleName}"
            }
        }
    }

    private fun enqueueTaskAction(taskId: String, operation: String, create: () -> TaskOutboxEntity) {
        if (responderId.isBlank()) { message = "Set a responder ID first."; return }
        viewModelScope.launch {
            try {
                val result = withContext(Dispatchers.IO) {
                    val dao = app.db.tasks()
                    if (dao.hasAction(taskId, operation)) 0L else dao.enqueue(create())
                }
                message = if (result > 0) "Saved on this phone. Sync will send it to the hub." else "This action is already recorded."
                refresh()
            } catch (e: Exception) {
                message = "Could not save task action: ${e.message ?: e.javaClass.simpleName}"
            }
        }
    }

    fun syncFieldTasks() {
        val sync = lanSync ?: return
        val actor = responderId
        val url = hubUrl
        val token = hubToken
        viewModelScope.launch {
            message = "Syncing assigned tasks and queued responses…"
            try {
                val result = withContext(Dispatchers.IO) { sync.syncTasks(url, token, actor) }
                message = "${result.missions} task(s) refreshed · ${result.uploaded} response(s) recorded by hub · ${result.pending} still queued. Hub receipt does not mean supervisor verification."
                refresh()
            } catch (e: Exception) {
                message = "Tasks remain saved offline. Hub sync failed: ${e.message ?: e.javaClass.simpleName}"
            }
        }
    }

    private fun now() = OffsetDateTime.now(ZoneOffset.UTC).toString()

    fun startNearby(context: Context, deviceName: String) {
        val n = node ?: return
        try {
            val relay = nearby ?: NearbyRelay(context, n, deviceName).also { nearby = it }
            relay.start()
        } catch (e: Exception) {
            message = "Nearby could not start: ${e.message ?: e.javaClass.simpleName}"
        }
    }

    fun stopNearby() {
        nearby?.stop()
    }

    fun showMessage(value: String) {
        message = value
    }
}
