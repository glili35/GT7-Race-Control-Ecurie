package io.github.glili35.racecontrol.core

/** Vecteurs produits par `scripts/mobile_vectors.py` à partir du code du poste PC. */
@Suppress("UNCHECKED_CAST")
object Vectors {
    val all: Map<String, Any?> by lazy {
        val text = Vectors::class.java.getResource("/vectors.json")!!.readText()
        Json.parse(text) as Map<String, Any?>
    }
    val packets get() = all["packets"] as List<Map<String, Any?>>
    val invitations get() = all["invitations"] as Map<String, Any?>
    val relay get() = all["relay"] as Map<String, Any?>

    fun hex(text: String) = text.chunked(2).map { it.toInt(16).toByte() }.toByteArray()

    /** Comparaison stricte : un entier doit rester entier, un décimal identique au bit près. */
    fun same(expected: Any?, actual: Any?): Boolean = when (expected) {
        null -> actual == null
        is Long -> actual is Long && actual == expected || actual is Int && actual.toLong() == expected
        is Double -> actual is Double && actual == expected || actual is Float && actual.toDouble() == expected
        is List<*> -> actual is List<*> && actual.size == expected.size && expected.indices.all { same(expected[it], actual[it]) }
        is Map<*, *> -> actual is Map<*, *> && actual.keys == expected.keys && expected.keys.all { same(expected[it], actual[it]) }
        else -> expected == actual
    }
}
