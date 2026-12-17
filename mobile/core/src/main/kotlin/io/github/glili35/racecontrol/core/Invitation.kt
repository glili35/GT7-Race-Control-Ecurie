package io.github.glili35.racecontrol.core

import java.net.URI
import java.util.Base64

class InvitationException(message: String) : IllegalArgumentException(message)

/** Invitation reçue du poste ingénieur : connexion directe ou relais. */
sealed class Invitation {
    abstract val car: Int

    /** `gt7rc://` : HTTPS vers le poste ingénieur, certificat épinglé. */
    data class Direct(val host: String, val port: Int, override val car: Int,
                      val token: String, val fingerprint: String) : Invitation() {
        override fun toString() = "Direct($host:$port, voiture $car)"  // Jamais le jeton.
    }

    /** `gt7relay://` : relais WSS, télémétrie chiffrée de bout en bout. */
    data class Relay(val url: String, val room: String, override val car: Int,
                     val token: String, val key: String) : Invitation() {
        override fun toString() = "Relay($url, voiture $car)"
    }

    /** Ce qu'on peut afficher sans révéler de secret. */
    val summary: String
        get() = when (this) {
            is Direct -> "Voiture $car · connexion directe vers $host:$port"
            is Relay -> "Voiture $car · relais ${URI(url).host}"
        }

    companion object {
        const val PROTOCOL_VERSION = 1L
        private val HOSTNAME = Regex("[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?")
        private val TOKEN = Regex("[A-Za-z0-9_-]{43}")
        private val FINGERPRINT = Regex("[0-9a-f]{64}")
        private val ID = Regex("[0-9a-f]{32}")

        fun parse(text: String): Invitation {
            val value = text.trim()
            return when {
                value.startsWith("gt7rc://") -> parseDirect(value.removePrefix("gt7rc://"))
                value.startsWith("gt7relay://") -> parseRelay(value.removePrefix("gt7relay://"))
                else -> throw InvitationException("Invitation attendue : gt7rc://… ou gt7relay://…")
            }
        }

        private fun decode(encoded: String, max: Int): Map<String, Any?> {
            if (encoded.isEmpty() || encoded.length > max || !Regex("[A-Za-z0-9_-]+={0,2}").matches(encoded)) {
                throw InvitationException("Invitation invalide")
            }
            return try {
                Json.parseObject(String(Base64.getUrlDecoder().decode(encoded.trimEnd('=')), Charsets.UTF_8))
            } catch (e: IllegalArgumentException) {
                throw InvitationException("Invitation invalide")
            }
        }

        private fun car(value: Any?): Int =
            (value as? Long)?.takeIf { it in 1..4 }?.toInt() ?: throw InvitationException("Numéro de voiture invalide")

        private fun parseDirect(encoded: String): Direct {
            val data = decode(encoded, 2002)
            if (data.keys != setOf("v", "host", "port", "car", "token", "fingerprint") || data["v"] != PROTOCOL_VERSION) {
                throw InvitationException("Invitation ingénieur invalide ou incompatible")
            }
            val host = data["host"] as? String ?: throw InvitationException("Adresse ingénieur invalide")
            if (!validHost(host)) throw InvitationException("Adresse ingénieur invalide")
            val port = (data["port"] as? Long)?.takeIf { it in 1..65535 }?.toInt()
                ?: throw InvitationException("Port ingénieur invalide")
            val token = (data["token"] as? String)?.takeIf { TOKEN.matches(it) } ?: throw InvitationException("Invitation invalide")
            val fingerprint = (data["fingerprint"] as? String)?.takeIf { FINGERPRINT.matches(it) }
                ?: throw InvitationException("Invitation invalide")
            return Direct(host, port, car(data["car"]), token, fingerprint)
        }

        private fun validHost(host: String): Boolean {
            if (host.isEmpty() || host.length > 253 || host != host.trim() || host.any { it in "/\\@?#% \t\r\n\u0000" }) return false
            if (isIpLiteral(host)) return true
            return HOSTNAME.matches(host) && host.split('.').all { it.isNotEmpty() && it.length <= 63 && !it.startsWith('-') && !it.endsWith('-') }
        }

        private fun isIpLiteral(host: String): Boolean {
            val parts = host.split('.')
            if (parts.size == 4 && parts.all { p -> p.isNotEmpty() && p.length <= 3 && p.all(Char::isDigit) && p.toInt() <= 255 }) return true
            return host.contains(':') && host.all { it.isLetterOrDigit() || it == ':' || it == '.' }
        }

        private fun secret(value: Any?): String {
            val text = value as? String ?: throw InvitationException("Secret de relais invalide")
            if (!TOKEN.matches(text)) throw InvitationException("Secret de relais invalide")
            val bytes = try { Base64.getUrlDecoder().decode(text) } catch (e: IllegalArgumentException) {
                throw InvitationException("Secret de relais invalide")
            }
            if (bytes.size != 32 || Base64.getUrlEncoder().withoutPadding().encodeToString(bytes) != text) {
                throw InvitationException("Secret de relais invalide")
            }
            return text
        }

        fun validRelayUrl(url: String): Boolean {
            if (url.isEmpty() || url.length > 1024 || url.any { it.code < 33 || it.code == 127 || it in "\\@?#%" }) return false
            val uri = try { URI(url) } catch (e: Exception) { return false }
            val scheme = uri.scheme ?: return false
            if (scheme != "ws" && scheme != "wss") return false
            if (!url.startsWith("$scheme://") || uri.rawUserInfo != null || uri.rawPath != "/relay/v1"
                || uri.rawQuery != null || uri.rawFragment != null) return false
            val host = uri.host?.removePrefix("[")?.removeSuffix("]") ?: return false
            if (uri.port != -1 && uri.port !in 1..65535) return false
            // WS sans chiffrement uniquement vers la boucle locale (essai).
            return scheme == "wss" || host == "127.0.0.1" || host == "::1"
        }

        private fun parseRelay(encoded: String): Relay {
            val data = decode(encoded, 4000)
            if (data.keys != setOf("v", "url", "room", "car", "token", "key") || data["v"] != PROTOCOL_VERSION) {
                throw InvitationException("Invitation de relais invalide ou incompatible")
            }
            val url = (data["url"] as? String)?.takeIf { validRelayUrl(it) } ?: throw InvitationException("Adresse de relais invalide")
            val room = (data["room"] as? String)?.takeIf { ID.matches(it) } ?: throw InvitationException("Invitation de relais invalide")
            return Relay(url, room, car(data["car"]), secret(data["token"]), secret(data["key"]))
        }
    }
}
