// KotlinKit probes: Kotlin's own values (computed in the framework) and the Objective-C bridge as Swift sees it.

import Foundation
import KotlinKitCore

extension Probes {
    /// A Kotlin probe's key under "kotlin.", keeping "info." first for host-dependent values (they are not scored).
    static func kotlinKey(_ key: String) -> String {
        key.hasPrefix("info.") ? "info.kotlin." + key.dropFirst(5) : "kotlin." + key
    }

    /// A value that is JSON text already (Kotlin's probes encode their values with kotlinx.serialization).
    static func emitJSON(_ key: String, _ json: String) {
        print("ORCHARD-PROBE {\"k\":" + PV.quote(key) + ",\"v\":" + json + "}")
        fflush(stdout)
        count += 1
    }
}

@MainActor
enum KotlinProbes {
    /// Each Kotlin probe is printed as soon as Kotlin computes it (on this thread, the main one): a probe that never
    /// returns leaves the ones before it on record.
    static func runKotlin() {
        _ = ProbesKt.commonProbes { p in
            Probes.emitJSON(Probes.kotlinKey(p.key), p.json)
        }
        _ = PlatformProbesKt.iosProbes { p in
            Probes.emitJSON(Probes.kotlinKey(p.key), p.json)
        }
    }
}

/// A Swift implementation of a Kotlin interface, called from a Kotlin coroutine.
final class Collector: NSObject, Listener {
    private var values: [Int] = []
    private var onMain: [Bool] = []
    private let finished: ([Int], Int, [Bool]) -> Void

    init(finished: @escaping ([Int], Int, [Bool]) -> Void) {
        self.finished = finished
    }

    func onValue(value: Int32) {
        values.append(Int(value))
        onMain.append(Thread.isMainThread)
    }

    func onDone(total: Int32) {
        finished(values, Int(total), onMain)
    }
}

@MainActor
enum BridgeProbes {
    static func error(_ e: Error) -> PV {
        let ns = e as NSError
        let kotlin = ns.userInfo["KotlinException"].map { String(describing: type(of: $0)) } ?? "none"
        return .o([("domain", .s(ns.domain)), ("code", .i(ns.code)), ("description", .s(ns.localizedDescription)),
                   ("kotlinException", .s(kotlin))])
    }

    static func run() async {
        let kit = WorkoutKit()
        let w = kit.sample()

        Probes.emit("bridge.greeting", .s(kit.greeting(name: "Zoë 😀 日本")))
        Probes.emit("bridge.classNames", .strings([NSStringFromClass(WorkoutKit.self), NSStringFromClass(Workout.self),
                                                   NSStringFromClass(Outcome.Success.self), NSStringFromClass(Kind.self),
                                                   String(describing: type(of: w))]))
        Probes.emit("bridge.data.description", .s(String(describing: w)))
        Probes.emit("bridge.data.properties", .o([
            ("id", .i(Int(w.id))), ("name", .s(w.name)), ("sets", .i(w.sets.count)), ("kind", .s(w.kind.name)),
            ("note", w.note.map { .s($0) } ?? .null), ("volume", .d(w.volume)),
            ("firstSet", .s(w.sets.first.map { "\($0.reps)x\($0.weightKg)" } ?? "-")),
        ]))
        let copy = w.doCopy(id: w.id, name: w.name, sets: w.sets, kind: w.kind, note: w.note)
        Probes.emit("bridge.data.equality", .a([.b(copy == w), .b(copy === w), .b(copy.hashValue == w.hashValue),
                                                .b(w.isEqual(kit.sample())), .b(w == w.doCopy(id: 8, name: w.name, sets: w.sets, kind: w.kind, note: nil))]))
        Probes.emit("bridge.enum", .a(Kind.entries.map { .s("\($0.name)#\($0.ordinal)") } + [.b(Kind.cardio === Kind.entries[1])]))
        Probes.emit("bridge.sealed", .strings([200, 102, 500].map { code -> String in
            let o = kit.classify(code: Int32(code))
            switch o {
            case let s as Outcome.Success: return "success:\(s.value)"
            case let f as Outcome.Failure: return "failure:\(f.code):\(f.reason)"
            case is Outcome.Pending: return "pending:\(o === Outcome.Pending.shared)"
            default: return "other:\(o)"
            }
        }))
        do {
            let r = try kit.validate(workout: w.doCopy(id: 1, name: "Empty", sets: [], kind: Kind.cardio, note: nil))
            Probes.emit("bridge.throws", .s("no error: \(r)"))
        } catch {
            Probes.emit("bridge.throws", Self.error(error))
        }
        do {
            let r = try kit.validate(workout: w)
            Probes.emit("bridge.throws.none", .s(String(describing: r)))
        } catch {
            Probes.emit("bridge.throws.none", Self.error(error))
        }
        let b = w.doCopy(id: 2, name: "B", sets: [WorkoutSet(reps: 10, weightKg: 20.5)], kind: Kind.mobility, note: "n")
        let volumes = kit.volumes(workouts: [w, b])
        Probes.emit("bridge.map", .o(volumes.keys.sorted().map { ($0, .d(volumes[$0]?.doubleValue ?? -1)) }))
        Probes.emit("bridge.longSum", .s(String(kit.longSum(values: [KotlinLong(longLong: Int64.max - 1), KotlinLong(longLong: 1)]))))
        Probes.emit("bridge.kinds", .strings(kit.kinds().map { $0.name }))
        Probes.emit("bridge.topLevel", .s(WorkoutKitKt.describeKind(kind: Kind.mobility)))
        Registry.shared.reset()
        Probes.emit("bridge.object", .a([.i(Int(Registry.shared.register(name: "a"))), .i(Int(Registry.shared.register(name: "b"))),
                                         .i(Int(Registry.shared.count))]))
        let pet = PlatformProbesKt.makePet(name: "Rex")
        Probes.emit("bridge.objcSubclass", .strings([String(describing: pet), NSStringFromClass(type(of: pet))]))
        let text = kit.encode(workout: w)
        Probes.emit("bridge.json", .a([.s(text), .b(kit.decode(text: text) == w)]))

        // suspend functions as Swift async functions
        do {
            let sum = try await kit.parallelSum(n: 10)
            Probes.emit("bridge.async.parallelSum", .a([.s(String(sum.int64Value)), .b(pthread_main_np() == 1)]))
        } catch {
            Probes.emit("bridge.async.parallelSum", Self.error(error))
        }
        do {
            Probes.emit("bridge.async.timeout", .s(try await kit.timeoutMessage()))
        } catch {
            Probes.emit("bridge.async.timeout", Self.error(error))
        }
        do {
            let r = try await kit.failingAsync(reason: "async boom")
            Probes.emit("bridge.async.throws", .s("no error: \(r)"))
        } catch {
            Probes.emit("bridge.async.throws", Self.error(error))
        }

        // a Kotlin flow on Dispatchers.Default reporting to a Swift object
        let (values, total, onMain) = await withCheckedContinuation { (c: CheckedContinuation<([Int], Int, [Bool]), Never>) in
            kit.watch(n: 4, listener: Collector { v, t, m in c.resume(returning: (v, t, m)) })
        }
        Probes.emit("bridge.flow.listener", .o([("values", .a(values.map { .i($0) })), ("total", .i(total)),
                                                ("onMainThread", .a(onMain.map { .b($0) }))]))
    }
}
