// Shortcuts: an app with App Intents and localized App Shortcuts (en, fr). Prints deterministic probes about what the
// build put in the bundle for them (Metadata.appintents: the extracted metadata and the App Shortcuts training model),
// the compiled string tables and the localized titles, then stays on screen (or exits when launched with
// -OrchardExitAfterProbes YES).

import SwiftUI

@main
struct ShortcutsApp: App {
    var body: some Scene {
        WindowGroup {
            ContentView()
        }
    }
}

@MainActor
struct ContentView: View {
    @State private var status = "Running probes…"

    var body: some View {
        VStack(spacing: 16) {
            Text("Shortcuts Lab").font(.largeTitle).bold()
            Text(status).accessibilityIdentifier("statusLabel")
            Text("Say “Start a focus session in Shortcuts Lab”")
                .font(.footnote)
                .multilineTextAlignment(.center)
        }
        .padding()
        .task {
            let n = await ProbeRunner.runAll()
            status = "Done: \(n) probes"
        }
    }
}

@MainActor
enum ProbeRunner {
    static func runAll() async -> Int {
        // Let the first layout pass finish so that the window exists.
        try? await Task.sleep(nanoseconds: 300_000_000)
        Probes.begin("Shortcuts")
        ShortcutsProbes.run()
        Probes.done()
        if UserDefaults.standard.bool(forKey: "OrchardExitAfterProbes") {
            exit(0)
        }
        return Probes.count
    }
}
