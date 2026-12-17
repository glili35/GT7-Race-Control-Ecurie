import Foundation

/// Liaison vers l'ingénieur : publication non bloquante, au plus 10 envois par seconde.
public protocol EngineerLink: AnyObject {
    var car: Int { get }
    func start()
    func publish(_ telemetry: Telemetry)
    func stop()
}

/// Mesures récentes seulement : une donnée de plus d'une seconde n'est pas envoyée.
final class LatestSample {
    private let condition = NSCondition()
    private var sequence: Int64 = 0
    private var pending: (Int64, UInt64, Telemetry)?

    func put(_ telemetry: Telemetry) {
        condition.lock()
        sequence += 1
        pending = (sequence, DispatchTime.now().uptimeNanoseconds, telemetry)
        condition.broadcast()
        condition.unlock()
    }

    func take(waitMs: Int) -> (Int64, UInt64, Telemetry)? {
        condition.lock(); defer { condition.unlock() }
        if pending == nil && waitMs > 0 { _ = condition.wait(until: Date().addingTimeInterval(Double(waitMs) / 1000)) }
        let value = pending
        pending = nil
        return value
    }

    func clear() {
        condition.lock()
        pending = nil
        condition.broadcast()
        condition.unlock()
    }

    var hasPending: Bool { condition.lock(); defer { condition.unlock() }; return pending != nil }
}

func ageMs(_ produced: UInt64) -> Double { Double(DispatchTime.now().uptimeNanoseconds &- produced) / 1_000_000 }

func newSession() -> String { UUID().uuidString.replacingOccurrences(of: "-", with: "").lowercased() }

/// Arrêt coopératif d'un fil de travail.
final class StopFlag {
    private let lock = NSLock()
    private var value = true
    var stopped: Bool { lock.lock(); defer { lock.unlock() }; return value }
    func set(_ v: Bool) { lock.lock(); value = v; lock.unlock() }

    /// Attente interrompue dès l'arrêt ; retourne true si l'arrêt est demandé.
    func sleep(ms: Int) -> Bool {
        let end = Date().addingTimeInterval(Double(ms) / 1000)
        while Date() < end {
            if stopped { return true }
            Thread.sleep(forTimeInterval: min(0.05, end.timeIntervalSinceNow))
        }
        return stopped
    }
}

/// Statut affiché, transmis seulement quand il change.
final class StatusReporter {
    private let lock = NSLock()
    private var last: String?
    private let callback: (String) -> Void
    init(_ callback: @escaping (String) -> Void) { self.callback = callback }

    func report(_ text: String) {
        lock.lock()
        let changed = text != last
        last = text
        lock.unlock()
        if changed { callback(text) }
    }
}

/// Connexion directe HTTPS épinglée (comme mobile/core DirectLink.kt et le pilote PC).
public final class DirectLink: EngineerLink {
    public static let networkTimeout: TimeInterval = 1.5
    public static let sampleTTLMs = 1000.0
    public static let sendIntervalMs = 100
    public static let maxNotesBody = 4096

    let host: String, port: Int, token: String, fingerprint: String
    public let car: Int
    private let inbox: NoteInbox
    private let status: StatusReporter
    private let samples = LatestSample()
    private let session = newSession()
    private let stopFlag = StopFlag()
    private let lock = NSLock()
    private var worker: Thread?
    private var legacy = false

    public init(_ invitation: Invitation, onStatus: @escaping (String) -> Void = { _ in },
                onNote: @escaping (String, Date) -> Void = { _, _ in }) {
        guard case .direct(let host, let port, let car, let token, let fingerprint) = invitation else {
            preconditionFailure("Invitation directe attendue")
        }
        self.host = host; self.port = port; self.car = car; self.token = token; self.fingerprint = fingerprint
        inbox = NoteInbox(onNote: onNote)
        status = StatusReporter(onStatus)
    }

    public func start() {
        lock.lock(); defer { lock.unlock() }
        if let worker = worker, worker.isExecuting { return }
        stopFlag.set(false)
        let thread = Thread { [weak self] in self?.run() }
        thread.name = "gt7-pilot-\(car)"
        worker = thread
        thread.start()
    }

    public func publish(_ telemetry: Telemetry) {
        if !stopFlag.stopped { samples.put(telemetry) }
    }

    public func stop() {
        stopFlag.set(true)
        samples.clear()
        lock.lock(); let thread = worker; lock.unlock()
        let deadline = Date().addingTimeInterval(Self.networkTimeout + 1)
        while let t = thread, t.isExecuting, Date() < deadline, t != Thread.current { Thread.sleep(forTimeInterval: 0.02) }
    }

    enum SendResult { case sent, skipped }
    struct Refused: Error {}

    private func send(_ sequence: Int64, _ produced: UInt64, _ telemetry: Telemetry) throws -> SendResult {
        guard let payload = TelemetryPayload.build(telemetry, legacy: legacy) else {
            status.report("Mesure PS5 invalide : non transmise")
            return .skipped
        }
        let age = ageMs(produced)
        if age > Self.sampleTTLMs || stopFlag.stopped { return .skipped }
        let body = try JSONCodec.data(.object(["v": .int(Invitation.protocolVersion), "session": .string(session),
                                               "sequence": .int(sequence), "age_ms": .double(max(0, age)),
                                               "telemetry": .object(payload)]))
        let (code, response) = try PinnedHTTPS.post(
            host: host, port: port, fingerprint: fingerprint, path: "/v1/telemetry/\(car)",
            headers: [("Authorization", "Bearer \(token)"), ("Content-Type", "application/json"),
                      ("X-GT7RC-Notes", inbox.header())],
            body: body, timeout: Self.networkTimeout)
        switch code {
        case 204: return .sent
        case 200:
            receiveNotes(response)
            return .sent
        case 401: throw Refused()
        case 400 where !legacy && payload.keys.contains(where: { !TelemetryPayload.legacyNames.contains($0) }):
            // Poste ingénieur 0.10 ou antérieur : seulement les données de base.
            legacy = true
            status.report("Ingénieur en version antérieure : données de base transmises")
            return .skipped
        default:
            throw LinkError("Mesure refusée par le poste ingénieur")
        }
    }

    private func receiveNotes(_ raw: Data) {
        // Une réponse illisible est ignorée : la télémétrie continue.
        guard raw.count <= Self.maxNotesBody, let data = try? JSONCodec.parse(raw), data.keys == ["epoch", "notes"] else { return }
        _ = try? inbox.receive(epoch: data["epoch"], notes: data["notes"])
    }

    private func run() {
        status.report("En attente des données PS5")
        var nextSend = Date.distantPast
        var backoffMs = 250
        while !stopFlag.stopped {
            let delay = nextSend.timeIntervalSinceNow
            if delay > 0, stopFlag.sleep(ms: Int(delay * 1000)) { break }
            guard let sample = samples.take(waitMs: 250) else { continue }
            let (sequence, produced, telemetry) = sample
            if stopFlag.stopped { break }
            if ageMs(produced) > Self.sampleTTLMs {
                status.report("En attente de données PS5 récentes")
                continue
            }
            do {
                switch try send(sequence, produced, telemetry) {
                case .sent: status.report("Télémétrie transmise à l’ingénieur")
                case .skipped: status.report("En attente de données PS5 récentes")
                }
                backoffMs = 250
                nextSend = Date().addingTimeInterval(Double(Self.sendIntervalMs) / 1000)
            } catch is Refused {
                status.report("Invitation refusée : demande une nouvelle invitation")
                nextSend = Date().addingTimeInterval(2)
            } catch is PinMismatchError {
                status.report("Certificat ingénieur différent : renouvelle l’invitation")
                nextSend = Date().addingTimeInterval(2)
            } catch {
                if stopFlag.stopped { break }
                status.report("Ingénieur injoignable : reconnexion automatique")
                nextSend = Date().addingTimeInterval(Double(backoffMs) / 1000)
                backoffMs = min(backoffMs * 2, 5000)
            }
        }
        status.report("Transmission arrêtée")
    }
}
