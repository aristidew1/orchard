// DynKit: a dynamic framework target embedded in the app (Frameworks/DynKit.framework).

import Foundation

public final class DynKitInfo {
    public static var bundle: Bundle { Bundle(for: DynKitInfo.self) }

    public static var identifier: String? { bundle.bundleIdentifier }

    public static var shortVersion: String? {
        bundle.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String
    }

    public static var buildNumber: String? {
        bundle.object(forInfoDictionaryKey: "CFBundleVersion") as? String
    }

    public static var bundleFolder: String { bundle.bundleURL.lastPathComponent }

    public static var isMainBundle: Bool { bundle == Bundle.main }

    /// A text resource copied into the framework bundle.
    public static func palette() -> [String] {
        guard let url = bundle.url(forResource: "palette", withExtension: "txt"),
              let text = try? String(contentsOf: url, encoding: .utf8) else { return [] }
        return text.split(separator: "\n").map(String.init)
    }

    public static func histogram(_ values: [Int]) -> String {
        var counts: [Int: Int] = [:]
        for v in values {
            counts[v, default: 0] += 1
        }
        return counts.keys.sorted().map { "\($0)x\(counts[$0]!)" }.joined(separator: " ")
    }
}
