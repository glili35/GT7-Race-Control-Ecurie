package io.github.glili35.racecontrol.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertIs
import kotlin.test.assertTrue

class InvitationTest {
    private val invitations = Vectors.invitations

    @Test
    fun parsesDirectInvitation() {
        val fields = invitations["direct_fields"] as Map<*, *>
        val invitation = assertIs<Invitation.Direct>(Invitation.parse("  ${invitations["direct"]}\n"))
        assertEquals(fields["host"], invitation.host)
        assertEquals(fields["port"], invitation.port.toLong())
        assertEquals(fields["car"], invitation.car.toLong())
        assertEquals(fields["token"], invitation.token)
        assertEquals(fields["fingerprint"], invitation.fingerprint)
        assertFalse(invitation.toString().contains(invitation.token))
    }

    @Test
    fun parsesRelayInvitation() {
        val fields = invitations["relay_fields"] as Map<*, *>
        val invitation = assertIs<Invitation.Relay>(Invitation.parse(invitations["relay"] as String))
        assertEquals(fields["url"], invitation.url)
        assertEquals(fields["room"], invitation.room)
        assertEquals(fields["car"], invitation.car.toLong())
        assertEquals(fields["key"], invitation.key)
        assertFalse(invitation.toString().contains(invitation.key))
        assertFalse(invitation.toString().contains(invitation.token))
    }

    @Test
    fun rejectsInvalidInvitations() {
        for (text in invitations["invalid"] as List<*>) {
            assertFailsWith<InvitationException>(text.toString()) { Invitation.parse(text as String) }
        }
    }

    @Test
    fun relayUrlRules() {
        assertTrue(Invitation.validRelayUrl("wss://relais.example.net/relay/v1"))
        assertTrue(Invitation.validRelayUrl("ws://127.0.0.1:8765/relay/v1"))
        assertFalse(Invitation.validRelayUrl("ws://192.168.1.4/relay/v1"))
        assertFalse(Invitation.validRelayUrl("https://relais.example.net/relay/v1"))
    }
}
