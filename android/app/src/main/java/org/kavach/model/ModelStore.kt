package org.kavach.model

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import org.kavach.core.Crypto
import org.kavach.core.Json
import java.io.File
import java.io.FileOutputStream
import java.nio.file.Files
import java.nio.file.StandardCopyOption

enum class ModelState {
    NOT_CHECKED, MANIFEST_FETCHING, MANIFEST_INVALID, PENDING_NETWORK, QUEUED, DOWNLOADING, PAUSED, VERIFYING,
    READY, FAILED_RETRYABLE, FAILED_PERMANENT, INCOMPATIBLE, INSUFFICIENT_STORAGE, ROLLBACK_ACTIVE
}

data class Installed(val version: String, val sha256: String)

data class ModelStatus(
    val state: ModelState = ModelState.NOT_CHECKED,
    val detail: String = "",
    val wifiOnly: Boolean = true,
    val paused: Boolean = false,
    val expectedBytes: Long = 0,
    val downloadedBytes: Long = 0,
    val active: Installed? = null,
    val previous: Installed? = null,
    /** A model that failed to load and was rolled back; not downloaded again until the user retries. */
    val badSha: String = "",
)

data class LoadedModel(val model: LinearModel, val version: String)

/** Runs a fixed sentence through the model; throws if the output is not a probability vector. */
internal fun smokeTest(model: LinearModel) {
    val probs = model.predict("water over the road at the bridge").probs
    check(probs.all { it.isFinite() } && kotlin.math.abs(probs.sum() - 1.0) < 1e-6) { "model self-test failed" }
}

/** Model files plus persisted delivery state under one directory. Thread safe. */
class ModelStore(private val dir: File) {
    private val stateFile = File(dir, "state.json")
    private val loadLock = Any()
    private var cache: Pair<String, LoadedModel>? = null
    private val flow: MutableStateFlow<ModelStatus>
    val status: StateFlow<ModelStatus>

    init {
        dir.mkdirs()
        flow = MutableStateFlow(read())
        status = flow.asStateFlow()
    }

    fun file(sha: String) = File(dir, "$sha.json")

    fun partFile(sha: String) = File(dir, "$sha.part")

    @Synchronized
    fun update(change: (ModelStatus) -> ModelStatus): ModelStatus {
        val next = change(flow.value)
        if (next != flow.value) {
            write(next)
            flow.value = next
        }
        return next
    }

    /** Moves a verified download into place and keeps the model it replaces as last-known-good. */
    @Synchronized
    fun activate(part: File, version: String, sha: String) {
        move(part, file(sha))
        val next = update {
            val previous = if (it.active != null && it.active.sha256 != sha) it.active else it.previous
            it.copy(active = Installed(version, sha), previous = previous?.takeIf { p -> p.sha256 != sha }, badSha = "")
        }
        val keep = setOfNotNull(next.active?.sha256, next.previous?.sha256).map { "$it.json" } + stateFile.name
        dir.listFiles()?.filter { it.name !in keep }?.forEach { it.delete() }
    }

    /** Loads lazily. A model that no longer loads is dropped in favour of the previous one. */
    fun model(): LoadedModel? = synchronized(loadLock) { loadActive() }

    private fun loadActive(): LoadedModel? {
        while (true) {
            val active = flow.value.active ?: return null
            cache?.takeIf { it.first == active.sha256 }?.let { return it.second }
            val attempt = runCatching { load(active) }
            val loaded = attempt.getOrNull()
            if (loaded != null) {
                cache = active.sha256 to loaded
                return loaded
            }
            dropBroken(active, "Version ${active.version} failed to load (${attempt.exceptionOrNull()?.message})")
        }
    }

    /** Rolls back only if [broken] is still the active model: a download may have replaced it meanwhile. */
    @Synchronized
    internal fun dropBroken(broken: Installed, why: String) {
        if (flow.value.active != broken) return
        file(broken.sha256).delete()
        update {
            val fallback = it.previous
            if (fallback != null) it.copy(state = ModelState.ROLLBACK_ACTIVE, active = fallback, previous = null,
                badSha = broken.sha256, detail = why)
            else it.copy(state = ModelState.FAILED_RETRYABLE, active = null, detail = why)
        }
    }

    private fun load(installed: Installed): LoadedModel {
        val bytes = file(installed.sha256).readBytes()
        check(Crypto.sha256Hex(bytes) == installed.sha256) { "hash mismatch" }
        val model = LinearModel.parse(bytes)
        smokeTest(model)
        return LoadedModel(model, installed.version)
    }

    private fun move(from: File, to: File) {
        Files.move(from.toPath(), to.toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE)
    }

    private fun write(s: ModelStatus) {
        fun installed(i: Installed?) = i?.let { mapOf("version" to it.version, "sha256" to it.sha256) }
        val temp = File(dir, "state.tmp")
        FileOutputStream(temp).use {
            it.write(Json.canonical(mapOf(
                "state" to s.state.name, "detail" to s.detail, "wifi_only" to s.wifiOnly, "paused" to s.paused,
                "expected_bytes" to s.expectedBytes, "downloaded_bytes" to s.downloadedBytes,
                "active" to installed(s.active), "previous" to installed(s.previous), "bad_sha" to s.badSha,
            )).toByteArray())
            it.fd.sync()
        }
        move(temp, stateFile)
    }

    private fun read(): ModelStatus = runCatching {
        val m = Json.parse(stateFile.readText()) as Map<*, *>
        fun installed(v: Any?) = (v as Map<*, *>?)?.let { Installed(it["version"] as String, it["sha256"] as String) }
        ModelStatus(
            ModelState.valueOf(m["state"] as String), m["detail"] as String, m["wifi_only"] as Boolean,
            m["paused"] as Boolean, (m["expected_bytes"] as Number).toLong(),
            (m["downloaded_bytes"] as Number).toLong(), installed(m["active"]), installed(m["previous"]),
            m["bad_sha"] as String,
        )
    }.getOrDefault(ModelStatus())
}
