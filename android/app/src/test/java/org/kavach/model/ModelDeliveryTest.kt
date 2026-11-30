package org.kavach.model

import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.kavach.core.Crypto
import org.kavach.core.Json
import java.net.InetAddress
import java.net.ServerSocket
import java.security.SecureRandom
import java.util.Base64
import java.util.concurrent.ConcurrentHashMap
import kotlin.concurrent.thread

/** Just enough HTTP on loopback: GET, Range, and an optional early cut of one model response. */
private class FileServer {
    val files = ConcurrentHashMap<String, ByteArray>()
    val ranges = mutableListOf<String>()
    @Volatile var cutAfter: Int? = null
    private val socket = ServerSocket(0, 50, InetAddress.getByName("127.0.0.1"))
    val url = "http://127.0.0.1:${socket.localPort}/manifest.json"

    init {
        thread(isDaemon = true) {
            while (!socket.isClosed) runCatching {
                socket.accept().use { client ->
                    val input = client.getInputStream().bufferedReader()
                    val path = input.readLine().split(' ')[1].removePrefix("/")
                    var from = 0
                    while (true) {
                        val line = input.readLine()
                        if (line.isNullOrEmpty()) break
                        if (line.startsWith("Range:", true)) {
                            ranges.add(line.substringAfter(':').trim())
                            from = line.substringAfter('=').substringBefore('-').toInt()
                        }
                    }
                    val body = files[path]
                    val out = client.getOutputStream()
                    if (body == null) {
                        out.write("HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".toByteArray())
                    } else {
                        val status = if (from > 0) "206 Partial Content\r\nContent-Range: bytes $from-${body.size - 1}/${body.size}"
                        else "200 OK"
                        out.write("HTTP/1.1 $status\r\nContent-Length: ${body.size - from}\r\nConnection: close\r\n\r\n".toByteArray())
                        val cut = cutAfter?.takeIf { path.startsWith("model") }
                        if (cut != null) cutAfter = null
                        out.write(body, from, cut ?: (body.size - from))
                    }
                    out.flush()
                }
            }
        }
    }

    fun close() = socket.close()
}

class ModelDeliveryTest {
    @get:Rule val folder = TemporaryFolder()
    private val seed = ByteArray(32).also { SecureRandom().nextBytes(it) } // throwaway test key
    private val trust = ModelTrust("test-key", Crypto.publicKeyFromSeed(seed))
    private val server = FileServer()
    private val store by lazy { ModelStore(folder.root.resolve("models")) }

    @After fun stop() = server.close()

    private fun publish(model: ByteArray, version: String = "0.1.0", minApp: Int = 3,
        sha: String = Crypto.sha256Hex(model), keyId: String = "test-key", url: String = "model-$version.json") {
        val manifest = Json.canonical(mapOf("schema" to 1, "key_id" to keyId, "models" to listOf(mapOf(
            "model_id" to MODEL_ID, "version" to version, "url" to url, "sha256" to sha, "bytes" to model.size,
            "format" to "kavach-linear-v1", "required" to true, "min_app_version_code" to minApp,
            "feature_schema_version" to 1, "licence" to "test", "dataset_fingerprint" to "test",
            "released_at" to "2026-01-01T00:00:00Z",
        )))).toByteArray()
        server.files["manifest.json"] = manifest
        server.files["manifest.sig"] = Base64.getEncoder().encode(Crypto.sign(manifest, seed))
        server.files[url] = model
    }

    private fun delivery(free: Long = Long.MAX_VALUE, key: ModelTrust? = trust, url: String = server.url,
        loopback: Boolean = true, into: ModelStore = store) = ModelDelivery(into, url, key, 3, loopback) { free }

    @Test fun downloadsVerifiesActivatesAndPersists() {
        publish(tinyModel())
        assertEquals(ModelState.READY, delivery().run())
        assertEquals("0.1.0", store.model()!!.version)
        val reopened = ModelStore(folder.root.resolve("models"))
        assertEquals(ModelState.READY, reopened.status.value.state)
        assertEquals("0.1.0", reopened.model()!!.version)
    }

    @Test fun tamperedManifestOrWrongKeyIsRejected() {
        publish(tinyModel())
        server.files["manifest.json"] = server.files.getValue("manifest.json") + ' '.code.toByte()
        assertEquals(ModelState.MANIFEST_INVALID, delivery().run())
        publish(tinyModel())
        val other = ModelTrust("test-key", Crypto.publicKeyFromSeed(ByteArray(32)))
        assertEquals(ModelState.MANIFEST_INVALID, delivery(key = other).run())
        publish(tinyModel(), keyId = "someone-else")
        assertEquals(ModelState.MANIFEST_INVALID, delivery().run())
        publish(tinyModel(), url = "../model.json")
        assertEquals(ModelState.MANIFEST_INVALID, delivery().run())
        assertNull(store.status.value.active)
        assertEquals(ModelState.FAILED_PERMANENT, delivery(key = null).run())
    }

    @Test fun badHashKeepsLastKnownGood() {
        publish(tinyModel())
        delivery().run()
        publish(tinyModel(5f), version = "0.2.0", sha = "0".repeat(64))
        assertEquals(ModelState.FAILED_PERMANENT, delivery().run())
        assertEquals("0.1.0", store.model()!!.version)
        assertFalse(store.partFile("0".repeat(64)).exists())
    }

    @Test fun signedButUnloadableModelFailsSelfTest() {
        publish("{\"format\":\"kavach-linear-v1\"}".toByteArray())
        assertEquals(ModelState.FAILED_PERMANENT, delivery().run())
        assertNull(store.status.value.active)
    }

    @Test fun newerAppRequirementIsIncompatible() {
        publish(tinyModel(), minApp = 4)
        assertEquals(ModelState.INCOMPATIBLE, delivery().run())
        assertNull(store.model())
    }

    @Test fun missingRegistryAndLowStorage() {
        assertEquals(ModelState.FAILED_RETRYABLE, delivery().run())
        publish(tinyModel())
        assertEquals(ModelState.INSUFFICIENT_STORAGE, delivery(free = 1000).run())
    }

    @Test fun interruptedDownloadResumesWithRange() {
        val model = tinyModel()
        publish(model)
        server.cutAfter = 50_000
        assertEquals(ModelState.FAILED_RETRYABLE, delivery().run())
        assertEquals(50_000L, store.partFile(Crypto.sha256Hex(model)).length())
        assertEquals(50_000L, store.status.value.downloadedBytes)
        assertEquals(ModelState.READY, delivery().run())
        assertEquals(listOf("bytes=50000-"), server.ranges.toList())
        assertNotNull(store.model())
    }

    @Test fun stoppedWaitsAndPausedStaysPaused() {
        publish(tinyModel())
        assertEquals(ModelState.PENDING_NETWORK, delivery().run { true })
        store.update { it.copy(paused = true) }
        assertEquals(ModelState.PAUSED, delivery().run())
        assertNull(store.status.value.active)
    }

    @Test fun failedLoadRollsBackAndIsNotRedownloaded() {
        publish(tinyModel())
        delivery().run()
        val second = tinyModel(5f)
        publish(second, version = "0.2.0")
        assertEquals(ModelState.READY, delivery().run())
        store.file(Crypto.sha256Hex(second)).writeText("corrupt")

        val reopened = ModelStore(folder.root.resolve("models"))
        assertEquals("0.1.0", reopened.model()!!.version)
        assertEquals(ModelState.ROLLBACK_ACTIVE, reopened.status.value.state)
        assertEquals(ModelState.ROLLBACK_ACTIVE, delivery(into = reopened).run())
        assertEquals("0.1.0", reopened.status.value.active!!.version)
    }

    @Test fun failedLoadWithoutPreviousIsRetryable() {
        val model = tinyModel()
        publish(model)
        delivery().run()
        store.file(Crypto.sha256Hex(model)).writeText("corrupt")
        val reopened = ModelStore(folder.root.resolve("models"))
        assertNull(reopened.model())
        assertEquals(ModelState.FAILED_RETRYABLE, reopened.status.value.state)
    }

    @Test fun olderSignedManifestDoesNotDowngrade() {
        publish(tinyModel(5f), version = "0.2.0")
        delivery().run()
        publish(tinyModel(), version = "0.1.0")
        assertEquals(ModelState.READY, delivery().run())
        assertEquals("0.2.0", store.model()!!.version)
        assertTrue(store.status.value.detail.contains("older"))
    }

    @Test fun rollbackOfAReplacedModelDoesNothing() {
        publish(tinyModel())
        delivery().run()
        val replaced = store.status.value.active!!
        publish(tinyModel(5f), version = "0.2.0")
        delivery().run()
        store.dropBroken(replaced, "late failure for the old model")
        assertEquals("0.2.0", store.model()!!.version)
        assertEquals(ModelState.READY, store.status.value.state)
        assertTrue(store.file(replaced.sha256).exists())
    }

    @Test fun onlyHttpsOutsideDebugLoopback() {
        publish(tinyModel())
        assertEquals(ModelState.FAILED_PERMANENT, delivery(loopback = false).run())
        assertTrue(store.status.value.detail.contains("HTTPS"))
        assertEquals(ModelState.FAILED_PERMANENT, delivery(url = "http://example.invalid/manifest.json").run())
    }
}
