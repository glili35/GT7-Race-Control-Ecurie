import Foundation

/// Refus explicite du relais (code public, jamais le texte arbitraire du serveur).
public struct RelayRefused: Error { public let code: String }
public struct RelayProtocolError: Error {}

/// Connexion WebSocket sortante vers le relais, lue de façon bloquante par un fil de travail.
final class RelayChannel {
    static let maxFrame = 32_768
    static let openTimeout: TimeInterval = 3
    static let errorCodes: Set<String> = ["unauthorized", "room_unknown", "slot_busy", "capacity", "invalid_message"]

    enum Event { case text(String), closed(Error?) }

    private let session: URLSession
    private let task: URLSessionWebSocketTask
    private let condition = NSCondition()
    private var events: [Event] = []
    private var closed = false

    private init(url: URL) {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = Self.openTimeout
        configuration.waitsForConnectivity = false
        if url.scheme == "ws" { configuration.connectionProxyDictionary = [:] }
        session = URLSession(configuration: configuration)
        task = session.webSocketTask(with: URLRequest(url: url))  // Pas d'en-tête Origin : exigé par le relais.
        task.maximumMessageSize = Self.maxFrame
    }

    static func open(_ url: String) throws -> RelayChannel {
        guard Invitation.validRelayURL(url), let u = URL(string: url) else { throw LinkError("Adresse de relais invalide") }
        let channel = RelayChannel(url: u)
        channel.task.resume()
        channel.listen()
        return channel
    }

    private func push(_ event: Event) {
        condition.lock()
        if !closed {
            events.append(event)
            if case .closed = event { closed = true }
        }
        condition.broadcast()
        condition.unlock()
    }

    private func listen() {
        task.receive { [weak self] result in
            guard let self = self else { return }
            switch result {
            case .success(.string(let text)):
                self.push(.text(text))
                self.listen()
            case .success:
                self.push(.closed(RelayProtocolError()))  // Trame binaire inattendue.
                self.task.cancel(with: .unsupportedData, reason: nil)
            case .failure(let error):
                self.push(.closed(error))
            }
        }
    }

    /// Trame suivante, ou nil après le délai ; erreur si la connexion est fermée.
    func receive(timeoutMs: Int) throws -> [String: JSON]? {
        condition.lock()
        if events.isEmpty { _ = condition.wait(until: Date().addingTimeInterval(Double(timeoutMs) / 1000)) }
        guard let event = events.first else { condition.unlock(); return nil }
        if case .text = event { events.removeFirst() }  // Une fermeture reste visible aux appels suivants.
        condition.unlock()
        switch event {
        case .closed(let error): throw error ?? LinkError("Connexion au relais fermée")
        case .text(let text):
            guard let frame = try? JSONCodec.parseObject(text) else { throw RelayProtocolError() }
            if frame["op"]?.stringValue == "error" {
                try Self.schema(frame, op: "error", fields: ["code", "message"])
                guard let code = frame["code"]?.stringValue, Self.errorCodes.contains(code) else { throw RelayProtocolError() }
                throw RelayRefused(code: code)
            }
            return frame
        }
    }

    func send(_ frame: [String: JSON]) throws {
        let text = try JSONCodec.write(.object(frame))
        let done = DispatchSemaphore(value: 0)
        var failure: Error?
        task.send(.string(text)) { error in failure = error; done.signal() }
        if done.wait(timeout: .now() + 2) == .timedOut {
            close()
            throw LinkError("Le relais ne reçoit plus les données")
        }
        if let failure = failure { throw failure }
    }

    func close() {
        task.cancel(with: .goingAway, reason: nil)
        session.invalidateAndCancel()
        push(.closed(nil))
    }

    @discardableResult
    static func schema(_ frame: [String: JSON], op: String, fields: Set<String>) throws -> [String: JSON] {
        guard Set(frame.keys) == fields.union(["v", "op"]), frame["v"]?.intValue == 1, frame["op"]?.stringValue == op else {
            throw RelayProtocolError()
        }
        return frame
    }

    static func id(_ value: JSON?) throws -> String {
        guard let s = value?.stringValue, s.fullMatch("[0-9a-f]{32}") else { throw RelayProtocolError() }
        return s
    }

    /// Rejoint l'emplacement pilote ; attend la confirmation.
    static func join(_ channel: RelayChannel, room: String, car: Int, token: String) throws {
        try channel.send(["v": .int(1), "op": .string("join"), "room": .string(room), "role": .string("pilot"),
                          "car": .int(Int64(car)), "token": .string(token), "features": .array([.string("notes")])])
        let deadline = Date().addingTimeInterval(openTimeout * 2)
        var frame: [String: JSON]?
        while frame == nil {
            let left = deadline.timeIntervalSinceNow
            if left <= 0 { throw LinkError("Le relais ne répond pas") }
            frame = try channel.receive(timeoutMs: Int(left * 1000))
        }
        try schema(frame!, op: "joined", fields: ["room", "role", "car"])
        guard frame!["room"]?.stringValue == room, frame!["role"]?.stringValue == "pilot", frame!["car"]?.intValue == Int64(car) else {
            throw RelayProtocolError()
        }
    }
}

/// Pilote via le relais : télémétrie chiffrée de bout en bout, au plus dix envois par seconde.
public final class RelayLink: EngineerLink {
    static let challengeTTL: TimeInterval = 2.5
    static let sendInterval: TimeInterval = 0.1

    private let invitation: Invitation
    let url: String, room: String, token: String
    public let car: Int
    private let inbox: NoteInbox
    private let status: StatusReporter
    private let samples = LatestSample()
    private let stopFlag = StopFlag()
    private let lock = NSLock()
    private var worker: Thread?
    private var channel: RelayChannel?
    private var session = newSession()
    private var sequence: Int64 = 0

    public init(_ invitation: Invitation, onStatus: @escaping (String) -> Void = { _ in },
                onNote: @escaping (String, Date) -> Void = { _, _ in }) {
        guard case .relay(let url, let room, let car, let token, _) = invitation else { preconditionFailure("Invitation relais attendue") }
        self.invitation = invitation
        self.url = url; self.room = room; self.car = car; self.token = token
        inbox = NoteInbox(onNote: onNote)
        status = StatusReporter(onStatus)
    }

    public func start() {
        lock.lock(); defer { lock.unlock() }
        if let worker = worker, worker.isExecuting { return }
        stopFlag.set(false)
        let thread = Thread { [weak self] in self?.run() }
        thread.name = "gt7-relay-pilot-\(car)"
        worker = thread
        thread.start()
    }

    public func publish(_ telemetry: Telemetry) {
        if !stopFlag.stopped { samples.put(telemetry) }
    }

    public func stop() {
        stopFlag.set(true)
        samples.clear()
        lock.lock(); let thread = worker; let current = channel; lock.unlock()
        current?.close()
        let deadline = Date().addingTimeInterval(3)
        while let t = thread, t.isExecuting, Date() < deadline, t != Thread.current { Thread.sleep(forTimeInterval: 0.02) }
    }

    private func setChannel(_ c: RelayChannel?) { lock.lock(); channel = c; lock.unlock() }

    private func run() {
        session = newSession()  // Nouveau sous-contexte cryptographique à chaque démarrage.
        sequence = 0
        var backoffMs = 250
        loop: while !stopFlag.stopped {
            var current: RelayChannel?
            do {
                current = try RelayChannel.open(url)
                setChannel(current)
                if stopFlag.stopped { current?.close(); break }
                try connected(current!)
                backoffMs = 250
            } catch let refused as RelayRefused {
                if refused.code == "unauthorized" || refused.code == "room_unknown" {
                    status.report("Invitation relais refusée. Demande une nouvelle invitation à l’ingénieur.")
                    current?.close()
                    setChannel(nil)
                    break loop
                }
                status.report("Emplacement relais indisponible. Nouvelle tentative automatique.")
            } catch {
                if !stopFlag.stopped { status.report("Relais injoignable : reconnexion automatique.") }
            }
            current?.close()
            setChannel(nil)
            samples.clear()
            if stopFlag.sleep(ms: backoffMs) { break }
            backoffMs = min(backoffMs * 2, 5000)
        }
        if stopFlag.stopped { status.report("Transmission relais arrêtée.") }
    }

    private func connected(_ channel: RelayChannel) throws {
        try RelayChannel.join(channel, room: room, car: car, token: token)
        samples.clear()  // Attendre une nouvelle capture après reconnexion.
        status.report("Relais connecté : en attente des données PS5 et de l’ingénieur.")
        var challenge: String?
        var receivedChallenge = Date.distantPast
        var nextSend = Date.distantPast
        while !stopFlag.stopped {
            if let frame = try channel.receive(timeoutMs: 50) {
                if frame["op"]?.stringValue == "note" {
                    try receiveNote(channel, frame)
                } else {
                    try RelayChannel.schema(frame, op: "challenge", fields: ["challenge"])
                    challenge = try RelayChannel.id(frame["challenge"])
                    receivedChallenge = Date()
                }
            }
            guard let current = challenge, Date().timeIntervalSince(receivedChallenge) <= Self.challengeTTL,
                  Date() >= nextSend, samples.hasPending, let sample = samples.take(waitMs: 0) else { continue }
            let (_, produced, telemetry) = sample
            let age = ageMs(produced)
            if age < 0 || age > DirectLink.sampleTTLMs { continue }
            guard let payload = TelemetryPayload.build(telemetry) else {
                status.report("Mesure PS5 invalide : non transmise au relais.")
                continue
            }
            sequence += 1
            let frame = try RelayCrypto.encryptSample(invitation, session: session, sequence: sequence, challenge: current,
                                                      telemetry: payload, ageMs: age)
            if stopFlag.stopped || ageMs(produced) > DirectLink.sampleTTLMs { continue }
            try channel.send(frame)
            nextSend = Date().addingTimeInterval(Self.sendInterval)
            status.report("Télémétrie chiffrée transmise au relais.")
        }
    }

    private func receiveNote(_ channel: RelayChannel, _ frame: [String: JSON]) throws {
        let epoch: JSON?
        let last: Int64
        do {
            let (e, notes) = try RelayCrypto.decryptNote(invitation, frame: frame)
            epoch = e
            last = try inbox.receive(epoch: e, notes: notes)
        } catch {
            status.report("Un message relais illisible a été ignoré.")
            return
        }
        if last > 0, let epoch = epoch {
            try channel.send(["v": .int(1), "op": .string("ack"), "epoch": epoch, "id": .int(last)])
        }
    }
}
