// Swift6Lab: Swift 6 language mode (complete strict concurrency). Prints deterministic probes about
// actors, task groups, async sequences, cancellation, continuations, Observation, Combine and typed
// throws, then stays on screen (or exits when launched with -OrchardExitAfterProbes YES).
//
// Every concurrent result is made deterministic before it is printed (sorted, counted or summed).

import SwiftUI

@main
struct Swift6LabApp: App {
    var body: some Scene {
        WindowGroup {
            ContentView()
        }
    }
}

@MainActor
struct ContentView: View {
    @State private var status = "Running probes…"
    @State private var model = ThermostatModel()

    var body: some View {
        VStack(spacing: 16) {
            Text("Swift6Lab").font(.largeTitle).bold()
            Text(status).accessibilityIdentifier("statusLabel")
            Text("Target: \(model.target)°").accessibilityIdentifier("targetLabel")
            Button("Warmer") { model.target += 1 }
                .buttonStyle(.borderedProminent)
                .accessibilityIdentifier("warmerButton")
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
        Probes.begin("Swift6Lab")
        await ConcurrencyProbes.run()
        ObservationProbes.run()
        CombineProbes.run()
        await TypedThrowsProbes.run()
        await SynchronizationProbes.run()
        Probes.done()
        if UserDefaults.standard.bool(forKey: "OrchardExitAfterProbes") {
            exit(0)
        }
        return Probes.count
    }
}
