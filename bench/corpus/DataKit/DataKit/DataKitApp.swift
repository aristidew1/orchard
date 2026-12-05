// DataKit: prints deterministic Core Data and SwiftData probes, then stays on screen
// (or exits when launched with -OrchardExitAfterProbes YES).

import SwiftUI
import UIKit

@main
struct DataKitApp: App {
    init() {
        setvbuf(stdout, nil, _IOLBF, 0)
    }

    var body: some Scene {
        WindowGroup {
            ContentView()
        }
    }
}

struct ContentView: View {
    @State private var status = "Running probes…"

    var body: some View {
        VStack(spacing: 16) {
            Text("DataKit").font(.largeTitle).bold()
            Text(status).accessibilityIdentifier("statusLabel")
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
        try? await Task.sleep(nanoseconds: 300_000_000)
        print("ORCHARD-PROBE-BEGIN {\"app\":\"DataKit\",\"schema\":1}")
        CoreDataProbes.run()
        SwiftDataProbes.run()
        Probes.done()
        if UserDefaults.standard.bool(forKey: "OrchardExitAfterProbes") {
            exit(0)
        }
        return Probes.count
    }
}
