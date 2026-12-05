// Observation: @Observable models and withObservationTracking (one-shot change notifications,
// only for the properties read inside the tracking closure).

import Observation
import os

@MainActor
@Observable
final class ThermostatModel {
    var target = 20
    var mode = "auto"
    var schedule: [Int] = [18, 21]
    @ObservationIgnored var ignoredCounter = 0

    var summary: String { "\(mode):\(target)" }
}

@MainActor
enum ObservationProbes {
    static func run() {
        Probes.run("observation.tracking") {
            let model = ThermostatModel()
            let fired = OSAllocatedUnfairLock(initialState: [String]())
            let seen = withObservationTracking {
                model.target
            } onChange: {
                fired.withLock { $0.append("target changed") }
            }
            model.mode = "eco"          // not read inside the tracking closure: no notification
            let afterUntracked = fired.withLock { $0.count }
            model.target = 22           // notifies once
            model.target = 23           // tracking is one-shot: no second notification
            return .o([("seen", .i(seen)), ("afterUntracked", .i(afterUntracked)),
                       ("events", .strings(fired.withLock { $0 })), ("final", .i(model.target))])
        }
        Probes.run("observation.computedAndCollections") {
            let model = ThermostatModel()
            let count = OSAllocatedUnfairLock(initialState: 0)
            let summary = withObservationTracking {
                model.summary
            } onChange: {
                count.withLock { $0 += 1 }
            }
            model.ignoredCounter += 5   // @ObservationIgnored: no notification
            let afterIgnored = count.withLock { $0 }
            model.mode = "off"          // summary depends on mode: notifies
            let afterMode = count.withLock { $0 }

            let collectionCount = OSAllocatedUnfairLock(initialState: 0)
            _ = withObservationTracking {
                model.schedule.count
            } onChange: {
                collectionCount.withLock { $0 += 1 }
            }
            model.schedule.append(23)   // in-place mutation of an observed array: notifies
            return .o([("summary", .s(summary)), ("afterIgnored", .i(afterIgnored)), ("afterMode", .i(afterMode)),
                       ("collectionNotifications", .i(collectionCount.withLock { $0 })),
                       ("schedule", .ints(model.schedule))])
        }
        Probes.run("observation.nestedTracking") {
            let a = ThermostatModel()
            let b = ThermostatModel()
            let log = OSAllocatedUnfairLock(initialState: [String]())
            _ = withObservationTracking {
                a.target + b.target
            } onChange: {
                log.withLock { $0.append("either changed") }
            }
            b.target = 30
            a.target = 31
            return .o([("events", .strings(log.withLock { $0 })), ("sum", .i(a.target + b.target))])
        }
    }
}
