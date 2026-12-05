import Foundation
import UIKit
import Testing
@testable import InternationalDraughts

struct GameReplayTests {
    @Test func completeGameRoundTripsEveryFrameAndRejectsPartialRecords() throws {
        let suite = "GameReplayTests." + UUID().uuidString
        let defaults = try #require(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        var game = DraughtsGame()
        var paths: [[Int]] = []
        var boards = [game.board]
        while game.status == .playing {
            try #require(paths.count < 1000)
            let move = try #require(Engine.legalMoves(board: game.board, color: game.turn).first)
            let played = game.play(move)
            try #require(played)
            paths.append(move.path)
            boards.append(game.board)
        }
        let replay = try #require(GameReplay(paths: paths, flipped: true))
        replay.save(to: defaults)
        let restored = try #require(GameReplay.load(from: defaults))
        #expect(restored.flipped)
        #expect(restored.reason == game.endReason)
        #expect(restored.result == game.status)
        #expect(restored.frames.map(\.board) == boards)
        #expect(restored.frames.compactMap { $0.move?.path } == paths)
        #expect(GameReplay(paths: Array(paths.dropLast()), flipped: false) == nil)
        #expect(GameReplay(paths: paths + [[0, 1]], flipped: true) == nil)
        defaults.set(Data([0xff]), forKey: GameReplay.storageKey)
        #expect(GameReplay.load(from: defaults) == nil)
    }
}

@MainActor
struct CompletedGameScreenTests {
    private func descendant<T: UIView>(_ type: T.Type, in view: UIView, id: String? = nil) -> T? {
        if let item = view as? T, id == nil || item.accessibilityIdentifier == id { return item }
        for child in view.subviews {
            if let found = descendant(type, in: child, id: id) { return found }
        }
        return nil
    }

    @Test func finishAgainstAIAndReopenSavedGame() async throws {
        let defaults = UserDefaults.standard
        let keys = [GameReplay.storageKey, "review.completedGames"]
        let previous = keys.map { defaults.object(forKey: $0) }
        defer {
            for (key, value) in zip(keys, previous) { defaults.set(value, forKey: key) }
        }
        defaults.removeObject(forKey: GameReplay.storageKey)
        let screen = ViewController()
        let view = try #require(screen.view)
        let board = try #require(descendant(BoardView.self, in: view))
        let open = try #require(descendant(UIButton.self, in: view, id: "openReplay"))
        let label = try #require(descendant(UILabel.self, in: view, id: "status"))
        var whiteMoves = 0
        while open.isHidden {
            let choices = Engine.legalMoves(board: board.board, color: .white)
            let move = try #require(choices.first)
            for square in move.path { board.onCellTap?(square) }
            whiteMoves += 1
            if !open.isHidden { break }
            for _ in 0..<200 where board.movable.isEmpty && open.isHidden {
                try await Task.sleep(for: .milliseconds(25))
            }
            try #require(!open.isHidden || !board.movable.isEmpty)
            try #require(whiteMoves < 400)
        }
        let saved = try #require(GameReplay.load())
        #expect(label.text?.contains(saved.reason.explanation) == true)
        #expect(saved.frames.last?.board == board.board)

        let freshScreen = ViewController()
        let fresh = try #require(freshScreen.view)
        let recent = try #require(descendant(UIButton.self, in: fresh, id: "openReplay"))
        #expect(!recent.isHidden)
        recent.sendActions(for: .touchUpInside)
        let replayBoard = try #require(descendant(BoardView.self, in: fresh))
        #expect(replayBoard.board == board.board)
        let back = try #require(descendant(UIButton.self, in: fresh, id: "replayPrevious"))
        back.sendActions(for: .touchUpInside)
        #expect(replayBoard.board == saved.frames[saved.frames.count - 2].board)
    }
}
