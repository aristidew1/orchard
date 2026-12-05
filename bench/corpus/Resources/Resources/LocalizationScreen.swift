// String Catalog (Localizable.xcstrings, en + fr, with plural variations) and InfoPlist.strings.
// The harness launches with the English locale; this screen shows the current-locale strings and, next
// to them, the French ones read deterministically from the app's fr.lproj bundle.

import SwiftUI

struct LocalizationRow: Identifiable {
    let id: String
    let current: String
    let french: String
}

enum LocalizationData {
    static let counts = [0, 1, 2, 5, 1_000_000]
    static let frenchLocale = Locale(identifier: "fr_FR")

    /// The French localization directory of the app as a bundle of its own.
    static var frenchBundle: Bundle? {
        Bundle.main.path(forResource: "fr", ofType: "lproj").flatMap { Bundle(path: $0) }
    }

    static func french(_ key: String, table: String? = nil) -> String {
        frenchBundle?.localizedString(forKey: key, value: "<missing>", table: table) ?? "<no fr.lproj>"
    }

    static func frenchApples(_ n: Int) -> String {
        String(format: french("%lld apples"), locale: frenchLocale, n)
    }

    static var rows: [LocalizationRow] {
        var rows = [
            LocalizationRow(id: "greeting", current: String(localized: "greeting"), french: french("greeting")),
            LocalizationRow(id: "farewell", current: String(localized: "farewell"), french: french("farewell")),
            LocalizationRow(id: "welcome", current: String(localized: "Welcome, \("Ada")!"),
                            french: String(format: french("Welcome, %@!"), locale: frenchLocale, "Ada")),
        ]
        for n in counts {
            rows.append(LocalizationRow(id: "apples-\(n)", current: String(localized: "\(n) apples"), french: frenchApples(n)))
        }
        let currentName = Bundle.main.localizedInfoDictionary?["CFBundleDisplayName"] as? String ?? "<none>"
        rows.append(LocalizationRow(id: "displayName", current: currentName, french: french("CFBundleDisplayName", table: "InfoPlist")))
        // LocalizedStringResource carries a locale of its own.
        let currentResource = LocalizedStringResource("greeting", table: nil, locale: Locale.current, bundle: LocalizedStringResource.BundleDescription.main, comment: nil)
        let frenchResource = LocalizedStringResource("greeting", table: nil, locale: frenchLocale, bundle: LocalizedStringResource.BundleDescription.main, comment: nil)
        rows.append(LocalizationRow(id: "resource", current: String(localized: currentResource), french: String(localized: frenchResource)))
        return rows
    }
}

struct LocalizationScreen: View {
    private let rows = LocalizationData.rows

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("screen.title").font(.largeTitle).bold()
            Text(verbatim: "Localizations: \(Bundle.main.localizations.filter { $0 != "Base" }.sorted().joined(separator: ", ")) · preferred: \(Bundle.main.preferredLocalizations.first ?? "-")")
                .font(.footnote)
                .foregroundStyle(.secondary)
            Grid(alignment: .leading, horizontalSpacing: 12, verticalSpacing: 8) {
                GridRow {
                    Text(verbatim: "key").bold()
                    Text(verbatim: "current").bold()
                    Text(verbatim: "fr").bold()
                }
                Divider()
                ForEach(rows) { row in
                    GridRow {
                        Text(row.id).font(.system(.caption, design: .monospaced))
                        Text(row.current)
                        Text(row.french)
                    }
                }
            }
            .font(.callout)
            Spacer()
        }
        .padding()
    }
}
