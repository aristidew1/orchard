// KotlinKit: a SwiftUI host app linking a Kotlin Multiplatform framework (KotlinKitCore, built by Gradle in the
// "Build KotlinKitCore (Kotlin)" phase). It prints the probes Kotlin computes and the probes of what crosses the
// Objective-C bridge, then stays on screen (or exits with -OrchardExitAfterProbes YES).

import KotlinKitCore
import SwiftUI
import UIKit

@main
struct KotlinKitApp: App {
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
            Text("KotlinKit").font(.largeTitle).bold()
            Text(WorkoutKit().greeting(name: "SwiftUI")).multilineTextAlignment(.center)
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
        try? await Task.sleep(nanoseconds: 500_000_000)
        print("ORCHARD-PROBE-BEGIN {\"app\":\"KotlinKit\",\"schema\":1}")
        KotlinProbes.runKotlin()
        await BridgeProbes.run()
        Probes.done()
        if UserDefaults.standard.bool(forKey: "OrchardExitAfterProbes") {
            exit(0)
        }
        return Probes.count
    }
}
