package io.github.glili35.racecontrol.core

import java.nio.ByteBuffer
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.Mac
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

/**
 * Chiffrement du relais, identique à `racecontrol/relay_protocol.py` :
 * sous-clé HKDF-SHA256 (sel = session, info = contexte JSON trié), AES-256-GCM,
 * nonce = version (4 octets) + séquence (8 octets), données authentifiées JSON.
 */
object RelayCrypto {
    private const val VERSION = 1L
    private const val SAMPLE_PURPOSE = "GT7RC relay session key"
    private const val NOTE_PURPOSE = "GT7RC relay engineer notes"
    const val MAX_SEQUENCE = Long.MAX_VALUE

    private val encoder = Base64.getUrlEncoder().withoutPadding()
    private val decoder = Base64.getUrlDecoder()

    fun b64(bytes: ByteArray): String = encoder.encodeToString(bytes)
    fun unb64(text: String): ByteArray = decoder.decode(text)

    private fun hex(text: String): ByteArray = ByteArray(text.length / 2) { text.substring(it * 2, it * 2 + 2).toInt(16).toByte() }

    fun hkdf(secret: ByteArray, salt: ByteArray, info: ByteArray, length: Int = 32): ByteArray {
        val mac = Mac.getInstance("HmacSHA256")
        mac.init(SecretKeySpec(salt, "HmacSHA256"))
        val prk = mac.doFinal(secret)
        mac.init(SecretKeySpec(prk, "HmacSHA256"))
        val out = ByteArray(length)
        var previous = ByteArray(0)
        var produced = 0
        var counter = 1
        while (produced < length) {
            mac.update(previous)
            mac.update(info)
            mac.update(counter.toByte())
            previous = mac.doFinal()
            val n = minOf(previous.size, length - produced)
            System.arraycopy(previous, 0, out, produced, n)
            produced += n
            counter++
        }
        return out
    }

    private fun subkey(room: String, car: Int, key: String, session: String, purpose: String): ByteArray {
        val info = Json.write(mapOf("v" to VERSION, "room" to room, "car" to car.toLong(), "purpose" to purpose))
        return hkdf(unb64(key), hex(session), info.toByteArray(Charsets.UTF_8))
    }

    private fun nonce(sequence: Long): ByteArray =
        ByteBuffer.allocate(12).putInt(VERSION.toInt()).putLong(sequence).array()

    private fun gcm(mode: Int, key: ByteArray, nonce: ByteArray, aad: ByteArray, data: ByteArray): ByteArray {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(mode, SecretKeySpec(key, "AES"), GCMParameterSpec(128, nonce))
        cipher.updateAAD(aad)
        return cipher.doFinal(data)
    }

    private fun sampleAad(room: String, car: Int, session: String, sequence: Long, challenge: String) =
        Json.write(mapOf("v" to VERSION, "room" to room, "car" to car.toLong(), "session" to session,
            "sequence" to sequence, "challenge" to challenge)).toByteArray(Charsets.UTF_8)

    private fun noteAad(room: String, car: Int, session: String, sequence: Long) =
        Json.write(mapOf("v" to VERSION, "room" to room, "car" to car.toLong(), "op" to "note",
            "session" to session, "sequence" to sequence)).toByteArray(Charsets.UTF_8)

    /** Trame « sample » ; une session/séquence ne doit jamais être réutilisée. */
    fun encryptSample(invitation: Invitation.Relay, session: String, sequence: Long, challenge: String,
                      telemetry: Map<String, Any>, ageMs: Double): Map<String, Any> {
        require(sequence in 1..MAX_SEQUENCE) { "Séquence de relais invalide." }
        require(ageMs in 0.0..1000.0) { "Âge de télémétrie invalide." }
        val plaintext = Json.write(mapOf("telemetry" to telemetry, "age_ms" to ageMs)).toByteArray(Charsets.UTF_8)
        val key = subkey(invitation.room, invitation.car, invitation.key, session, SAMPLE_PURPOSE)
        val encrypted = gcm(Cipher.ENCRYPT_MODE, key, nonce(sequence),
            sampleAad(invitation.room, invitation.car, session, sequence, challenge), plaintext)
        return mapOf("v" to VERSION, "op" to "sample", "session" to session, "sequence" to sequence,
            "challenge" to challenge, "payload" to b64(encrypted))
    }

    /** Déchiffre une trame « sample » (tests et outils) : (télémétrie, âge). */
    fun decryptSample(invitation: Invitation.Relay, frame: Map<String, Any?>): Pair<Map<String, Any?>, Double> {
        val session = frame["session"] as String
        val sequence = frame["sequence"] as Long
        val challenge = frame["challenge"] as String
        val key = subkey(invitation.room, invitation.car, invitation.key, session, SAMPLE_PURPOSE)
        val raw = gcm(Cipher.DECRYPT_MODE, key, nonce(sequence),
            sampleAad(invitation.room, invitation.car, session, sequence, challenge), unb64(frame["payload"] as String))
        val data = Json.parseObject(String(raw, Charsets.UTF_8))
        @Suppress("UNCHECKED_CAST")
        return (data["telemetry"] as Map<String, Any?>) to (data["age_ms"] as Number).toDouble()
    }

    /** Messages de l'ingénieur : (époque, liste de messages), ou exception si non authentifié. */
    fun decryptNote(invitation: Invitation.Relay, frame: Map<String, Any?>): Pair<Any?, Any?> {
        if (frame.keys != setOf("v", "op", "session", "sequence", "payload") || frame["v"] != VERSION || frame["op"] != "note") {
            throw IllegalArgumentException("Message relais invalide.")
        }
        val session = (frame["session"] as? String)?.takeIf { Regex("[0-9a-f]{32}").matches(it) }
            ?: throw IllegalArgumentException("Message relais invalide.")
        val sequence = (frame["sequence"] as? Long)?.takeIf { it >= 1 } ?: throw IllegalArgumentException("Message relais invalide.")
        val payload = unb64(frame["payload"] as? String ?: throw IllegalArgumentException("Message relais invalide."))
        if (payload.size !in 16..2048) throw IllegalArgumentException("Message relais invalide.")
        val key = subkey(invitation.room, invitation.car, invitation.key, session, NOTE_PURPOSE)
        val raw = gcm(Cipher.DECRYPT_MODE, key, nonce(sequence), noteAad(invitation.room, invitation.car, session, sequence), payload)
        val data = Json.parseObject(String(raw, Charsets.UTF_8))
        if (data.keys != setOf("epoch", "notes")) throw IllegalArgumentException("Contenu de message incorrect.")
        return data["epoch"] to data["notes"]
    }

    /** Chiffre une livraison de messages (tests : symétrique de l'ingénieur). */
    fun encryptNote(invitation: Invitation.Relay, session: String, sequence: Long, epoch: String,
                    notes: List<Map<String, Any>>): Map<String, Any> {
        val key = subkey(invitation.room, invitation.car, invitation.key, session, NOTE_PURPOSE)
        val plaintext = Json.write(mapOf("epoch" to epoch, "notes" to notes)).toByteArray(Charsets.UTF_8)
        val encrypted = gcm(Cipher.ENCRYPT_MODE, key, nonce(sequence),
            noteAad(invitation.room, invitation.car, session, sequence), plaintext)
        return mapOf("v" to VERSION, "op" to "note", "session" to session, "sequence" to sequence, "payload" to b64(encrypted))
    }
}
