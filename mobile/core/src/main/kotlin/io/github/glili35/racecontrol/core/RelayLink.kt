package io.github.glili35.racecontrol.core

import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import java.io.IOException
import java.net.Proxy
import java.net.URI
import java.util.UUID
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit

/** Refus explicite du relais (code public, jamais le texte arbitraire du serveur). */
class RelayRefusedException(val code: String) : IOException("Connexion au relais refusée")

/** Réponse du relais non conforme au protocole. */
class RelayProtocolException(message: String) : IOException(message)

internal sealed class RelayEvent {
    data class Text(val text: String) : RelayEvent()
    data class Closed(val error: Throwable?) : RelayEvent()
}

/** Connexion WebSocket sortante vers le relais ; aucune en-tête Origin n'est envoyée. */
internal class RelayChannel private constructor(private val client: OkHttpClient) {
    private val events = LinkedBlockingQueue<RelayEvent>(64)
    @Volatile private var socket: WebSocket? = null

    private val listener = object : WebSocketListener() {
        override fun onMessage(webSocket: WebSocket, text: String) {
            if (text.length > MAX_FRAME || !events.offer(RelayEvent.Text(text))) {
                events.offer(RelayEvent.Closed(RelayProtocolException("Trame relais trop grande")))
                webSocket.cancel()
            }
        }

        override fun onMessage(webSocket: WebSocket, bytes: okio.ByteString) {
            events.offer(RelayEvent.Closed(RelayProtocolException("Trame binaire inattendue")))
            webSocket.cancel()
        }

        override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
            webSocket.close(1000, null)
            events.offer(RelayEvent.Closed(null))
        }

        override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
            events.offer(RelayEvent.Closed(null))
        }

        override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
            events.offer(RelayEvent.Closed(t))
        }
    }

    /** Trame suivante, ou null après [timeoutMs] ; lève une exception si la connexion est fermée. */
    fun receive(timeoutMs: Long): Map<String, Any?>? {
        val event = events.poll(timeoutMs, TimeUnit.MILLISECONDS) ?: return null
        when (event) {
            is RelayEvent.Closed -> {
                events.offer(event)  // Les appels suivants voient aussi la fermeture.
                throw (event.error as? IOException) ?: IOException("Connexion au relais fermée", event.error)
            }
            is RelayEvent.Text -> {
                val frame = try { Json.parseObject(event.text) } catch (e: IllegalArgumentException) {
                    throw RelayProtocolException("Réponse du relais invalide")
                }
                if (frame["op"] == "error") {
                    schema(frame, "error", setOf("code", "message"))
                    val code = frame["code"] as? String
                    if (code !in ERROR_CODES) throw RelayProtocolException("Erreur du relais invalide")
                    throw RelayRefusedException(code!!)
                }
                return frame
            }
        }
    }

    fun send(frame: Map<String, Any?>) {
        val ws = socket ?: throw IOException("Relais non connecté")
        if (ws.queueSize() > MAX_QUEUED_BYTES) {
            ws.cancel()
            throw IOException("Le relais ne reçoit plus les données")
        }
        if (!ws.send(Json.write(frame))) throw IOException("Écriture vers le relais interrompue")
    }

    fun close() {
        socket?.cancel()
        socket = null
    }

    companion object {
        const val MAX_FRAME = 32_768
        const val MAX_QUEUED_BYTES = 16_384L
        const val OPEN_TIMEOUT_MS = 3000L
        val ERROR_CODES = setOf("unauthorized", "room_unknown", "slot_busy", "capacity", "invalid_message")

        fun client(url: String): OkHttpClient {
            val local = URI(url).scheme == "ws"
            val builder = OkHttpClient.Builder()
                .connectTimeout(OPEN_TIMEOUT_MS, TimeUnit.MILLISECONDS)
                .readTimeout(0, TimeUnit.MILLISECONDS)
                .writeTimeout(2000, TimeUnit.MILLISECONDS)
                .pingInterval(10, TimeUnit.SECONDS)
                .retryOnConnectionFailure(false)
            if (local) builder.proxy(Proxy.NO_PROXY)
            return builder.build()
        }

        fun open(client: OkHttpClient, url: String): RelayChannel {
            require(Invitation.validRelayUrl(url)) { "Adresse de relais invalide" }
            val channel = RelayChannel(client)
            // OkHttp n'ajoute pas d'en-tête Origin : le relais n'accepte que ce cas.
            channel.socket = client.newWebSocket(Request.Builder().url(url).build(), channel.listener)
            return channel
        }

        fun schema(frame: Map<String, Any?>, op: String, fields: Set<String>): Map<String, Any?> {
            if (frame.keys != setOf("v", "op") + fields || frame["v"] != 1L || frame["op"] != op) {
                throw RelayProtocolException("Réponse du relais invalide")
            }
            return frame
        }

        private val ID = Regex("[0-9a-f]{32}")

        fun id(value: Any?): String =
            (value as? String)?.takeIf { ID.matches(it) } ?: throw RelayProtocolException("Identifiant relais invalide")

        /** Rejoint l'emplacement pilote ; attend la confirmation (3 s). */
        fun join(channel: RelayChannel, invitation: Invitation.Relay) {
            channel.send(mapOf("v" to 1L, "op" to "join", "room" to invitation.room, "role" to "pilot",
                "car" to invitation.car.toLong(), "token" to invitation.token, "features" to listOf("notes")))
            val deadline = System.currentTimeMillis() + OPEN_TIMEOUT_MS * 2
            var frame: Map<String, Any?>? = null
            while (frame == null) {
                val left = deadline - System.currentTimeMillis()
                if (left <= 0) throw IOException("Le relais ne répond pas")
                frame = channel.receive(left)
            }
            schema(frame, "joined", setOf("room", "role", "car"))
            if (frame["room"] != invitation.room || frame["role"] != "pilot" || frame["car"] != invitation.car.toLong()) {
                throw RelayProtocolException("Le relais a rejoint une autre voiture")
            }
        }
    }
}

/** Pilote via le relais : télémétrie chiffrée de bout en bout, au plus dix envois par seconde. */
class RelayLink(
    private val invitation: Invitation.Relay,
    private val onStatus: (String) -> Unit = {},
    onNote: (String, Long) -> Unit = { _, _ -> },
) : EngineerLink {
    override val car = invitation.car
    private val inbox = NoteInbox(onNote)
    private val client = RelayChannel.client(invitation.url)
    private val samples = LatestSample()
    @Volatile private var stopped = true
    @Volatile private var channel: RelayChannel? = null
    private var worker: Thread? = null
    private var lastStatus: String? = null
    private var session = newSession()
    private var sequence = 0L

    private fun status(text: String) {
        if (text != lastStatus) {
            lastStatus = text
            runCatching { onStatus(text) }
        }
    }

    @Synchronized
    override fun start() {
        if (worker?.isAlive == true) return
        stopped = false
        worker = Thread(::run, "gt7-relay-pilot-$car").apply { isDaemon = true; start() }
    }

    override fun publish(telemetry: Telemetry) {
        if (!stopped) samples.put(telemetry)
    }

    override fun stop() {
        stopped = true
        samples.clear()
        val thread = synchronized(this) { worker }
        channel?.close()
        if (thread != null && thread !== Thread.currentThread()) {
            thread.interrupt()
            thread.join(3000)
        }
        client.dispatcher.cancelAll()
        client.connectionPool.evictAll()
    }

    private fun run() {
        // Nouveau sous-contexte cryptographique pour chaque démarrage.
        session = newSession()
        sequence = 0
        var backoff = 250L
        try {
            while (!stopped) {
                var current: RelayChannel? = null
                try {
                    current = RelayChannel.open(client, invitation.url)
                    channel = current
                    if (stopped) break
                    connected(current)
                    backoff = 250
                } catch (e: RelayRefusedException) {
                    if (e.code == "unauthorized" || e.code == "room_unknown") {
                        status("Invitation relais refusée. Demande une nouvelle invitation à l’ingénieur.")
                        break
                    }
                    status("Emplacement relais indisponible. Nouvelle tentative automatique.")
                } catch (e: IOException) {
                    if (!stopped) status("Relais injoignable : reconnexion automatique.")
                } catch (e: IllegalArgumentException) {
                    if (!stopped) status("Relais injoignable : reconnexion automatique.")
                } finally {
                    channel = null
                    current?.close()
                    samples.clear()
                }
                if (stopped) break
                Thread.sleep(backoff)
                backoff = minOf(backoff * 2, 5000)
            }
        } catch (e: InterruptedException) {
            // Arrêt demandé.
        }
        if (stopped) status("Transmission relais arrêtée.")
    }

    private fun connected(channel: RelayChannel) {
        RelayChannel.join(channel, invitation)
        samples.clear()  // Attendre une nouvelle capture après reconnexion.
        status("Relais connecté : en attente des données PS5 et de l’ingénieur.")
        var challenge: String? = null
        var receivedChallenge = 0L
        var nextSend = 0L
        while (!stopped) {
            val frame = channel.receive(50)
            val now = System.nanoTime()
            if (frame != null) {
                if (frame["op"] == "note") {
                    receiveNote(channel, frame)
                } else {
                    RelayChannel.schema(frame, "challenge", setOf("challenge"))
                    challenge = RelayChannel.id(frame["challenge"])
                    receivedChallenge = now
                }
            }
            if (challenge == null || now - receivedChallenge > CHALLENGE_TTL_NS || now < nextSend) continue
            if (!samples.hasPending()) continue
            val (_, produced, telemetry) = samples.take(0) ?: continue
            val age = ageMs(produced)
            if (age < 0 || age > DirectLink.SAMPLE_TTL_MS) continue
            val payload = TelemetryPayload.build(telemetry, false)
            if (payload == null) {
                status("Mesure PS5 invalide : non transmise au relais.")
                continue
            }
            sequence += 1
            val encrypted = RelayCrypto.encryptSample(invitation, session, sequence, challenge, payload, age)
            if (stopped || ageMs(produced) > DirectLink.SAMPLE_TTL_MS) continue
            channel.send(encrypted)
            nextSend = System.nanoTime() + SEND_INTERVAL_NS
            status("Télémétrie chiffrée transmise au relais.")
        }
    }

    private fun receiveNote(channel: RelayChannel, frame: Map<String, Any?>) {
        val epoch: Any?
        val last: Long
        try {
            val (e, notes) = RelayCrypto.decryptNote(invitation, frame)
            epoch = e
            last = inbox.receive(e, notes)
        } catch (e: Exception) {
            if (e is InterruptedException) throw e
            status("Un message relais illisible a été ignoré.")
            return
        }
        if (last > 0) channel.send(mapOf("v" to 1L, "op" to "ack", "epoch" to epoch, "id" to last))
    }

    companion object {
        const val CHALLENGE_TTL_NS = 2_500_000_000L
        const val SEND_INTERVAL_NS = 100_000_000L

        internal fun newSession() = UUID.randomUUID().toString().replace("-", "")
    }
}
