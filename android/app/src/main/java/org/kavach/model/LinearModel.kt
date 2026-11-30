package org.kavach.model

import org.kavach.core.Json
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.text.Normalizer
import java.util.Base64
import java.util.Locale
import kotlin.math.exp
import kotlin.math.sqrt

data class Prediction(val label: String, val probs: DoubleArray)

/** kavach-linear-v1: hashed character n-grams into a linear softmax. Must match the training code exactly. */
class LinearModel private constructor(
    val labels: List<String>,
    private val ngramMin: Int,
    private val ngramMax: Int,
    private val buckets: Int,
    private val abstainBelow: Double,
    private val bias: FloatArray,
    private val weights: FloatArray,
) {
    fun predict(text: String): Prediction {
        val clean = Normalizer.normalize(text, Normalizer.Form.NFC).lowercase(Locale.ROOT)
        val words = StringBuilder(" ")
        var gap = false
        for (c in clean) {
            if (c.isWhitespace()) gap = words.length > 1
            else {
                if (gap) words.append(' ')
                gap = false
                words.append(c)
            }
        }
        words.append(' ')
        val points = words.toString().codePoints().toArray()
        val counts = HashMap<Int, Int>()
        for (n in ngramMin..ngramMax) for (i in 0..points.size - n) {
            val bucket = bucketOf(String(points, i, n), buckets)
            counts[bucket] = (counts[bucket] ?: 0) + 1
        }
        val norm = sqrt(counts.values.sumOf { it.toDouble() * it })
        val scores = DoubleArray(labels.size) { label ->
            var score = bias[label].toDouble()
            for ((bucket, count) in counts) score += weights[label * buckets + bucket] * (count / norm)
            score
        }
        var best = 0
        for (i in scores.indices) if (scores[i] > scores[best]) best = i
        val exps = DoubleArray(scores.size) { exp(scores[it] - scores[best]) }
        val total = exps.sum()
        val probs = DoubleArray(exps.size) { exps[it] / total }
        return Prediction(if (probs[best] < abstainBelow) UNKNOWN else labels[best], probs)
    }

    companion object {
        const val FORMAT = "kavach-linear-v1"
        const val UNKNOWN = "UNKNOWN"

        /** FNV-1a 32-bit of the UTF-8 bytes, unsigned, modulo the bucket count. */
        internal fun bucketOf(gram: String, buckets: Int): Int {
            var hash = 0x811c9dc5.toInt()
            for (b in gram.toByteArray(Charsets.UTF_8)) hash = (hash xor (b.toInt() and 0xff)) * 0x01000193
            return ((hash.toLong() and 0xffffffffL) % buckets).toInt()
        }

        private fun floats(value: Any?, expected: Int): FloatArray {
            val bytes = Base64.getDecoder().decode(value as String)
            require(bytes.size == expected * 4) { "weight size mismatch" }
            val out = FloatArray(expected)
            ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer().get(out)
            require(out.all { it.isFinite() }) { "non-finite weight" }
            return out
        }

        fun parse(bytes: ByteArray): LinearModel {
            val m = Json.parse(String(bytes, Charsets.UTF_8)) as Map<*, *>
            require(m["format"] == FORMAT) { "unsupported model format" }
            val labels = (m["labels"] as List<*>).map { it as String }
            val min = (m["ngram_min"] as Number).toInt()
            val max = (m["ngram_max"] as Number).toInt()
            val buckets = (m["buckets"] as Number).toInt()
            require(labels.size in 1..64 && min >= 1 && max in min..8 && buckets in 1..(1 shl 18)) {
                "model shape out of range"
            }
            return LinearModel(labels, min, max, buckets, (m["abstain_below"] as Number).toDouble(),
                floats(m["bias_b64"], labels.size), floats(m["weights_b64"], labels.size * buckets))
        }
    }
}
