// Screens: deterministic screens for rendering-parity screenshots.
// Launch with `-OrchardScreen <id>` to show one screen full-screen; without it, a list of all screens.
// Every input is fixed (no clock, no randomness, no network) and animations are disabled
// with `-OrchardNoAnimations YES`, so Apple's simulator and the Linux backend can be compared pixel by pixel.

import SwiftUI
import UIKit

@main
struct ScreensApp: App {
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
        ScreenEntry(id: "layout", title: "Layout") { AnyView(LayoutScreen()) },
        ScreenEntry(id: "shapes", title: "Shapes") { AnyView(ShapesScreen()) },
        ScreenEntry(id: "typography", title: "Typography") { AnyView(TypographyScreen()) },
        ScreenEntry(id: "controls", title: "Controls") { AnyView(ControlsScreen()) },
        ScreenEntry(id: "list", title: "List") { AnyView(ListScreen()) },
        ScreenEntry(id: "navigation", title: "Navigation") { AnyView(NavigationScreen()) },
        ScreenEntry(id: "tabs", title: "Tabs") { AnyView(TabsScreen()) },
        ScreenEntry(id: "form", title: "Form") { AnyView(FormScreen()) },
        ScreenEntry(id: "materials", title: "Materials") { AnyView(MaterialsScreen()) },
        ScreenEntry(id: "colors", title: "Colors") { AnyView(ColorsScreen()) },
        ScreenEntry(id: "symbols", title: "Symbols") { AnyView(SymbolsScreen()) },
        ScreenEntry(id: "canvas", title: "Canvas") { AnyView(CanvasScreen()) },
        ScreenEntry(id: "alert", title: "Alert") { AnyView(AlertScreen()) },
        ScreenEntry(id: "sheet", title: "Sheet") { AnyView(SheetScreen()) },
        ScreenEntry(id: "uikit-controls", title: "UIKit controls") { AnyView(UIKitControlsScreen().ignoresSafeArea()) },
        ScreenEntry(id: "uikit-table", title: "UIKit table") { AnyView(UIKitTableScreen().ignoresSafeArea()) },
        ScreenEntry(id: "uikit-collection", title: "UIKit collection") { AnyView(UIKitCollectionScreen().ignoresSafeArea()) },
        ScreenEntry(id: "uikit-navigation", title: "UIKit navigation") { AnyView(UIKitNavigationScreen().ignoresSafeArea()) },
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
                Text("Unknown screen: \(id)")
            } else {
                NavigationStack {
                    List(ScreenCatalog.all) { e in
                        NavigationLink(e.title) { e.view() }
                    }
                    .navigationTitle("Screens")
                }
            }
        }
        .onAppear {
            print("ORCHARD-EVENT appear \(requested ?? "catalog")")
        }
    }
}
