package io.github.glili35.racecontrol.core

import java.io.IOException
import java.net.BindException
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.Inet4Address
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.NetworkInterface
import java.net.SocketException
import java.net.SocketTimeoutException
import java.util.concurrent.atomic.AtomicLong

/** Compteurs publics du récepteur (aucune donnée personnelle). */
data class ReceiverStats(
    val datagrams: Long,
    val decoded: Long,
    val rejected: Long,
    val invalid: Long,
    val packetsPerSecond: Double,
    val ps5Address: String?,
    val lastTelemetryAgeMs: Long?,
)

/**
 * Récepteur UDP Gran Turismo 7, identique à `racecontrol/telemetry/receiver.py` :
 * écoute sur 33740, heartbeat « A » vers 33739 toutes les 1,6 s. Sans IP
 * configurée, le heartbeat part en diffusion jusqu'à la découverte d'une PS5,
 * puis cette console seule est acceptée tant que sa télémétrie reste récente.
 */
class Gt7Receiver(
    ps5Ip: String? = null,
    private val listenPort: Int = 33740,
    private val heartbeatPort: Int = 33739,
    private val heartbeatIntervalMs: Long = 1600,
    private val bindAddress: String = "0.0.0.0",
    private val onTelemetry: (Telemetry) -> Unit = {},
    private val onStatus: (String) -> Unit = {},
) {
    val ps5Ip: String? = ps5Ip?.trim()?.takeIf { it.isNotEmpty() }?.also {
        require(isIpv4(it)) { "Adresse IPv4 PS5 invalide" }
    }

    init {
        require(listenPort in 1..65535) { "Port d'écoute invalide" }
        require(heartbeatPort in 1..65535) { "Port heartbeat invalide" }
        require(heartbeatIntervalMs > 0) { "Intervalle heartbeat invalide" }
    }

    private val lock = Any()
    @Volatile private var socket: DatagramSocket? = null
    @Volatile private var running = false
    private var receiver: Thread? = null
    private var heartbeat: Thread? = null
    private var discovered: String? = null
    private var lastTelemetryNanos: Long? = null
    private var staleNotified = false
    private var lastRejectionLog = 0L
    private val datagrams = AtomicLong()
    private val decoded = AtomicLong()
    private val rejected = AtomicLong()
    private val invalid = AtomicLong()
    private val recent = ArrayDeque<Long>()

    val isRunning get() = running

    private fun status(text: String) = runCatching { onStatus(text) }

    fun start() {
        synchronized(lock) {
            if (running) return
            discovered = null
            lastTelemetryNanos = null
            staleNotified = false
            val udp = DatagramSocket(null)
            try {
                udp.reuseAddress = false  // Un seul récepteur par PS5.
                udp.broadcast = true
                udp.soTimeout = 250
                udp.bind(InetSocketAddress(InetAddress.getByName(bindAddress), listenPort))
            } catch (e: SocketException) {
                udp.close()
                if (e is BindException) {
                    throw IOException("Le port UDP $listenPort est déjà utilisé. Ferme l'autre application de télémétrie.", e)
                }
                throw e
            }
            socket = udp
            running = true
            receiver = Thread(::receiveLoop, "gt7-udp-receiver").apply { isDaemon = true; start() }
            heartbeat = Thread(::heartbeatLoop, "gt7-heartbeat").apply { isDaemon = true; start() }
        }
        status("Écoute de la PS5 sur le port $listenPort")
    }

    fun stop() {
        val threads: List<Thread?>
        synchronized(lock) {
            if (!running) return
            running = false
            socket?.close()
            threads = listOf(receiver, heartbeat)
            receiver = null
            heartbeat = null
            socket = null
        }
        for (thread in threads) {
            if (thread != null && thread !== Thread.currentThread()) {
                thread.interrupt()
                thread.join(2000)
            }
        }
        status("Récepteur PS5 arrêté")
    }

    fun stats(): ReceiverStats {
        val now = System.nanoTime()
        synchronized(lock) {
            while (recent.isNotEmpty() && now - recent.first() > 2_000_000_000L) recent.removeFirst()
            return ReceiverStats(datagrams.get(), decoded.get(), rejected.get(), invalid.get(),
                recent.size / 2.0, ps5Ip ?: discovered, lastTelemetryNanos?.let { (now - it) / 1_000_000 })
        }
    }

    /** Source verrouillée : IP configurée, ou console découverte dont la télémétrie a moins de 3 s. */
    private fun activeSource(now: Long): String? {
        if (ps5Ip != null) return ps5Ip
        val last = lastTelemetryNanos ?: return null
        return if (now - last <= STALE_NS) discovered else null
    }

    private fun heartbeatTargets(): List<InetAddress> {
        val source = synchronized(lock) { activeSource(System.nanoTime()) }
        if (source != null) return listOf(InetAddress.getByName(source))
        // Diffusion générale, plus la diffusion de chaque réseau local :
        // certains téléphones ne transmettent pas 255.255.255.255 seul.
        val targets = linkedSetOf<InetAddress>(InetAddress.getByName("255.255.255.255"))
        runCatching {
            for (nif in NetworkInterface.getNetworkInterfaces()) {
                if (!nif.isUp || nif.isLoopback) continue
                for (address in nif.interfaceAddresses) {
                    if (address.address is Inet4Address) address.broadcast?.let { targets.add(it) }
                }
            }
        }
        return targets.toList()
    }

    private fun heartbeatLoop() {
        val payload = byteArrayOf('A'.code.toByte())
        try {
            while (running) {
                val udp = socket ?: break
                for (target in heartbeatTargets()) {
                    try {
                        udp.send(DatagramPacket(payload, payload.size, target, heartbeatPort))
                    } catch (e: IOException) {
                        if (!running) return
                    }
                }
                Thread.sleep(heartbeatIntervalMs)
            }
        } catch (e: InterruptedException) {
            // Arrêt.
        }
    }

    private fun receiveLoop() {
        val buffer = ByteArray(4096)
        while (running) {
            val udp = socket ?: break
            val packet = DatagramPacket(buffer, buffer.size)
            try {
                udp.receive(packet)
            } catch (e: SocketTimeoutException) {
                checkStale()
                continue
            } catch (e: IOException) {
                break
            }
            val sourceIp = packet.address.hostAddress
            val now = System.nanoTime()
            val expected = synchronized(lock) { activeSource(now) }
            if (expected != null && sourceIp != expected) {
                rejected.incrementAndGet()
                if (now - lastRejectionLog >= 30_000_000_000L || lastRejectionLog == 0L) {
                    lastRejectionLog = now
                    status("Paquets ignorés : autre source que la PS5 sélectionnée")
                }
                continue
            }
            datagrams.incrementAndGet()
            val telemetry = try {
                Gt7Packet.decode(packet.data.copyOfRange(packet.offset, packet.offset + packet.length))
            } catch (e: Exception) {
                invalid.incrementAndGet()
                continue
            }
            decoded.incrementAndGet()
            val newDiscovery: Boolean
            synchronized(lock) {
                newDiscovery = ps5Ip == null && discovered != sourceIp
                discovered = sourceIp
                lastTelemetryNanos = System.nanoTime()
                staleNotified = false
                recent.addLast(lastTelemetryNanos!!)
                while (recent.size > 400) recent.removeFirst()
            }
            if (newDiscovery) status("PS5 détectée : $sourceIp")
            runCatching { onTelemetry(telemetry) }
        }
    }

    private fun checkStale() {
        synchronized(lock) {
            val last = lastTelemetryNanos ?: return
            if (System.nanoTime() - last < STALE_NS || staleNotified) return
            staleNotified = true
        }
        status("Aucune donnée PS5 valide depuis plus de 3 secondes")
    }

    companion object {
        const val STALE_NS = 3_000_000_000L

        fun isIpv4(text: String): Boolean {
            val parts = text.split('.')
            return parts.size == 4 && parts.all { p ->
                p.isNotEmpty() && p.length <= 3 && p.all(Char::isDigit) && p.toInt() <= 255 && (p == "0" || !p.startsWith("0"))
            }
        }
    }
}
