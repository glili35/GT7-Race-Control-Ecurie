package io.github.glili35.racecontrol.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith

class NoteInboxTest {
    @Test
    fun deliversEachNoteOnceInOrder() {
        val received = mutableListOf<String>()
        val inbox = NoteInbox { text, _ -> received.add(text) }
        assertEquals("0000000000000000:0", inbox.header())
        val epoch = "0123456789abcdef"
        assertEquals(5, inbox.receive(epoch, listOf(mapOf("id" to 5L, "text" to "B"), mapOf("id" to 4L, "text" to " A\n  a "))))
        assertEquals(5, inbox.receive(epoch, listOf(mapOf("id" to 5L, "text" to "B"))))
        assertEquals(listOf("A a", "B"), received)
        assertEquals("$epoch:5", inbox.header())
        // Poste ingénieur redémarré : nouvelle numérotation.
        assertEquals(1, inbox.receive("fedcba9876543210", listOf(mapOf("id" to 1L, "text" to "C"))))
        assertEquals(listOf("A a", "B", "C"), received)
    }

    @Test
    fun rejectsWholeInvalidDelivery() {
        val received = mutableListOf<String>()
        val inbox = NoteInbox { text, _ -> received.add(text) }
        assertFailsWith<IllegalArgumentException> {
            inbox.receive("0123456789abcdef", listOf(mapOf("id" to 1L, "text" to "ok"), mapOf("id" to 2L, "text" to "  ")))
        }
        assertFailsWith<IllegalArgumentException> { inbox.receive("XYZ", emptyList<Any>()) }
        assertEquals(emptyList(), received)
        assertEquals(80, NoteInbox.clean("x".repeat(200)).length)
    }
}
