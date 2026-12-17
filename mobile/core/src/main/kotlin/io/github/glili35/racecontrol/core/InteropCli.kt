package io.github.glili35.racecontrol.core

import java.io.File

/**
 * Outil de test d'interopérabilité avec le poste ingénieur Python
 * (`scripts/check_mobile_interop.py`). L'invitation est lue dans un fichier,
 * jamais en argument de ligne de commande.
 *
 *   decode <fichier-hex>                 une trame chiffrée hex par ligne → charge utile JSON par ligne
 *   check <fichier-invitation>           test de liaison → JSON
 *   run <fichier-invitation> <ip-ps5> <port-écoute> <port-heartbeat> <secondes>
 */
fun main(args: Array<String>) {
    when (args.firstOrNull()) {
        "decode" -> File(args[1]).readLines().filter { it.isNotBlank() }.forEach { line ->
            val bytes = line.trim().chunked(2).map { it.toInt(16).toByte() }.toByteArray()
            val result = try {
                val t = Gt7Packet.decode(bytes)
                mapOf("ok" to true, "payload" to TelemetryPayload.build(t, false), "legacy" to TelemetryPayload.build(t, true))
            } catch (e: PacketException) {
                mapOf("ok" to false, "error" to (e.message ?: ""))
            }
            println(Json.write(result))
        }
        "check" -> {
            val check = ConnectionChecks.check(File(args[1]).readText())
            println(Json.write(mapOf("ok" to check.ok, "code" to check.code, "message" to check.message)))
        }
        "run" -> {
            val session = PilotSession(File(args[1]).readText(), ps5Ip = args[2], listenPort = args[3].toInt(),
                heartbeatPort = args[4].toInt(), bindAddress = "127.0.0.1",
                onNote = { text, _ -> synchronized(System.out) { println(Json.write(mapOf("event" to "note", "text" to text))); System.out.flush() } })
            var lastLink = ""
            session.start()
            val end = System.currentTimeMillis() + args[5].toLong() * 1000
            while (System.currentTimeMillis() < end) {
                Thread.sleep(100)
                val state = session.state()
                if (state.linkStatus != lastLink) {
                    lastLink = state.linkStatus
                    synchronized(System.out) { println(Json.write(mapOf("event" to "link", "status" to lastLink))); System.out.flush() }
                }
            }
            val stats = session.state().stats
            session.stop()
            println(Json.write(mapOf("event" to "done", "decoded" to (stats?.decoded ?: 0L), "invalid" to (stats?.invalid ?: 0L),
                "rejected" to (stats?.rejected ?: 0L))))
        }
        else -> {
            System.err.println("Usage : decode <fichier> | check <invitation> | run <invitation> <ip> <port> <port-hb> <s>")
            kotlin.system.exitProcess(2)
        }
    }
}
