// SwiftData: @Model classes with a cascading relationship and a unique attribute, an in-memory
// ModelContainer, FetchDescriptor with #Predicate / SortDescriptor / limits, counts, deletes.

import Foundation
import SwiftData

@Model
final class Trip {
    @Attribute(.unique) var code: String
    var name: String
    var start: Date
    var budget: Double
    var tags: [String]
    @Relationship(deleteRule: .cascade, inverse: \Stop.trip) var stops: [Stop] = []

    init(code: String, name: String, start: Date, budget: Double, tags: [String]) {
        self.code = code
        self.name = name
        self.start = start
        self.budget = budget
        self.tags = tags
    }
}

@Model
final class Stop {
    var city: String
    var order: Int
    var nights: Int
    var trip: Trip?

    init(city: String, order: Int, nights: Int) {
        self.city = city
        self.order = order
        self.nights = nights
    }
}

@MainActor
enum SwiftDataProbes {
    /// 2024-06-01T00:00:00Z
    static let base = Date(timeIntervalSince1970: 1_717_200_000)
    static func day(_ n: Int) -> Date { base.addingTimeInterval(Double(n) * 86_400) }

    static func seed(_ context: ModelContext) throws {
        let plan: [(String, String, Int, Double, [String], [(String, Int)])] = [
            ("PAR", "Paris weekend", 0, 850.0, ["city", "food"], [("Paris", 2), ("Versailles", 0)]),
            ("OSL", "Oslo fjords", 30, 2400.0, ["nature"], [("Oslo", 1), ("Bergen", 3), ("Flam", 1)]),
            ("ROM", "Rome history", 60, 1300.5, ["city", "history"], [("Rome", 4)]),
            ("TYO", "Tokyo lights", 90, 3999.99, ["city", "food", "tech"], [("Tokyo", 5), ("Kyoto", 2), ("Nara", 0)]),
            ("LIS", "Lisbon coast", 120, 640.0, [], []),
        ]
        for (code, name, offset, budget, tags, stops) in plan {
            let trip = Trip(code: code, name: name, start: day(offset), budget: budget, tags: tags)
            context.insert(trip)
            for (i, s) in stops.enumerated() {
                let stop = Stop(city: s.0, order: i + 1, nights: s.1)
                stop.trip = trip
                context.insert(stop)
            }
        }
        try context.save()
    }

    static func run() {
        let container: ModelContainer
        do {
            let config = ModelConfiguration(isStoredInMemoryOnly: true)
            container = try ModelContainer(for: Trip.self, Stop.self, migrationPlan: nil, configurations: config)
            try seed(container.mainContext)
        } catch {
            Probes.emit("swiftdata.setup", .o([("error", .s(String(describing: error)))]))
            return
        }
        let context = container.mainContext
        Probes.emit("swiftdata.setup", .o([("inMemory", .b(container.configurations.first?.isStoredInMemoryOnly ?? false)),
                                           ("autosave", .b(context.autosaveEnabled))]))

        Probes.run("swiftdata.counts") {
            .o([("trips", .i(try context.fetchCount(FetchDescriptor<Trip>()))),
                ("stops", .i(try context.fetchCount(FetchDescriptor<Stop>())))])
        }
        Probes.run("swiftdata.sortByName") {
            let trips = try context.fetch(FetchDescriptor<Trip>(sortBy: [SortDescriptor(\Trip.name)]))
            return .strings(trips.map { $0.code })
        }
        Probes.run("swiftdata.predicateBudget") {
            let minimum = 1000.0
            let d = FetchDescriptor<Trip>(predicate: #Predicate { $0.budget > minimum },
                                          sortBy: [SortDescriptor(\Trip.budget, order: .reverse)])
            return .strings(try context.fetch(d).map { "\($0.code):\($0.budget)" })
        }
        Probes.run("swiftdata.predicateString") {
            let d = FetchDescriptor<Trip>(predicate: #Predicate { $0.name.localizedStandardContains("o") },
                                          sortBy: [SortDescriptor(\Trip.code)])
            return .strings(try context.fetch(d).map { $0.code })
        }
        Probes.run("swiftdata.predicateDate") {
            let cutoff = day(60)
            let d = FetchDescriptor<Trip>(predicate: #Predicate { $0.start < cutoff }, sortBy: [SortDescriptor(\Trip.start)])
            return .strings(try context.fetch(d).map { $0.code })
        }
        Probes.run("swiftdata.predicateCompound") {
            let d = FetchDescriptor<Stop>(predicate: #Predicate { $0.nights >= 2 && $0.order == 1 },
                                          sortBy: [SortDescriptor(\Stop.city)])
            return .strings(try context.fetch(d).map { $0.city })
        }
        Probes.run("swiftdata.limitOffset") {
            var d = FetchDescriptor<Stop>(sortBy: [SortDescriptor(\Stop.nights, order: .reverse), SortDescriptor(\Stop.city)])
            d.fetchLimit = 3
            d.fetchOffset = 1
            return .strings(try context.fetch(d).map { "\($0.city):\($0.nights)" })
        }
        Probes.run("swiftdata.relationships") {
            let d = FetchDescriptor<Trip>(predicate: #Predicate { $0.code == "TYO" })
            guard let tokyo = try context.fetch(d).first else { return .null }
            let cities = tokyo.stops.sorted { $0.order < $1.order }.map { $0.city }
            let nights = tokyo.stops.reduce(0) { $0 + $1.nights }
            return .o([("cities", .strings(cities)), ("nights", .i(nights)), ("tags", .strings(tokyo.tags)),
                       ("inverse", .s(tokyo.stops.first?.trip?.code ?? "nil"))])
        }
        Probes.run("swiftdata.uniqueUpsert") {
            let duplicate = Trip(code: "PAR", name: "Paris again", start: day(5), budget: 900.0, tags: ["city"])
            context.insert(duplicate)
            try context.save()
            let d = FetchDescriptor<Trip>(predicate: #Predicate { $0.code == "PAR" })
            let rows = try context.fetch(d)
            return .o([("rows", .i(rows.count)), ("name", .s(rows.first?.name ?? "")),
                       ("trips", .i(try context.fetchCount(FetchDescriptor<Trip>())))])
        }
        Probes.run("swiftdata.cascadeDelete") {
            let d = FetchDescriptor<Trip>(predicate: #Predicate { $0.code == "OSL" })
            guard let oslo = try context.fetch(d).first else { return .null }
            let stopsBefore = try context.fetchCount(FetchDescriptor<Stop>())
            context.delete(oslo)
            try context.save()
            return .o([("stopsBefore", .i(stopsBefore)), ("stopsAfter", .i(try context.fetchCount(FetchDescriptor<Stop>()))),
                       ("tripsAfter", .i(try context.fetchCount(FetchDescriptor<Trip>())))])
        }
        Probes.run("swiftdata.batchDelete") {
            try context.delete(model: Stop.self, where: #Predicate { $0.nights == 0 })
            try context.save()
            let remaining = try context.fetch(FetchDescriptor<Stop>(sortBy: [SortDescriptor(\Stop.city)]))
            return .strings(remaining.map { $0.city })
        }
        Probes.run("swiftdata.changes") {
            let lisbon = try context.fetch(FetchDescriptor<Trip>(predicate: #Predicate { $0.code == "LIS" })).first
            lisbon?.budget = 700.0
            let changed = context.hasChanges
            let changedCount = context.changedModelsArray.count
            context.rollback()
            let after = try context.fetch(FetchDescriptor<Trip>(predicate: #Predicate { $0.code == "LIS" })).first?.budget ?? -1
            return .o([("hasChanges", .b(changed)), ("changedModels", .i(changedCount)), ("budgetAfterRollback", .d(after))])
        }
    }
}
