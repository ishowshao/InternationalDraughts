import Foundation

/// Store only the move paths and viewing side. Rebuild boards and the result
/// through the rules engine, including captures that revisit the same square.
struct GameReplay {
    private struct Record: Codable {
        var paths: [[Int]]
        var flipped: Bool
    }

    struct Frame {
        let board: Board
        let move: Move?
    }

    static let storageKey = "replay.lastCompleted.v1"
    private let record: Record
    let frames: [Frame]
    let result: GameStatus
    let reason: GameEndReason
    var flipped: Bool { record.flipped }

    init?(paths: [[Int]], flipped: Bool) {
        var game = DraughtsGame()
        var frames = [Frame(board: game.board, move: nil)]
        for path in paths {
            guard let move = Engine.legalMoves(board: game.board, color: game.turn)
                .first(where: { $0.path == path }), game.play(move) else { return nil }
            frames.append(Frame(board: game.board, move: move))
        }
        guard let reason = game.endReason else { return nil }
        self.frames = frames
        self.reason = reason
        self.result = game.status
        record = Record(paths: paths, flipped: flipped)
    }

    func save(to defaults: UserDefaults = .standard) {
        if let data = try? JSONEncoder().encode(record) { defaults.set(data, forKey: Self.storageKey) }
    }

    static func load(from defaults: UserDefaults = .standard) -> GameReplay? {
        guard let data = defaults.data(forKey: storageKey),
              let record = try? JSONDecoder().decode(Record.self, from: data) else { return nil }
        return GameReplay(paths: record.paths, flipped: record.flipped)
    }

    var resultText: String {
        switch result {
        case .whiteWin: return String(localized: "White wins")
        case .blackWin: return String(localized: "Black wins")
        case .draw: return String(localized: "Draw")
        case .playing: preconditionFailure("A replay must be a completed game")
        }
    }
}
