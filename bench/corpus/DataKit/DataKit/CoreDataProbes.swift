// Core Data: a compiled .xcdatamodeld (Author <-->> Book, Xcode-generated classes), a fresh SQLite store
// in the temporary directory, fetches with sort descriptors and predicates, dictionary results,
// NSFetchedResultsController sections, batch requests, uniqueness constraints and delete rules.
// All data is fixed (dates are constants), so two conforming implementations print the same values.

import CoreData
import Foundation

extension PV {
    static func ints(_ xs: [Int]) -> PV { .a(xs.map { .i($0) }) }
}

@MainActor
enum CoreDataProbes {
    /// 2024-02-29T13:45:30Z
    static let base = Date(timeIntervalSince1970: 1_709_214_330)
    static func day(_ n: Int) -> Date { base.addingTimeInterval(Double(n) * 86_400) }

    /// Xcode's generated `fetchRequest()` is overloaded with NSManagedObject's untyped one; the return type picks it.
    static func bookRequest() -> NSFetchRequest<Book> { Book.fetchRequest() }
    static func authorRequest() -> NSFetchRequest<Author> { Author.fetchRequest() }

    static var storeURL: URL {
        URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("DataKit-probes.sqlite")
    }

    static func makeContainer() throws -> NSPersistentContainer {
        let url = storeURL
        for suffix in ["", "-wal", "-shm"] {
            try? FileManager.default.removeItem(atPath: url.path + suffix)
        }
        let container = NSPersistentContainer(name: "DataKit")
        let description = NSPersistentStoreDescription(url: url)
        description.type = NSSQLiteStoreType
        description.shouldAddStoreAsynchronously = false
        container.persistentStoreDescriptions = [description]
        var loadError: Error?
        container.loadPersistentStores { _, error in
            loadError = error
        }
        if let loadError {
            throw loadError
        }
        container.viewContext.mergePolicy = NSMergeByPropertyObjectTrumpMergePolicy
        return container
    }

    @discardableResult
    static func book(_ ctx: NSManagedObjectContext, _ title: String, _ genre: String, pages: Int32, price: String?,
                     published: Date?, isbn: String, author: Author?) -> Book {
        let b = Book(context: ctx)
        b.title = title
        b.genre = genre
        b.pages = pages
        b.price = price.map { NSDecimalNumber(string: $0) }
        b.published = published
        b.isbn = isbn
        b.author = author
        return b
    }

    static func seed(_ ctx: NSManagedObjectContext) throws {
        let ada = Author(context: ctx)
        ada.name = "Ada Lovelace"
        ada.born = Date(timeIntervalSince1970: -4_861_728_000)  // 1815-12-10
        ada.rating = NSDecimalNumber(string: "4.75")
        ada.score = 9.5
        ada.yearsActive = 12
        ada.active = false
        ada.avatar = Data([0xDE, 0xAD, 0xBE, 0xEF])
        ada.identifier = UUID(uuidString: "11111111-2222-3333-4444-555555555555")
        ada.homepage = URL(string: "https://example.com/ada")

        let grace = Author(context: ctx)
        grace.name = "Grace Hopper"
        grace.born = Date(timeIntervalSince1970: -1_990_137_600)  // 1906-12-09
        grace.rating = NSDecimalNumber(string: "4.9")
        grace.score = 9.75
        grace.yearsActive = 42
        grace.identifier = UUID(uuidString: "22222222-3333-4444-5555-666666666666")

        let alan = Author(context: ctx)
        alan.name = "Alan Turing"
        alan.born = Date(timeIntervalSince1970: -1_815_350_400)  // 1912-06-23
        alan.rating = NSDecimalNumber(string: "4.5")
        alan.score = 9.0
        alan.yearsActive = 22

        let edsger = Author(context: ctx)
        edsger.name = "Edsger Dijkstra"
        edsger.born = Date(timeIntervalSince1970: -1_251_072_000)  // 1930-05-11
        edsger.rating = NSDecimalNumber(string: "4.2")
        edsger.score = 8.5
        edsger.yearsActive = 40

        book(ctx, "Notes on the Analytical Engine", "science", pages: 66, price: "12.50", published: day(-100), isbn: "isbn-001", author: ada)
        book(ctx, "The Thinking Machine", "fiction", pages: 320, price: "19.99", published: day(-50), isbn: "isbn-002", author: ada)
        book(ctx, "Compiling for Humans", "science", pages: 480, price: "45.00", published: day(-20), isbn: "isbn-003", author: grace)
        book(ctx, "the art of debugging", "essays", pages: 210, price: "9.95", published: day(-10), isbn: "isbn-004", author: grace)
        book(ctx, "COBOL Diaries", "essays", pages: 150, price: "7.25", published: day(-5), isbn: "isbn-005", author: grace)
        book(ctx, "On Computable Numbers", "science", pages: 36, price: "5.00", published: day(-200), isbn: "isbn-006", author: alan)
        book(ctx, "Imitation Games 2", "fiction", pages: 512, price: "24.50", published: day(-1), isbn: "isbn-007", author: alan)
        book(ctx, "Orphan Pages", "fiction", pages: 99, price: nil, published: nil, isbn: "isbn-008", author: nil)
        try ctx.save()
    }

    static func titles(_ ctx: NSManagedObjectContext, _ predicate: NSPredicate?, sort: [NSSortDescriptor]? = nil) throws -> [String] {
        let r = bookRequest()
        r.predicate = predicate
        r.sortDescriptors = sort ?? [NSSortDescriptor(key: "isbn", ascending: true)]
        return try ctx.fetch(r).map { $0.title ?? "<nil>" }
    }

    static func authorNames(_ ctx: NSManagedObjectContext, _ predicate: NSPredicate) throws -> [String] {
        let r = authorRequest()
        r.predicate = predicate
        r.sortDescriptors = [NSSortDescriptor(key: "name", ascending: true)]
        return try ctx.fetch(r).map { $0.name ?? "<nil>" }
    }

    static func run() {
        let container: NSPersistentContainer
        do {
            container = try makeContainer()
            try seed(container.viewContext)
        } catch {
            Probes.emit("coredata.setup", .o([("error", .s(String(describing: error)))]))
            return
        }
        let ctx = container.viewContext
        Probes.emit("coredata.setup", .o([("stores", .i(container.persistentStoreCoordinator.persistentStores.count)),
                                          ("storeType", .s(container.persistentStoreCoordinator.persistentStores.first?.type ?? "none")),
                                          ("modelName", .s(container.name))]))
        model(container)
        attributes(container)
        fetching(ctx)
        predicates(ctx)
        aggregates(ctx)
        fetchedResults(ctx)
        objectLifecycle(ctx)
        constraints(container)
        batches(container)
        deleteRules(ctx)
    }

    // MARK: model

    static func model(_ container: NSPersistentContainer) {
        let model = container.managedObjectModel
        Probes.run("coredata.model.entities") {
            let entities = model.entities.sorted { ($0.name ?? "") < ($1.name ?? "") }
            return .a(entities.map { e in
                .o([("name", .s(e.name ?? "")), ("class", .s(e.managedObjectClassName ?? "")),
                    ("attributes", .strings(e.attributesByName.keys.sorted())),
                    ("relationships", .strings(e.relationshipsByName.keys.sorted()))])
            })
        }
        Probes.run("coredata.model.attributeTypes") {
            let author = model.entitiesByName["Author"]!
            return .o(author.attributesByName.keys.sorted().map { name in
                let a = author.attributesByName[name]!
                let defaultValue: PV = a.defaultValue.map { PV.s(String(describing: $0)) } ?? PV.null
                return (name, PV.o([("type", .i(Int(a.attributeType.rawValue))), ("optional", .b(a.isOptional)),
                                    ("valueClass", .s(a.attributeValueClassName ?? "nil")), ("default", defaultValue)]))
            })
        }
        Probes.run("coredata.model.relationships") {
            let author = model.entitiesByName["Author"]!
            let book = model.entitiesByName["Book"]!
            let books = author.relationshipsByName["books"]!
            let owner = book.relationshipsByName["author"]!
            return .o([("books.toMany", .b(books.isToMany)), ("books.ordered", .b(books.isOrdered)),
                       ("books.deleteRule", .i(Int(books.deleteRule.rawValue))),
                       ("books.inverse", .s(books.inverseRelationship?.name ?? "nil")),
                       ("books.destination", .s(books.destinationEntity?.name ?? "nil")),
                       ("author.toMany", .b(owner.isToMany)), ("author.maxCount", .i(owner.maxCount)),
                       ("author.deleteRule", .i(Int(owner.deleteRule.rawValue)))])
        }
        Probes.run("coredata.model.indexesAndConstraints") {
            let book = model.entitiesByName["Book"]!
            return .o([("indexes", .a(book.indexes.map { idx in
                            .o([("name", .s(idx.name)),
                                ("elements", .strings(idx.elements.map { "\($0.propertyName ?? "?"):\($0.collationType.rawValue):\($0.isAscending)" }))])
                        })),
                       ("uniqueness", .a(book.uniquenessConstraints.map { group in .strings(group.compactMap { $0 as? String }) }))])
        }
    }

    // MARK: attributes round trip (new context, values read back from SQLite)

    static func attributes(_ container: NSPersistentContainer) {
        Probes.run("coredata.attributes.roundTrip") {
            let ctx = container.newBackgroundContext()
            var result: PV = .null
            var thrown: Error?
            ctx.performAndWait {
                do {
                    let r = authorRequest()
                    r.predicate = NSPredicate(format: "name == %@", "Ada Lovelace")
                    guard let ada = try ctx.fetch(r).first else { return }
                    let avatar = (ada.avatar ?? Data()).map { String(format: "%02x", $0) }.joined()
                    result = .o([("name", .s(ada.name ?? "")), ("born", .d(ada.born?.timeIntervalSince1970 ?? .nan)),
                                 ("rating", .s(ada.rating?.description ?? "nil")), ("score", .d(ada.score)),
                                 ("yearsActive", .i(Int(ada.yearsActive))), ("active", .b(ada.active)),
                                 ("avatar", .s(avatar)), ("identifier", .s(ada.identifier?.uuidString ?? "nil")),
                                 ("homepage", .s(ada.homepage?.absoluteString ?? "nil")),
                                 ("books", .i(ada.books?.count ?? -1)), ("isFault", .b(ada.isFault))])
                } catch {
                    thrown = error
                }
            }
            if let thrown { throw thrown }
            return result
        }
        Probes.run("coredata.attributes.defaults") {
            let ctx = container.newBackgroundContext()
            var result: PV = .null
            ctx.performAndWait {
                let fresh = Book(context: ctx)
                result = .o([("genre", .s(fresh.genre ?? "nil")), ("pages", .i(Int(fresh.pages))),
                             ("price", .s(fresh.price?.description ?? "nil")), ("title", .s(fresh.title ?? "nil")),
                             ("published", .b(fresh.published == nil)), ("inserted", .b(fresh.isInserted))])
                ctx.rollback()
            }
            return result
        }
    }

    // MARK: fetching

    static func fetching(_ ctx: NSManagedObjectContext) {
        Probes.run("coredata.counts") {
            let books = try ctx.count(for: bookRequest())
            let authors = try ctx.count(for: authorRequest())
            let r = bookRequest()
            r.predicate = NSPredicate(format: "genre == %@", "fiction")
            let fiction = try ctx.count(for: r)
            let ids = NSFetchRequest<NSManagedObjectID>(entityName: "Book")
            ids.resultType = .managedObjectIDResultType
            let idCount = try ctx.fetch(ids).count
            let countRequest = NSFetchRequest<NSNumber>(entityName: "Book")
            countRequest.resultType = .countResultType
            let counted = try ctx.fetch(countRequest).first?.intValue ?? -1
            return .o([("books", .i(books)), ("authors", .i(authors)), ("fiction", .i(fiction)), ("objectIDs", .i(idCount)),
                       ("countResultType", .i(counted))])
        }
        Probes.run("coredata.sort.binary") {
            .strings(try titles(ctx, nil, sort: [NSSortDescriptor(key: "title", ascending: true)]))
        }
        Probes.run("coredata.sort.caseInsensitive") {
            .strings(try titles(ctx, nil, sort: [NSSortDescriptor(key: "title", ascending: true,
                                                                  selector: #selector(NSString.caseInsensitiveCompare(_:)))]))
        }
        Probes.run("coredata.sort.multiKey") {
            let r = bookRequest()
            r.sortDescriptors = [NSSortDescriptor(key: "genre", ascending: true), NSSortDescriptor(key: "pages", ascending: false)]
            return .strings(try ctx.fetch(r).map { "\($0.genre ?? ""):\($0.pages)" })
        }
        Probes.run("coredata.sort.keyPathAndNil") {
            let r = bookRequest()
            r.sortDescriptors = [NSSortDescriptor(key: "author.name", ascending: false), NSSortDescriptor(key: "published", ascending: true)]
            return .strings(try ctx.fetch(r).map { $0.isbn ?? "" })
        }
        Probes.run("coredata.limitOffset") {
            let r = bookRequest()
            r.sortDescriptors = [NSSortDescriptor(key: "pages", ascending: true)]
            r.fetchLimit = 3
            r.fetchOffset = 2
            let page = try ctx.fetch(r).map { Int($0.pages) }
            let batched = bookRequest()
            batched.sortDescriptors = [NSSortDescriptor(key: "isbn", ascending: true)]
            batched.fetchBatchSize = 2
            let all = try ctx.fetch(batched)
            return .o([("page", .ints(page)), ("batchedCount", .i(all.count)), ("batchedLast", .s(all.last?.isbn ?? ""))])
        }
    }

    static func predicates(_ ctx: NSManagedObjectContext) {
        let bookCases: [(String, NSPredicate)] = [
            ("pages > 300", NSPredicate(format: "pages > 300")),
            ("title BEGINSWITH[c] 'the'", NSPredicate(format: "title BEGINSWITH[c] %@", "the")),
            ("author.name == 'Grace Hopper'", NSPredicate(format: "author.name == %@", "Grace Hopper")),
            ("price >= 20", NSPredicate(format: "price >= %@", NSDecimalNumber(string: "20"))),
            ("published < day(-30)", NSPredicate(format: "published < %@", day(-30) as NSDate)),
            ("genre IN essays,fiction", NSPredicate(format: "genre IN %@", ["essays", "fiction"] as NSArray)),
            ("author == nil", NSPredicate(format: "author == nil")),
            ("title CONTAINS[cd] 'DEBUG'", NSPredicate(format: "title CONTAINS[cd] %@", "DEBUG")),
            ("title LIKE[c] '*games*'", NSPredicate(format: "title LIKE[c] %@", "*games*")),
            ("title MATCHES '.*[0-9].*'", NSPredicate(format: "title MATCHES %@", ".*[0-9].*")),
            // `BETWEEN %@` with an NSArray of numbers raises in Core Data's SQLite translation on iOS
            // ("-[__NSCFNumber constantValue]: unrecognized selector", orchard reference run); the literal form is valid.
            ("pages BETWEEN 100,400", NSPredicate(format: "pages BETWEEN {100, 400}")),
            ("NOT genre == science AND pages < 300", NSPredicate(format: "NOT (genre == 'science') AND pages < 300")),
            ("compound OR", NSCompoundPredicate(orPredicateWithSubpredicates: [
                NSPredicate(format: "pages < 50"), NSPredicate(format: "price > 40")])),
        ]
        for (name, predicate) in bookCases {
            Probes.run("coredata.predicate.book[\(name)]") { .strings(try titles(ctx, predicate)) }
        }
        let authorCases: [(String, NSPredicate)] = [
            ("books.@count >= 2", NSPredicate(format: "books.@count >= 2")),
            ("ANY books.genre == fiction", NSPredicate(format: "ANY books.genre == %@", "fiction")),
            ("SUBQUERY pages > 400", NSPredicate(format: "SUBQUERY(books, $b, $b.pages > 400).@count > 0")),
            ("books.@sum.pages > 500", NSPredicate(format: "books.@sum.pages > 500")),
            ("rating > 4.5", NSPredicate(format: "rating > %@", NSDecimalNumber(string: "4.5"))),
            ("born < 1900", NSPredicate(format: "born < %@", Date(timeIntervalSince1970: -2_208_988_800) as NSDate)),
            ("books.@count == 0", NSPredicate(format: "books.@count == 0")),
        ]
        for (name, predicate) in authorCases {
            Probes.run("coredata.predicate.author[\(name)]") { .strings(try authorNames(ctx, predicate)) }
        }
        Probes.run("coredata.predicate.formats") {
            .strings([NSPredicate(format: "pages > %d AND title BEGINSWITH[c] %@", 10, "x").predicateFormat,
                      NSPredicate(format: "genre IN %@", ["a", "b"] as NSArray).predicateFormat,
                      NSPredicate(format: "SUBQUERY(books, $b, $b.pages > 400).@count > 0").predicateFormat])
        }
    }

    static func aggregates(_ ctx: NSManagedObjectContext) {
        Probes.run("coredata.dictionaryResults.groupBy") {
            let r = NSFetchRequest<NSDictionary>(entityName: "Book")
            r.resultType = .dictionaryResultType
            let count = NSExpressionDescription()
            count.name = "count"
            count.expression = NSExpression(forFunction: "count:", arguments: [NSExpression(forKeyPath: "isbn")])
            count.expressionResultType = .integer64AttributeType
            let pages = NSExpressionDescription()
            pages.name = "pages"
            pages.expression = NSExpression(forFunction: "sum:", arguments: [NSExpression(forKeyPath: "pages")])
            pages.expressionResultType = .integer64AttributeType
            let maxPrice = NSExpressionDescription()
            maxPrice.name = "maxPrice"
            maxPrice.expression = NSExpression(forFunction: "max:", arguments: [NSExpression(forKeyPath: "price")])
            maxPrice.expressionResultType = .decimalAttributeType
            r.propertiesToFetch = ["genre", count, pages, maxPrice]
            r.propertiesToGroupBy = ["genre"]
            r.sortDescriptors = [NSSortDescriptor(key: "genre", ascending: true)]
            return .strings(try ctx.fetch(r).map { row in
                let genre = row["genre"] as? String ?? "?"
                let c = (row["count"] as? NSNumber)?.intValue ?? -1
                let p = (row["pages"] as? NSNumber)?.intValue ?? -1
                let m = (row["maxPrice"] as? NSNumber)?.description ?? "nil"
                return "\(genre):\(c):\(p):\(m)"
            })
        }
        Probes.run("coredata.dictionaryResults.distinct") {
            let r = NSFetchRequest<NSDictionary>(entityName: "Book")
            r.resultType = .dictionaryResultType
            r.propertiesToFetch = ["genre"]
            r.returnsDistinctResults = true
            r.sortDescriptors = [NSSortDescriptor(key: "genre", ascending: false)]
            return .strings(try ctx.fetch(r).compactMap { $0["genre"] as? String })
        }
        Probes.run("coredata.keyPathAggregates") {
            let r = authorRequest()
            r.predicate = NSPredicate(format: "name == %@", "Grace Hopper")
            guard let grace = try ctx.fetch(r).first, let books = grace.books else { return .null }
            return .o([("sumPages", .s((books.value(forKeyPath: "@sum.pages") as? NSNumber)?.description ?? "nil")),
                       ("maxPrice", .s((books.value(forKeyPath: "@max.price") as? NSNumber)?.description ?? "nil")),
                       ("titles", .strings((books.value(forKeyPath: "title") as? Set<String> ?? []).sorted()))])
        }
    }

    static func fetchedResults(_ ctx: NSManagedObjectContext) {
        Probes.run("coredata.fetchedResultsController") {
            let r = bookRequest()
            r.sortDescriptors = [NSSortDescriptor(key: "genre", ascending: true), NSSortDescriptor(key: "title", ascending: true)]
            let frc = NSFetchedResultsController(fetchRequest: r, managedObjectContext: ctx, sectionNameKeyPath: "genre", cacheName: nil)
            try frc.performFetch()
            let sections = frc.sections ?? []
            let names: [String] = sections.map { $0.name }
            let counts: [Int] = sections.map { $0.numberOfObjects }
            let first: Book = frc.object(at: IndexPath(row: 0, section: 1))
            var lastPath: [Int] = []
            if let last = frc.fetchedObjects?.last, let path = frc.indexPath(forObject: last) {
                lastPath = [path.section, path.row]
            }
            let indexTitle: String = frc.sectionIndexTitle(forSectionName: "science") ?? "nil"
            let fetched: Int = frc.fetchedObjects?.count ?? -1
            return .o([("sections", .strings(names)), ("counts", .ints(counts)),
                       ("indexTitles", .strings(frc.sectionIndexTitles)), ("indexTitle", .s(indexTitle)),
                       ("section1Row0", .s(first.title ?? "")), ("lastIndexPath", .ints(lastPath)),
                       ("fetched", .i(fetched))])
        }
    }

    static func objectLifecycle(_ ctx: NSManagedObjectContext) {
        Probes.run("coredata.objectIDs") {
            let temp = Author(context: ctx)
            temp.name = "Temporary"
            let wasTemporary = temp.objectID.isTemporaryID
            let inserted = ctx.insertedObjects.count
            let hadChanges = ctx.hasChanges
            var saved: [String] = []
            let token = NotificationCenter.default.addObserver(forName: .NSManagedObjectContextDidSave, object: ctx, queue: nil) { note in
                let inserted = (note.userInfo?[NSInsertedObjectsKey] as? Set<NSManagedObject>)?.count ?? 0
                saved.append("didSave inserted=\(inserted)")
            }
            try ctx.save()
            NotificationCenter.default.removeObserver(token)
            let uri = temp.objectID.uriRepresentation()
            let isPermanent = !temp.objectID.isTemporaryID
            ctx.delete(temp)
            try ctx.save()
            return .o([("temporaryBeforeSave", .b(wasTemporary)), ("permanentAfterSave", .b(isPermanent)),
                       ("insertedBeforeSave", .i(inserted)), ("hadChanges", .b(hadChanges)),
                       ("uriScheme", .s(uri.scheme ?? "")), ("uriEntity", .s(uri.pathComponents.dropLast().last ?? "")),
                       ("notifications", .strings(saved)), ("hasChangesAfter", .b(ctx.hasChanges))])
        }
        Probes.run("coredata.faultsAndRefresh") {
            let r = bookRequest()
            r.predicate = NSPredicate(format: "isbn == %@", "isbn-002")
            r.returnsObjectsAsFaults = true
            guard let b = try ctx.fetch(r).first else { return .null }
            b.pages = 999
            let changedKeys = b.changedValues().keys.sorted()
            ctx.refresh(b, mergeChanges: false)
            return .o([("changedKeys", .strings(changedKeys)), ("pagesAfterRefresh", .i(Int(b.pages))),
                       ("hasChanges", .b(ctx.hasChanges))])
        }
    }

    static func constraints(_ container: NSPersistentContainer) {
        Probes.run("coredata.uniqueness.errorPolicy") {
            let ctx = container.newBackgroundContext()
            ctx.mergePolicy = NSErrorMergePolicy
            var outcome: PV = .null
            ctx.performAndWait {
                book(ctx, "Duplicate (rejected)", "fiction", pages: 1, price: nil, published: nil, isbn: "isbn-001", author: nil)
                do {
                    try ctx.save()
                    outcome = .s("saved")
                } catch {
                    let error = error as NSError
                    outcome = .o([("domain", .s(error.domain)), ("code", .i(error.code)),
                                  ("isConstraintMergeError", .b(error.code == NSManagedObjectConstraintMergeError))])
                }
                ctx.rollback()
            }
            return outcome
        }
        Probes.run("coredata.uniqueness.objectTrump") {
            let ctx = container.newBackgroundContext()
            ctx.mergePolicy = NSMergeByPropertyObjectTrumpMergePolicy
            var outcome: PV = .null
            var thrown: Error?
            ctx.performAndWait {
                book(ctx, "Notes (revised)", "science", pages: 70, price: "13.00", published: day(-100), isbn: "isbn-001", author: nil)
                do {
                    try ctx.save()
                    let r = bookRequest()
                    r.predicate = NSPredicate(format: "isbn == %@", "isbn-001")
                    let rows = try ctx.fetch(r)
                    outcome = .o([("rows", .i(rows.count)), ("title", .s(rows.first?.title ?? "")),
                                  ("pages", .i(Int(rows.first?.pages ?? -1))),
                                  ("total", .i(try ctx.count(for: bookRequest())))])
                } catch {
                    thrown = error
                }
            }
            if let thrown { throw thrown }
            return outcome
        }
    }

    static func batches(_ container: NSPersistentContainer) {
        let ctx = container.viewContext
        Probes.run("coredata.batch.update") {
            let update = NSBatchUpdateRequest(entityName: "Book")
            update.predicate = NSPredicate(format: "genre == %@", "essays")
            update.propertiesToUpdate = ["pages": NSExpression(format: "pages + 10")]
            update.resultType = .updatedObjectsCountResultType
            let result = try ctx.execute(update) as? NSBatchUpdateResult
            ctx.refreshAllObjects()
            let essays = bookRequest()
            essays.predicate = NSPredicate(format: "genre == %@", "essays")
            essays.sortDescriptors = [NSSortDescriptor(key: "isbn", ascending: true)]
            let pages: [Int] = try ctx.fetch(essays).map { Int($0.pages) }
            return .o([("updated", .i((result?.result as? NSNumber)?.intValue ?? -1)), ("pages", .ints(pages))])
        }
        Probes.run("coredata.batch.insert") {
            let rows: [[String: Any]] = [
                ["title": "Batch One", "genre": "poetry", "pages": 40, "isbn": "isbn-101"],
                ["title": "Batch Two", "genre": "poetry", "pages": 60, "isbn": "isbn-102"],
                ["title": "Batch Three", "genre": "poetry", "pages": 80, "isbn": "isbn-103"],
            ]
            let insert = NSBatchInsertRequest(entityName: "Book", objects: rows)
            insert.resultType = .count
            let result = try ctx.execute(insert) as? NSBatchInsertResult
            let r = bookRequest()
            r.predicate = NSPredicate(format: "genre == %@", "poetry")
            return .o([("inserted", .i((result?.result as? NSNumber)?.intValue ?? -1)), ("poetry", .i(try ctx.count(for: r)))])
        }
        Probes.run("coredata.batch.delete") {
            let fetch = NSFetchRequest<NSFetchRequestResult>(entityName: "Book")
            fetch.predicate = NSPredicate(format: "pages < 70")
            let delete = NSBatchDeleteRequest(fetchRequest: fetch)
            delete.resultType = .resultTypeCount
            let result = try ctx.execute(delete) as? NSBatchDeleteResult
            ctx.reset()
            return .o([("deleted", .i((result?.result as? NSNumber)?.intValue ?? -1)),
                       ("remaining", .i(try ctx.count(for: bookRequest())))])
        }
    }

    static func deleteRules(_ ctx: NSManagedObjectContext) {
        Probes.run("coredata.deleteRules") {
            let authors = authorRequest()
            authors.predicate = NSPredicate(format: "name == %@", "Grace Hopper")
            guard let grace = try ctx.fetch(authors).first else { return .null }
            let before = try ctx.count(for: bookRequest())
            let graceBooks = grace.books?.count ?? -1
            ctx.delete(grace)  // cascade: her books go too
            try ctx.save()
            let afterCascade = try ctx.count(for: bookRequest())
            let r = bookRequest()
            r.predicate = NSPredicate(format: "isbn == %@", "isbn-002")
            guard let thinking = try ctx.fetch(r).first, let ada = thinking.author else { return .null }
            let adaBefore = ada.books?.count ?? -1
            ctx.delete(thinking)  // nullify: Ada keeps existing with one book fewer
            try ctx.save()
            return .o([("booksBefore", .i(before)), ("graceBooks", .i(graceBooks)), ("afterCascade", .i(afterCascade)),
                       ("adaBefore", .i(adaBefore)), ("adaAfter", .i(ada.books?.count ?? -1)),
                       ("authorsLeft", .i(try ctx.count(for: authorRequest())))])
        }
    }
}
