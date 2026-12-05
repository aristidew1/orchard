// Results from each dependency kind: remote packages (OrderedCollections, DequeModule, HeapModule,
// Algorithms), the local package (LocalKit over the CLocalMath C target, Bundle.module resources),
// the static library (StaticUtils) and the embedded framework (DynKit).

import Algorithms
import DequeModule
import DynKit
import Foundation
import HeapModule
import LocalKit
import OrderedCollections
import StaticUtils

extension PV {
    static func ints(_ xs: [Int]) -> PV { .a(xs.map { .i($0) }) }
}

@MainActor
enum PackageProbes {
    static func run() {
        collections()
        algorithms()
        localPackage()
        staticLibrary()
        framework()
        bundleLayout()
    }

    static func collections() {
        Probes.run("collections.orderedDictionary") {
            var d: OrderedDictionary<String, Int> = ["zulu": 26, "alpha": 1, "mike": 13]
            d["bravo"] = 2
            d["alpha"] = 100            // updating keeps the position
            d.removeValue(forKey: "mike")
            let keysBeforeSort = Array(d.keys)
            d.sort()
            return .o([("insertionOrder", .strings(keysBeforeSort)), ("sortedKeys", .strings(Array(d.keys))),
                       ("values", .ints(Array(d.values))), ("indexOfBravo", .i(d.index(forKey: "bravo") ?? -1))])
        }
        Probes.run("collections.orderedSet") {
            var s = OrderedSet([5, 3, 9, 3, 1])
            let (inserted, index) = s.append(7)
            let again = s.append(3)
            let union = s.union([2, 9, 4])
            let intersection = s.intersection([9, 1, 42])
            return .o([("elements", .ints(Array(s))), ("appended", .ints([inserted ? 1 : 0, index])),
                       ("appendExisting", .ints([again.inserted ? 1 : 0, again.index])),
                       ("union", .ints(Array(union))), ("intersection", .ints(Array(intersection)))])
        }
        Probes.run("collections.deque") {
            var q: Deque = [3, 4]
            q.prepend(2)
            q.prepend(1)
            q.append(5)
            let first = q.popFirst() ?? -1
            let last = q.popLast() ?? -1
            q.append(contentsOf: [6, 7])
            q.insert(0, at: 1)
            return .o([("elements", .ints(Array(q))), ("popped", .ints([first, last])), ("count", .i(q.count))])
        }
        Probes.run("collections.heap") {
            var h = Heap<Int>([42, 7, 19, 3, 88, 21])
            h.insert(1)
            let min = h.popMin() ?? -1
            let max = h.popMax() ?? -1
            var drained: [Int] = []
            while let v = h.popMin() {
                drained.append(v)
            }
            return .o([("min", .i(min)), ("max", .i(max)), ("rest", .ints(drained))])
        }
    }

    static func algorithms() {
        Probes.run("algorithms.chunksAndWindows") {
            let chunks: [[Int]] = (1...10).chunks(ofCount: 3).map { Array($0) }
            let windows: [[Int]] = [1, 2, 3, 4, 5].windows(ofCount: 3).map { Array($0) }
            let pairs: [String] = [1, 2, 3, 4].adjacentPairs().map { "\($0.0)-\($0.1)" }
            let parity: [[Int]] = [1, 3, 2, 4, 5, 7].chunked(on: { $0 % 2 }).map { Array($0.1) }
            return .o([("chunks", .a(chunks.map { PV.ints($0) })), ("windows", .a(windows.map { PV.ints($0) })),
                       ("adjacentPairs", .strings(pairs)), ("chunkedByParity", .a(parity.map { PV.ints($0) }))])
        }
        Probes.run("algorithms.combinatorics") {
            let combinations: [String] = [1, 2, 3, 4].combinations(ofCount: 2).map { $0.map { String($0) }.joined() }
            let permutations: [String] = [1, 2, 3].permutations().map { $0.map { String($0) }.joined() }
            let pairs: [String] = product([1, 2], ["a", "b"]).map { "\($0.0)\($0.1)" }
            let cycled: [Int] = Array([1, 2].cycled(times: 3))
            return .o([("combinations", .strings(combinations)), ("permutations", .strings(permutations)),
                       ("product", .strings(pairs)), ("cycled", .ints(cycled))])
        }
        Probes.run("algorithms.selection") {
            let values = [9, 4, 7, 1, 8, 2, 6]
            var rotated = [1, 2, 3, 4, 5]
            let pivot: Int = rotated.rotate(toStartAt: 2)
            var partitioned = values
            let split: Int = partitioned.partition(by: { $0 >= 5 })
            let low: [Int] = partitioned[..<split].sorted()
            let high: [Int] = partitioned[split...].sorted()
            let uniqued: [Int] = Array([3, 1, 3, 2, 1, 4].uniqued())
            let striding: [Int] = Array((0..<20).striding(by: 6))
            let firstNumber: Int = ["x", "12", "7"].firstNonNil { Int($0) } ?? -1
            let trimmed = String("--hi--".trimming(while: { $0 == "-" }))
            let interspersed = String("abc".interspersed(with: "."))
            return .o([("uniqued", .ints(uniqued)), ("minCount3", .ints(values.min(count: 3))),
                       ("maxCount2", .ints(values.max(count: 2))), ("striding", .ints(striding)),
                       ("rotated", .ints(rotated)), ("rotatePivot", .i(pivot)),
                       ("partitionLow", .ints(low)), ("partitionHigh", .ints(high)),
                       ("firstNonNil", .i(firstNumber)), ("trimmed", .s(trimmed)), ("interspersed", .s(interspersed))])
        }
    }

    static func localPackage() {
        Probes.run("localkit.cTarget") {
            let r = LocalKit.rotate90(x: 3, y: 4)
            return .o([("gcd", .i(Int(LocalKit.gcd(1071, -462)))), ("adler32", .i(Int(LocalKit.adler32("Wikipedia")))),
                       ("rotate90", .ints([Int(r.x), Int(r.y)])), ("popcounts", .s(LocalKit.popcounts(0x0F01_FF80))),
                       ("cVersion", .s(LocalKit.cVersion)), ("swiftVersion", .s(LocalKit.version))])
        }
        Probes.run("localkit.resources") {
            let g = try LocalKit.greeting()
            return .o([("bundle", .s(LocalKit.bundleName)), ("message", .s(g.message)), ("languages", .strings(g.languages)),
                       ("version", .i(g.version)), ("notes", .strings(LocalKit.notes())),
                       ("files", .strings(LocalKit.resourceNames()))])
        }
    }

    static func staticLibrary() {
        Probes.run("staticlib") {
            .o([("tag", .s(StaticUtils.buildTag)), ("slug", .s(StaticUtils.slugify("  Hello, Wörld: Swift 6 & C! "))),
                ("roman", .strings([1994, 2024, 3999, 4].map(StaticUtils.romanNumeral)))])
        }
    }

    static func framework() {
        Probes.run("framework.dynkit") {
            .o([("identifier", .s(DynKitInfo.identifier ?? "nil")), ("shortVersion", .s(DynKitInfo.shortVersion ?? "nil")),
                ("build", .s(DynKitInfo.buildNumber ?? "nil")), ("folder", .s(DynKitInfo.bundleFolder)),
                ("isMainBundle", .b(DynKitInfo.isMainBundle)), ("palette", .strings(DynKitInfo.palette())),
                ("histogram", .s(DynKitInfo.histogram([3, 1, 3, 2, 3, 1])))])
        }
    }

    static func bundleLayout() {
        Probes.run("bundle.layout") {
            let fm = FileManager.default
            let root = Bundle.main.bundleURL
            let frameworks = (try? fm.contentsOfDirectory(atPath: root.appendingPathComponent("Frameworks").path)) ?? []
            let bundles = ((try? fm.contentsOfDirectory(atPath: root.path)) ?? []).filter { $0.hasSuffix(".bundle") }
            return .o([("frameworks", .strings(frameworks.sorted())), ("resourceBundles", .strings(bundles.sorted()))])
        }
    }
}
