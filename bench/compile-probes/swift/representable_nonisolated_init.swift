// EXPECT(apple): compiles in Swift 5 mode (UIViewRepresentable is @MainActor @preconcurrency in Apple's SDK)
// Constructing a representable from a nonisolated synchronous context.
import SwiftUI
import UIKit

struct ProbeRepresentable: UIViewRepresentable {
    func makeUIView(context: Context) -> UIView { UIView() }
    func updateUIView(_ uiView: UIView, context: Context) {}
}

enum Catalog {
    static let make: () -> AnyView = { AnyView(ProbeRepresentable()) }
}
