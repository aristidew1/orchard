// Unit tests whose *outcomes* are compared between Apple's simulator and the Linux backend:
// the expected-pass tests must pass, `testIntentionalFailure` must fail with the same message,
// `testSkipped` must be reported as skipped.

import XCTest
import Testing
@testable import ProbeKit

final class ProbeKitTests: XCTestCase {
    func testJSONRoundTrip() throws {
        struct S: Codable, Equatable { var a: Int; var b: String }
        let data = try JSONEncoder().encode(S(a: 1, b: "x"))
        XCTAssertEqual(try JSONDecoder().decode(S.self, from: data), S(a: 1, b: "x"))
    }

    func testDateMath() {
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = TimeZone(identifier: "UTC")!
        let next = cal.date(byAdding: .day, value: 1, to: Date(timeIntervalSince1970: 1_709_214_330))!
        XCTAssertEqual(cal.component(.day, from: next), 1)
        XCTAssertEqual(cal.component(.month, from: next), 3)
    }

    func testAsyncAwait() async throws {
        let value = await Task.detached { 21 * 2 }.value
        XCTAssertEqual(value, 42)
    }

    @MainActor
    func testMainActorProbeCore() {
        XCTAssertEqual(PV.a([.i(1), .s("a\"b"), .b(true), .null]).json, #"[1,"a\"b",true,null]"#)
    }

    func testExpectation() {
        let exp = expectation(description: "async callback")
        DispatchQueue.global().asyncAfter(deadline: .now() + 0.05) { exp.fulfill() }
        wait(for: [exp], timeout: 2)
    }

    func testExpectedFailureIsReported() {
        XCTExpectFailure("known issue") {
            XCTAssertEqual(1, 2)
        }
    }

    func testSkipped() throws {
        throw XCTSkip("skipped on purpose")
    }

    func testIntentionalFailure() {
        XCTAssertEqual("apple", "orchard", "intentional failure for reporting parity")
    }

    func testPerformanceSort() {
        let input = (0..<10_000).map { ($0 * 7919) % 10_007 }
        measure { _ = input.sorted() }
    }
}

@Suite struct ProbeKitSwiftTesting {
    @Test func addition() { #expect(1 + 1 == 2) }

    @Test(arguments: [1, 2, 3]) func positive(_ n: Int) { #expect(n > 0) }

    @Test func throwsError() {
        #expect(throws: (any Error).self) { try JSONDecoder().decode(Int.self, from: Data("x".utf8)) }
    }
}
