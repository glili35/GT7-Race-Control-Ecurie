package io.github.glili35.racecontrol.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

class PacketTest {
    @Test
    fun decodesLikeThePcStation() {
        var checked = 0
        for ((index, vector) in Vectors.packets.withIndex()) {
            val datagram = Vectors.hex(vector["hex"] as String)
            if (vector["ok"] != true) {
                assertFailsWith<PacketException>("paquet $index") { Gt7Packet.decode(datagram) }
                continue
            }
            val t = Gt7Packet.decode(datagram)
            assertEquals(vector["speed_kmh"], t.speedKmh, "vitesse $index")
            assertEquals(vector["throttle_percent"], t.throttlePercent)
            assertEquals(vector["brake_percent"], t.brakePercent)
            assertEquals(vector["on_track"], t.onTrack)
            assertEquals(vector["paused"], t.paused)
            assertEquals(vector["loading"], t.loading)
            val payload = TelemetryPayload.build(t, false)
            assertTrue(Vectors.same(vector["payload"], payload), "charge $index :\n${vector["payload"]}\n$payload")
            assertTrue(Vectors.same(vector["legacy"], TelemetryPayload.build(t, true)), "charge 0.10 $index")
            // Le JSON envoyé se relit à l'identique.
            assertTrue(Vectors.same(vector["payload"], Json.parse(Json.write(payload))), "JSON $index")
            checked++
        }
        assertEquals(9, checked)
    }

    @Test
    fun salsa20IsSymmetric() {
        val key = ByteArray(32) { it.toByte() }
        val nonce = ByteArray(8) { (it * 3).toByte() }
        val data = ByteArray(200) { (it * 7).toByte() }
        val encrypted = Salsa20.xor(key, nonce, data)
        assertTrue(!encrypted.contentEquals(data))
        assertTrue(Salsa20.xor(key, nonce, encrypted).contentEquals(data))
    }
}
