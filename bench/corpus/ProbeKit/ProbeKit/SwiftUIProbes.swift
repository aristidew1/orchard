// SwiftUI layout probes: sizes proposed and returned by UIHostingController.sizeThatFits.
// Default spacing, padding, control sizes and text metrics decide whether a layout matches iOS.

import SwiftUI
import UIKit

@MainActor
enum SwiftUIProbes {
    static func measure<V: View>(_ v: V, width: CGFloat = 402) -> PV {
        let host = UIHostingController(rootView: v)
        return PV.size(host.sizeThatFits(in: CGSize(width: width, height: CGFloat.greatestFiniteMagnitude)))
    }

    static func box(_ c: Color) -> some View { c.frame(width: 10, height: 10) }

    static func run() {
        let P = Probes.self
        P.run("swiftui.color.frame") { measure(Color.red.frame(width: 100, height: 50)) }
        P.run("swiftui.hstack.spacing.shapes") { measure(HStack { box(.red); box(.blue) }) }
        P.run("swiftui.vstack.spacing.shapes") { measure(VStack { box(.red); box(.blue) }) }
        P.run("swiftui.hstack.spacing.text") { measure(HStack { Text("A"); Text("B") }.fixedSize()) }
        P.run("swiftui.vstack.spacing.text") { measure(VStack { Text("A"); Text("B") }.fixedSize()) }
        P.run("swiftui.hstack.spacing.textImage") { measure(HStack { Image(systemName: "star"); Text("B") }.fixedSize()) }
        P.run("swiftui.zstack") { measure(ZStack { box(.red); Color.blue.frame(width: 30, height: 5) }) }
        P.run("swiftui.padding.default") { measure(box(.red).padding()) }
        P.run("swiftui.padding.text") { measure(Text("A").padding().fixedSize()) }
        P.run("swiftui.padding.horizontal") { measure(box(.red).padding(.horizontal)) }
        P.run("swiftui.spacer.min") { measure(HStack(spacing: 0) { box(.red); Spacer(); box(.blue) }.fixedSize()) }
        P.run("swiftui.divider") { measure(VStack(spacing: 0) { Divider() }.frame(width: 100)) }
        P.run("swiftui.text.hello") { measure(Text("Hello, World!").fixedSize()) }
        let fonts: [(String, Font)] = [("largeTitle", .largeTitle), ("title", .title), ("title2", .title2), ("title3", .title3),
                                       ("headline", .headline), ("subheadline", .subheadline), ("body", .body),
                                       ("callout", .callout), ("footnote", .footnote), ("caption", .caption), ("caption2", .caption2)]
        for (name, font) in fonts {
            P.run("swiftui.text.font.\(name)") { measure(Text("Xg").font(font).fixedSize()) }
        }
        P.run("swiftui.text.bold") { measure(Text("Hello, World!").bold().fixedSize()) }
        P.run("swiftui.text.monospaced") { measure(Text("0123456789").monospaced().fixedSize()) }
        P.run("swiftui.text.multiline") {
            measure(Text(String(repeating: "lorem ipsum dolor ", count: 12)).frame(width: 300).fixedSize(horizontal: false, vertical: true))
        }
        P.run("swiftui.text.lineLimit") {
            measure(Text(String(repeating: "lorem ipsum dolor ", count: 12)).lineLimit(2).frame(width: 300))
        }
        P.run("swiftui.image.symbol") { measure(Image(systemName: "star").fixedSize()) }
        P.run("swiftui.image.symbol.large") { measure(Image(systemName: "star").imageScale(.large).fixedSize()) }
        P.run("swiftui.image.symbol.title") { measure(Image(systemName: "star").font(.title).fixedSize()) }
        P.run("swiftui.label") { measure(Label("Favorites", systemImage: "star").fixedSize()) }
        P.run("swiftui.button.automatic") { measure(Button("Tap") {}.fixedSize()) }
        P.run("swiftui.button.bordered") { measure(Button("Tap") {}.buttonStyle(.bordered).fixedSize()) }
        P.run("swiftui.button.borderedProminent") { measure(Button("Tap") {}.buttonStyle(.borderedProminent).fixedSize()) }
        P.run("swiftui.button.borderedProminent.large") {
            measure(Button("Continue") {}.buttonStyle(.borderedProminent).controlSize(.large).fixedSize())
        }
        P.run("swiftui.button.capsule") {
            measure(Button("Tap") {}.buttonStyle(.bordered).buttonBorderShape(.capsule).fixedSize())
        }
        P.run("swiftui.toggle") { measure(Toggle("Wi-Fi", isOn: .constant(true))) }
        P.run("swiftui.toggle.hidden") { measure(Toggle("", isOn: .constant(true)).labelsHidden().fixedSize()) }
        P.run("swiftui.textfield") { measure(TextField("Placeholder", text: .constant(""))) }
        P.run("swiftui.textfield.rounded") { measure(TextField("Placeholder", text: .constant("")).textFieldStyle(.roundedBorder)) }
        P.run("swiftui.slider") { measure(Slider(value: .constant(0.5))) }
        P.run("swiftui.stepper") { measure(Stepper("Count", value: .constant(1))) }
        P.run("swiftui.picker.segmented") {
            measure(Picker("P", selection: .constant(0)) { Text("One").tag(0); Text("Two").tag(1) }.pickerStyle(.segmented))
        }
        P.run("swiftui.progress.linear") { measure(ProgressView(value: 0.5)) }
        P.run("swiftui.progress.circular") { measure(ProgressView().fixedSize()) }
        P.run("swiftui.gauge") { measure(Gauge(value: 0.3) { Text("G") }) }
        P.run("swiftui.datepicker.compact") {
            measure(DatePicker("Date", selection: .constant(FoundationProbes.fixed), displayedComponents: .date)
                .environment(\.locale, Locale(identifier: "en_US"))
                .environment(\.timeZone, TimeZone(identifier: "UTC")!))
        }
        P.run("swiftui.list.row") {
            measure(List { Text("Row") }.listStyle(.insetGrouped).frame(height: 200))
        }
        P.run("swiftui.geometry.reader") { measure(GeometryReader { _ in Color.red }) }
        P.run("swiftui.frame.alignment") { measure(box(.red).frame(maxWidth: .infinity, alignment: .leading)) }
        P.run("swiftui.aspectRatio") { measure(Color.red.aspectRatio(2, contentMode: .fit)) }
        P.run("swiftui.environment.defaults") {
            let e = EnvironmentValues()
            return .a([.s(String(describing: e.colorScheme)), .s(String(describing: e.dynamicTypeSize)),
                       .s(String(describing: e.layoutDirection)), .s(String(describing: e.horizontalSizeClass)),
                       .d(Double(e.displayScale)), .s(String(describing: e.sizeCategory))])
        }
    }
}
