// Foundation and Swift standard library behaviour probes.
// Every input is fixed (date, locale, time zone) so that two conforming
// implementations must print exactly the same values.

import Foundation
import CryptoKit
import UIKit

struct ProbeSample: Codable {
    var name: String
    var path: String
    var value: Double
    var big: Double
    var whole: Double
    var date: Date
    var flag: Bool
    var missing: Int?
    var nested: [String: Int]
}

struct ProbePoint: CustomStringConvertible, Equatable {
    var x: Int
    var y: String
    var description: String { "P(\(x), \(y))" }
}

struct ProbePlain { var x: Int; var y: String }
enum ProbeEnum { case alpha, beta(Int) }

final class ProbeKVO: NSObject {
    @objc dynamic var value = 0
}

@MainActor
enum FoundationProbes {
    /// 2024-02-29T13:45:30Z (a leap day, a Thursday).
    static let fixed = Date(timeIntervalSince1970: 1_709_214_330)

    static func tz(_ id: String) -> TimeZone { TimeZone(identifier: id)! }
    static func loc(_ id: String) -> Locale { Locale(identifier: id) }
    static func epoch(_ d: Date?) -> PV { d.map { .d($0.timeIntervalSince1970) } ?? .null }

    static func run() {
        dates()
        numbers()
        strings()
        codable()
        urls()
        decimals()
        stdlib()
        predicates()
        misc()
        errors()
        descriptions()
        system()
    }

    // MARK: Dates, calendars, time zones

    static func dates() {
        let P = Probes.self
        P.run("foundation.dateformatter.posix") {
            let f = DateFormatter()
            f.locale = loc("en_US_POSIX")
            f.timeZone = tz("UTC")
            f.dateFormat = "yyyy-MM-dd'T'HH:mm:ss.SSSZZZZZ EEEE MMM a"
            return .s(f.string(from: fixed))
        }
        P.run("foundation.dateformatter.posix.parse") {
            let f = DateFormatter()
            f.locale = loc("en_US_POSIX")
            f.timeZone = tz("UTC")
            f.dateFormat = "yyyy-MM-dd HH:mm:ss"
            return epoch(f.date(from: "2024-02-29 13:45:30"))
        }
        let styles: [(String, DateFormatter.Style)] = [("full", .full), ("long", .long), ("medium", .medium), ("short", .short)]
        for id in ["en_US", "en_GB", "fr_FR", "de_DE", "ja_JP", "ar_EG", "ru_RU"] {
            for (name, style) in styles {
                P.run("foundation.dateformatter.\(id).\(name)") {
                    let f = DateFormatter()
                    f.locale = loc(id)
                    f.timeZone = tz("America/New_York")
                    f.dateStyle = style
                    f.timeStyle = style
                    return .s(f.string(from: fixed))
                }
            }
        }
        P.run("foundation.dateformatter.template.fr") {
            let f = DateFormatter()
            f.locale = loc("fr_FR")
            f.timeZone = tz("Europe/Paris")
            f.setLocalizedDateFormatFromTemplate("yMMMMdjmm")
            return .a([.s(f.dateFormat), .s(f.string(from: fixed))])
        }
        P.run("foundation.dateformatter.template.en") {
            .s(DateFormatter.dateFormat(fromTemplate: "yMMMdjmm", options: 0, locale: loc("en_US")) ?? "nil")
        }
        P.run("foundation.dateformatter.symbols.fr") {
            let f = DateFormatter()
            f.locale = loc("fr_FR")
            return .a([PV.strings(f.weekdaySymbols), PV.strings(f.shortMonthSymbols), .s(f.amSymbol), .s(f.pmSymbol)])
        }
        P.run("foundation.formatstyle.date.abbreviated") {
            let style = Date.FormatStyle(date: .abbreviated, time: .shortened, locale: loc("en_US"),
                                         calendar: Calendar(identifier: .gregorian), timeZone: tz("UTC"))
            return .s(fixed.formatted(style))
        }
        P.run("foundation.formatstyle.date.complete.fr") {
            let style = Date.FormatStyle(date: .complete, time: .complete, locale: loc("fr_FR"),
                                         calendar: Calendar(identifier: .gregorian), timeZone: tz("Europe/Paris"))
            return .s(fixed.formatted(style))
        }
        P.run("foundation.formatstyle.iso8601") { .s(fixed.formatted(.iso8601)) }
        P.run("foundation.iso8601formatter") {
            let f = ISO8601DateFormatter()
            f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
            let g = ISO8601DateFormatter()
            g.timeZone = tz("Asia/Tokyo")
            return .a([.s(f.string(from: fixed)), .s(g.string(from: fixed)),
                       epoch(ISO8601DateFormatter().date(from: "2024-02-29T13:45:30+01:00"))])
        }
        P.run("foundation.relativeformatter") {
            let f = RelativeDateTimeFormatter()
            f.locale = loc("en_US")
            f.unitsStyle = .full
            let g = RelativeDateTimeFormatter()
            g.locale = loc("fr_FR")
            g.dateTimeStyle = .named
            return .a([.s(f.localizedString(for: fixed.addingTimeInterval(3 * 86400), relativeTo: fixed)),
                       .s(f.localizedString(for: fixed.addingTimeInterval(-90), relativeTo: fixed)),
                       .s(g.localizedString(for: fixed.addingTimeInterval(-86400), relativeTo: fixed))])
        }
        P.run("foundation.dateintervalformatter") {
            let f = DateIntervalFormatter()
            f.locale = loc("en_US")
            f.timeZone = tz("UTC")
            f.dateStyle = .medium
            f.timeStyle = .short
            return .s(f.string(from: fixed, to: fixed.addingTimeInterval(7200)))
        }
        P.run("foundation.datecomponentsformatter") {
            let f = DateComponentsFormatter()
            f.unitsStyle = .full
            f.allowedUnits = [.hour, .minute, .second]
            var c = Calendar(identifier: .gregorian)
            c.locale = loc("en_US")
            f.calendar = c
            let g = DateComponentsFormatter()
            g.unitsStyle = .positional
            g.zeroFormattingBehavior = .pad
            g.allowedUnits = [.hour, .minute, .second]
            return .a([.s(f.string(from: 3725) ?? "nil"), .s(g.string(from: 3725) ?? "nil")])
        }

        var utc = Calendar(identifier: .gregorian)
        utc.timeZone = tz("UTC")
        P.run("foundation.calendar.components") {
            let c = utc.dateComponents([.year, .month, .day, .hour, .minute, .weekday, .weekOfYear,
                                        .yearForWeekOfYear, .weekdayOrdinal, .quarter], from: fixed)
            return .a([c.year, c.month, c.day, c.hour, c.minute, c.weekday, c.weekOfYear,
                       c.yearForWeekOfYear, c.weekdayOrdinal, c.quarter].map { $0.map { .i($0) } ?? .null })
        }
        P.run("foundation.calendar.range.feb") { .i(utc.range(of: .day, in: .month, for: fixed)?.count ?? -1) }
        P.run("foundation.calendar.add.month") {
            let jan31 = utc.date(from: DateComponents(year: 2024, month: 1, day: 31, hour: 12))!
            return .a([epoch(utc.date(byAdding: .month, value: 1, to: jan31)),
                       epoch(utc.date(byAdding: .year, value: 1, to: fixed))])
        }
        P.run("foundation.calendar.nextDate") {
            epoch(utc.nextDate(after: fixed, matching: DateComponents(hour: 9, minute: 0), matchingPolicy: .nextTime))
        }
        P.run("foundation.calendar.startOfDay.paris") {
            var c = Calendar(identifier: .gregorian)
            c.timeZone = tz("Europe/Paris")
            return epoch(c.startOfDay(for: fixed))
        }
        P.run("foundation.calendar.locale.week") {
            var fr = Calendar(identifier: .gregorian)
            fr.locale = loc("fr_FR")
            var us = Calendar(identifier: .gregorian)
            us.locale = loc("en_US")
            return .a([.i(fr.firstWeekday), .i(fr.minimumDaysInFirstWeek), .i(us.firstWeekday), .i(us.minimumDaysInFirstWeek)])
        }
        for (name, ident) in [("islamic", Calendar.Identifier.islamicUmmAlQura), ("hebrew", .hebrew),
                              ("japanese", .japanese), ("buddhist", .buddhist), ("chinese", .chinese), ("persian", .persian)] {
            P.run("foundation.calendar.\(name)") {
                var c = Calendar(identifier: ident)
                c.timeZone = tz("UTC")
                let d = c.dateComponents([.era, .year, .month, .day], from: fixed)
                return .a([d.era.map { .i($0) } ?? .null, d.year.map { .i($0) } ?? .null,
                           d.month.map { .i($0) } ?? .null, d.day.map { .i($0) } ?? .null])
            }
        }
        P.run("foundation.timezone.paris") {
            let p = tz("Europe/Paris")
            let july = Date(timeIntervalSince1970: 1_720_000_000)
            return .a([.i(p.secondsFromGMT(for: fixed)), .i(p.secondsFromGMT(for: july)),
                       .b(p.isDaylightSavingTime(for: july)), epoch(p.nextDaylightSavingTimeTransition(after: fixed)),
                       .s(p.abbreviation(for: fixed) ?? "nil")])
        }
        P.run("foundation.timezone.names") {
            let la = tz("America/Los_Angeles")
            return .a([.s(la.abbreviation(for: fixed) ?? "nil"),
                       .s(la.localizedName(for: .standard, locale: loc("en_US")) ?? "nil"),
                       .s(la.localizedName(for: .shortGeneric, locale: loc("en_US")) ?? "nil"),
                       .s(tz("Europe/Paris").localizedName(for: .generic, locale: loc("fr_FR")) ?? "nil"),
                       .i(tz("Asia/Kolkata").secondsFromGMT(for: fixed)),
                       .i(tz("Australia/Lord_Howe").secondsFromGMT(for: fixed))])
        }
        P.run("foundation.timezone.gmtOffsets") {
            .a([TimeZone(secondsFromGMT: 19800)?.identifier, TimeZone(abbreviation: "EST")?.identifier,
                TimeZone(identifier: "GMT+2")?.identifier].map { $0.map { .s($0) } ?? .null })
        }
        P.run("info.foundation.timezone.knownCount") { .i(TimeZone.knownTimeZoneIdentifiers.count) }
    }

    // MARK: Numbers and units

    static func numbers() {
        let P = Probes.self
        let values: [Double] = [1_234_567.891, -0.5, 0, 0.000123]
        let styles: [(String, NumberFormatter.Style)] = [("decimal", .decimal), ("currency", .currency),
                                                          ("percent", .percent), ("scientific", .scientific),
                                                          ("spellout", .spellOut), ("ordinal", .ordinal)]
        for id in ["en_US", "fr_FR", "de_DE", "de_CH", "ja_JP", "ar_EG", "hi_IN"] {
            for (name, style) in styles {
                P.run("foundation.numberformatter.\(id).\(name)") {
                    let f = NumberFormatter()
                    f.locale = loc(id)
                    f.numberStyle = style
                    return .a(values.map { .s(f.string(from: NSNumber(value: $0)) ?? "nil") })
                }
            }
        }
        P.run("foundation.numberformatter.parse") {
            let f = NumberFormatter()
            f.locale = loc("fr_FR")
            f.numberStyle = .decimal
            return .a([f.number(from: "1 234,5"), f.number(from: "1\u{202F}234,5"), f.number(from: "abc")]
                .map { $0.map { .d($0.doubleValue) } ?? .null })
        }
        P.run("foundation.numberformatter.digits") {
            let f = NumberFormatter()
            f.locale = loc("en_US")
            f.minimumFractionDigits = 2
            f.maximumFractionDigits = 2
            f.roundingMode = .halfEven
            return .a([2.345, 2.355, 2.5, -1.005].map { .s(f.string(from: NSNumber(value: $0)) ?? "nil") })
        }
        P.run("foundation.formatstyle.number") {
            .a([.s(1_234_567.891.formatted(.number.locale(loc("fr_FR")))),
                .s(1_234_567.891.formatted(.number.precision(.fractionLength(1)).locale(loc("en_US")))),
                .s(0.256.formatted(.percent.locale(loc("en_US")))),
                .s(1234.5.formatted(.currency(code: "EUR").locale(loc("de_DE")))),
                .s(1234.5.formatted(.currency(code: "JPY").locale(loc("en_US")))),
                .s(1_500_000.formatted(.number.notation(.compactName).locale(loc("en_US")))),
                .s(42.formatted(.number.locale(loc("ar_EG"))))])
        }
        P.run("foundation.bytecount") {
            .a([.s(ByteCountFormatter.string(fromByteCount: 1_536_000, countStyle: .file)),
                .s(ByteCountFormatter.string(fromByteCount: 1_536_000, countStyle: .memory)),
                .s(Int64(999).formatted(.byteCount(style: .file))),
                .s(Int64(1_000_000_000).formatted(.byteCount(style: .decimal)))])
        }
        P.run("foundation.measurement") {
            let km = Measurement(value: 10, unit: UnitLength.kilometers)
            let f = MeasurementFormatter()
            f.locale = loc("en_US")
            let g = MeasurementFormatter()
            g.locale = loc("fr_FR")
            g.unitOptions = .providedUnit
            let t = Measurement(value: 20, unit: UnitTemperature.celsius)
            return .a([.s(f.string(from: km)), .s(g.string(from: km)), PV.rounded(km.converted(to: .miles).value),
                       .s(f.string(from: t)), .s(f.string(from: UnitSpeed.kilometersPerHour))])
        }
        P.run("foundation.listformatter") {
            let en = ListFormatter()
            en.locale = loc("en_US")
            let fr = ListFormatter()
            fr.locale = loc("fr_FR")
            return .a([.s(en.string(from: ["a", "b", "c"]) ?? "nil"), .s(fr.string(from: ["a", "b", "c"]) ?? "nil"),
                       .s(en.string(from: ["a", "b"]) ?? "nil")])
        }
        P.run("foundation.personname") {
            var c = PersonNameComponents()
            c.givenName = "Ada"
            c.familyName = "Lovelace"
            c.middleName = "King"
            let f = PersonNameComponentsFormatter()
            f.style = .abbreviated
            let g = PersonNameComponentsFormatter()
            g.style = .long
            return .a([.s(f.string(from: c)), .s(g.string(from: c))])
        }
        P.run("foundation.locale.queries") {
            let fr = loc("fr_FR")
            return .a([.s(loc("en_US").localizedString(forLanguageCode: "fr") ?? "nil"),
                       .s(fr.localizedString(forRegionCode: "DE") ?? "nil"),
                       .s(fr.localizedString(forIdentifier: "en_US") ?? "nil"),
                       .s(fr.currencySymbol ?? "nil"), .s(fr.decimalSeparator ?? "nil"),
                       .s(fr.groupingSeparator ?? "nil"), .s(loc("de_CH").groupingSeparator ?? "nil"),
                       .s(loc("en_US").quotationBeginDelimiter ?? "nil"), .s(fr.quotationBeginDelimiter ?? "nil"),
                       .s(loc("ar_EG").numberingSystem.identifier), .s(loc("en_US").measurementSystem.identifier),
                       .s(loc("en_GB").measurementSystem.identifier)])
        }
        P.run("foundation.locale.current") {
            .a([.s(Locale.current.identifier), .s(Locale.preferredLanguages.first ?? "nil"),
                .s(Locale.current.language.languageCode?.identifier ?? "nil"),
                .s(Locale.current.region?.identifier ?? "nil")])
        }
    }

    // MARK: Strings and text

    static func strings() {
        let P = Probes.self
        P.run("swift.string.equivalence") {
            .a([.b("e\u{301}" == "é"), .i("e\u{301}".count), .i("e\u{301}".unicodeScalars.count),
                .b(("e\u{301}" as NSString).isEqual(to: "é"))])
        }
        P.run("swift.string.grapheme") {
            let family = "👨‍👩‍👧‍👦"
            return .a([.i(family.count), .i(family.utf16.count), .i(family.utf8.count), .i("🇫🇷🇩🇪".count),
                       .i((family as NSString).length)])
        }
        P.run("foundation.string.case") {
            .a([.s("İstanbul".lowercased()), .s(("I" as NSString).lowercased(with: loc("tr"))),
                .s("straße".uppercased()), .s("hello wORLD".capitalized), .s("ǆ".capitalized),
                .s("ﬁ".uppercased())])
        }
        P.run("foundation.string.sort.localizedStandard") {
            PV.strings(["file10", "file2", "File1", "file1", "file1.txt"].sorted { $0.localizedStandardCompare($1) == .orderedAscending })
        }
        P.run("foundation.string.sort.fr") {
            PV.strings(["é", "e", "f", "E", "ê", "z", "a"].sorted { $0.compare($1, locale: loc("fr_FR")) == .orderedAscending })
        }
        P.run("foundation.string.sort.sv") {
            PV.strings(["ö", "z", "a", "å", "ä"].sorted { $0.compare($1, locale: loc("sv_SE")) == .orderedAscending })
        }
        P.run("swift.string.sort.binary") { PV.strings(["é", "e", "f", "E", "Z", "a"].sorted()) }
        P.run("foundation.string.folding") {
            .a([.s("Crème Brûlée".folding(options: .diacriticInsensitive, locale: loc("en_US"))),
                .s("Ｆｕｌｌ".folding(options: .widthInsensitive, locale: nil)),
                .s("Привет мир".applyingTransform(.toLatin, reverse: false) ?? "nil"),
                .s("Hello".applyingTransform(.latinToKatakana, reverse: false) ?? "nil")])
        }
        P.run("foundation.string.format") {
            .s(String(format: "%.3f|%5d|%@|%x|%e|%g|%05.1f|%-4s|", 3.14159, 42, "str" as NSString, 255,
                      12345.678, 0.0001, 2.25, ("ab" as NSString).utf8String!))
        }
        P.run("foundation.string.format.locale") {
            .s(String(format: "%.2f %d", locale: loc("fr_FR"), 1234.5, 1_234_567))
        }
        // Grouping rules: minimum grouping digits (CLDR es, pl: no separator in 4-digit numbers) and Indian grouping,
        // through String(format:locale:), NumberFormatter and FormatStyle
        P.run("foundation.grouping.locales") {
            var out: [PV] = []
            for id in ["es_ES", "pl_PL", "en_IN", "pt_PT"] {
                let f = NumberFormatter()
                f.locale = loc(id)
                f.numberStyle = .decimal
                out.append(.a([.s(String(format: "%d %d %d", locale: loc(id), 1234, 12345, 1_234_567)),
                               .s(f.string(from: 1234) ?? "nil"), .s(f.string(from: 12345) ?? "nil"),
                               .s(1234.formatted(.number.locale(loc(id))))]))
            }
            return .a(out)
        }
        P.run("foundation.string.ops") {
            let s = "  Hello, World!\n"
            let h = "Hello"
            return .a([PV.strings("a,b,,c".components(separatedBy: ",")),
                       .s(s.trimmingCharacters(in: .whitespacesAndNewlines)),
                       .i(NSRange(h.range(of: "LL", options: .caseInsensitive)!, in: h).location),
                       .s("one two  three".replacingOccurrences(of: " ", with: "_")),
                       .b("Résumé".localizedCaseInsensitiveContains("resume")),
                       .b("Résumé".localizedStandardContains("resume")),
                       PV.strings("The quick brown fox".split(separator: " ").map(String.init)),
                       .s("abc".padding(toLength: 6, withPad: "-", startingAt: 0))])
        }
        P.run("swift.unicode.properties") {
            let g = Character("😀").unicodeScalars.first!.properties
            let a = Unicode.Scalar("A").properties
            return .a([.s(g.name ?? "nil"), .b(g.isEmoji), .b(a.isUppercase), .s(a.lowercaseMapping),
                       .s(Unicode.Scalar(0x1F6DC)!.properties.name ?? "nil")])
        }
        P.run("foundation.string.encodings") {
            let s = "Grüße €"
            return .a([.i(s.data(using: .isoLatin1).map { $0.count } ?? -1),
                       .i(s.data(using: .windowsCP1252).map { $0.count } ?? -1),
                       .i(s.data(using: .utf16).map { $0.count } ?? -1),
                       .s(String(data: Data([0x47, 0x72, 0xFC]), encoding: .isoLatin1) ?? "nil"),
                       .b(String(data: Data([0xFF, 0xFE, 0xFD]), encoding: .utf8) == nil)])
        }
        P.run("foundation.attributedstring.markdown") {
            let a = try AttributedString(markdown: "Hello **bold** and _italic_ [link](https://example.com) `code`")
            return .a([.s(String(a.characters)), .i(a.runs.count),
                       .s(NSAttributedString(a).string)])
        }
        P.run("foundation.regex.swift") {
            let s = "Order 1234 shipped on 2024-02-29 and 2025-01-01"
            let r = try Regex("(\\d{4})-(\\d{2})-(\\d{2})")
            let ms = s.matches(of: r)
            return .a(ms.map { m in .s(String(m.output[0].substring ?? "")) })
        }
        P.run("foundation.regex.ns") {
            let re = try NSRegularExpression(pattern: "\\b(\\w)(\\w*)\\b")
            let s = "hello big world"
            return .s(re.stringByReplacingMatches(in: s, range: NSRange(location: 0, length: (s as NSString).length),
                                                  withTemplate: "$2$1ay"))
        }
        P.run("foundation.scanner") {
            let sc = Scanner(string: "42 apples 3.5 kg")
            let n = sc.scanInt()
            let w = sc.scanUpToCharacters(from: .decimalDigits)
            let d = sc.scanDouble()
            return .a([n.map { .i($0) } ?? .null, w.map { .s($0) } ?? .null, d.map { .d($0) } ?? .null])
        }
    }

    // MARK: Codable, JSON, property lists

    static func codable() {
        let P = Probes.self
        let sample = ProbeSample(name: "Zoë \"Q\"", path: "a/b", value: 0.1, big: 1e21, whole: 3.0, date: fixed,
                                 flag: true, missing: nil, nested: ["b": 2, "a": 1])
        P.run("foundation.json.encoder.sorted") {
            let e = JSONEncoder()
            e.outputFormatting = [.sortedKeys]
            e.dateEncodingStrategy = .iso8601
            return .s(String(data: try e.encode(sample), encoding: .utf8)!)
        }
        P.run("foundation.json.encoder.pretty") {
            let e = JSONEncoder()
            e.outputFormatting = [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
            return .s(String(data: try e.encode(sample), encoding: .utf8)!)
        }
        P.run("foundation.json.encoder.defaultDate") {
            let e = JSONEncoder()
            e.outputFormatting = [.sortedKeys]
            return .s(String(data: try e.encode(["d": fixed]), encoding: .utf8)!)
        }
        P.run("foundation.json.encoder.doubles") {
            let e = JSONEncoder()
            return .s(String(data: try e.encode([0.1, 1.0 / 3.0, -0.0, 1e-7, 123456789012345680.0, 5e-324]), encoding: .utf8)!)
        }
        P.run("foundation.json.encoder.snake") {
            struct S: Codable { var userName: String; var urlValue: Int }
            let e = JSONEncoder()
            e.keyEncodingStrategy = .convertToSnakeCase
            e.outputFormatting = [.sortedKeys]
            return .s(String(data: try e.encode(S(userName: "u", urlValue: 1)), encoding: .utf8)!)
        }
        P.run("foundation.json.decoder") {
            struct D: Decodable { var a: Double; var b: String; var c: [Int]? }
            let d = try JSONDecoder().decode(D.self, from: Data(#"{"a":1.5e3,"b":"é\/","c":null}"#.utf8))
            return .a([.d(d.a), .s(d.b), .b(d.c == nil)])
        }
        P.run("foundation.json.decoder.error") {
            struct D: Decodable { var a: Int }
            do {
                _ = try JSONDecoder().decode(D.self, from: Data(#"{"a":"x"}"#.utf8))
                return .s("no error")
            } catch let DecodingError.typeMismatch(type, ctx) {
                return .a([.s(String(describing: type)), .s(ctx.codingPath.map { $0.stringValue }.joined(separator: ".")),
                           .s(ctx.debugDescription)])
            }
        }
        P.run("foundation.jsonserialization.write") {
            let obj: [String: Any] = ["b": true, "n": 1, "d": 0.1, "s": "a/b", "u": "é", "z": NSNull(), "arr": [1, 2.5]]
            let data = try JSONSerialization.data(withJSONObject: obj, options: [.sortedKeys])
            return .s(String(data: data, encoding: .utf8)!)
        }
        P.run("foundation.jsonserialization.read.types") {
            let arr = try JSONSerialization.jsonObject(with: Data("[1, 1.0, true, 1e2, 12345678901234567890]".utf8)) as! [Any]
            return .a(arr.map { v in
                guard let n = v as? NSNumber else { return .s("not-number") }
                return .s(String(cString: n.objCType) + ":" + n.stringValue)
            })
        }
        P.run("foundation.plist.xml") {
            struct S: Codable { var a: Int; var b: [Bool]; var c: String; var d: Double }
            let e = PropertyListEncoder()
            e.outputFormat = .xml
            return .s(String(data: try e.encode(S(a: 1, b: [true, false], c: "x<y", d: 2.5)), encoding: .utf8)!)
        }
        P.run("foundation.plist.serialization") {
            let d = try PropertyListSerialization.data(fromPropertyList: ["k": [1, "two", 3.0] as [Any]], format: .xml, options: 0)
            return .s(String(data: d, encoding: .utf8)!)
        }
        P.run("foundation.keyedarchiver") {
            let d = try NSKeyedArchiver.archivedData(withRootObject: ["k": "v"] as NSDictionary, requiringSecureCoding: true)
            let plist = try PropertyListSerialization.propertyList(from: d, format: nil) as! [String: Any]
            let back = try NSKeyedUnarchiver.unarchivedObject(ofClasses: [NSDictionary.self, NSString.self], from: d) as? NSDictionary
            return .a([PV.strings(plist.keys.sorted()), .i(plist["$version"] as? Int ?? -1),
                       .s(plist["$archiver"] as? String ?? "nil"), .s(back?["k"] as? String ?? "nil")])
        }
    }

    // MARK: URLs

    static func urls() {
        let P = Probes.self
        P.run("foundation.url.space") {
            .a([.s(URL(string: "https://example.com/a b")?.absoluteString ?? "nil"),
                .s(URL(string: "https://example.com/a%20b")?.path ?? "nil"),
                .s(URL(string: "https://exa mple.com/")?.absoluteString ?? "nil")])
        }
        P.run("foundation.url.components") {
            let u = URL(string: "https://user:pass@example.com:8443/path/to/file.tar.gz?x=1&y=2#frag")!
            return .a([.s(u.scheme ?? "nil"), .s(u.user ?? "nil"), .s(u.password ?? "nil"), .s(u.host ?? "nil"),
                       .i(u.port ?? -1), .s(u.path), .s(u.pathExtension), .s(u.lastPathComponent),
                       .s(u.query ?? "nil"), .s(u.fragment ?? "nil"),
                       .s(u.deletingLastPathComponent().absoluteString), .s(u.deletingPathExtension().lastPathComponent),
                       PV.strings(u.pathComponents)])
        }
        P.run("foundation.url.ipv6") {
            let u = URL(string: "http://[::1]:8080/p?q=1#f")!
            return .a([.s(u.host ?? "nil"), .i(u.port ?? -1), .s(u.host(percentEncoded: false) ?? "nil")])
        }
        P.run("foundation.urlcomponents.query") {
            let c = URLComponents(string: "https://ex.com/s?q=a+b&r=c%20d&e&f=")!
            return .a((c.queryItems ?? []).map { .a([.s($0.name), $0.value.map { .s($0) } ?? .null]) })
        }
        P.run("foundation.urlcomponents.build") {
            var c = URLComponents()
            c.scheme = "https"
            c.host = "ex.com"
            c.path = "/a b/ü"
            c.queryItems = [URLQueryItem(name: "q", value: "x y&z=1+2"), URLQueryItem(name: "e", value: nil)]
            return .a([.s(c.url?.absoluteString ?? "nil"), .s(c.percentEncodedQuery ?? "nil")])
        }
        P.run("foundation.url.relative") {
            let base = URL(string: "https://ex.com/a/b/")!
            return .a([.s(URL(string: "../c", relativeTo: base)!.absoluteString),
                       .s(URL(string: "//other.org/x", relativeTo: base)!.absoluteString),
                       .s(URL(string: "?q=1", relativeTo: URL(string: "https://ex.com/a/b"))!.absoluteString),
                       .s(URL(string: "../c", relativeTo: base)!.relativeString)])
        }
        P.run("foundation.url.appending") {
            let u = URL(string: "https://ex.com/base")!
            return .a([.s(u.appendingPathComponent("a b").absoluteString),
                       .s(u.appending(path: "a b/c").absoluteString),
                       .s(u.appending(queryItems: [URLQueryItem(name: "k", value: "v w")]).absoluteString),
                       .s(URL(string: "https://ex.com/")!.appendingPathComponent("/x").absoluteString)])
        }
        P.run("foundation.url.file") {
            let u = URL(fileURLWithPath: "/tmp/../tmp/./a b.txt")
            return .a([.s(u.absoluteString), .s(u.standardized.path), .s(u.path(percentEncoded: true)),
                       .b(u.isFileURL), .s(URL(fileURLWithPath: "/a/b", isDirectory: true).absoluteString)])
        }
        P.run("foundation.url.percentEncoding") {
            .a([.s("a b&c=d/é?".addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? "nil"),
                .s("a b&c=d/é?".addingPercentEncoding(withAllowedCharacters: .urlPathAllowed) ?? "nil"),
                .s("a b&c=d/é?".addingPercentEncoding(withAllowedCharacters: .alphanumerics) ?? "nil"),
                .s("%E2%82%AC%zz".removingPercentEncoding ?? "nil")])
        }
        P.run("foundation.url.case") {
            let u = URL(string: "HTTPS://EXAMPLE.COM:443/Path/%7Euser")!
            return .a([.s(u.scheme ?? "nil"), .s(u.host ?? "nil"), .s(u.path), .s(u.absoluteString)])
        }
    }

    // MARK: Decimal

    static func decimals() {
        let P = Probes.self
        P.run("foundation.decimal.arith") {
            let a = Decimal(string: "0.1")! * 3
            let b = Decimal(1) / Decimal(3)
            let c = Decimal(string: "123.456")!
            return .a([.s(a.description), .s(b.description), .s((c as NSDecimalNumber).stringValue),
                       .d((c as NSDecimalNumber).doubleValue), .s(Decimal(string: "1e-5")!.description),
                       .s((Decimal(2).significand).description), .i(Int(Decimal(string: "123.456")!.exponent))])
        }
        P.run("foundation.decimal.rounding") {
            let h = NSDecimalNumberHandler(roundingMode: .plain, scale: 2, raiseOnExactness: false, raiseOnOverflow: false,
                                           raiseOnUnderflow: false, raiseOnDivideByZero: false)
            let b = NSDecimalNumberHandler(roundingMode: .bankers, scale: 1, raiseOnExactness: false, raiseOnOverflow: false,
                                           raiseOnUnderflow: false, raiseOnDivideByZero: false)
            return .a([.s(NSDecimalNumber(string: "1.005").rounding(accordingToBehavior: h).stringValue),
                       .s(NSDecimalNumber(string: "2.25").rounding(accordingToBehavior: b).stringValue),
                       .s(NSDecimalNumber(string: "2.35").rounding(accordingToBehavior: b).stringValue)])
        }
        P.run("foundation.decimal.formatted") {
            .a([.s(Decimal(string: "1234.5")!.formatted(.currency(code: "USD").locale(loc("en_US")))),
                .s(Decimal(string: "0.125")!.formatted(.percent.locale(loc("en_US"))))])
        }
    }

    // MARK: Swift standard library

    static func stdlib() {
        let P = Probes.self
        P.run("swift.double.description") {
            PV.strings([String(0.1 + 0.2), String(Float(1) / 3), String(Double.pi), "\(1e300 * 1e10)",
                        Double("1e-400").map { String($0) } ?? "nil", String(Int64.max), String(Double.greatestFiniteMagnitude),
                        String(Float.leastNonzeroMagnitude), String(-0.0), String(1e16), String(123456.0)])
        }
        P.run("swift.double.rounding") {
            PV.strings([(2.5).rounded().description, (-2.5).rounded(.toNearestOrEven).description,
                        (2.5).rounded(.down).description, String(Int(-7.9)), String(-7 / 2), String(-7 % 3)])
        }
        P.run("swift.math.libm") {
            // split up: one array literal of 14 libm calls is too slow to type-check against Apple's SDK
            let a: [Double] = [sqrt(2.0), sin(1.0), cos(1e10), exp(1.0), log(10.0), pow(2.0, 0.5), atan2(1.0, 2.0)]
            let b: [Double] = [tan(1.5), cbrt(27.0), hypot(3.0, 4.0), lgamma(4.5), erf(0.5), sinh(2.0), fmod(10.0, 3.3)]
            return .a((a + b).map { PV.d($0) })
        }
        P.run("swift.describing") {
            var dumped = ""
            dump(ProbePlain(x: 1, y: "a"), to: &dumped)
            return PV.strings([String(describing: Optional(3)), String(reflecting: "a\n\"b\""),
                               String(describing: ProbePlain(x: 1, y: "a")), String(describing: ProbeEnum.beta(2)),
                               String(describing: ProbePoint(x: 2, y: "q")), String(describing: [1, 2, 3]),
                               String(describing: ["k": 1]), String(describing: (1, "a")),
                               String(describing: ProbePlain.self), String(reflecting: ProbePlain.self), dumped,
                               String(describing: 1...5), String(describing: [Int]?.none as Any)])
        }
        P.run("swift.collections") {
            let words = ["pear", "Apple", "fig", "banana", "apple"]
            return .a([PV.strings(words.sorted()), PV.strings(words.sorted { $0.count < $1.count }),
                       .i(Set(words.map { $0.lowercased() }).count), PV.strings(Array(words.reversed().prefix(2))),
                       .s(words.joined(separator: "|")), .i(words.firstIndex(of: "fig") ?? -1)])
        }
        P.run("swift.integer.overflow") {
            let a: Int8 = 127
            return .a([.i(Int(a &+ 1)), .i(Int(UInt8(255).addingReportingOverflow(1).partialValue)),
                       .b(Int.max.multipliedReportingOverflow(by: 2).overflow), .i(Int(Int32(bitPattern: 0xFFFF_FFFF))),
                       .i((-17).signum()), .i(1 << 62)])
        }
        P.run("swift.string.interpolation") {
            .s("\(1.5) \(true) \(Int8(-3)) \(UInt64.max) \([1.0, 2.5]) \(Character("x"))")
        }
    }

    // MARK: NSPredicate, KVC, KVO, sorting

    static func predicates() {
        let P = Probes.self
        let people: [NSDictionary] = [NSDictionary(dictionary: ["name": "Alice", "age": 31]),
                                      NSDictionary(dictionary: ["name": "bob", "age": 40]),
                                      NSDictionary(dictionary: ["name": "anna", "age": 20])]
        P.run("foundation.predicate.eval") {
            let p = NSPredicate(format: "age > 30 AND name BEGINSWITH[c] 'a'")
            return .a([PV.strings(people.filter { p.evaluate(with: $0) }.map { $0["name"] as! String }), .s(p.predicateFormat)])
        }
        P.run("foundation.predicate.format") {
            let p = NSPredicate(format: "name IN %@ OR age BETWEEN {18, 25}", ["x", "y"] as NSArray)
            return .s(p.predicateFormat)
        }
        P.run("foundation.expression") {
            let e = NSExpression(format: "2 + 3 * 4")
            return .a([.s(String(describing: e.expressionValue(with: nil, context: nil) ?? "nil")), .s(e.description)])
        }
        P.run("foundation.kvc.collection") {
            let arr = people as NSArray
            return .a([.s(String(describing: arr.value(forKeyPath: "@avg.age") ?? "nil")),
                       .s(String(describing: arr.value(forKeyPath: "@max.age") ?? "nil")),
                       .s(String(describing: arr.value(forKeyPath: "@count") ?? "nil"))])
        }
        P.run("foundation.sortdescriptor") {
            let sd = NSSortDescriptor(key: "name", ascending: true, selector: #selector(NSString.localizedCaseInsensitiveCompare(_:)))
            return PV.strings((people as NSArray).sortedArray(using: [sd]).map { ($0 as! NSDictionary)["name"] as! String })
        }
        P.run("foundation.kvo") {
            let o = ProbeKVO()
            var seen: [String] = []
            let token = o.observe(\.value, options: [.old, .new, .initial]) { _, change in
                seen.append("\(change.oldValue.map(String.init) ?? "nil")->\(change.newValue.map(String.init) ?? "nil")")
            }
            o.value = 5
            o.value = 7
            token.invalidate()
            o.value = 9
            return PV.strings(seen)
        }
    }

    // MARK: Hashing, UUID, Data, notifications, defaults

    static func misc() {
        let P = Probes.self
        P.run("cryptokit.digests") {
            func hex<S: Sequence>(_ s: S) -> String where S.Element == UInt8 { s.map { String(format: "%02x", $0) }.joined() }
            let key = SymmetricKey(data: Data("key".utf8))
            return PV.strings([hex(SHA256.hash(data: Data("abc".utf8))), hex(Insecure.MD5.hash(data: Data("abc".utf8))),
                               hex(HMAC<SHA256>.authenticationCode(for: Data("msg".utf8), using: key)),
                               hex(SHA512.hash(data: Data()).prefix(8))])
        }
        P.run("foundation.uuid") {
            let u = UUID(uuidString: "e621e1f8-c36c-495a-93fc-0c247a3e6e5f")!
            return .a([.s(u.uuidString), .s(u.description), .b(UUID(uuidString: "not-a-uuid") == nil)])
        }
        P.run("foundation.data") {
            let d = Data("hello world, this is a long string that will wrap around the line".utf8)
            return PV.strings([d.base64EncodedString(options: .lineLength64Characters), Data([0x61, 0x62, 0x63]).description,
                               (Data([0x61, 0x62, 0x63]) as NSData).description,
                               Data(base64Encoded: "aGVsbG8=").map { String(decoding: $0, as: UTF8.self) } ?? "nil"])
        }
        P.run("foundation.notificationcenter.order") {
            let nc = NotificationCenter()
            var order: [String] = []
            let name = Notification.Name("probe")
            let t1 = nc.addObserver(forName: name, object: nil, queue: nil) { _ in order.append("first") }
            let t2 = nc.addObserver(forName: name, object: nil, queue: nil) { n in order.append("second:\(n.userInfo?["k"] ?? "")") }
            nc.post(name: name, object: nil, userInfo: ["k": 1])
            nc.removeObserver(t1)
            nc.post(name: name, object: nil)
            nc.removeObserver(t2)
            return PV.strings(order)
        }
        P.run("foundation.userdefaults") {
            let d = UserDefaults.standard
            d.register(defaults: ["orchard.reg": 42])
            d.set([1, 2], forKey: "orchard.arr")
            return .a([.i(d.integer(forKey: "orchard.reg")), .s(String(describing: d.array(forKey: "orchard.arr") ?? [])),
                       .s(d.string(forKey: "OrchardProbeArg") ?? "nil"), .b(d.bool(forKey: "orchard.missing")),
                       .d(d.double(forKey: "orchard.reg"))])
        }
        P.run("foundation.operationqueue") {
            let q = OperationQueue()
            q.maxConcurrentOperationCount = 1
            var out: [Int] = []
            let a = BlockOperation { out.append(1) }
            let b = BlockOperation { out.append(2) }
            a.addDependency(b)
            q.addOperations([a, b], waitUntilFinished: true)
            return .a(out.map { .i($0) })
        }
        P.run("foundation.progress") {
            let p = Progress(totalUnitCount: 10)
            p.completedUnitCount = 3
            return .a([.d(p.fractionCompleted), .s(p.localizedDescription ?? "nil")])
        }
    }

    // MARK: Errors (user-visible strings)

    static func errors() {
        let P = Probes.self
        P.run("foundation.error.cocoa") {
            PV.strings([CocoaError(.fileNoSuchFile).localizedDescription, CocoaError(.fileWriteNoPermission).localizedDescription,
                        CocoaError(.coderReadCorrupt).localizedDescription])
        }
        P.run("foundation.error.url") {
            PV.strings([URLError(.notConnectedToInternet).localizedDescription, URLError(.timedOut).localizedDescription,
                        URLError(.cannotFindHost).localizedDescription,
                        NSError(domain: NSURLErrorDomain, code: NSURLErrorBadServerResponse).localizedDescription])
        }
        P.run("foundation.error.file.read") {
            do {
                _ = try String(contentsOfFile: "/nonexistent/orchard.txt", encoding: .utf8)
                return .s("no error")
            } catch {
                let e = error as NSError
                return .a([.s(e.domain), .i(e.code), .s(e.localizedDescription)])
            }
        }
        P.run("foundation.error.generic") {
            PV.strings([NSError(domain: "Orchard", code: 7).localizedDescription,
                        NSError(domain: "Orchard", code: 7, userInfo: [NSLocalizedDescriptionKey: "Custom"]).localizedDescription,
                        String(describing: NSError(domain: "Orchard", code: 7))])
        }
    }

    // MARK: Object descriptions (logs depend on them)

    static func descriptions() {
        let P = Probes.self
        P.run("foundation.description.collections") {
            PV.strings([(["b": 2] as NSDictionary).description, (["a", "b"] as NSArray).description,
                        NSNumber(value: 3.5).description, NSNumber(value: true).description,
                        NSSet(array: [1]).description, (["k": ["x": 1]] as NSDictionary).description])
        }
        P.run("foundation.description.geometry") {
            // Swift name of NSStringFromCGRect & co. on iOS (the C functions are unavailable in Swift)
            PV.strings([NSCoder.string(for: CGRect(x: 0, y: 0.5, width: 10, height: 20)),
                        NSCoder.string(for: CGPoint(x: 1, y: 2)), NSCoder.string(for: CGSize(width: 3.25, height: 4)),
                        NSValue(cgRect: CGRect(x: 0, y: 0, width: 10, height: 20)).description])
        }
        P.run("foundation.description.misc") {
            PV.strings([String(describing: URL(string: "https://ex.com/a")!), String(describing: IndexPath(row: 1, section: 2)),
                        String(describing: NSRange(location: 1, length: 2)), NSStringFromRange(NSRange(location: 1, length: 2)),
                        String(describing: Date(timeIntervalSince1970: 0)), String(describing: TimeZone(identifier: "UTC")!),
                        String(describing: Locale(identifier: "fr_FR"))])
        }
    }

    // MARK: Process, bundle, sandbox layout

    static func normalize(_ path: String) -> String {
        // Replace UUID path components and everything above the sandbox container root.
        var comps = path.split(separator: "/", omittingEmptySubsequences: false).map(String.init)
        for i in comps.indices where UUID(uuidString: comps[i]) != nil { comps[i] = "<UUID>" }
        var p = comps.joined(separator: "/")
        if let r = p.range(of: "/Containers/") { p = "<ROOT>" + p[r.lowerBound...] }
        return p
    }

    static func system() {
        let P = Probes.self
        P.run("system.bundle") {
            let b = Bundle.main
            return .a([.s(b.bundleIdentifier ?? "nil"),
                       .s(b.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "nil"),
                       .s(b.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "nil"),
                       .s(b.object(forInfoDictionaryKey: "CFBundleExecutable") as? String ?? "nil"),
                       .s(b.object(forInfoDictionaryKey: "CFBundlePackageType") as? String ?? "nil"),
                       .s(b.object(forInfoDictionaryKey: "MinimumOSVersion") as? String ?? "nil"),
                       PV.strings((b.object(forInfoDictionaryKey: "CFBundleSupportedPlatforms") as? [String]) ?? []),
                       .s(b.object(forInfoDictionaryKey: "DTPlatformName") as? String ?? "nil"),
                       PV.strings(b.preferredLocalizations), .s(b.developmentLocalization ?? "nil")])
        }
        P.run("system.bundle.infoKeys") { PV.strings((Bundle.main.infoDictionary ?? [:]).keys.sorted()) }
        P.run("system.bundle.contents") {
            PV.strings(((try? FileManager.default.contentsOfDirectory(atPath: Bundle.main.bundlePath)) ?? []).sorted())
        }
        P.run("system.paths") {
            let fm = FileManager.default
            return PV.strings([normalize(Bundle.main.bundlePath), normalize(NSHomeDirectory()),
                               normalize(fm.urls(for: .documentDirectory, in: .userDomainMask)[0].path),
                               normalize(fm.urls(for: .cachesDirectory, in: .userDomainMask)[0].path),
                               normalize(fm.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].path),
                               normalize(fm.temporaryDirectory.path), normalize(NSTemporaryDirectory())])
        }
        P.run("system.filemanager") {
            let fm = FileManager.default
            let dir = fm.temporaryDirectory.appendingPathComponent("orchard-probe", isDirectory: true)
            try? fm.removeItem(at: dir)
            try fm.createDirectory(at: dir, withIntermediateDirectories: true)
            let file = dir.appendingPathComponent("f.txt")
            try Data("12345".utf8).write(to: file)
            let attrs = try fm.attributesOfItem(atPath: file.path)
            var isDir: ObjCBool = false
            let exists = fm.fileExists(atPath: dir.path, isDirectory: &isDir)
            let size = (attrs[.size] as? NSNumber).map { Int($0.intValue) } ?? -1
            let type = attrs[.type] as? FileAttributeType
            try fm.removeItem(at: dir)
            return .a([PV.strings(attrs.keys.map { $0.rawValue }.sorted()), .i(size), .s(type?.rawValue ?? "nil"),
                       .b(exists), .b(isDir.boolValue), .b(fm.fileExists(atPath: dir.path))])
        }
        P.run("system.arguments") { PV.strings(Array(CommandLine.arguments.dropFirst())) }
        P.run("system.environment.simulatorKeys") {
            PV.strings(ProcessInfo.processInfo.environment.keys.filter { $0.hasPrefix("SIMULATOR_") }.sorted())
        }
        P.run("system.environment.values") {
            let env = ProcessInfo.processInfo.environment
            return .a(["SIMULATOR_DEVICE_NAME", "SIMULATOR_MODEL_IDENTIFIER", "CFFIXED_USER_HOME", "TMPDIR"].map { k in
                env[k].map { .s(k + "=" + normalize($0)) } ?? .s(k + "=<unset>")
            })
        }
        P.run("system.thread") { .a([.b(Thread.isMainThread), .s(Thread.current.name ?? "nil"), .b(Thread.current.isMainThread)]) }
        P.run("system.processinfo") {
            let p = ProcessInfo.processInfo
            return .a([.s(p.processName), .b(p.isMacCatalystApp), .b(p.isiOSAppOnMac), .b(p.isLowPowerModeEnabled)])
        }
        P.run("info.system.os") {
            let v = ProcessInfo.processInfo.operatingSystemVersion
            return .a([.s(ProcessInfo.processInfo.operatingSystemVersionString),
                       .s("\(v.majorVersion).\(v.minorVersion).\(v.patchVersion)")])
        }
        P.run("info.system.hardware") {
            .a([.i(ProcessInfo.processInfo.processorCount), .d(Double(ProcessInfo.processInfo.physicalMemory) / 1e9)])
        }
    }
}
