// What the build put in the bundle for App Intents and App Shortcuts, read back at run time:
// - Metadata.appintents: its files, parts of extract.actionsdata (App Intents' metadata), and root.ssu.yaml when the
//   build left the App Shortcuts training model there;
// - <lang>.lproj/nlu.appintents: each language's trained App Shortcuts (<model md5>.version names the model);
// - the compiled string tables (AppShortcuts and InfoPlist, per language);
// - the intent titles and enum cases, localized through LocalizedStringResource.
// The tools' versions (version.json, the metadata's generator) differ from one Xcode to the next: info only.

import AppIntents
import Foundation

@MainActor
enum ShortcutsProbes {
    static let root = Bundle.main.bundleURL.appendingPathComponent("Metadata.appintents")

    static func run() {
        Probes.run("shortcuts.provider.count") { .i(LabShortcuts.appShortcuts.count) }
        Probes.run("shortcuts.metadata.files") { PV.strings(files(under: root)) }

        let data = (try? Data(contentsOf: root.appendingPathComponent("extract.actionsdata")))
            .flatMap { try? JSONSerialization.jsonObject(with: $0) } as? [String: Any]
        Probes.run("shortcuts.actionsdata.autoShortcuts") {
            guard let data else { return .null }
            let list = data["autoShortcuts"] as? [[String: Any]] ?? []
            return PV.strings(list.map { s in
                let phrases = (s["phraseTemplates"] as? [[String: Any]] ?? []).map { key($0) }
                return "\(s["actionIdentifier"] ?? "?") image=\(s["systemImageName"] ?? "?") "
                    + "shortTitle=\(key(s["shortTitle"])) phrases=\(phrases.joined(separator: " | "))"
            })
        }
        Probes.run("shortcuts.actionsdata.actions") {
            guard let data else { return .null }
            let actions = data["actions"] as? [String: [String: Any]] ?? [:]
            return PV.strings(actions.keys.sorted().map { id in
                let a = actions[id] ?? [:]
                let params = (a["parameters"] as? [[String: Any]] ?? []).map { "\($0["name"] ?? "?")" }
                return "\(id) title=\(key(a["title"])) openAppWhenRun=\(a["openAppWhenRun"] ?? "?") "
                    + "parameters=\(params.joined(separator: ","))"
            })
        }
        Probes.run("shortcuts.actionsdata.enums") {
            guard let data else { return .null }
            let enums = data["enums"] as? [[String: Any]] ?? []
            return PV.strings(enums.map { e in
                let cases = (e["cases"] as? [[String: Any]] ?? []).map { c -> String in
                    let rep = c["displayRepresentation"] as? [String: Any]
                    return "\(c["identifier"] ?? "?")=\(key(rep?["title"]))"
                }
                return "\(e["identifier"] ?? "?") \(cases.joined(separator: ","))"
            })
        }
        Probes.run("shortcuts.actionsdata.provider") {
            guard let data else { return .null }
            return .s("\(data["autoShortcutProviderMangledName"] ?? "none")")
        }
        Probes.run("info.appintents.generator") {
            guard let g = data?["generator"] as? [String: Any] else { return .null }
            return .s("\(g["name"] ?? "?") \(g["version"] ?? "?")")
        }
        Probes.run("info.appintents.version") { text(root.appendingPathComponent("version.json")).map { PV.s($0) } ?? .null }
        Probes.run("shortcuts.ssu.yaml") {
            guard let yaml = text(root.appendingPathComponent("root.ssu.yaml")) else { return .null }
            return PV.strings(yaml.components(separatedBy: "\n"))
        }
        Probes.run("info.nlu.size") { size(root.appendingPathComponent("nlu/nlu.lzfse")) }

        for lang in ["en", "fr"] {
            // With localized phrases Xcode trains each language into <lang>.lproj/nlu.appintents: <model md5>.version
            // and nlu.lzfse (whose bytes carry the build's time: its size is info only)
            let nlu = Bundle.main.bundleURL.appendingPathComponent("\(lang).lproj/nlu.appintents")
            Probes.run("shortcuts.nlu.\(lang).files") { PV.strings(files(under: nlu)) }
            Probes.run("info.nlu.\(lang).size") { size(nlu.appendingPathComponent("nlu.lzfse")) }
            for table in ["AppShortcuts", "InfoPlist"] {
                Probes.run("shortcuts.strings.\(table).\(lang)") {
                    guard let url = Bundle.main.url(forResource: table, withExtension: "strings", subdirectory: nil, localization: lang),
                          let dict = NSDictionary(contentsOf: url) as? [String: String] else { return .null }
                    return PV.strings(dict.keys.sorted().map { "\($0) = \(dict[$0] ?? "")" })
                }
            }
            Probes.run("shortcuts.localized.\(lang)") {
                let locale = Locale(identifier: lang)
                var titles = [StartFocusIntent.title, AddNoteIntent.title, OpenSectionIntent.title]
                titles += LabSection.allCases.compactMap { LabSection.caseDisplayRepresentations[$0]?.title }
                return PV.strings(titles.map { r in
                    var r = r
                    r.locale = locale
                    return String(localized: r)
                })
            }
        }
    }

    /// Files under a directory, relative and sorted ("nlu/nlu.lzfse")
    static func files(under dir: URL) -> [String] {
        guard let e = FileManager.default.enumerator(atPath: dir.path) else { return [] }
        var out: [String] = []
        while let rel = e.nextObject() as? String {
            if e.fileAttributes?[.type] as? FileAttributeType == .typeRegular {
                out.append(rel)
            }
        }
        return out.sorted()
    }

    /// A localized string's key in App Intents' metadata ({"key": ..., "alternatives": []})
    static func key(_ v: Any?) -> String {
        (v as? [String: Any])?["key"] as? String ?? "-"
    }

    static func size(_ url: URL) -> PV {
        let attrs = try? FileManager.default.attributesOfItem(atPath: url.path)
        return (attrs?[.size] as? Int).map { PV.i($0) } ?? .null
    }

    static func text(_ url: URL) -> String? {
        (try? Data(contentsOf: url)).flatMap { String(data: $0, encoding: .utf8) }
    }
}
