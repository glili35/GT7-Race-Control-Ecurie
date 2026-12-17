package io.github.glili35.racecontrol.core

/**
 * JSON minimal et strict, identique en comportement au poste PC :
 * clés dupliquées refusées, nombres non finis refusés, profondeur bornée.
 * L'écriture trie les clés et n'ajoute aucun espace, comme `dumps_frame`
 * côté Python : les données authentifiées (AAD) et les contextes HKDF du
 * relais doivent être identiques octet pour octet.
 */
class JsonException(message: String) : IllegalArgumentException(message)

object Json {
    private const val MAX_DEPTH = 16
    private const val MAX_VALUES = 8192

    fun write(value: Any?): String = StringBuilder().also { append(it, value) }.toString()

    private fun append(out: StringBuilder, value: Any?) {
        when (value) {
            null -> out.append("null")
            is Boolean -> out.append(if (value) "true" else "false")
            is Int, is Long, is Short, is Byte -> out.append(value.toString())
            is Float -> appendDouble(out, value.toDouble())
            is Double -> appendDouble(out, value)
            is String -> appendString(out, value)
            is Map<*, *> -> {
                out.append('{')
                val keys = value.keys.map { it as? String ?: throw JsonException("Clé JSON non textuelle") }.sorted()
                keys.forEachIndexed { index, key ->
                    if (index > 0) out.append(',')
                    appendString(out, key)
                    out.append(':')
                    append(out, value[key])
                }
                out.append('}')
            }
            is Iterable<*> -> {
                out.append('[')
                value.forEachIndexed { index, item ->
                    if (index > 0) out.append(',')
                    append(out, item)
                }
                out.append(']')
            }
            is Array<*> -> append(out, value.asList())
            else -> throw JsonException("Valeur JSON non prise en charge")
        }
    }

    private fun appendDouble(out: StringBuilder, value: Double) {
        if (!value.isFinite()) throw JsonException("Nombre JSON non fini")
        out.append(value.toString())  // Notation acceptée par le parseur Python (1.0E-5 inclus).
    }

    private fun appendString(out: StringBuilder, value: String) {
        out.append('"')
        for (ch in value) {
            when (ch) {
                '"' -> out.append("\\\"")
                '\\' -> out.append("\\\\")
                '\n' -> out.append("\\n")
                '\r' -> out.append("\\r")
                '\t' -> out.append("\\t")
                '\b' -> out.append("\\b")
                '\u000C' -> out.append("\\f")
                else -> if (ch < ' ') out.append(String.format("\\u%04x", ch.code)) else out.append(ch)
            }
        }
        out.append('"')
    }

    fun parse(text: String): Any? {
        val parser = Parser(text)
        val value = parser.value(0)
        parser.skipSpace()
        if (parser.pos != text.length) throw JsonException("JSON invalide")
        return value
    }

    fun parseObject(text: String): Map<String, Any?> {
        @Suppress("UNCHECKED_CAST")
        return parse(text) as? Map<String, Any?> ?: throw JsonException("Objet JSON attendu")
    }

    private class Parser(val text: String) {
        var pos = 0
        var count = 0

        fun skipSpace() {
            while (pos < text.length && text[pos] in " \t\r\n") pos++
        }

        fun value(depth: Int): Any? {
            if (depth > MAX_DEPTH || ++count > MAX_VALUES) throw JsonException("JSON trop profond")
            skipSpace()
            if (pos >= text.length) throw JsonException("JSON incomplet")
            return when (val ch = text[pos]) {
                '{' -> obj(depth)
                '[' -> array(depth)
                '"' -> string()
                't' -> literal("true", true)
                'f' -> literal("false", false)
                'n' -> literal("null", null)
                else -> if (ch == '-' || ch.isDigit()) number() else throw JsonException("JSON invalide")
            }
        }

        fun literal(word: String, result: Any?): Any? {
            if (!text.startsWith(word, pos)) throw JsonException("JSON invalide")
            pos += word.length
            return result
        }

        fun obj(depth: Int): Map<String, Any?> {
            pos++
            val result = LinkedHashMap<String, Any?>()
            skipSpace()
            if (pos < text.length && text[pos] == '}') { pos++; return result }
            while (true) {
                skipSpace()
                if (pos >= text.length || text[pos] != '"') throw JsonException("JSON invalide")
                val key = string()
                skipSpace()
                if (pos >= text.length || text[pos] != ':') throw JsonException("JSON invalide")
                pos++
                if (result.containsKey(key)) throw JsonException("Clé JSON dupliquée")
                result[key] = value(depth + 1)
                skipSpace()
                if (pos >= text.length) throw JsonException("JSON incomplet")
                when (text[pos++]) {
                    ',' -> continue
                    '}' -> return result
                    else -> throw JsonException("JSON invalide")
                }
            }
        }

        fun array(depth: Int): List<Any?> {
            pos++
            val result = ArrayList<Any?>()
            skipSpace()
            if (pos < text.length && text[pos] == ']') { pos++; return result }
            while (true) {
                result.add(value(depth + 1))
                skipSpace()
                if (pos >= text.length) throw JsonException("JSON incomplet")
                when (text[pos++]) {
                    ',' -> continue
                    ']' -> return result
                    else -> throw JsonException("JSON invalide")
                }
            }
        }

        fun string(): String {
            pos++
            val out = StringBuilder()
            while (true) {
                if (pos >= text.length) throw JsonException("Texte JSON incomplet")
                val ch = text[pos++]
                when {
                    ch == '"' -> return out.toString()
                    ch == '\\' -> {
                        if (pos >= text.length) throw JsonException("Texte JSON incomplet")
                        when (val esc = text[pos++]) {
                            '"' -> out.append('"'); '\\' -> out.append('\\'); '/' -> out.append('/')
                            'b' -> out.append('\b'); 'f' -> out.append('\u000C'); 'n' -> out.append('\n')
                            'r' -> out.append('\r'); 't' -> out.append('\t')
                            'u' -> {
                                if (pos + 4 > text.length) throw JsonException("Texte JSON invalide")
                                out.append(text.substring(pos, pos + 4).toIntOrNull(16)?.toChar()
                                    ?: throw JsonException("Texte JSON invalide"))
                                pos += 4
                            }
                            else -> throw JsonException("Échappement JSON invalide : $esc")
                        }
                    }
                    ch < ' ' -> throw JsonException("Caractère de contrôle dans le JSON")
                    else -> out.append(ch)
                }
            }
        }

        fun number(): Any {
            val start = pos
            if (text[pos] == '-') pos++
            while (pos < text.length && text[pos].isDigit()) pos++
            var decimal = false
            if (pos < text.length && text[pos] == '.') {
                decimal = true
                pos++
                while (pos < text.length && text[pos].isDigit()) pos++
            }
            if (pos < text.length && (text[pos] == 'e' || text[pos] == 'E')) {
                decimal = true
                pos++
                if (pos < text.length && (text[pos] == '+' || text[pos] == '-')) pos++
                while (pos < text.length && text[pos].isDigit()) pos++
            }
            val raw = text.substring(start, pos)
            if (!decimal) raw.toLongOrNull()?.let { return it }
            val value = raw.toDoubleOrNull() ?: throw JsonException("Nombre JSON invalide")
            if (!value.isFinite()) throw JsonException("Nombre JSON non fini")
            return value
        }
    }
}
