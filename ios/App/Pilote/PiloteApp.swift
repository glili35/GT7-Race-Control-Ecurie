import SwiftUI

@main
struct PiloteApp: App {
    @StateObject private var model = PilotModel()
    @Environment(\.scenePhase) private var scenePhase

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(model)
                .preferredColorScheme(.dark)
        }
        .onChange(of: scenePhase) { phase in model.scenePhaseChanged(phase) }
    }
}
