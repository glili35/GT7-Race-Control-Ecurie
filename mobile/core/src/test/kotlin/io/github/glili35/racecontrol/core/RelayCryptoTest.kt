package io.github.glili35.racecontrol.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

@Suppress("UNCHECKED_CAST")
class RelayCryptoTest {
    private val relay = Vectors.relay
    private val invitation = Invitation.parse(Vectors.invitations["relay"] as String) as Invitation.Relay

    @Test
    fun decryptsPythonSample() {
        val (telemetry, age) = RelayCrypto.decryptSample(invitation, relay["sample"] as Map<String, Any?>)
        assertTrue(Vectors.same(relay["sample_telemetry"], telemetry))
        assertEquals(relay["sample_age_ms"], age)
    }

    @Test
    fun encryptsExactlyLikePython() {
        val frame = RelayCrypto.encryptSample(invitation, relay["session"] as String, 8, relay["challenge"] as String,
            relay["simple_telemetry"] as Map<String, Any>, relay["simple_age_ms"] as Double)
        assertEquals(Json.write(relay["simple_frame"]), Json.write(frame))
    }

    @Test
    fun roundTripsRealPayload() {
        val telemetry = relay["sample_telemetry"] as Map<String, Any>
        val frame = RelayCrypto.encryptSample(invitation, relay["session"] as String, 11, relay["challenge"] as String, telemetry, 40.0)
        val (decoded, age) = RelayCrypto.decryptSample(invitation, frame)
        assertTrue(Vectors.same(telemetry, decoded))
        assertEquals(40.0, age)
    }

    @Test
    fun decryptsPythonNote() {
        val (epoch, notes) = RelayCrypto.decryptNote(invitation, relay["note"] as Map<String, Any?>)
        assertEquals(relay["note_epoch"], epoch)
        assertTrue(Vectors.same(relay["notes"], notes))
    }

    @Test
    fun rejectsTamperedNote() {
        val note = (relay["note"] as Map<String, Any?>).toMutableMap()
        note["sequence"] = (note["sequence"] as Long) + 1
        assertFailsWith<Exception> { RelayCrypto.decryptNote(invitation, note) }
        val other = invitation.copy(car = 3)
        assertFailsWith<Exception> { RelayCrypto.decryptNote(other, relay["note"] as Map<String, Any?>) }
    }
}
