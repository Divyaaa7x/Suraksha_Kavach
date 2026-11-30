package org.kavach.model

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.kavach.core.Json
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.Base64
import kotlin.math.exp

private fun b64(values: FloatArray): String {
    val buffer = ByteBuffer.allocate(values.size * 4).order(ByteOrder.LITTLE_ENDIAN)
    values.forEach { buffer.putFloat(it) }
    return Base64.getEncoder().encodeToString(buffer.array())
}

/** Two labels; every n-gram of " flood " pushes towards WATER with weight [pull]. */
internal fun tinyModel(pull: Float = 4f): ByteArray {
    val buckets = 16384
    val weights = FloatArray(2 * buckets)
    val padded = " flood "
    for (n in 3..5) for (i in 0..padded.length - n) {
        weights[LinearModel.bucketOf(padded.substring(i, i + n), buckets)] = pull
    }
    return Json.canonical(mapOf(
        "format" to "kavach-linear-v1", "labels" to listOf("WATER", "BLOCKAGE"), "ngram_min" to 3, "ngram_max" to 5,
        "buckets" to buckets, "abstain_below" to 0.6, "bias_b64" to b64(floatArrayOf(0f, 0f)),
        "weights_b64" to b64(weights),
    )).toByteArray()
}

class LinearModelTest {

    @Test fun fnv1aMatchesPublishedVectors() {
        // FNV-1a 32: "a" = 0xe40c292c, "foobar" = 0xbf9cf968.
        assertEquals((0xe40c292cL % 16384).toInt(), LinearModel.bucketOf("a", 16384))
        assertEquals((0xbf9cf968L % 10007).toInt(), LinearModel.bucketOf("foobar", 10007))
    }

    @Test fun tinyModelPredictsNormalisesAndAbstains() {
        val model = LinearModel.parse(tinyModel())
        val hit = model.predict("  FLOOD \n")
        assertEquals("WATER", hit.label)
        // " flood " has 12 distinct n-grams, each once: score = 4 * 12 / sqrt(12).
        val expected = exp(4 * Math.sqrt(12.0))
        assertEquals(expected / (expected + 1), hit.probs[0], 1e-9)
        assertArrayEquals(hit.probs, model.predict("flood").probs, 0.0)
        val miss = model.predict("zzzz qqqq")
        assertEquals(LinearModel.UNKNOWN, miss.label)
        assertEquals(0.5, miss.probs[0], 1e-9)
    }

    @Test(expected = IllegalArgumentException::class)
    fun wrongWeightSizeIsRejected() {
        LinearModel.parse(String(tinyModel()).replace("\"buckets\":16384", "\"buckets\":8").toByteArray())
    }

    @Test fun parityWithTrainingCodeWhenRegistryIsPresent() {
        val registry = File("../../ml/registry")
        val parity = File(registry, "parity.json")
        assumeTrue("ml/registry/parity.json not present", parity.isFile)
        val manifest = File(registry, "manifest.json")
        val name = if (manifest.isFile) {
            ((Json.parse(manifest.readText()) as Map<*, *>)["models"] as List<*>).map { it as Map<*, *> }
                .first { it["model_id"] == MODEL_ID }["url"] as String
        } else registry.list()!!.sorted().last { it.startsWith(MODEL_ID) }
        val model = LinearModel.parse(File(registry, name).readBytes())
        for (case in (Json.parse(parity.readText()) as List<*>).map { it as Map<*, *> }) {
            val text = case["text"] as String
            val got = model.predict(text)
            assertEquals(text, case["label"], got.label)
            val raw = case["probs"]
            val probs = if (raw is Map<*, *>) model.labels.map { raw[it] } else raw as List<*>
            assertEquals(model.labels.size, probs.size)
            probs.forEachIndexed { i, v -> assertEquals(text, (v as Number).toDouble(), got.probs[i], 1e-4) }
        }
    }
}
