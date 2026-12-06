// ProbeCore: a tiny, Foundation-free JSON emitter so that the output channel itself
// never depends on the framework behaviour being measured.
//
// Every probe prints one line:   ORCHARD-PROBE {"k":"<key>","v":<value>}
// and the run ends with:         ORCHARD-PROBE-DONE {"count":N}
// Keys starting with "info." are recorded but excluded from parity scoring
// (values that legitimately differ between hosts: OS build, CPU count, ...).

import CoreGraphics
import Darwin

indirect enum PV {
    case s(String)
    case i(Int)
    case d(Double)
    case b(Bool)
    case a([PV])
    case o([(String, PV)])
    case null

    var json: String {
        switch self {
        case .s(let v): return PV.quote(v)
        case .i(let v): return String(v)
        case .d(let v):
            if v.isNaN { return "\"NaN\"" }
            if v.isInfinite { return v > 0 ? "\"+Inf\"" : "\"-Inf\"" }
            return String(v)  // Swift stdlib shortest round-trip representation
        case .b(let v): return v ? "true" : "false"
        case .a(let vs): return "[" + vs.map { $0.json }.joined(separator: ",") + "]"
        case .o(let kv): return "{" + kv.map { PV.quote($0.0) + ":" + $0.1.json }.joined(separator: ",") + "}"
        case .null: return "null"
        }
    }

    static func quote(_ s: String) -> String {
        var out = "\""
        for u in s.unicodeScalars {
            switch u {
            case "\"": out += "\\\""
            case "\\": out += "\\\\"
            case "\n": out += "\\n"
            case "\r": out += "\\r"
            case "\t": out += "\\t"
            default:
                if u.value < 0x20 {
                    let hex = String(u.value, radix: 16)
                    out += "\\u" + String(repeating: "0", count: 4 - hex.count) + hex
                } else {
                    out.unicodeScalars.append(u)
                }
            }
        }
        return out + "\""
    }

    static func cg(_ v: CGFloat) -> PV { .d(Double(v)) }
    static func size(_ s: CGSize) -> PV { .o([("w", cg(s.width)), ("h", cg(s.height))]) }
    static func point(_ p: CGPoint) -> PV { .o([("x", cg(p.x)), ("y", cg(p.y))]) }
    static func rect(_ r: CGRect) -> PV {
        .o([("x", cg(r.origin.x)), ("y", cg(r.origin.y)), ("w", cg(r.size.width)), ("h", cg(r.size.height))])
    }
    static func strings(_ xs: [String]) -> PV { .a(xs.map { .s($0) }) }
    /// Rounds to a fixed number of decimals so that last-ulp libm noise is reported separately.
    static func rounded(_ v: Double, _ digits: Int = 6) -> PV {
        var m = 1.0
        for _ in 0..<digits { m *= 10 }
        return .d((v * m).rounded() / m)
    }
}

@MainActor
enum Probes {
    static var count = 0

    static func emit(_ key: String, _ value: PV) {
        print("ORCHARD-PROBE " + PV.o([("k", .s(key)), ("v", value)]).json)
        fflush(stdout)
        count += 1
    }

    static func run(_ key: String, _ body: () throws -> PV) {
        do {
            emit(key, try body())
        } catch {
            emit(key, .o([("error", .s(String(describing: error)))]))
        }
    }

    static func done() {
        print("ORCHARD-PROBE-DONE {\"count\":\(count)}")
        fflush(stdout)
    }
}
