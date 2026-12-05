// Combine: subjects and synchronous operator chains (no schedulers, so the order is fixed).

import Combine

enum CombineLabError: Error {
    case bad(Int)
}

/// Requests a limited demand and adds more after the second value.
final class CountingSubscriber: Subscriber {
    typealias Input = Int
    typealias Failure = Never
    var received: [Int] = []
    var subscription: (any Subscription)?
    func receive(subscription: any Subscription) {
        self.subscription = subscription
        subscription.request(.max(2))
    }
    func receive(_ input: Int) -> Subscribers.Demand {
        received.append(input)
        return input == 2 ? .max(1) : .none
    }
    func receive(completion: Subscribers.Completion<Never>) {
        received.append(-1)
    }
}

@MainActor
enum CombineProbes {
    static func run() {
        Probes.run("combine.passthroughChain") {
            let subject = PassthroughSubject<Int, Never>()
            var bag = Set<AnyCancellable>()
            var collected: [[Int]] = []
            var tripled: [Int] = []
            var completion = "none"
            subject
                .map { $0 * 2 }
                .filter { $0 > 2 }
                .collect()
                .sink(receiveCompletion: { _ in completion = "finished" }, receiveValue: { collected.append($0) })
                .store(in: &bag)
            subject
                .map { $0 * 3 }
                .filter { $0 % 2 == 1 }
                .sink { tripled.append($0) }
                .store(in: &bag)
            for i in 1...5 {
                subject.send(i)
            }
            let beforeCompletion = collected.count
            subject.send(completion: .finished)
            subject.send(99)  // ignored after completion
            return .o([("collected", .a(collected.map { .ints($0) })), ("beforeCompletion", .i(beforeCompletion)),
                       ("tripledOdd", .ints(tripled)), ("completion", .s(completion))])
        }
        Probes.run("combine.currentValue") {
            let subject = CurrentValueSubject<String, Never>("a")
            var seen: [String] = []
            let c = subject.removeDuplicates().sink { seen.append($0) }
            subject.send("a")
            subject.send("b")
            subject.send("b")
            subject.value = "c"
            c.cancel()
            subject.send("d")  // after cancel
            return .o([("seen", .strings(seen)), ("value", .s(subject.value))])
        }
        Probes.run("combine.operators") {
            var out: [String] = []
            _ = [1, 2, 3, 4].publisher.scan(0, +).sink { out.append("scan:\($0)") }
            _ = [5, 1, 4].publisher.reduce(0, +).sink { out.append("reduce:\($0)") }
            _ = Just(7).map { $0 * 6 }.sink { out.append("just:\($0)") }
            _ = [1, 2, 3].publisher.zip(["a", "b"].publisher).sink { out.append("zip:\($0.0)\($0.1)") }
            _ = [1, 2].publisher.merge(with: [10, 20].publisher).sink { out.append("merge:\($0)") }
            _ = (1...10).publisher.dropFirst(2).prefix(3).sink { out.append("window:\($0)") }
            _ = ["x", "y"].publisher.first().sink { out.append("first:\($0)") }
            _ = [3, 1, 2].publisher.max().sink { out.append("max:\($0)") }
            _ = [1, 2, 3].publisher.flatMap { n in [n, n * 10].publisher }.sink { out.append("flatMap:\($0)") }
            return .strings(out)
        }
        Probes.run("combine.combineLatest") {
            let a = PassthroughSubject<Int, Never>()
            let b = PassthroughSubject<String, Never>()
            var out: [String] = []
            let c = a.combineLatest(b).sink { out.append("\($0.0)\($0.1)") }
            a.send(1)
            b.send("x")
            a.send(2)
            b.send("y")
            c.cancel()
            return .strings(out)
        }
        Probes.run("combine.errors") {
            var out: [String] = []
            _ = [1, 2, 3].publisher
                .tryMap { v -> Int in
                    if v == 2 { throw CombineLabError.bad(v) }
                    return v * 100
                }
                .sink(receiveCompletion: { completion in
                    switch completion {
                    case .finished: out.append("finished")
                    case .failure(let error): out.append("failure:\(error)")
                    }
                }, receiveValue: { out.append("value:\($0)") })
            _ = Fail<Int, CombineLabError>(error: .bad(9))
                .catch { _ in Just(-1) }
                .sink { out.append("caught:\($0)") }
            _ = Fail<Int, CombineLabError>(error: .bad(3))
                .replaceError(with: 0)
                .sink { out.append("replaced:\($0)") }
            return .strings(out)
        }
        Probes.run("combine.demand") {
            let subscriber = CountingSubscriber()
            (1...10).publisher.subscribe(subscriber)
            return .ints(subscriber.received)
        }
    }
}
