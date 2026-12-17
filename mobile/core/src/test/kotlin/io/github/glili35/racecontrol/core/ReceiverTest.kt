package io.github.glili35.racecontrol.core

import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.InetSocketAddress
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertTrue

class ReceiverTest {
    @Test
    fun heartbeatAndDecodeOnLoopback() {
        val ps5 = DatagramSocket(InetSocketAddress("127.0.0.1", 0)).apply { soTimeout = 3000 }
        val listenPort = DatagramSocket(0).use { it.localPort }
        val received = LinkedBlockingQueue<Telemetry>()
        val receiver = Gt7Receiver("127.0.0.1", listenPort, ps5.localPort, 200, "127.0.0.1", onTelemetry = { received.add(it) })
        receiver.start()
        try {
            val heartbeat = DatagramPacket(ByteArray(16), 16)
            ps5.receive(heartbeat)
            assertEquals("A", String(heartbeat.data, 0, heartbeat.length))
            val target = InetSocketAddress(InetAddress.getByName("127.0.0.1"), listenPort)
            for (vector in Vectors.packets) {
                val bytes = Vectors.hex(vector["hex"] as String)
                ps5.send(DatagramPacket(bytes, bytes.size, target))
            }
            repeat(9) { assertNotNull(received.poll(3, TimeUnit.SECONDS)) }
            Thread.sleep(200)
            val stats = receiver.stats()
            assertEquals(9, stats.decoded)
            assertEquals(3, stats.invalid)
            assertEquals("127.0.0.1", stats.ps5Address)
            assertTrue(stats.lastTelemetryAgeMs!! < 3000)
        } finally {
            receiver.stop()
            ps5.close()
        }
        assertFalse(receiver.isRunning)
    }

    @Test
    fun validatesConfiguredAddress() {
        assertTrue(Gt7Receiver.isIpv4("192.168.1.30"))
        assertFalse(Gt7Receiver.isIpv4("192.168.1.300"))
        assertFalse(Gt7Receiver.isIpv4("ps5.local"))
        assertFalse(Gt7Receiver.isIpv4("01.2.3.4"))
    }
}
