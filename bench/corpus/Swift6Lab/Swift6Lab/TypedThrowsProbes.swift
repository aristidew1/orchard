// Typed throws (SE-0413): concrete error types in signatures, inferred in do/catch,
// propagated through generic code, throws(Never), and async typed throws.

enum ParseError: Error, Equatable {
    case empty
    case notANumber(String)
    case outOfRange(Int)
}

enum LoadError: Error {
    case missing(String)
}

func parseDigit(_ text: String) throws(ParseError) -> Int {
    guard !text.isEmpty else { throw .empty }
    guard let value = Int(text) else { throw .notANumber(text) }
    guard (0...9).contains(value) else { throw .outOfRange(value) }
    return value
}

func parseAll(_ texts: [String]) throws(ParseError) -> [Int] {
    var out: [Int] = []
    for t in texts {
        out.append(try parseDigit(t))
    }
    return out
}

/// Generic over the thrown error type.
func attempt<T, E: Error>(_ body: () throws(E) -> T) -> Result<T, E> {
    do {
        return .success(try body())
    } catch {
        return .failure(error)
    }
}

func neverThrows() throws(Never) -> Int { 7 }

func load(_ name: String) async throws(LoadError) -> Int {
    await Task.yield()
    guard name == "config" else { throw .missing(name) }
    return name.count
}

func describe(_ text: String) -> String {
    do {
        let v = try parseDigit(text)
        return "ok:\(v)"
    } catch {
        switch error {
        case .empty: return "empty"
        case .notANumber(let t): return "notANumber:\(t)"
        case .outOfRange(let v): return "outOfRange:\(v)"
        }
    }
}

@MainActor
enum TypedThrowsProbes {
    static func run() async {
        Probes.emit("typedThrows.inferredCatch", .strings(["7", "", "x7", "42"].map(describe)))
        let all: String
        do {
            all = "ok:\(try parseAll(["1", "2", "3"]))"
        } catch {
            all = "error:\(error)"
        }
        let failing: String
        do {
            failing = "ok:\(try parseAll(["1", "20", ""]))"
        } catch {
            failing = "error:\(error)"
        }
        Probes.emit("typedThrows.propagation", .strings([all, failing]))

        let r1 = attempt { () throws(ParseError) -> Int in try parseDigit("5") }
        let r2 = attempt { () throws(ParseError) -> Int in try parseDigit("") }
        func render(_ r: Result<Int, ParseError>) -> String {
            switch r {
            case .success(let v): return "success:\(v)"
            case .failure(let e): return "failure:\(e)"
            }
        }
        Probes.emit("typedThrows.generic", .strings([render(r1), render(r2), "never:\(neverThrows())"]))

        var loads: [String] = []
        for name in ["config", "secrets"] {
            do {
                loads.append("loaded:\(try await load(name))")
            } catch {
                switch error {
                case .missing(let n): loads.append("missing:\(n)")
                }
            }
        }
        Probes.emit("typedThrows.async", .strings(loads))

        let anyError: any Error = ParseError.outOfRange(12)
        Probes.emit("typedThrows.existential", .o([("isParseError", .b(anyError is ParseError)),
                                                    ("equal", .b((anyError as? ParseError) == .outOfRange(12)))]))
    }
}
