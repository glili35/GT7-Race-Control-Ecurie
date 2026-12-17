import RaceControlCore
import SwiftUI

/// Couleurs du poste PC (racecontrol/qtui.py) et de l'appli Android.
enum Palette {
    static func hex(_ v: UInt32) -> Color {
        Color(red: Double(v >> 16 & 0xFF) / 255, green: Double(v >> 8 & 0xFF) / 255, blue: Double(v & 0xFF) / 255)
    }
    static let background = hex(0x0B1220)
    static let panel = hex(0x152233)
    static let raised = hex(0x1C2C41)
    static let border = hex(0x25394E)
    static let text = hex(0xECF3FA)
    static let muted = hex(0x9DB0C5)
    static let accent = hex(0x38BDF8)
    static let primary = hex(0x0E7490)
    static let good = hex(0x34D399)
    static let warning = hex(0xF59E0B)
    static let danger = hex(0xF87171)
    static let stop = hex(0x7F1D1D)
    static let noteBackground = hex(0x5A3A06)
    static let noteText = hex(0xFFF3C4)
    static let noteTime = hex(0xFCD34D)
    static let cars = [hex(0x38BDF8), hex(0xC084FC), hex(0xFBBF24), hex(0x34D399)]
    static func car(_ n: Int?) -> Color { n.flatMap { cars.indices.contains($0 - 1) ? cars[$0 - 1] : nil } ?? accent }
}

struct ContentView: View {
    @EnvironmentObject var model: PilotModel

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                Header(car: model.car)
                if let note = model.note { NoteBanner(note: note, dismiss: model.dismissNote) }
                if let error = model.error { MessageBox(text: error, color: Palette.danger) }
                if model.running { RunningView() } else { SetupView() }
            }
            .padding(16)
            .frame(maxWidth: 760)
            .frame(maxWidth: .infinity)
        }
        .background(Palette.background.ignoresSafeArea())
        .foregroundColor(Palette.text)
    }
}

struct Header: View {
    let car: Int?
    var body: some View {
        HStack {
            VStack(alignment: .leading, spacing: 2) {
                Text("Race Control").font(.system(size: 26, weight: .heavy))
                Text("Poste pilote").foregroundColor(Palette.muted)
            }
            Spacer()
            if let car = car {
                Text("Voiture \(car)")
                    .font(.system(size: 18, weight: .bold))
                    .foregroundColor(Palette.car(car))
                    .padding(.horizontal, 14).padding(.vertical, 6)
                    .background(Palette.car(car).opacity(0.18), in: RoundedRectangle(cornerRadius: 10))
                    .overlay(RoundedRectangle(cornerRadius: 10).stroke(Palette.car(car), lineWidth: 2))
            }
        }
    }
}

struct Card<Content: View>: View {
    @ViewBuilder let content: Content
    var body: some View {
        VStack(alignment: .leading, spacing: 10) { content }
            .padding(16)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Palette.panel, in: RoundedRectangle(cornerRadius: 14))
            .overlay(RoundedRectangle(cornerRadius: 14).stroke(Palette.border, lineWidth: 1))
    }
}

struct MessageBox: View {
    let text: String
    let color: Color
    var body: some View {
        Text(text)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(12)
            .background(color.opacity(0.14), in: RoundedRectangle(cornerRadius: 10))
            .overlay(RoundedRectangle(cornerRadius: 10).stroke(color.opacity(0.6), lineWidth: 1))
    }
}

struct NoteBanner: View {
    let note: EngineerNote
    let dismiss: () -> Void

    var body: some View {
        TimelineView(.periodic(from: .now, by: 1)) { context in
            let age = max(0, Int(context.date.timeIntervalSince(note.receivedAt)))
            let fresh = age < 30
            VStack(alignment: .leading, spacing: 6) {
                HStack {
                    Text("INGÉNIEUR · \(ago(age))").font(.headline).foregroundColor(Palette.noteTime)
                    Spacer()
                    Button("OK", action: dismiss).font(.headline).foregroundColor(Palette.noteText)
                }
                Text(note.text)
                    .font(.system(size: 32, weight: .heavy))
                    .foregroundColor(Palette.noteText)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(16)
            .background(fresh ? Palette.noteBackground : Palette.raised, in: RoundedRectangle(cornerRadius: 14))
            .overlay(RoundedRectangle(cornerRadius: 14).stroke(fresh ? Palette.warning : Palette.border, lineWidth: 2))
            .accessibilityElement(children: .combine)
            .accessibilityAddTraits(.updatesFrequently)
        }
    }

    func ago(_ seconds: Int) -> String {
        seconds < 5 ? "à l’instant" : seconds < 60 ? "il y a \(seconds) s" : "il y a \(seconds / 60) min"
    }
}

struct SetupView: View {
    @EnvironmentObject var model: PilotModel

    var body: some View {
        let parsed = model.invitation
        let valid: Bool = { if case .success = parsed { return true }; return false }()

        Card {
            Text("1. Invitation de l’ingénieur").font(.headline)
            Text("Ton ingénieur copie l’invitation de ta voiture et te l’envoie. Colle-la ici.").foregroundColor(Palette.muted)
            SecureField("Invitation (gt7rc://… ou gt7relay://…)", text: $model.invitationText)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .padding(12)
                .background(Palette.raised, in: RoundedRectangle(cornerRadius: 8))
            HStack {
                Button("Coller", action: model.paste).buttonStyle(.borderedProminent).tint(Palette.primary)
                if !model.invitationText.isEmpty {
                    Button("Effacer") { model.invitationText = "" }.buttonStyle(.bordered)
                }
            }
            switch parsed {
            case .success(let invitation): Text("✓ \(invitation.summary)").foregroundColor(Palette.good)
            case .failure(let error): Text((error as? LocalizedError)?.errorDescription ?? "Invitation invalide").foregroundColor(Palette.danger)
            case nil: EmptyView()
            }
        }

        Card {
            Text("2. PlayStation 5").font(.headline)
            Text("Le téléphone doit être sur le même Wi-Fi que la PS5. Saisis l’adresse IP de la console (PS5 : Paramètres › Réseau › État de la connexion).")
                .foregroundColor(Palette.muted)
            TextField("Adresse IP de la PS5, ex. 192.168.1.30", text: $model.ps5Ip)
                .keyboardType(.decimalPad)
                .padding(12)
                .background(Palette.raised, in: RoundedRectangle(cornerRadius: 8))
            if !model.ipValid {
                Text("Adresse IPv4 attendue, par exemple 192.168.1.30").foregroundColor(Palette.danger).font(.footnote)
            } else if model.ps5Ip.isEmpty {
                Text("Sans adresse, l’appli essaie de trouver la PS5 automatiquement ; iOS peut l’empêcher.")
                    .foregroundColor(Palette.muted).font(.footnote)
            }
        }

        Card {
            Text("3. Transmission").font(.headline)
            Button(model.checking ? "Vérification…" : "Vérifier la liaison avec l’ingénieur", action: model.runCheck)
                .buttonStyle(.bordered)
                .disabled(!valid || model.checking)
            if let check = model.check { MessageBox(text: check.message, color: check.ok ? Palette.good : Palette.danger) }
            Button(action: model.start) {
                Text(model.starting ? "Démarrage…" : "Démarrer la transmission")
                    .font(.system(size: 18, weight: .bold))
                    .frame(maxWidth: .infinity, minHeight: 44)
            }
            .buttonStyle(.borderedProminent)
            .tint(Palette.primary)
            .disabled(!valid || !model.ipValid || model.starting)
            Text("Garde l’appli ouverte pendant la course : l’écran reste allumé. Un seul appareil par PS5. Rien n’est enregistré sur le téléphone.")
                .font(.footnote).foregroundColor(Palette.muted)
        }
    }
}

struct RunningView: View {
    @EnvironmentObject var model: PilotModel

    var body: some View {
        let linkOk = model.linkStatus.hasPrefix("Télémétrie")
        let ps5Ok = model.dashboard != nil
        Card {
            StatusLine(color: ps5Ok ? Palette.good : Palette.warning,
                       text: ps5Ok ? "PS5 reçue\(model.ps5Address.map { " (\($0))" } ?? "") · \(Int(model.packetsPerSecond)) paquets/s"
                                   : (model.receiverStatus.isEmpty ? "En attente de la PS5…" : model.receiverStatus))
            StatusLine(color: linkOk ? Palette.good : Palette.warning,
                       text: model.linkStatus.isEmpty ? "Connexion à l’ingénieur…" : model.linkStatus)
            if !ps5Ok {
                Text(model.broadcastBlocked
                     ? "iOS bloque la recherche automatique : arrête, saisis l’adresse IP de la PS5, puis redémarre."
                     : "Lance une course ou un essai dans GT7. Vérifie que la PS5 et le téléphone sont sur le même Wi-Fi.")
                    .font(.footnote).foregroundColor(Palette.muted)
            }
        }
        if let d = model.dashboard { DashboardView(d: d) }
        Button(action: model.stop) {
            Text("Arrêter la transmission").font(.system(size: 18, weight: .bold)).frame(maxWidth: .infinity, minHeight: 44)
        }
        .buttonStyle(.borderedProminent)
        .tint(Palette.stop)
        Text("Garde l’appli au premier plan : iOS suspend la transmission quand elle passe en arrière-plan.")
            .font(.footnote).foregroundColor(Palette.muted).frame(maxWidth: .infinity)
            .multilineTextAlignment(.center)
    }
}

struct StatusLine: View {
    let color: Color
    let text: String
    var body: some View {
        HStack(spacing: 10) {
            Circle().fill(color).frame(width: 12, height: 12)
            Text(text)
        }
    }
}

struct DashboardView: View {
    let d: Dashboard

    var body: some View {
        Card {
            HStack(spacing: 10) {
                Metric(label: "Vitesse km/h", value: "\(Int(d.speedKmh))", big: true)
                Metric(label: "Rapport", value: d.gear == 0 ? "N" : "\(d.gear)", big: true)
                Metric(label: "Régime tr/min", value: "\(Int(d.rpm))")
            }
            HStack(spacing: 10) {
                Metric(label: "Tour", value: d.totalLaps > 0 ? "\(d.lap)/\(d.totalLaps)" : "\(d.lap)")
                Metric(label: "Position", value: d.position > 0 ? "P\(d.position)" + (d.positionTotal > 0 ? "/\(d.positionTotal)" : "") : "—")
                Metric(label: "Carburant", value: d.fuelPercent.map { "\(Int($0.rounded())) %" } ?? "—")
            }
            HStack(spacing: 10) {
                Metric(label: "Dernier tour", value: lapTime(d.lastLapMs))
                Metric(label: "Meilleur tour", value: lapTime(d.bestLapMs))
            }
            Text("Pneus (°C)").font(.footnote).foregroundColor(Palette.muted)
            HStack(spacing: 10) { Tyre(label: "AVG", t: d.tyres[safe: 0]); Tyre(label: "AVD", t: d.tyres[safe: 1]) }
            HStack(spacing: 10) { Tyre(label: "ARG", t: d.tyres[safe: 2]); Tyre(label: "ARD", t: d.tyres[safe: 3]) }
            if d.paused { Text("Jeu en pause").bold().foregroundColor(Palette.warning) }
        }
    }

    func lapTime(_ ms: Int64) -> String {
        guard ms > 0, ms < 0xFFFF_FFFF else { return "—" }
        return String(format: "%d:%06.3f", Int(ms / 60_000), Double(ms % 60_000) / 1000)  // Comme le poste PC.
    }
}

struct Metric: View {
    let label: String
    let value: String
    var big = false
    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(label).font(.caption).foregroundColor(Palette.muted).lineLimit(1).minimumScaleFactor(0.8)
            Text(value).font(.system(size: big ? 32 : 22, weight: .bold)).lineLimit(1).minimumScaleFactor(0.6)
        }
        .padding(.horizontal, 12).padding(.vertical, 10)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(Palette.raised, in: RoundedRectangle(cornerRadius: 10))
    }
}

struct Tyre: View {
    let label: String
    let t: Float?
    var body: some View {
        let color: Color = t == nil ? Palette.muted : t! < 60 ? Palette.accent : t! <= 100 ? Palette.good : Palette.danger
        HStack {
            Text(label).font(.footnote).foregroundColor(Palette.muted)
            Spacer()
            Text(t.map { "\(Int($0))" } ?? "—").font(.system(size: 20, weight: .bold)).foregroundColor(color)
        }
        .padding(.horizontal, 12).padding(.vertical, 8)
        .background(Palette.raised, in: RoundedRectangle(cornerRadius: 10))
    }
}

extension Array {
    subscript(safe index: Int) -> Element? { indices.contains(index) ? self[index] : nil }
}
