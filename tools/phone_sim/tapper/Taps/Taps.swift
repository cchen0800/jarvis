import XCTest

/// Taps for the simulator, since simctl has none. sim.sh runs this one test
/// with the step in the environment: STEP, and for some steps NAME, APP
/// (a bundle id) or AT ("x,y" in points, from the top left of the screen).
final class Taps: XCTestCase {
    let env = ProcessInfo.processInfo.environment
    let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")

    func value(_ key: String) -> String? { env[key].flatMap { $0.isEmpty ? nil : $0 } }

    func testStep() throws {
        let app = XCUIApplication(bundleIdentifier: value("APP") ?? "com.apple.mobilesafari")
        let out = URL(fileURLWithPath: value("OUT") ?? NSTemporaryDirectory())
        let numbers = (value("AT") ?? "").split(separator: ",").compactMap { Double($0) }
        func point(_ x: Double, _ y: Double) -> XCUICoordinate {
            app.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: x, dy: y))
        }
        switch value("STEP") ?? "" {
        case "tree":
            // Every element the app shows, with its frame, to find what to tap.
            try app.debugDescription.write(to: out.appendingPathComponent("tree.txt"), atomically: true, encoding: .utf8)
        case "tap":
            if numbers.count == 2 {
                point(numbers[0], numbers[1]).tap()
            } else if let name = value("NAME") {
                let found = app.descendants(matching: .any)
                    .matching(NSPredicate(format: "label == %@ OR identifier == %@", name, name)).firstMatch
                XCTAssertTrue(found.waitForExistence(timeout: 6), "nothing is named \(name)")
                found.tap()
            } else {
                XCTFail("tap needs NAME or AT")
            }
        case "drag":
            // AT is "x,y,dy": press at x,y and drag dy points down (negative is up).
            XCTAssertEqual(numbers.count, 3, "drag needs AT x,y,dy")
            point(numbers[0], numbers[1]).press(forDuration: 0.05, thenDragTo: point(numbers[0], numbers[1] + numbers[2]))
        case "icon":
            // The icon may be on another Home Screen page: an icon on a page
            // that is not showing has a frame outside the screen.
            XCUIDevice.shared.press(.home)
            sleep(2)
            let name = value("NAME") ?? "Jarvis"
            let screen = springboard.frame
            for _ in 0..<4 {
                let icons = springboard.icons.matching(identifier: name).allElementsBoundByIndex
                if let icon = icons.first(where: { !$0.frame.isEmpty && screen.contains($0.frame) }) {
                    springboard.coordinate(withNormalizedOffset: .zero)
                        .withOffset(CGVector(dx: icon.frame.midX, dy: icon.frame.midY)).tap()
                    sleep(1)
                    return
                }
                springboard.swipeLeft()
                sleep(1)
            }
            XCTFail("no \(name) icon on the Home Screen")
        case "hold":
            // AT is "x,y,dx,dy,seconds": press at x,y, drag by dx,dy, and hold
            // there for that long before letting go (a held stick).
            XCTAssertEqual(numbers.count, 5, "hold needs AT x,y,dx,dy,seconds")
            point(numbers[0], numbers[1]).press(forDuration: 0.05, thenDragTo: point(numbers[0] + numbers[2], numbers[1] + numbers[3]),
                                                withVelocity: .default, thenHoldForDuration: numbers[4])
        case "press":
            // AT is "x,y,seconds": one finger down at x,y for that long, then
            // up, with no move: a hold that ends soon after the buzz.
            XCTAssertEqual(numbers.count, 3, "press needs AT x,y,seconds")
            point(numbers[0], numbers[1]).press(forDuration: numbers[2])
        case "turn":
            // NAME "wide" turns the phone on its side (landscape), anything else upright.
            XCUIDevice.shared.orientation = value("NAME") == "wide" ? .landscapeLeft : .portrait
            sleep(2)
        case "home":
            XCUIDevice.shared.press(.home)
        default:
            XCTFail("no STEP")
        }
        sleep(1)
    }
}
