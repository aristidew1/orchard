// ProbeKit: prints deterministic API-behaviour probes, then stays on screen
// (or exits when launched with -OrchardExitAfterProbes YES).

import SwiftUI
import UIKit

@main
struct ProbeKitApp: App {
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
    @State private var count = 0
    @State private var status = "Running probes…"

    var body: some View {
        VStack(spacing: 16) {
            Text("ProbeKit").font(.largeTitle).bold()
            Text(status).accessibilityIdentifier("statusLabel")
            Text("Count: \(count)").accessibilityIdentifier("countLabel")
            Button("Tap me") { count += 1 }
                .buttonStyle(.borderedProminent)
                .accessibilityIdentifier("tapButton")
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
        // Let the first layout pass finish so that the window and its safe areas exist.
        try? await Task.sleep(nanoseconds: 500_000_000)
        print("ORCHARD-PROBE-BEGIN {\"app\":\"ProbeKit\",\"schema\":1}")
        FoundationProbes.run()
        GraphicsProbes.run()
        if let window = UIApplication.shared.connectedScenes.compactMap({ $0 as? UIWindowScene }).first?.windows.first {
            UIKitProbes.run(window: window)
        } else {
            Probes.emit("uikit.window.missing", .b(true))
        }
        SwiftUIProbes.run()
        Probes.done()
        if UserDefaults.standard.bool(forKey: "OrchardExitAfterProbes") {
            exit(0)
        }
        return Probes.count
    }
}
