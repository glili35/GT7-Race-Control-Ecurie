import RaceControlCore
import SwiftUI
import UIKit

struct EngineerNote: Equatable {
    let text: String
    let receivedAt: Date
}

/// Mesures affichées sur le tableau de bord.
struct Dashboard: Equatable {
    var speedKmh: Double
    var gear: Int
    var rpm: Float
    var lap: Int
    var totalLaps: Int
    var position: Int
    var positionTotal: Int
    var fuelPercent: Double?
    var tyres: [Float]
    var lastLapMs: Int64
    var bestLapMs: Int64
    var paused: Bool

    init(_ t: Telemetry) {
        speedKmh = t.speedKmh; gear = t.currentGear; rpm = t.rpm; lap = t.currentLap; totalLaps = t.totalLaps
        position = t.racePosition; positionTotal = t.racePositionTotal; fuelPercent = t.fuelPercent
        tyres = t.tyreTemperatures; lastLapMs = t.lastLapMs; bestLapMs = t.bestLapMs; paused = t.paused
    }
}

/// État partagé entre la session de transmission et l'écran.
@MainActor
final class PilotModel: ObservableObject {
    @Published var invitationText: String { didSet { Keychain.write("invitation", invitationText.trimmingCharacters(in: .whitespacesAndNewlines)) } }
    @Published var ps5Ip: String { didSet { UserDefaults.standard.set(ps5Ip.trimmingCharacters(in: .whitespaces), forKey: "ps5_ip") } }
    @Published private(set) var running = false
    @Published private(set) var starting = false
    @Published private(set) var linkStatus = ""
    @Published private(set) var receiverStatus = ""
    @Published private(set) var ps5Address: String?
    @Published private(set) var packetsPerSecond = 0.0
    @Published private(set) var broadcastBlocked = false
    @Published private(set) var dashboard: Dashboard?
    @Published private(set) var note: EngineerNote?
    @Published var error: String?
    @Published var check: ConnectionCheck?
    @Published private(set) var checking = false
    @Published private(set) var backgrounded = false

    private var session: PilotSession?
    private var timer: Timer?
    private var backgroundTask: UIBackgroundTaskIdentifier = .invalid

    init() {
        invitationText = Keychain.read("invitation")
        ps5Ip = UserDefaults.standard.string(forKey: "ps5_ip") ?? ""
    }

    var invitation: Result<Invitation, Error>? {
        let text = invitationText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return nil }
        do { return .success(try Invitation.parse(text)) } catch { return .failure(error) }
    }

    var ipValid: Bool {
        let ip = ps5Ip.trimmingCharacters(in: .whitespaces)
        return ip.isEmpty || Invitation.isIPv4(ip)
    }

    var car: Int? {
        if case .success(let i) = invitation { return i.car }
        return nil
    }

    func runCheck() {
        let text = invitationText
        checking = true
        check = nil
        Task.detached {
            let result = ConnectionChecks.check(text)
            await MainActor.run { self.check = result; self.checking = false }
        }
    }

    func start() {
        guard !running, !starting else { return }
        error = nil
        starting = true
        let text = invitationText, ip = ps5Ip.trimmingCharacters(in: .whitespaces)
        Task.detached {
            do {
                let session = try PilotSession(invitation: text, ps5Ip: ip.isEmpty ? nil : ip, onNote: { text, at in
                    Task { @MainActor in self.received(text, at) }
                })
                try session.start()
                await MainActor.run { self.started(session) }
            } catch {
                let message = (error as? LocalizedError)?.errorDescription ?? "Impossible de démarrer la transmission."
                await MainActor.run { self.starting = false; self.error = message }
            }
        }
    }

    private func started(_ session: PilotSession) {
        self.session = session
        starting = false
        running = true
        UIApplication.shared.isIdleTimerDisabled = true  // Écran allumé : iOS suspend les applis en arrière-plan.
        timer = Timer.scheduledTimer(withTimeInterval: 0.2, repeats: true) { [weak self] _ in
            Task { @MainActor in self?.refresh() }
        }
        refresh()
    }

    func stop() {
        timer?.invalidate()
        timer = nil
        let current = session
        session = nil
        running = false
        dashboard = nil
        linkStatus = "Transmission arrêtée"
        UIApplication.shared.isIdleTimerDisabled = false
        endBackgroundTask()
        if let current = current { Task.detached { current.stop() } }
    }

    private func refresh() {
        guard let session = session else { return }
        let state = session.state()
        linkStatus = state.linkStatus
        receiverStatus = state.receiverStatus
        ps5Address = state.stats?.ps5Address
        packetsPerSecond = state.stats?.packetsPerSecond ?? 0
        broadcastBlocked = state.stats?.broadcastBlocked ?? false
        let fresh = (state.stats?.lastTelemetryAgeMs ?? Int.max) < 3000
        dashboard = fresh ? state.telemetry.map(Dashboard.init) : nil
    }

    private func received(_ text: String, _ at: Date) {
        note = EngineerNote(text: text, receivedAt: at)
        UINotificationFeedbackGenerator().notificationOccurred(.warning)  // Vibration, sans son.
    }

    func dismissNote() { note = nil }

    func paste() {
        if let text = UIPasteboard.general.string { invitationText = text.trimmingCharacters(in: .whitespacesAndNewlines) }
    }

    /// iOS suspend l'appli peu après son passage en arrière-plan : on demande un
    /// court délai, puis on relance proprement la transmission au retour.
    func scenePhaseChanged(_ phase: ScenePhase) {
        switch phase {
        case .background:
            backgrounded = running
            if running && backgroundTask == .invalid {
                backgroundTask = UIApplication.shared.beginBackgroundTask(withName: "transmission") { [weak self] in
                    Task { @MainActor in self?.endBackgroundTask() }
                }
            }
        case .active:
            endBackgroundTask()
            if backgrounded, running, let current = session {
                backgrounded = false
                // Les sockets ont pu être fermées pendant la suspension.
                session = nil
                timer?.invalidate()
                running = false
                Task.detached {
                    current.stop()
                    await MainActor.run { self.start() }
                }
            }
        default: break
        }
    }

    private func endBackgroundTask() {
        if backgroundTask != .invalid {
            UIApplication.shared.endBackgroundTask(backgroundTask)
            backgroundTask = .invalid
        }
    }
}
