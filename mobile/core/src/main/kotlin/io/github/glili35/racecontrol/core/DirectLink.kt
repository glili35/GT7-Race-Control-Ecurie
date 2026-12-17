package io.github.glili35.racecontrol.core

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.net.Proxy
import java.security.MessageDigest
import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.UUID
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager

/** Liaison vers l'ingénieur : publication non bloquante, au plus 10 envois par seconde. */
interface EngineerLink {
    val car: Int
    fun start()
    fun publish(telemetry: Telemetry)
    fun stop()
}

/** Certificat présenté différent de l'empreinte de l'invitation. */
class PinMismatchException : CertificateException("Certificat ingénieur différent")

/** Confiance = empreinte SHA-256 du certificat, fournie hors bande dans l'invitation. */
class PinnedTrustManager(private val fingerprint: String) : X509TrustManager {
    override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) =
        throw CertificateException("Non utilisé")

    override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
        val leaf = chain?.firstOrNull() ?: throw PinMismatchException()
        val actual = MessageDigest.getInstance("SHA-256").digest(leaf.encoded).joinToString("") { "%02x".format(it) }
        if (!MessageDigest.isEqual(actual.toByteArray(), fingerprint.toByteArray())) throw PinMismatchException()
    }

    override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
}

internal fun pinnedClient(invitation: Invitation.Direct, timeoutMs: Long): OkHttpClient {
    val trust = PinnedTrustManager(invitation.fingerprint)
    val context = SSLContext.getInstance("TLS").apply { init(null, arrayOf(trust), SecureRandom()) }
    return OkHttpClient.Builder()
        .sslSocketFactory(context.socketFactory, trust)
        .hostnameVerifier { _, _ -> true }  // L'empreinte épinglée remplace le nom d'hôte.
        .proxy(Proxy.NO_PROXY)
        .retryOnConnectionFailure(false)
        .connectTimeout(timeoutMs, TimeUnit.MILLISECONDS)
        .readTimeout(timeoutMs, TimeUnit.MILLISECONDS)
        .writeTimeout(timeoutMs, TimeUnit.MILLISECONDS)
        .callTimeout(timeoutMs * 2, TimeUnit.MILLISECONDS)
        .build()
}

internal fun isPinError(error: Throwable): Boolean {
    var cause: Throwable? = error
    while (cause != null) {
        if (cause is PinMismatchException) return true
        cause = cause.cause
    }
    return false
}

/** Mesures récentes seulement : une donnée de plus d'une seconde n'est pas envoyée. */
internal class LatestSample {
    private var sequence = 0L
    private var pending: Triple<Long, Long, Telemetry>? = null

    @Synchronized
    fun put(telemetry: Telemetry) {
        sequence += 1
        pending = Triple(sequence, System.nanoTime(), telemetry)
        (this as Object).notifyAll()
    }

    @Synchronized
    fun take(waitMs: Long): Triple<Long, Long, Telemetry>? {
        if (pending == null && waitMs > 0) (this as Object).wait(waitMs)
        return pending.also { pending = null }
    }

    @Synchronized
    fun clear() {
        pending = null
        (this as Object).notifyAll()
    }

    @Synchronized
    fun hasPending() = pending != null
}

internal fun ageMs(producedNanos: Long) = (System.nanoTime() - producedNanos) / 1_000_000.0

class DirectLink(
    private val invitation: Invitation.Direct,
    private val onStatus: (String) -> Unit = {},
    onNote: (String, Long) -> Unit = { _, _ -> },
) : EngineerLink {
    override val car = invitation.car
    private val inbox = NoteInbox(onNote)
    private val client = pinnedClient(invitation, NETWORK_TIMEOUT_MS)
    private val samples = LatestSample()
    private val session = UUID.randomUUID().toString().replace("-", "")
    @Volatile private var stopped = true
    @Volatile private var legacy = false
    private var worker: Thread? = null
    private var lastStatus: String? = null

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
        worker = Thread(::run, "gt7-pilot-$car").apply { isDaemon = true; start() }
    }

    override fun publish(telemetry: Telemetry) {
        if (!stopped) samples.put(telemetry)
    }

    override fun stop() {
        stopped = true
        samples.clear()
        val thread = synchronized(this) { worker }
        client.dispatcher.cancelAll()
        if (thread != null && thread !== Thread.currentThread()) thread.interrupt()
        thread?.join(NETWORK_TIMEOUT_MS + 1000)
        client.connectionPool.evictAll()
    }

    private fun send(sequence: Long, produced: Long, telemetry: Telemetry): Boolean {
        val payload = TelemetryPayload.build(telemetry, legacy) ?: run {
            status("Mesure PS5 invalide : non transmise")
            return false
        }
        val age = ageMs(produced)
        if (age > SAMPLE_TTL_MS || stopped) return false
        val body = Json.write(mapOf("v" to Invitation.PROTOCOL_VERSION, "session" to session, "sequence" to sequence,
            "age_ms" to maxOf(0.0, age), "telemetry" to payload))
        val request = Request.Builder()
            .url("https://${hostForUrl(invitation.host)}:${invitation.port}/v1/telemetry/$car")
            .post(body.toByteArray(Charsets.UTF_8).toRequestBody(JSON))
            .header("Authorization", "Bearer ${invitation.token}")
            .header("X-GT7RC-Notes", inbox.header())
            .build()
        client.newCall(request).execute().use { response ->
            when (response.code) {
                204 -> return true
                200 -> {
                    receiveNotes(response.body?.source()?.let { source ->
                        source.request(MAX_NOTES_BODY + 1L)
                        source.buffer.readByteArray(minOf(source.buffer.size, MAX_NOTES_BODY + 1L))
                    } ?: ByteArray(0))
                    return true
                }
                401 -> throw SecurityException("Invitation refusée")
                400 -> if (!legacy && payload.keys.any { it !in TelemetryPayload.LEGACY_NAMES }) {
                    // Poste ingénieur 0.10 ou antérieur : seulement les données de base.
                    legacy = true
                    status("Ingénieur en version antérieure : données de base transmises")
                    return false
                }
            }
            throw IOException("Mesure refusée par le poste ingénieur")
        }
    }

    private fun receiveNotes(raw: ByteArray) {
        // Une réponse illisible est ignorée : la télémétrie continue.
        runCatching {
            if (raw.size > MAX_NOTES_BODY) return
            val data = Json.parseObject(String(raw, Charsets.UTF_8))
            if (data.keys != setOf("epoch", "notes")) return
            inbox.receive(data["epoch"], data["notes"])
        }
    }

    private fun run() {
        status("En attente des données PS5")
        try {
            loop()
        } catch (e: InterruptedException) {
            // Arrêt demandé.
        }
        status("Transmission arrêtée")
    }

    private fun loop() {
        var nextSend = 0L
        var backoff = 250L
        while (!stopped) {
            val delay = nextSend - System.currentTimeMillis()
            if (delay > 0) Thread.sleep(delay)  // Puis le plus récent échantillon.
            val sample = samples.take(250) ?: continue
            if (stopped) break
            val (sequence, produced, telemetry) = sample
            if (ageMs(produced) > SAMPLE_TTL_MS) {
                status("En attente de données PS5 récentes")
                continue
            }
            try {
                if (send(sequence, produced, telemetry)) status("Télémétrie transmise à l’ingénieur")
                else status("En attente de données PS5 récentes")
                backoff = 250
                nextSend = System.currentTimeMillis() + SEND_INTERVAL_MS
            } catch (e: SecurityException) {
                status("Invitation refusée : demande une nouvelle invitation")
                nextSend = System.currentTimeMillis() + 2000
            } catch (e: IOException) {
                if (stopped) break
                if (isPinError(e)) {
                    status("Certificat ingénieur différent : renouvelle l’invitation")
                    nextSend = System.currentTimeMillis() + 2000
                } else {
                    status("Ingénieur injoignable : reconnexion automatique")
                    nextSend = System.currentTimeMillis() + backoff
                    backoff = minOf(backoff * 2, 5000)
                }
            }
        }
    }

    companion object {
        const val NETWORK_TIMEOUT_MS = 1500L
        const val SAMPLE_TTL_MS = 1000.0
        const val SEND_INTERVAL_MS = 100L
        const val MAX_NOTES_BODY = 4096
        private val JSON = "application/json".toMediaType()

        fun hostForUrl(host: String) = if (host.contains(':')) "[$host]" else host
    }
}
