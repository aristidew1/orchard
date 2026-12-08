// Structured and unstructured concurrency under Swift 6 strict checking. The work runs in
// nonisolated code (enum Lab) and only Sendable results come back to the main actor.

import Foundation
import os

// MARK: - Sendable model types

struct Reading: Sendable, Hashable {
    let sensor: String
    let value: Int
}

final class Station: Sendable {
    let name: String
    let readings: [Reading]

    init(name: String, readings: [Reading]) {
        self.name = name
        self.readings = readings
    }
}

enum LabError: Error, Equatable {
    case failed(Int)
}

// MARK: - actors

actor Counter {
    private(set) var value = 0
    private var history: [Int] = []

    func increment(by n: Int = 1) -> Int {
        value += n
        history.append(value)
        return value
    }

    func snapshot() -> [Int] { history }
}

actor Ledger {
    enum Failure: Error, Equatable {
        case insufficientFunds(needed: Int)
    }

    let owner: String
    private var balance: Int
    private var entries: [String] = []

    init(owner: String, balance: Int) {
        self.owner = owner
        self.balance = balance
    }

    nonisolated var label: String { "ledger:" + owner }

    func withdraw(_ amount: Int) throws(Failure) -> Int {
        guard amount <= balance else { throw .insufficientFunds(needed: amount - balance) }
        balance -= amount
        entries.append("-\(amount)")
        return balance
    }

    func deposit(_ amount: Int) -> Int {
        balance += amount
        entries.append("+\(amount)")
        return balance
    }

    func transfer(_ amount: Int, to other: Ledger) async throws(Failure) -> (Int, Int) {
        let mine = try withdraw(amount)
        let theirs = await other.deposit(amount)
        return (mine, theirs)
    }

    func log() -> [String] { entries }
}

/// Runs a closure with the actor isolated (an `isolated` parameter).
func bumpTwice(_ counter: isolated Counter) -> Int {
    _ = counter.increment()
    return counter.increment()
}

@globalActor
actor LabActor {
    static let shared = LabActor()
}

@LabActor
final class LabJournal {
    private var lines: [String] = []
    nonisolated init() {}
    func write(_ line: String) { lines.append(line) }
    func all() -> [String] { lines }
}

enum RequestContext {
    @TaskLocal static var requestID: String = "none"
}

/// A main-actor view model that loads data from nonisolated code.
@MainActor
final class StationViewModel {
    private(set) var titles: [String] = []
    private(set) var loads = 0

    func load() async {
        let station = await Lab.makeStation()
        titles = station.readings.map { "\($0.sensor)=\($0.value)" }
        loads += 1
    }
}

// MARK: - nonisolated work

enum Lab {
    static func square(_ x: Int) async -> Int {
        await Task.yield()
        return x * x
    }

    static func makeStation() async -> Station {
        await Task.yield()
        return Station(name: "north", readings: [Reading(sensor: "t1", value: 21), Reading(sensor: "t2", value: 19)])
    }

    static func onMainThread() -> Bool { Thread.isMainThread }

    static func actorCounter() async -> (value: Int, historyCount: Int, historyOrdered: Bool, bumped: Int) {
        let counter = Counter()
        await withTaskGroup(of: Void.self) { group in
            for _ in 0..<100 {
                group.addTask { _ = await counter.increment() }
            }
        }
        let history = await counter.snapshot()
        let value = await counter.value
        let bumped = await bumpTwice(counter)
        return (value, history.count, history == Array(1...100), bumped)
    }

    static func ledger() async -> [String] {
        let a = Ledger(owner: "ada", balance: 100)
        let b = Ledger(owner: "bob", balance: 10)
        var out: [String] = [a.label]
        do {
            let (left, right) = try await a.transfer(30, to: b)
            out.append("transfer:\(left),\(right)")
            _ = try await b.transfer(500, to: a)
            out.append("unexpected")
        } catch {
            switch error {
            case .insufficientFunds(let needed): out.append("insufficient:\(needed)")
            }
        }
        out.append(contentsOf: await a.log())
        out.append(contentsOf: await b.log())
        return out
    }

    static func orderedGroup() async -> [Int] {
        let pairs = await withTaskGroup(of: (Int, Int).self, returning: [(Int, Int)].self) { group in
            for i in 1...8 {
                group.addTask { (i, await square(i)) }
            }
            var out: [(Int, Int)] = []
            for await pair in group {
                out.append(pair)
            }
            return out
        }
        return pairs.sorted { $0.0 < $1.0 }.map { $0.1 }
    }

    static func throwingGroup() async -> String {
        do {
            let sum = try await withThrowingTaskGroup(of: Int.self, returning: Int.self) { group in
                for i in 1...5 {
                    group.addTask {
                        if i == 3 { throw LabError.failed(i) }
                        return i
                    }
                }
                var total = 0
                for try await v in group {
                    total += v
                }
                return total
            }
            return "sum:\(sum)"
        } catch {
            return "error:\(error)"
        }
    }

    static func discardingGroup() async -> Int {
        let total = OSAllocatedUnfairLock(initialState: 0)
        await withDiscardingTaskGroup { group in
            for i in 1...10 {
                group.addTask { total.withLock { $0 += i } }
            }
        }
        return total.withLock { $0 }
    }

    static func asyncLet() async -> [Int] {
        async let a = square(3)
        async let b = square(4)
        async let c = makeStation()
        let (x, y, station) = await (a, b, c)
        return [x, y, x + y, station.readings.count]
    }

    static func stream() async -> [Int] {
        let stream = AsyncStream<Int> { continuation in
            for i in 1...5 {
                continuation.yield(i * 10)
            }
            continuation.finish()
        }
        var values: [Int] = []
        for await v in stream {
            values.append(v)
        }
        return values
    }

    static func madeStream() async -> [String] {
        let (stream, continuation) = AsyncStream.makeStream(of: String.self, bufferingPolicy: .bufferingNewest(2))
        for word in ["a", "b", "c", "d"] {
            continuation.yield(word)
        }
        continuation.finish()
        var out: [String] = []
        for await w in stream {
            out.append(w)
        }
        return out
    }

    static func throwingStream() async -> [String] {
        let stream = AsyncThrowingStream<Int, Error> { continuation in
            continuation.yield(1)
            continuation.yield(2)
            continuation.finish(throwing: LabError.failed(2))
        }
        var out: [String] = []
        do {
            for try await v in stream {
                out.append("value:\(v)")
            }
        } catch {
            out.append("error:\(error)")
        }
        return out
    }

    static func streamTransforms() async -> [Int] {
        let stream = AsyncStream<Int> { continuation in
            for i in 1...10 { continuation.yield(i) }
            continuation.finish()
        }
        var out: [Int] = []
        for await v in stream.filter({ $0 % 2 == 0 }).map({ $0 * 100 }).prefix(3) {
            out.append(v)
        }
        return out
    }

    static func cancellation() async -> [String] {
        var out: [String] = []
        let sleeper = Task { () -> String in
            do {
                try await Task.sleep(nanoseconds: 60_000_000_000)
                return "slept"
            } catch is CancellationError {
                return "CancellationError, isCancelled=\(Task.isCancelled)"
            } catch {
                return "other"
            }
        }
        sleeper.cancel()
        out.append(await sleeper.value)

        let handlerRan = OSAllocatedUnfairLock(initialState: false)
        let waiter = Task { () -> String in
            await withTaskCancellationHandler {
                while !Task.isCancelled {
                    await Task.yield()
                }
                return "operation saw cancellation"
            } onCancel: {
                handlerRan.withLock { $0 = true }
            }
        }
        waiter.cancel()
        out.append(await waiter.value)
        out.append("handler:\(handlerRan.withLock { $0 })")

        out.append(await cancelledBeforeStart())

        let group = await withTaskGroup(of: Bool.self, returning: [Bool].self) { group in
            group.cancelAll()
            group.addTask { Task.isCancelled }
            var flags: [Bool] = []
            for await f in group { flags.append(f) }
            return flags
        }
        out.append("groupChildCancelled:\(group)")
        out.append("currentTaskCancelled:\(Task.isCancelled)")
        return out
    }

    /// Task.checkCancellation() in a task cancelled before it starts. The task is isolated to the main actor, as this
    /// function is, so it cannot start before this function suspends: cancel() comes first on every scheduler. (An
    /// unstructured task created in nonisolated code may start on another thread and run to its end before the
    /// creator's cancel(); how often is info.task.cancellation.ranBeforeCancel.)
    @MainActor
    static func cancelledBeforeStart() async -> String {
        let checker = Task { @MainActor () -> String in
            do {
                try Task.checkCancellation()
                return "not cancelled"
            } catch {
                return "checkCancellation threw \(type(of: error))"
            }
        }
        checker.cancel()
        return await checker.value
    }

    /// Scheduling order, which no API promises: of `rounds` unstructured tasks created in nonisolated code and
    /// cancelled right after creation, how many ran checkCancellation() before the cancel(), and whether the first did.
    static func cancelRace(rounds: Int) async -> (first: Bool, ranBeforeCancel: Int) {
        var first = false
        var count = 0
        for i in 0..<rounds {
            let checker = Task { () -> Bool in
                do {
                    try Task.checkCancellation()
                    return true
                } catch {
                    return false
                }
            }
            checker.cancel()
            let ranFirst = await checker.value
            if ranFirst { count += 1 }
            if i == 0 { first = ranFirst }
        }
        return (first, count)
    }

    static func continuations() async -> [String] {
        let value = await withCheckedContinuation { (continuation: CheckedContinuation<Int, Never>) in
            DispatchQueue.global().async {
                continuation.resume(returning: 42)
            }
        }
        var out = ["checked:\(value)"]
        do {
            let never: Int = try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Int, Error>) in
                DispatchQueue.global().async {
                    continuation.resume(throwing: LabError.failed(7))
                }
            }
            out.append("unexpected:\(never)")
        } catch {
            out.append("throwing:\(error)")
        }
        let unsafe = await withUnsafeContinuation { (continuation: UnsafeContinuation<String, Never>) in
            continuation.resume(returning: "resumed synchronously")
        }
        out.append("unsafe:\(unsafe)")
        let fromResult = try? await withCheckedThrowingContinuation { (continuation: CheckedContinuation<String, Error>) in
            continuation.resume(with: .success("result"))
        }
        out.append("withResult:\(fromResult ?? "nil")")
        return out
    }

    static func taskLocals() async -> [String] {
        await RequestContext.$requestID.withValue("req-42") {
            async let child = RequestContext.requestID
            let detached = await Task.detached { RequestContext.requestID }.value
            let unstructured = await Task { RequestContext.requestID }.value
            return [RequestContext.requestID, await child, unstructured, detached]
        } + [RequestContext.requestID]
    }

    static func globalActor() async -> [String] {
        let journal = LabJournal()
        await journal.write("one")
        await journal.write("two")
        return await journal.all()
    }

    static func sendableAcrossActors() async -> [String] {
        let station = await makeStation()
        let counter = Counter()
        for reading in station.readings {
            _ = await counter.increment(by: reading.value)
        }
        let set: Set<Reading> = Set(station.readings + station.readings)
        return [station.name, "sum:\(await counter.value)", "unique:\(set.count)"]
    }
}

// MARK: - probes (main actor)

@MainActor
enum ConcurrencyProbes {
    static func run() async {
        let c = await Lab.actorCounter()
        Probes.emit("actor.counter", .o([("value", .i(c.value)), ("historyCount", .i(c.historyCount)),
                                         ("historyOrdered", .b(c.historyOrdered)), ("bumpedTwice", .i(c.bumped))]))
        Probes.emit("actor.ledgerTypedThrows", .strings(await Lab.ledger()))
        Probes.emit("taskGroup.sortedResults", .ints(await Lab.orderedGroup()))
        Probes.emit("taskGroup.throwing", .s(await Lab.throwingGroup()))
        Probes.emit("taskGroup.discarding", .i(await Lab.discardingGroup()))
        Probes.emit("asyncLet", .ints(await Lab.asyncLet()))
        Probes.emit("asyncStream.basic", .ints(await Lab.stream()))
        Probes.emit("asyncStream.makeStreamBufferingNewest", .strings(await Lab.madeStream()))
        Probes.emit("asyncStream.throwing", .strings(await Lab.throwingStream()))
        Probes.emit("asyncStream.transforms", .ints(await Lab.streamTransforms()))
        Probes.emit("task.cancellation", .strings(await Lab.cancellation()))
        let race = await Lab.cancelRace(rounds: 200)
        Probes.emit("info.task.cancellation.ranBeforeCancel", .o([("rounds", .i(200)), ("first", .b(race.first)),
                                                                  ("ranBeforeCancel", .i(race.ranBeforeCancel))]))
        Probes.emit("continuations", .strings(await Lab.continuations()))
        Probes.emit("task.locals", .strings(await Lab.taskLocals()))
        Probes.emit("actor.global", .strings(await Lab.globalActor()))
        Probes.emit("sendable.acrossActors", .strings(await Lab.sendableAcrossActors()))

        let vm = StationViewModel()
        await vm.load()
        await vm.load()
        MainActor.assertIsolated()
        Probes.emit("mainActor.viewModel", .o([("titles", .strings(vm.titles)), ("loads", .i(vm.loads)),
                                              ("onMainThread", .b(Lab.onMainThread()))]))
        let fromDetached = await Task.detached { await MainActor.run { Lab.onMainThread() } }.value
        Probes.emit("mainActor.run", .b(fromDetached))
    }
}
