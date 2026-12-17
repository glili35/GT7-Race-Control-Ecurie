package io.github.glili35.racecontrol.core

/**
 * Messages de l'ingénieur côté pilote : dédoublonnés et remis une seule fois.
 * Même règle que `racecontrol/notes.py` (NoteInbox).
 */
class NoteInbox(private val onNote: (String, Long) -> Unit) {
    var epoch: String = ""
        private set
    var lastId: Long = 0
        private set

    @Synchronized
    fun header(): String = "${epoch.ifEmpty { "0".repeat(16) }}:$lastId"

    /** Traite une livraison ; retourne le dernier identifiant reçu (pour l'accusé). */
    fun receive(newEpoch: Any?, notes: Any?): Long {
        if (newEpoch !is String || !EPOCH.matches(newEpoch) || notes !is List<*> || notes.size > MAX_PER_DELIVERY) {
            throw IllegalArgumentException("Livraison de messages invalide.")
        }
        val items = notes.map { item ->
            val map = item as? Map<*, *> ?: throw IllegalArgumentException("Message invalide.")
            val id = map["id"] as? Long
            if (map.keys != setOf("id", "text") || id == null || id <= 0 || id >= (1L shl 53)) {
                throw IllegalArgumentException("Message invalide.")
            }
            id to clean(map["text"])
        }.sortedBy { it.first }
        val fresh = ArrayList<String>()
        val last: Long
        synchronized(this) {
            if (newEpoch != epoch) {
                epoch = newEpoch  // Poste ingénieur redémarré : nouvelle numérotation.
                lastId = 0
            }
            for ((id, text) in items) {
                if (id > lastId) {
                    lastId = id
                    fresh.add(text)
                }
            }
            last = lastId
        }
        val now = System.currentTimeMillis()
        for (text in fresh) runCatching { onNote(text, now) }
        return last
    }

    companion object {
        const val MAX_TEXT = 80
        const val MAX_PER_DELIVERY = 4
        private val EPOCH = Regex("[0-9a-f]{16}")
        private val CONTROL = Regex("[\\u0000-\\u001f\\u007f]")

        fun clean(text: Any?): String {
            if (text !is String) throw IllegalArgumentException("Message attendu sous forme de texte.")
            val value = CONTROL.replace(text, " ").split(Regex("(?U)\\s+")).filter { it.isNotEmpty() }.joinToString(" ")
            if (value.isEmpty()) throw IllegalArgumentException("Message vide.")
            return value.take(MAX_TEXT)
        }
    }
}
