// LocalKit: Swift API over the CLocalMath C target, plus resources loaded through Bundle.module.

import CLocalMath
import Foundation

public struct Greeting: Decodable, Equatable {
    public let message: String
    public let languages: [String]
    public let version: Int
}

public enum LocalKit {
    public static let version = "1.4.0"

    public static func gcd(_ a: Int32, _ b: Int32) -> Int32 {
        clm_gcd(a, b)
    }

    public static func adler32(_ text: String) -> UInt32 {
        let bytes = Array(text.utf8)
        return bytes.withUnsafeBufferPointer { clm_adler32($0.baseAddress, $0.count) }
    }

    public static func rotate90(x: Int32, y: Int32) -> (x: Int32, y: Int32) {
        let r = clm_rotate90(clm_point(x: x, y: y))
        return (r.x, r.y)
    }

    public static func popcounts(_ value: UInt32) -> String {
        let size = 32
        var buf = [CChar](repeating: 0, count: size)
        clm_popcounts(value, &buf, size)
        return String(cString: buf)
    }

    public static var cVersion: String {
        String(cString: clm_version)
    }

    /// The name of the resource bundle the build generated for this target.
    public static var bundleName: String {
        Bundle.module.bundleURL.lastPathComponent
    }

    public static func greeting() throws -> Greeting {
        guard let url = Bundle.module.url(forResource: "greeting", withExtension: "json") else {
            throw CocoaError(.fileNoSuchFile)
        }
        return try JSONDecoder().decode(Greeting.self, from: Data(contentsOf: url))
    }

    public static func notes() -> [String] {
        guard let url = Bundle.module.url(forResource: "notes", withExtension: "txt"),
              let text = try? String(contentsOf: url, encoding: .utf8) else { return [] }
        return text.split(separator: "\n").map(String.init)
    }

    public static func resourceNames() -> [String] {
        let urls = Bundle.module.urls(forResourcesWithExtension: nil, subdirectory: nil) ?? []
        return urls.map { $0.lastPathComponent }.filter { !$0.hasPrefix("_") }.sorted()
    }
}
