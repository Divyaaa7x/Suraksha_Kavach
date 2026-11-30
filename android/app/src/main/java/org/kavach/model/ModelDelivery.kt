package org.kavach.model

import org.kavach.core.Crypto
import org.kavach.core.Json
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.Base64

const val MODEL_ID = "incident-text"
private const val FEATURE_SCHEMA = 1L
private const val MAX_MODEL_BYTES = 32L * 1024 * 1024
private const val STORAGE_MARGIN = 10L * 1024 * 1024

data class ModelTrust(val keyId: String, val publicKey: ByteArray) {
    companion object {
        fun parse(text: String): ModelTrust {
            val m = Json.parse(text) as Map<*, *>
            val key = Crypto.unhex(m["public_key_hex"] as String)
            require(key.size == 32) { "model key must be 32 bytes" }
            return ModelTrust(m["key_id"] as String, key)
        }
    }
}

data class ModelEntry(val version: String, val url: String, val sha256: String, val bytes: Long,
    val format: String, val minAppVersionCode: Long, val featureSchema: Long) {
    fun compatible(appVersionCode: Int) = format == LinearModel.FORMAT && featureSchema == FEATURE_SCHEMA &&
        minAppVersionCode <= appVersionCode
}

/** Verifies the detached signature over the exact bytes before reading anything, then returns the model entries. */
internal fun parseManifest(manifest: ByteArray, signatureB64: String, trust: ModelTrust): List<ModelEntry> {
    val signature = Base64.getDecoder().decode(signatureB64.trim())
    require(Crypto.verify(manifest, signature, trust.publicKey)) { "signature does not match" }
    val m = Json.parse(String(manifest, Charsets.UTF_8)) as Map<*, *>
    require((m["schema"] as Number).toLong() == 1L) { "unknown manifest schema" }
    require(m["key_id"] == trust.keyId) { "unknown signing key" }
    return (m["models"] as List<*>).map { it as Map<*, *> }.filter { it["model_id"] == MODEL_ID }.map {
        val entry = ModelEntry(it["version"] as String, it["url"] as String, (it["sha256"] as String).lowercase(),
            (it["bytes"] as Number).toLong(), it["format"] as String, (it["min_app_version_code"] as Number).toLong(),
            (it["feature_schema_version"] as Number).toLong())
        require(entry.url.matches(Regex("[A-Za-z0-9_-][A-Za-z0-9._-]*"))) { "model url must be a plain file name" }
        require(entry.sha256.matches(Regex("[0-9a-f]{64}"))) { "bad sha256" }
        require(entry.bytes in 1..MAX_MODEL_BYTES) { "bad model size" }
        entry
    }
}

private fun compareVersions(a: String, b: String): Int {
    val x = a.split('.', '-').map { it.toIntOrNull() ?: 0 }
    val y = b.split('.', '-').map { it.toIntOrNull() ?: 0 }
    return (0 until maxOf(x.size, y.size)).map { x.getOrElse(it) { 0 }.compareTo(y.getOrElse(it) { 0 }) }
        .firstOrNull { it != 0 } ?: 0
}

private val versionOrder = Comparator<ModelEntry> { a, b -> compareVersions(a.version, b.version) }

private class Stopped : Exception()

/**
 * One blocking check-and-download pass. No Android types, so it runs in JVM tests; ModelWorker calls it.
 * HTTPS only, except loopback HTTP when [allowLoopbackHttp] is set for debug builds.
 */
class ModelDelivery(
    private val store: ModelStore,
    private val registryUrl: String,
    private val trust: ModelTrust?,
    private val appVersionCode: Int,
    private val allowLoopbackHttp: Boolean,
    private val freeBytes: () -> Long,
) {
    fun run(stopped: () -> Boolean = { false }): ModelState {
        val halted = { stopped() || store.status.value.paused }
        return try {
            if (halted()) throw Stopped()
            check(halted)
        } catch (e: Stopped) {
            set(ModelState.PENDING_NETWORK, "Waiting to continue")
        } catch (e: IOException) {
            set(ModelState.FAILED_RETRYABLE, e.message ?: e.javaClass.simpleName)
        } catch (e: Exception) {
            set(ModelState.FAILED_PERMANENT, e.message ?: e.javaClass.simpleName)
        }
    }

    private fun set(state: ModelState, detail: String = ""): ModelState = store.update {
        if (it.paused) it.copy(state = ModelState.PAUSED, detail = "")
        else it.copy(state = state, detail = detail)
    }.state

    private fun check(halted: () -> Boolean): ModelState {
        val key = trust ?: return set(ModelState.FAILED_PERMANENT, "This build has no trusted model key")
        store.model() // rolls back first if the installed model is broken
        set(ModelState.MANIFEST_FETCHING)
        val base = URL(registryUrl)
        val manifest = fetch(base, 256 * 1024)
        val signature = String(fetch(URL(base, "manifest.sig"), 1024), Charsets.US_ASCII)
        val entries = try {
            parseManifest(manifest, signature, key)
        } catch (e: Exception) {
            return set(ModelState.MANIFEST_INVALID, e.message ?: e.javaClass.simpleName)
        }
        if (entries.isEmpty()) return set(ModelState.MANIFEST_INVALID, "Manifest lists no $MODEL_ID model")
        val entry = entries.filter { it.compatible(appVersionCode) }.maxWithOrNull(versionOrder)
            ?: return set(ModelState.INCOMPATIBLE, "No published model works with this app version")
        val current = store.status.value
        // A validly signed but older manifest (replay, stale mirror) must not replace a newer model.
        // To withdraw a model, publish a higher version.
        current.active?.let {
            if (compareVersions(entry.version, it.version) < 0)
                return set(ModelState.READY, "Ignoring an older published model (${entry.version})")
        }
        store.update { it.copy(expectedBytes = entry.bytes) }
        if (current.badSha == entry.sha256) return set(ModelState.ROLLBACK_ACTIVE, "Keeping the previous model")
        if (current.active?.sha256 == entry.sha256) {
            store.update { it.copy(downloadedBytes = entry.bytes) }
            return set(ModelState.READY)
        }

        val part = store.partFile(entry.sha256)
        if (part.length() > entry.bytes) part.delete()
        if (freeBytes() < entry.bytes - part.length() + STORAGE_MARGIN)
            return set(ModelState.INSUFFICIENT_STORAGE, "Free up space and retry")
        set(ModelState.QUEUED)
        download(URL(base, entry.url), part, entry.bytes, halted)

        set(ModelState.VERIFYING)
        if (part.length() != entry.bytes || sha256(part) != entry.sha256) {
            part.delete()
            return set(ModelState.FAILED_PERMANENT, "Downloaded file does not match the signed size and hash")
        }
        try {
            smokeTest(LinearModel.parse(part.readBytes()))
        } catch (e: Exception) {
            part.delete()
            return set(ModelState.FAILED_PERMANENT, "Model failed its self-test: ${e.message}")
        }
        if (halted()) throw Stopped()
        store.activate(part, entry.version, entry.sha256)
        return set(ModelState.READY)
    }

    /** Appends to [part] using HTTP Range; a server that ignores the range restarts the file. */
    private fun download(url: URL, part: File, size: Long, halted: () -> Boolean) {
        var have = part.length()
        if (have == size) return
        val connection = open(url, have)
        try {
            val code = connection.responseCode
            val resumed = code == 206 &&
                connection.getHeaderField("Content-Range")?.startsWith("bytes $have-") == true
            if (!resumed && code != 200) {
                part.delete()
                throw IOException("Download failed (HTTP $code)")
            }
            if (!resumed) have = 0
            store.update { it.copy(downloadedBytes = have) }
            set(ModelState.DOWNLOADING)
            connection.inputStream.use { input ->
                FileOutputStream(part, resumed).use { output ->
                    val buffer = ByteArray(32 * 1024)
                    var reported = have
                    while (true) {
                        if (halted()) throw Stopped()
                        val count = input.read(buffer)
                        if (count < 0) break
                        have += count
                        if (have > size) {
                            part.delete()
                            error("Server sent more data than the signed size")
                        }
                        output.write(buffer, 0, count)
                        if (have - reported >= 128 * 1024) {
                            reported = have
                            store.update { it.copy(downloadedBytes = have) }
                        }
                    }
                    output.fd.sync()
                }
            }
        } finally {
            store.update { it.copy(downloadedBytes = part.length()) }
            connection.disconnect()
        }
        if (have < size) throw IOException("Download interrupted; it will resume")
    }

    private fun fetch(url: URL, limit: Int): ByteArray {
        val connection = open(url, 0)
        try {
            if (connection.responseCode != 200) throw IOException("Registry unavailable (HTTP ${connection.responseCode})")
            val out = ByteArrayOutputStream()
            connection.inputStream.use { input ->
                val buffer = ByteArray(8 * 1024)
                while (true) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    out.write(buffer, 0, count)
                    if (out.size() > limit) throw IOException("Registry file is too large")
                }
            }
            return out.toByteArray()
        } finally {
            connection.disconnect()
        }
    }

    private fun allowed(url: URL) = url.protocol == "https" ||
        (allowLoopbackHttp && url.protocol == "http" && url.host == "127.0.0.1")

    /** Redirects are followed by hand so every hop passes the HTTPS rule. */
    private fun open(start: URL, from: Long): HttpURLConnection {
        var url = start
        repeat(5) {
            require(allowed(url)) { "Only HTTPS model downloads are allowed" }
            val connection = url.openConnection() as HttpURLConnection
            connection.connectTimeout = 15_000
            connection.readTimeout = 30_000
            connection.instanceFollowRedirects = false
            connection.setRequestProperty("Accept-Encoding", "identity")
            if (from > 0) connection.setRequestProperty("Range", "bytes=$from-")
            if (connection.responseCode !in intArrayOf(301, 302, 303, 307, 308)) return connection
            val location = connection.getHeaderField("Location") ?: throw IOException("Redirect without a target")
            connection.disconnect()
            url = URL(url, location)
        }
        throw IOException("Too many redirects")
    }

    private fun sha256(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().use { input ->
            val buffer = ByteArray(64 * 1024)
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                digest.update(buffer, 0, count)
            }
        }
        return Crypto.hex(digest.digest())
    }
}
