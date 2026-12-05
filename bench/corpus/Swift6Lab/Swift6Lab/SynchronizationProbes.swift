// Locks: OSAllocatedUnfairLock (iOS 16) everywhere, and the Synchronization module's Mutex and
// Atomic, which exist from iOS 18 only (guarded with #available; the deployment target is iOS 17).

import Foundation
import os
import Synchronization

@available(iOS 18.0, *)
final class MutexCounter: Sendable {
    private let state = Mutex<[Int]>([])
    private let hits = Atomic<Int>(0)

    func record(_ value: Int) {
        state.withLock { $0.append(value) }
        hits.wrappingAdd(1, ordering: .relaxed)
    }

    var sortedValues: [Int] { state.withLock { $0.sorted() } }
    var hitCount: Int { hits.load(ordering: .relaxed) }
}

/// A pre-Swift-6 style class made Sendable by hand: all mutable state behind an NSLock.
final class LockedBox: @unchecked Sendable {
    private let lock = NSLock()
    private var items: [String] = []

    func add(_ item: String) {
        lock.lock()
        defer { lock.unlock() }
        items.append(item)
    }

    var sorted: [String] {
        lock.lock()
        defer { lock.unlock() }
        return items.sorted()
    }
}

enum SyncLab {
    static func unfairLock() async -> Int {
        let lock = OSAllocatedUnfairLock(initialState: 0)
        await withTaskGroup(of: Void.self) { group in
            for i in 1...50 {
                group.addTask { lock.withLock { $0 += i } }
            }
        }
        return lock.withLock { $0 }
    }

    static func lockedBox() async -> [String] {
        let box = LockedBox()
        await withTaskGroup(of: Void.self) { group in
            for word in ["delta", "alpha", "charlie", "bravo"] {
                group.addTask { box.add(word) }
            }
        }
        return box.sorted
    }

    @available(iOS 18.0, *)
    static func mutex() async -> (values: [Int], hits: Int) {
        let counter = MutexCounter()
        await withTaskGroup(of: Void.self) { group in
            for i in 0..<20 {
                group.addTask { counter.record(i * i) }
            }
        }
        return (counter.sortedValues, counter.hitCount)
    }
}

@MainActor
enum SynchronizationProbes {
    static func run() async {
        Probes.emit("sync.unfairLock", .i(await SyncLab.unfairLock()))
        Probes.emit("sync.uncheckedSendable", .strings(await SyncLab.lockedBox()))
        if #available(iOS 18.0, *) {
            let r = await SyncLab.mutex()
            Probes.emit("sync.mutex", .o([("count", .i(r.values.count)), ("sum", .i(r.values.reduce(0, +))),
                                          ("first", .ints(Array(r.values.prefix(4)))), ("atomicHits", .i(r.hits))]))
        } else {
            Probes.emit("sync.mutex", .s("unavailable before iOS 18"))
        }
    }
}
