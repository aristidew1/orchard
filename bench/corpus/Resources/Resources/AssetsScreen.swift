// Asset catalog: a 1x/2x/3x image set, a named color with a dark-appearance variant, and the global
// accent color (ASSETCATALOG_COMPILER_GLOBAL_ACCENT_COLOR_NAME). Shown in light and dark appearance.

import SwiftUI
import UIKit

struct AssetsScreen: View {
    @Environment(\.colorScheme) private var colorScheme

    var body: some View {
        VStack(spacing: 20) {
            Text(verbatim: "Asset catalog").font(.largeTitle).bold()
            HStack(spacing: 24) {
                Image("Swatch")
                Image("Swatch")
                    .resizable()
                    .interpolation(.none)
                    .frame(width: 96, height: 96)
            }
            RoundedRectangle(cornerRadius: 12)
                .fill(Color("Brand"))
                .frame(width: 260, height: 64)
                .overlay(Text(verbatim: "Brand").font(.headline).foregroundStyle(.white))
            Button(action: {}) { Text(verbatim: "Accent button") }
                .buttonStyle(.borderedProminent)
            Toggle(isOn: .constant(true)) { Text(verbatim: "Accent toggle") }
                .frame(width: 260)
            Text(details)
                .font(.system(.footnote, design: .monospaced))
                .multilineTextAlignment(.center)
        }
        .padding()
    }

    private var details: String {
        let style: UIUserInterfaceStyle = colorScheme == .dark ? .dark : .light
        let traits = UITraitCollection(userInterfaceStyle: style)
        var lines: [String] = []
        if let image = UIImage(named: "Swatch") {
            lines.append("Swatch \(Int(image.size.width))x\(Int(image.size.height)) pt @\(Int(image.scale))x")
        } else {
            lines.append("Swatch missing")
        }
        for name in ["Brand", "AccentColor"] {
            guard let color = UIColor(named: name)?.resolvedColor(with: traits) else {
                lines.append("\(name) missing")
                continue
            }
            var r: CGFloat = 0, g: CGFloat = 0, b: CGFloat = 0, a: CGFloat = 0
            _ = color.getRed(&r, green: &g, blue: &b, alpha: &a)
            lines.append(String(format: "%@ %.3f %.3f %.3f %.2f", name, Double(r), Double(g), Double(b), Double(a)))
        }
        return lines.joined(separator: "\n")
    }
}
