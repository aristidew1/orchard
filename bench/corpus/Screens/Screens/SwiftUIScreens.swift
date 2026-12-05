import SwiftUI

/// Fixed date shown by date controls: 2024-02-29 13:45:30 UTC.
let orchardFixedDate = Date(timeIntervalSince1970: 1_709_214_330)

// MARK: Pure geometry (no text, no symbols): the cleanest layout comparison.

struct LayoutScreen: View {
    var body: some View {
        VStack {
            HStack {
                Color.red.frame(width: 60, height: 60)
                Color.green.frame(width: 60, height: 60)
                Spacer()
                Color.blue.frame(width: 60, height: 60)
            }
            HStack(alignment: .top, spacing: 4) {
                Color.orange.frame(width: 40, height: 80)
                Color.purple.frame(width: 40, height: 40)
                Color.teal.frame(width: 40, height: 60)
            }
            .padding()
            .background(Color.gray.opacity(0.2))
            ZStack(alignment: .bottomTrailing) {
                Color.yellow.frame(width: 200, height: 100)
                Color.pink.frame(width: 50, height: 30)
            }
            .border(Color.black, width: 2)
            HStack(spacing: 0) {
                ForEach(0..<8) { i in
                    Color(hue: Double(i) / 8, saturation: 0.8, brightness: 0.9)
                }
            }
            .frame(height: 30)
            Color.indigo
                .frame(maxWidth: .infinity, minHeight: 40, maxHeight: 40)
                .padding(.horizontal, 24)
            Color.mint.frame(width: 120, height: 40).offset(x: 40, y: 0)
            GeometryReader { geo in
                Color.cyan.frame(width: geo.size.width / 2, height: geo.size.height)
            }
            .frame(height: 50)
            Spacer()
            Color.brown.frame(height: 20)
        }
        .background(Color.white)
    }
}

struct ShapesScreen: View {
    var body: some View {
        VStack(spacing: 20) {
            HStack(spacing: 16) {
                Circle().fill(Color.red).frame(width: 70, height: 70)
                Ellipse().fill(Color.green).frame(width: 90, height: 60)
                Capsule().fill(Color.blue).frame(width: 90, height: 40)
            }
            HStack(spacing: 16) {
                RoundedRectangle(cornerRadius: 24, style: .continuous).fill(Color.orange).frame(width: 90, height: 90)
                RoundedRectangle(cornerRadius: 24, style: .circular).fill(Color.orange).frame(width: 90, height: 90)
                Rectangle().stroke(Color.black, lineWidth: 1).frame(width: 90, height: 90)
            }
            HStack(spacing: 16) {
                Circle().stroke(Color.purple, lineWidth: 8).frame(width: 70, height: 70)
                Circle().stroke(Color.black, style: StrokeStyle(lineWidth: 3, dash: [8, 4])).frame(width: 70, height: 70)
                Circle().trim(from: 0, to: 0.7).stroke(Color.teal, style: StrokeStyle(lineWidth: 6, lineCap: .round))
                    .frame(width: 70, height: 70)
            }
            HStack(spacing: 16) {
                Rectangle().fill(LinearGradient(colors: [.red, .yellow, .blue], startPoint: .leading, endPoint: .trailing))
                    .frame(width: 100, height: 70)
                Circle().fill(RadialGradient(colors: [.white, .blue], center: .center, startRadius: 0, endRadius: 40))
                    .frame(width: 80, height: 80)
                Circle().fill(AngularGradient(colors: [.red, .green, .blue, .red], center: .center))
                    .frame(width: 80, height: 80)
            }
            HStack(spacing: 24) {
                RoundedRectangle(cornerRadius: 12).fill(Color.white).frame(width: 80, height: 60)
                    .shadow(color: .black.opacity(0.4), radius: 8, x: 0, y: 4)
                Rectangle().fill(Color.blue).frame(width: 60, height: 60).rotationEffect(.degrees(15))
                Rectangle().fill(Color.red).frame(width: 60, height: 60).opacity(0.5)
                    .overlay(Circle().fill(Color.blue.opacity(0.5)).frame(width: 40, height: 40))
            }
            Spacer()
        }
        .padding(.top, 20)
        .frame(maxWidth: .infinity)
        .background(Color(white: 0.95))
    }
}

struct TypographyScreen: View {
    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text("Large Title").font(.largeTitle)
            Text("Title").font(.title)
            Text("Title 2").font(.title2)
            Text("Title 3").font(.title3)
            Text("Headline").font(.headline)
            Text("Body text").font(.body)
            Text("Callout").font(.callout)
            Text("Subheadline").font(.subheadline)
            Text("Footnote").font(.footnote)
            Text("Caption").font(.caption)
            Text("Caption 2").font(.caption2)
            HStack(spacing: 8) {
                Text("Light").fontWeight(.light)
                Text("Regular")
                Text("Semibold").fontWeight(.semibold)
                Text("Bold").bold()
                Text("Black").fontWeight(.black)
            }
            HStack(spacing: 8) {
                Text("Italic").italic()
                Text("1234567890").monospacedDigit()
                Text("Mono").font(.body.monospaced())
                Text("Rounded").font(.system(.body, design: .rounded))
                Text("Serif").font(.system(.body, design: .serif))
            }
            Text("Kerning 4").kerning(4)
            Text("The quick brown fox jumps over the lazy dog. Pack my box with five dozen liquor jugs. How vexingly quick daft zebras jump!")
                .lineSpacing(6)
            Text("Centered multi-line text that wraps onto a second line.")
                .multilineTextAlignment(.center)
                .frame(maxWidth: .infinity)
            Text("Secondary").foregroundStyle(.secondary)
            Text("Tertiary").foregroundStyle(.tertiary)
            Spacer()
        }
        .padding(.horizontal)
    }
}

struct ControlsScreen: View {
    var body: some View {
        VStack(spacing: 14) {
            HStack {
                Button("Automatic") {}
                Button("Bordered") {}.buttonStyle(.bordered)
                Button("Prominent") {}.buttonStyle(.borderedProminent)
            }
            HStack {
                Button("Borderless") {}.buttonStyle(.borderless)
                Button("Plain") {}.buttonStyle(.plain)
                Button("Destructive", role: .destructive) {}.buttonStyle(.bordered)
            }
            Button("Large Capsule") {}.buttonStyle(.borderedProminent).controlSize(.large).buttonBorderShape(.capsule)
            Toggle("Toggle on", isOn: .constant(true))
            Toggle("Toggle off", isOn: .constant(false))
            Slider(value: .constant(0.3))
            Stepper("Stepper: 3", value: .constant(3))
            Picker("Segmented", selection: .constant(1)) {
                Text("One").tag(0)
                Text("Two").tag(1)
                Text("Three").tag(2)
            }
            .pickerStyle(.segmented)
            ProgressView(value: 0.6)
            Gauge(value: 0.4) { Text("Gauge") }
            Spacer()
        }
        .padding()
    }
}

struct ListScreen: View {
    var body: some View {
        List {
            Section {
                Label("Wi-Fi", systemImage: "wifi")
                HStack {
                    Label("Bluetooth", systemImage: "antenna.radiowaves.left.and.right")
                    Spacer()
                    Text("On").foregroundStyle(.secondary)
                }
                Toggle(isOn: .constant(true)) { Label("Airplane Mode", systemImage: "airplane") }
            } header: {
                Text("Connectivity")
            } footer: {
                Text("A footer explains the section in a smaller, secondary font.")
            }
            Section("Plain rows") {
                Text("First row")
                Text("Second row")
                Text("Third row with a longer title that may wrap onto two lines in the list")
            }
        }
        .listStyle(.insetGrouped)
    }
}

struct NavigationScreen: View {
    var body: some View {
        NavigationStack {
            List {
                ForEach(1..<9) { i in
                    NavigationLink("Message \(i)", value: i)
                }
            }
            .navigationTitle("Inbox")
            .toolbar {
                ToolbarItem(placement: .topBarLeading) { Button("Edit") {} }
                ToolbarItem(placement: .topBarTrailing) {
                    Button { } label: { Image(systemName: "square.and.pencil") }
                }
            }
            .navigationDestination(for: Int.self) { i in Text("Detail \(i)") }
        }
    }
}

struct TabsScreen: View {
    var body: some View {
        TabView {
            Text("Home tab").tabItem { Label("Home", systemImage: "house") }
            Text("Search tab").tabItem { Label("Search", systemImage: "magnifyingglass") }
            Text("Library tab").tabItem { Label("Library", systemImage: "books.vertical") }
            Text("Settings tab").tabItem { Label("Settings", systemImage: "gear") }
        }
    }
}

struct FormScreen: View {
    var body: some View {
        Form {
            Section("Account") {
                TextField("Name", text: .constant(""))
                TextField("Email", text: .constant("someone@example.com"))
                SecureField("Password", text: .constant("secret"))
            }
            Section("Preferences") {
                Toggle("Notifications", isOn: .constant(true))
                Picker("Theme", selection: .constant(1)) {
                    Text("Light").tag(0)
                    Text("Automatic").tag(1)
                    Text("Dark").tag(2)
                }
                Stepper("Volume: 5", value: .constant(5))
                DatePicker("Date", selection: .constant(orchardFixedDate), displayedComponents: .date)
            }
        }
        .environment(\.locale, Locale(identifier: "en_US"))
        .environment(\.timeZone, TimeZone(identifier: "UTC")!)
    }
}

struct MaterialsScreen: View {
    var body: some View {
        ZStack {
            LinearGradient(colors: [.orange, .pink, .purple, .blue], startPoint: .topLeading, endPoint: .bottomTrailing)
            VStack(spacing: 0) {
                HStack {
                    Circle().fill(Color.yellow).frame(width: 120, height: 120)
                    Spacer()
                    Rectangle().fill(Color.green).frame(width: 90, height: 160)
                }
                Spacer()
            }
            .padding(30)
            VStack(spacing: 16) {
                materialCard("Ultra thin", .ultraThinMaterial)
                materialCard("Thin", .thinMaterial)
                materialCard("Regular", .regularMaterial)
                materialCard("Thick", .thickMaterial)
                materialCard("Ultra thick", .ultraThickMaterial)
            }
            .padding(.horizontal, 40)
        }
        .ignoresSafeArea()
    }

    func materialCard(_ title: String, _ material: Material) -> some View {
        Text(title)
            .font(.headline)
            .frame(maxWidth: .infinity, minHeight: 70)
            .background(material, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
    }
}

struct ColorsScreen: View {
    let colors: [(String, Color)] = [
        ("background", Color(uiColor: .systemBackground)), ("secondaryBg", Color(uiColor: .secondarySystemBackground)),
        ("groupedBg", Color(uiColor: .systemGroupedBackground)), ("label", Color(uiColor: .label)),
        ("secondaryLabel", Color(uiColor: .secondaryLabel)), ("separator", Color(uiColor: .separator)),
        ("fill", Color(uiColor: .systemFill)), ("gray", Color(uiColor: .systemGray)),
        ("gray4", Color(uiColor: .systemGray4)), ("gray6", Color(uiColor: .systemGray6)),
        ("red", .red), ("orange", .orange), ("yellow", .yellow), ("green", .green), ("mint", .mint), ("teal", .teal),
        ("cyan", .cyan), ("blue", .blue), ("indigo", .indigo), ("purple", .purple), ("pink", .pink), ("brown", .brown),
        ("accent", .accentColor), ("primary", .primary),
    ]

    var body: some View {
        LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 8), count: 4), spacing: 8) {
            ForEach(colors, id: \.0) { name, color in
                VStack(spacing: 2) {
                    RoundedRectangle(cornerRadius: 8).fill(color).frame(height: 56)
                        .overlay(RoundedRectangle(cornerRadius: 8).stroke(Color.gray.opacity(0.4), lineWidth: 1))
                    Text(name).font(.caption2)
                }
            }
        }
        .padding()
        .frame(maxHeight: .infinity, alignment: .top)
    }
}

struct SymbolsScreen: View {
    let names = ["star.fill", "heart", "gear", "trash", "paperplane.fill", "person.crop.circle", "bell.badge",
                 "cloud.sun.rain.fill", "folder", "magnifyingglass", "square.and.arrow.up", "checkmark.circle.fill",
                 "exclamationmark.triangle.fill", "wifi", "battery.100", "plus.circle"]

    var body: some View {
        VStack(spacing: 24) {
            LazyVGrid(columns: Array(repeating: GridItem(.flexible()), count: 4), spacing: 20) {
                ForEach(names, id: \.self) { n in
                    Image(systemName: n).font(.system(size: 32))
                }
            }
            HStack(spacing: 24) {
                Image(systemName: "cloud.sun.rain.fill").symbolRenderingMode(.multicolor)
                Image(systemName: "cloud.sun.rain.fill").symbolRenderingMode(.hierarchical).foregroundStyle(.blue)
                Image(systemName: "person.crop.circle.badge.plus").symbolRenderingMode(.palette).foregroundStyle(.red, .blue)
                Image(systemName: "wifi").symbolVariant(.circle.fill)
            }
            .font(.system(size: 44))
            HStack(spacing: 20) {
                ForEach([Font.Weight.ultraLight, .regular, .bold, .black], id: \.self) { w in
                    Image(systemName: "star").font(.system(size: 36, weight: w))
                }
            }
            Spacer()
        }
        .padding()
    }
}

struct CanvasScreen: View {
    var body: some View {
        Canvas { ctx, size in
            var path = Path()
            path.move(to: CGPoint(x: 20, y: 40))
            path.addCurve(to: CGPoint(x: size.width - 20, y: 40), control1: CGPoint(x: 120, y: 200), control2: CGPoint(x: 260, y: -100))
            ctx.stroke(path, with: .color(.blue), lineWidth: 4)
            ctx.fill(Path(ellipseIn: CGRect(x: 40, y: 120, width: 120, height: 80)), with: .color(.orange))
            ctx.fill(Path(roundedRect: CGRect(x: 200, y: 120, width: 140, height: 80), cornerRadius: 20), with: .linearGradient(
                Gradient(colors: [.green, .blue]), startPoint: CGPoint(x: 200, y: 120), endPoint: CGPoint(x: 340, y: 200)))
            var wedge = Path()
            wedge.move(to: CGPoint(x: 100, y: 320))
            wedge.addArc(center: CGPoint(x: 100, y: 320), radius: 70, startAngle: .degrees(-30), endAngle: .degrees(210), clockwise: false)
            wedge.closeSubpath()
            ctx.fill(wedge, with: .color(.purple))
            ctx.stroke(Path(CGRect(x: 200, y: 260, width: 140, height: 120)), with: .color(.red), style: StrokeStyle(lineWidth: 2, dash: [6, 3]))
            ctx.draw(Text("Canvas text").font(.title2.bold()), at: CGPoint(x: size.width / 2, y: 440))
            ctx.opacity = 0.5
            ctx.fill(Path(CGRect(x: 60, y: 480, width: 280, height: 60)), with: .color(.teal))
        }
        .background(Color.white)
    }
}

struct AlertScreen: View {
    var body: some View {
        Text("Behind the alert")
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .alert("Delete Item?", isPresented: .constant(true)) {
                Button("Delete", role: .destructive) {}
                Button("Cancel", role: .cancel) {}
            } message: {
                Text("This action cannot be undone.")
            }
    }
}

struct SheetScreen: View {
    var body: some View {
        Text("Behind the sheet")
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .sheet(isPresented: .constant(true)) {
                VStack(spacing: 12) {
                    Text("Sheet title").font(.title2.bold())
                    Text("A medium-detent sheet with a grabber.")
                }
                .presentationDetents([.medium])
                .presentationDragIndicator(.visible)
            }
    }
}
