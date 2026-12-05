// Packages: prints probes from Swift package dependencies (swift-collections and swift-algorithms pinned
// to exact versions, a local package with Swift + C targets and resources), an app-level static library
// and an embedded dynamic framework, then stays on screen (or exits with -OrchardExitAfterProbes YES).

import SwiftUI
import UIKit

@main
struct PackagesApp: App {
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
            Text("Packages").font(.largeTitle).bold()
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
        print("ORCHARD-PROBE-BEGIN {\"app\":\"Packages\",\"schema\":1}")
        PackageProbes.run()
        Probes.done()
        if UserDefaults.standard.bool(forKey: "OrchardExitAfterProbes") {
            exit(0)
        }
        return Probes.count
    }
}
