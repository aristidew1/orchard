// Resources: deterministic screens built from compiled resources — a storyboard, a XIB, an asset catalog
// (app icon, accent color, a named color with a dark variant, a 1x/2x/3x image set), a String Catalog
// with plural variations and a localized InfoPlist.strings.
// Launch with `-OrchardScreen <id>` to show one screen full-screen; without it, a list of all screens.
// Every input is fixed (no clock, no randomness, no network); `-OrchardNoAnimations YES` disables animations.

import SwiftUI
import UIKit

@main
struct ResourcesApp: App {
    init() {
        setvbuf(stdout, nil, _IOLBF, 0)
        if UserDefaults.standard.bool(forKey: "OrchardNoAnimations") {
            UIView.setAnimationsEnabled(false)
        }
        print("ORCHARD-EVENT init")
    }

    var body: some Scene {
        WindowGroup {
            RootView()
        }
    }
}

struct ScreenEntry: Identifiable {
    let id: String
    let title: String
    let view: @MainActor () -> AnyView
}

@MainActor
enum ScreenCatalog {
    static let all: [ScreenEntry] = [
        ScreenEntry(id: "storyboard", title: "Storyboard") { AnyView(StoryboardScreen().ignoresSafeArea()) },
        ScreenEntry(id: "xib", title: "XIB") { AnyView(XibScreen()) },
        ScreenEntry(id: "assets", title: "Asset catalog") { AnyView(AssetsScreen()) },
        ScreenEntry(id: "localization", title: "Localization") { AnyView(LocalizationScreen()) },
    ]

    static func entry(_ id: String) -> ScreenEntry? { all.first { $0.id == id } }
}

struct RootView: View {
    private let requested = UserDefaults.standard.string(forKey: "OrchardScreen")

    var body: some View {
        Group {
            if let id = requested, let entry = ScreenCatalog.entry(id) {
                entry.view()
            } else if let id = requested {
                Text(verbatim: "Unknown screen: \(id)")
            } else {
                NavigationStack {
                    List(ScreenCatalog.all) { e in
                        NavigationLink(e.title) { e.view() }
                    }
                    .navigationTitle(Text(verbatim: "Resources"))
                }
            }
        }
        .onAppear {
            print("ORCHARD-EVENT appear \(requested ?? "catalog")")
        }
    }
}
