import XCTest

final class ProbeKitUITests: XCTestCase {
    override func setUpWithError() throws {
        continueAfterFailure = false
    }

    func testTapIncrementsCounter() throws {
        let app = XCUIApplication()
        app.launch()
        let button = app.buttons["tapButton"]
        XCTAssertTrue(button.waitForExistence(timeout: 10))
        button.tap()
        button.tap()
        XCTAssertEqual(app.staticTexts["countLabel"].label, "Count: 2")
    }

    func testProbesFinish() throws {
        let app = XCUIApplication()
        app.launch()
        let done = app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH 'Done:'")).firstMatch
        XCTAssertTrue(done.waitForExistence(timeout: 60))
    }
}
