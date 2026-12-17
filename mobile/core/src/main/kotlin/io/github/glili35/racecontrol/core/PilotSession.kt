package io.github.glili35.racecontrol.core

import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.net.URI

/** Résultat public d'un test de liaison (jamais l'invitation ni le jeton). */
data class ConnectionCheck(val ok: Boolean, val code: String, val message: String, val latencyMs: Double? = null)

object ConnectionChecks {
    /** Teste l'invitation sans envoyer de donnée PS5. Appel bloquant : hors du fil graphique. */
    fun check(text: String): ConnectionCheck {
        val invitation = try { Invitation.parse(text) } catch (e: InvitationException) {
            return ConnectionCheck(false, "invalid_invitation", "Invitation invalide. Copie une nouvelle invitation depuis le poste ingénieur.")
        }
        return when (invitation) {
            is Invitation.Direct -> checkDirect(invitation)
            is Invitation.Relay -> checkRelay(invitation)
        }
    }

    fun checkDirect(invitation: Invitation.Direct): ConnectionCheck {
        val started = System.nanoTime()
        val client = pinnedClient(invitation, 3000)
        return try {
            val request = Request.Builder()
                .url("https://${DirectLink.hostForUrl(invitation.host)}:${invitation.port}/v1/check/${invitation.car}")
                .post(ByteArray(0).toRequestBody(null))
                .header("Authorization", "Bearer ${invitation.token}")
                .build()
            client.newCall(request).execute().use { response ->
                when (response.code) {
                    204 -> ConnectionCheck(true, "ok", "Connexion au poste ingénieur vérifiée. Aucune donnée PS5 n’a été envoyée.",
                        (System.nanoTime() - started) / 1e6)
                    401, 403 -> ConnectionCheck(false, "unauthorized", "Invitation refusée. Demande une nouvelle invitation au poste ingénieur.")
                    408, 429, 500, 502, 503, 504 -> ConnectionCheck(false, "unreachable",
                        "Le poste ingénieur est momentanément indisponible. Vérifie qu’il est démarré, puis réessaie.")
                    404, 405, 501 -> ConnectionCheck(false, "incompatible_server",
                        "Le poste ingénieur ne prend pas en charge ce test. Mets à jour son logiciel, puis réessaie.")
                    else -> ConnectionCheck(false, "incompatible_server",
                        "Réponse du poste ingénieur incompatible. Vérifie sa version et mets-le à jour.")
                }
            }
        } catch (e: IOException) {
            if (isPinError(e)) ConnectionCheck(false, "certificate_mismatch", "Le certificat du poste ingénieur a changé. Demande une nouvelle invitation.")
            else ConnectionCheck(false, "unreachable", "Poste ingénieur injoignable. Vérifie qu’il est démarré et que ton téléphone est sur un réseau qui l’atteint.")
        } finally {
            client.dispatcher.executorService.shutdown()
            client.connectionPool.evictAll()
        }
    }

    fun checkRelay(invitation: Invitation.Relay): ConnectionCheck {
        val started = System.nanoTime()
        val client = RelayChannel.client(invitation.url)
        var channel: RelayChannel? = null
        return try {
            channel = RelayChannel.open(client, invitation.url)
            RelayChannel.join(channel, invitation)
            ConnectionCheck(true, "ok", "Accès au relais vérifié. Aucune donnée PS5 n’a été envoyée.", (System.nanoTime() - started) / 1e6)
        } catch (e: RelayRefusedException) {
            when (e.code) {
                "slot_busy" -> ConnectionCheck(false, "slot_busy", "Cette voiture utilise déjà le relais. Sa connexion est conservée.")
                "unauthorized", "room_unknown" -> ConnectionCheck(false, "unauthorized", "Invitation relais refusée. Demande une nouvelle invitation.")
                else -> ConnectionCheck(false, "unreachable", "Le relais ne peut pas accepter cette connexion.")
            }
        } catch (e: RelayProtocolException) {
            ConnectionCheck(false, "incompatible_server", "Réponse du relais incompatible. Vérifie sa version.")
        } catch (e: javax.net.ssl.SSLException) {
            ConnectionCheck(false, "certificate_mismatch", "Le certificat du relais n’a pas pu être vérifié.")
        } catch (e: IOException) {
            ConnectionCheck(false, "unreachable", "Relais injoignable. Vérifie son adresse et ta connexion.")
        } finally {
            channel?.close()
            client.dispatcher.executorService.shutdown()
        }
    }

    /** Hôte affichable (sans secret) pour l'interface. */
    fun publicHost(invitation: Invitation): String = when (invitation) {
        is Invitation.Direct -> "${invitation.host}:${invitation.port}"
        is Invitation.Relay -> URI(invitation.url).host ?: "relais"
    }
}

/** État affiché par l'application pilote. */
data class PilotState(
    val car: Int,
    val receiverStatus: String,
    val linkStatus: String,
    val telemetry: Telemetry?,
    val stats: ReceiverStats?,
)

/**
 * Poste pilote complet : capture PS5 + liaison ingénieur (directe ou relais).
 * Les mesures ne sont jamais enregistrées sur le téléphone.
 */
class PilotSession(
    invitationText: String,
    ps5Ip: String? = null,
    listenPort: Int = 33740,
    heartbeatPort: Int = 33739,
    bindAddress: String = "0.0.0.0",
    private val onChange: (PilotState) -> Unit = {},
    private val onNote: (String, Long) -> Unit = { _, _ -> },
) {
    val invitation = Invitation.parse(invitationText)
    @Volatile private var receiverStatus = "Arrêté"
    @Volatile private var linkStatus = "Arrêté"
    @Volatile private var latest: Telemetry? = null

    private val link: EngineerLink = when (val i = invitation) {
        is Invitation.Direct -> DirectLink(i, ::linkChanged, onNote)
        is Invitation.Relay -> RelayLink(i, ::linkChanged, onNote)
    }

    val receiver: Gt7Receiver = Gt7Receiver(ps5Ip, listenPort, heartbeatPort, bindAddress = bindAddress,
        onTelemetry = { t ->
            latest = t
            link.publish(t)
        },
        onStatus = { receiverStatus = it; notifyChange() })

    val car get() = invitation.car

    fun state(): PilotState = PilotState(invitation.car, receiverStatus, linkStatus, latest, if (receiver.isRunning) receiver.stats() else null)

    private fun linkChanged(text: String) {
        linkStatus = text
        notifyChange()
    }

    private fun notifyChange() = runCatching { onChange(state()) }

    fun start() {
        link.start()
        try {
            receiver.start()
        } catch (e: IOException) {
            link.stop()
            throw e
        }
    }

    fun stop() {
        receiver.stop()
        link.stop()
        latest = null
        notifyChange()
    }
}
