import Foundation

/// Résultat public d'un test de liaison (jamais l'invitation ni le jeton).
public struct ConnectionCheck: Equatable {
    public let ok: Bool
    public let code: String
    public let message: String
}

public enum ConnectionChecks {
    /// Teste l'invitation sans envoyer de donnée PS5. Appel bloquant : hors du fil principal.
    public static func check(_ text: String) -> ConnectionCheck {
        guard let invitation = try? Invitation.parse(text) else {
            return .init(ok: false, code: "invalid_invitation",
                         message: "Invitation invalide. Copie une nouvelle invitation depuis le poste ingénieur.")
        }
        switch invitation {
        case .direct(let host, let port, let car, let token, let fingerprint):
            return checkDirect(host: host, port: port, car: car, token: token, fingerprint: fingerprint)
        case .relay(let url, let room, let car, let token, _):
            return checkRelay(url: url, room: room, car: car, token: token)
        }
    }

    static func checkDirect(host: String, port: Int, car: Int, token: String, fingerprint: String) -> ConnectionCheck {
        do {
            let (code, _) = try PinnedHTTPS.post(host: host, port: port, fingerprint: fingerprint, path: "/v1/check/\(car)",
                                                 headers: [("Authorization", "Bearer \(token)")], body: Data(), timeout: 4)
            switch code {
            case 204: return .init(ok: true, code: "ok", message: "Connexion au poste ingénieur vérifiée. Aucune donnée PS5 n’a été envoyée.")
            case 401, 403: return .init(ok: false, code: "unauthorized", message: "Invitation refusée. Demande une nouvelle invitation au poste ingénieur.")
            case 408, 429, 500, 502, 503, 504:
                return .init(ok: false, code: "unreachable", message: "Le poste ingénieur est momentanément indisponible. Vérifie qu’il est démarré, puis réessaie.")
            case 404, 405, 501:
                return .init(ok: false, code: "incompatible_server", message: "Le poste ingénieur ne prend pas en charge ce test. Mets à jour son logiciel, puis réessaie.")
            default:
                return .init(ok: false, code: "incompatible_server", message: "Réponse du poste ingénieur incompatible. Vérifie sa version et mets-le à jour.")
            }
        } catch is PinMismatchError {
            return .init(ok: false, code: "certificate_mismatch", message: "Le certificat du poste ingénieur a changé. Demande une nouvelle invitation.")
        } catch {
            return .init(ok: false, code: "unreachable",
                         message: "Poste ingénieur injoignable. Vérifie qu’il est démarré et que ton téléphone est sur un réseau qui l’atteint.")
        }
    }

    static func checkRelay(url: String, room: String, car: Int, token: String) -> ConnectionCheck {
        var channel: RelayChannel?
        defer { channel?.close() }
        do {
            channel = try RelayChannel.open(url)
            try RelayChannel.join(channel!, room: room, car: car, token: token)
            return .init(ok: true, code: "ok", message: "Accès au relais vérifié. Aucune donnée PS5 n’a été envoyée.")
        } catch let refused as RelayRefused {
            switch refused.code {
            case "slot_busy": return .init(ok: false, code: "slot_busy", message: "Cette voiture utilise déjà le relais. Sa connexion est conservée.")
            case "unauthorized", "room_unknown": return .init(ok: false, code: "unauthorized", message: "Invitation relais refusée. Demande une nouvelle invitation.")
            default: return .init(ok: false, code: "unreachable", message: "Le relais ne peut pas accepter cette connexion.")
            }
        } catch is RelayProtocolError {
            return .init(ok: false, code: "incompatible_server", message: "Réponse du relais incompatible. Vérifie sa version.")
        } catch {
            return .init(ok: false, code: "unreachable", message: "Relais injoignable. Vérifie son adresse et ta connexion.")
        }
    }
}

/// État affiché par l'application pilote.
public struct PilotState {
    public let car: Int
    public let receiverStatus: String
    public let linkStatus: String
    public let telemetry: Telemetry?
    public let stats: ReceiverStats?
}

/// Poste pilote complet : capture PS5 + liaison ingénieur (directe ou relais).
/// Les mesures ne sont jamais enregistrées sur l'appareil.
public final class PilotSession {
    public let invitation: Invitation
    private let lock = NSLock()
    private var receiverStatus = "Arrêté"
    private var linkStatus = "Arrêté"
    private var latest: Telemetry?
    private var link: EngineerLink!
    private var receiver: Gt7Receiver!
    private let onChange: (PilotState) -> Void

    public init(invitation text: String, ps5Ip: String? = nil, listenPort: Int = 33740, heartbeatPort: Int = 33739,
                bindAddress: String = "0.0.0.0", onChange: @escaping (PilotState) -> Void = { _ in },
                onNote: @escaping (String, Date) -> Void = { _, _ in }) throws {
        invitation = try Invitation.parse(text)
        self.onChange = onChange
        let linkStatusChanged: (String) -> Void = { [weak self] text in self?.update { $0.linkStatus = text } }
        switch invitation {
        case .direct: link = DirectLink(invitation, onStatus: linkStatusChanged, onNote: onNote)
        case .relay: link = RelayLink(invitation, onStatus: linkStatusChanged, onNote: onNote)
        }
        receiver = try Gt7Receiver(ps5Ip: ps5Ip, listenPort: listenPort, heartbeatPort: heartbeatPort, bindAddress: bindAddress,
                                   onTelemetry: { [weak self] t in
                                       guard let self = self else { return }
                                       self.lock.lock(); self.latest = t; self.lock.unlock()
                                       self.link.publish(t)
                                   },
                                   onStatus: { [weak self] text in self?.update { $0.receiverStatus = text } })
    }

    public var car: Int { invitation.car }

    private func update(_ change: (PilotSession) -> Void) {
        lock.lock(); change(self); lock.unlock()
        onChange(state())
    }

    public func state() -> PilotState {
        lock.lock()
        let receiverStatus = receiverStatus, linkStatus = linkStatus, latest = latest
        lock.unlock()
        return PilotState(car: invitation.car, receiverStatus: receiverStatus, linkStatus: linkStatus, telemetry: latest,
                          stats: receiver.isRunning ? receiver.stats() : nil)
    }

    public func start() throws {
        link.start()
        do { try receiver.start() } catch { link.stop(); throw error }
    }

    public func stop() {
        receiver.stop()
        link.stop()
        lock.lock(); latest = nil; lock.unlock()
        onChange(state())
    }
}
