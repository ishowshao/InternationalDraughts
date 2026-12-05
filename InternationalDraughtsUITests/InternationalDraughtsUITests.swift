//
//  InternationalDraughtsUITests.swift
//  InternationalDraughtsUITests
//
//  Created by cyberoldman on 2026/7/4.
//

import XCTest

final class InternationalDraughtsUITests: XCTestCase {

    override func setUpWithError() throws {
        continueAfterFailure = false
    }

    private func makeApp(language: String = "zh-Hans", arguments: [String] = []) -> XCUIApplication {
        let app = XCUIApplication()
        let locale: String
        switch language {
        case "zh-Hans": locale = "zh_CN"
        case "zh-Hant": locale = "zh_TW"
        case "fr": locale = "fr_FR"
        default: locale = "en_US"
        }
        app.launchArguments = arguments + [
            "-AppleLanguages", "(\(language))",
            "-AppleLocale", locale,
        ]
        return app
    }

    /// Taps the center of board cell (row, col), accounting for the 10pt frame.
    private func tapCell(_ board: XCUIElement, _ r: Int, _ c: Int) {
        let border: CGFloat = 10
        let w = board.frame.width
        let h = board.frame.height
        let cell = (w - 2 * border) / 10
        let dx = (border + (CGFloat(c) + 0.5) * cell) / w
        let dy = (border + (CGFloat(r) + 0.5) * cell) / h
        board.coordinate(withNormalizedOffset: CGVector(dx: dx, dy: dy)).tap()
    }

    private func attach(_ app: XCUIApplication, _ name: String) {
        let attachment = XCTAttachment(screenshot: app.screenshot())
        attachment.name = name
        attachment.lifetime = .keepAlways
        add(attachment)
    }

    func testReviewCompletedGameOnBoard() throws {
        // A full legal game ending in a king's double capture.
        let paths: [[Int]] = [
            [63, 52], [38, 47], [72, 63], [30, 41], [52, 30], [32, 43], [61, 52], [43, 61],
            [70, 52], [34, 43], [52, 34], [25, 43], [81, 70], [23, 34], [65, 54], [43, 65],
            [74, 56, 38], [27, 49], [90, 81], [14, 25], [63, 52], [5, 14], [70, 61], [36, 45],
            [67, 58], [49, 67], [78, 56], [45, 67], [76, 58], [25, 36], [87, 78], [36, 47],
            [58, 36], [14, 23], [52, 43], [34, 52, 70], [78, 67], [16, 25], [36, 14, 32], [21, 43],
            [96, 87], [12, 23], [83, 74], [10, 21], [30, 12, 34, 52], [1, 12], [92, 83], [70, 92],
            [67, 58], [12, 23], [74, 63], [92, 74, 96, 78], [89, 67], [3, 12], [94, 83], [29, 38],
            [83, 72], [23, 32], [98, 87], [32, 41], [52, 30], [18, 27], [63, 52], [12, 21],
            [30, 12], [38, 47], [58, 36, 18], [9, 27], [12, 1], [7, 16], [1, 12], [27, 36],
            [12, 56], [36, 45], [56, 34, 7],
        ]
        let record = try JSONSerialization.data(withJSONObject: ["paths": paths, "flipped": true])
        let hex = record.map { String(format: "%02x", $0) }.joined()
        let app = makeApp(arguments: ["-replay.lastCompleted.v1", "<" + hex + ">"])
        app.launch()
        XCTAssertTrue(app.buttons["openReplay"].waitForExistence(timeout: 8))
        app.buttons["openReplay"].tap()
        XCTAssertTrue(app.staticTexts["status"].label.contains("对方的棋子已全部被吃"))
        XCTAssertTrue(app.staticTexts["replayStep"].label.contains("29×18×4"))
        XCTAssertFalse(app.buttons["replayNext"].isEnabled)
        attach(app, "replay-final-capture")
        app.buttons["replayPrevious"].tap()
        XCTAssertTrue(app.staticTexts["replayStep"].label.contains("第 74 步"))
        app.buttons["replayNext"].tap()
        XCTAssertTrue(app.staticTexts["replayStep"].label.contains("第 75 步"))
        app.buttons["closeReplay"].tap()
        XCTAssertEqual(app.staticTexts["status"].label, "你的回合（白方）")
    }

    func testRatingEntryIsLocalizedAndReachable() throws {
        for (language, title) in [("zh-Hans", "给我们评分"), ("en", "Rate this app"), ("zh-Hant", "給我們評分")] {
            let app = makeApp(language: language)
            app.launch()
            let button = app.buttons["rateApp"]
            XCTAssertTrue(button.waitForExistence(timeout: 5))
            for _ in 0..<5 where !button.isHittable { app.scrollViews.firstMatch.swipeUp() }
            XCTAssertTrue(button.isHittable)
            XCTAssertEqual(button.label, title)
            attach(app, "rating-entry-\(language)")
            app.terminate()
        }
    }

    // MARK: - Nearby match (MultipeerConnectivity, two simulators)
    // Run testNearbyMatchHost on one simulator and testNearbyMatchJoin on
    // another at the same time; they connect and play one move each.

    private func waitLabel(_ element: XCUIElement, _ text: String, timeout: TimeInterval,
                           contains: Bool = false) {
        let format = contains ? "label CONTAINS %@" : "label == %@"
        let predicate = NSPredicate(format: format, text)
        wait(for: [expectation(for: predicate, evaluatedWith: element)], timeout: timeout)
    }

    /// Host (White): creates the room, plays (6,3)->(5,4), waits for Black's reply.
    func testNearbyMatchHost() throws {
        let app = makeApp(arguments: ["-mpAutoHost"])
        app.launch()

        let board = app.otherElements["board"]
        XCTAssertTrue(board.waitForExistence(timeout: 5))
        let peerStatus = app.staticTexts["peerStatus"]
        waitLabel(peerStatus, "已连接", timeout: 120, contains: true)
        waitLabel(peerStatus, "你执白", timeout: 10, contains: true)
        attach(app, "host-connected")

        // A brief app switch must stay inside the background-task grace period
        // instead of tearing down the nearby match immediately.
        XCUIDevice.shared.press(.home)
        Thread.sleep(forTimeInterval: 10)
        app.activate()
        XCTAssertTrue(board.waitForExistence(timeout: 10))
        waitLabel(peerStatus, "已连接", timeout: 10, contains: true)
        attach(app, "host-still-connected-after-background")

        let status = app.staticTexts["status"]
        waitLabel(status, "你的回合（白方）", timeout: 10)
        tapCell(board, 6, 3)
        tapCell(board, 5, 4)

        // Wait on the board's machine-readable state instead of the transient
        // "等待对方走子…" label — Black's reply can arrive within a second.
        let blackReplied = NSPredicate(format: "value CONTAINS %@", "last:34-45")
        wait(for: [expectation(for: blackReplied, evaluatedWith: board)], timeout: 90)
        waitLabel(status, "你的回合（白方）", timeout: 10)
        XCTAssertEqual(app.staticTexts["whiteCount"].label, "20")
        XCTAssertEqual(app.staticTexts["blackCount"].label, "20")
        attach(app, "host-after-black-move")

        // Keep the session alive briefly so the joiner finishes its asserts.
        Thread.sleep(forTimeInterval: 5)
    }

    /// Joiner (Black, flipped board): auto-joins, answers White's move.
    func testNearbyMatchJoin() throws {
        let app = makeApp(arguments: ["-mpAutoJoin"])
        app.launch()

        let board = app.otherElements["board"]
        XCTAssertTrue(board.waitForExistence(timeout: 5))
        let peerStatus = app.staticTexts["peerStatus"]
        waitLabel(peerStatus, "已连接", timeout: 120, contains: true)
        waitLabel(peerStatus, "你执黑", timeout: 10, contains: true)
        attach(app, "join-connected")

        // Wait for White's opening move, then reply. Board is flipped for
        // Black, so model (3,4)->(4,5) is display (6,5)->(5,4).
        let status = app.staticTexts["status"]
        waitLabel(status, "你的回合（黑方）", timeout: 90)
        attach(app, "join-white-moved")
        tapCell(board, 6, 5)
        tapCell(board, 5, 4)
        waitLabel(status, "等待对方走子…", timeout: 10)
        XCTAssertEqual(app.staticTexts["whiteCount"].label, "20")
        XCTAssertEqual(app.staticTexts["blackCount"].label, "20")
        attach(app, "join-after-reply")

        // Give the reliable send time to flush before the app dies.
        Thread.sleep(forTimeInterval: 5)
    }

    /// Landscape layout check (board left, panel right) — intended for iPad.
    func testLandscapeLayoutPlaysMove() throws {
        XCUIDevice.shared.orientation = .landscapeLeft
        let app = makeApp()
        app.launch()

        let board = app.otherElements["board"]
        XCTAssertTrue(board.waitForExistence(timeout: 5))
        attach(app, "landscape-initial")

        // The panel sits to the right of the board in landscape.
        let status = app.staticTexts["status"]
        XCTAssertGreaterThan(status.frame.minX, board.frame.maxX)

        tapCell(board, 6, 3)
        attach(app, "landscape-selected")
        tapCell(board, 5, 4)
        let myTurn = NSPredicate(format: "label == %@", "你的回合（白方）")
        wait(for: [expectation(for: myTurn, evaluatedWith: status)], timeout: 10)
        attach(app, "landscape-after-ai-reply")
    }

    func testPlayMoveAndAIReplies() throws {
        XCUIDevice.shared.orientation = .portrait
        let app = makeApp()
        app.launch()

        let board = app.otherElements["board"]
        XCTAssertTrue(board.waitForExistence(timeout: 5))

        let status = app.staticTexts["status"]
        XCTAssertEqual(status.label, "你的回合（白方）")
        XCTAssertEqual(app.staticTexts["whiteCount"].label, "20")
        XCTAssertEqual(app.staticTexts["blackCount"].label, "20")
        attach(app, "initial")

        // Pick up the white man at (6,3) and check the selection renders.
        tapCell(board, 6, 3)
        attach(app, "selected")

        // Move it forward to (5,4). Black (AI) should reply within a few seconds.
        tapCell(board, 5, 4)
        let myTurn = NSPredicate(format: "label == %@", "你的回合（白方）")
        let backToPlayer = expectation(for: myTurn, evaluatedWith: status)
        wait(for: [backToPlayer], timeout: 10)
        attach(app, "after-ai-reply")

        // Opening simple moves capture nothing.
        XCTAssertEqual(app.staticTexts["whiteCount"].label, "20")
        XCTAssertEqual(app.staticTexts["blackCount"].label, "20")

        // New game resets the board and gives the turn back to the player.
        app.buttons["newGame"].tap()
        XCTAssertEqual(status.label, "你的回合（白方）")
        attach(app, "new-game")
    }

    func testChooseBlackAndSwitchBackToWhite() throws {
        XCUIDevice.shared.orientation = .portrait
        let app = makeApp()
        app.launch()
        let board = app.otherElements["board"]
        XCTAssertTrue(board.waitForExistence(timeout: 5))
        let colors = app.segmentedControls["playerColor"]
        colors.buttons["黑方"].tap()
        let status = app.staticTexts["status"]
        waitLabel(status, "你的回合（黑方）", timeout: 15)
        XCTAssertTrue(app.staticTexts["电脑（白）"].exists)
        XCTAssertTrue(app.staticTexts["你（黑）"].exists)
        let opening = board.value as? String
        XCTAssertTrue(opening?.contains("turn:b last:") == true)

        // Black's model (3,4)->(4,5), seen from Black's rotated board.
        tapCell(board, 6, 5)
        tapCell(board, 5, 4)
        let replied = NSPredicate(format: "value != %@ AND value BEGINSWITH %@", opening ?? "", "turn:b")
        wait(for: [expectation(for: replied, evaluatedWith: board)], timeout: 15)
        attach(app, "black-after-ai-reply")

        app.buttons["newGame"].tap()
        waitLabel(status, "你的回合（黑方）", timeout: 15)
        XCTAssertTrue(colors.buttons["黑方"].isSelected)
        colors.buttons["白方"].tap()
        XCTAssertEqual(status.label, "你的回合（白方）")
        XCTAssertEqual(board.value as? String, "turn:w last:")
        tapCell(board, 6, 3)
        tapCell(board, 5, 4)
        waitLabel(status, "你的回合（白方）", timeout: 15)
        attach(app, "white-after-switching-back")
    }

    func testEnglishLocalization() throws {
        XCUIDevice.shared.orientation = .portrait
        let app = makeApp(language: "en")
        app.launch()

        XCTAssertTrue(app.staticTexts["status"].waitForExistence(timeout: 5))
        XCTAssertEqual(app.staticTexts["status"].label, "Your turn (White)")
        XCTAssertTrue(app.buttons["New Game"].exists)
        XCTAssertTrue(app.buttons["Create Room"].exists)
        XCTAssertTrue(app.buttons["Find Room"].exists)
    }

    func testTraditionalChineseLocalization() throws {
        let app = makeApp(language: "zh-Hant")
        app.launch()

        XCTAssertTrue(app.staticTexts["status"].waitForExistence(timeout: 5))
        XCTAssertEqual(app.staticTexts["status"].label, "你的回合（白方）")
        XCTAssertTrue(app.buttons["新遊戲"].exists)
    }

    func testUnsupportedLanguageFallsBackToEnglish() throws {
        let app = makeApp(language: "fr")
        app.launch()

        XCTAssertTrue(app.staticTexts["status"].waitForExistence(timeout: 5))
        XCTAssertEqual(app.staticTexts["status"].label, "Your turn (White)")
    }

    func testMasterReleaseScreenshots() throws {
        XCUIDevice.shared.orientation = .portrait
        for language in ["zh-Hans", "en"] {
            let app = makeApp(language: language)
            app.launch()
            let board = app.otherElements["board"]
            XCTAssertTrue(board.waitForExistence(timeout: 10))
            let master = app.buttons[language == "en" ? "Master" : "大师"]
            let hard = app.buttons[language == "en" ? "Hard" : "困难"]
            XCTAssertTrue(hard.exists)
            master.tap()
            XCTAssertTrue(master.isSelected)
            attach(app, "\(language)-master-home")
            let initial = board.value as? String ?? ""
            tapCell(board, 6, 3)
            tapCell(board, 5, 4)
            let replied = NSPredicate(format: "value != %@ AND value BEGINSWITH %@", initial, "turn:w last:")
            wait(for: [expectation(for: replied, evaluatedWith: board)], timeout: 15)
            attach(app, "\(language)-master-reply")
            app.terminate()
        }
    }

    func testMasterRestartDiscardsOldReply() throws {
        XCUIDevice.shared.orientation = .portrait
        let app = makeApp(language: "en")
        app.launch()
        let board = app.otherElements["board"]
        XCTAssertTrue(board.waitForExistence(timeout: 10))
        app.buttons["Master"].tap()
        let initial = board.value as? String ?? ""
        tapCell(board, 6, 3)
        tapCell(board, 5, 4)
        app.buttons["newGame"].tap()
        // Let any already scheduled reply finish; it must not alter the new game.
        Thread.sleep(forTimeInterval: 1)
        XCTAssertEqual(board.value as? String, initial)
        tapCell(board, 6, 3)
        tapCell(board, 5, 4)
        let replied = NSPredicate(format: "value != %@ AND value BEGINSWITH %@", initial, "turn:w last:")
        wait(for: [expectation(for: replied, evaluatedWith: board)], timeout: 15)
        app.terminate()
    }

    func testEnglishStoreScreenshots() throws {
        XCUIDevice.shared.orientation = .portrait
        let app = makeApp(language: "en")
        app.launch()

        let board = app.otherElements["board"]
        XCTAssertTrue(board.waitForExistence(timeout: 5))
        let status = app.staticTexts["status"]
        XCTAssertEqual(status.label, "Your turn (White)")
        Thread.sleep(forTimeInterval: 0.5)
        attach(app, "01-home")

        tapCell(board, 6, 3)
        Thread.sleep(forTimeInterval: 3)
        attach(app, "02-selected-move")

        app.buttons["Hard"].tap()
        Thread.sleep(forTimeInterval: 3)
        attach(app, "03-hard-difficulty")

        app.buttons["newGame"].tap()
        XCTAssertEqual(status.label, "Your turn (White)")
        Thread.sleep(forTimeInterval: 0.5)
        attach(app, "04-new-game")
    }
}
