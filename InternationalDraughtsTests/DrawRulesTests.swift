import Testing
@testable import InternationalDraughts

struct DrawRulesTests {
    // Replay numbered squares (1–50) against the same game object as the UI.
    // Check every intermediate status so an early draw fails the test too.
    private func replay(white: [Int], black: [Int], whiteMen: [Int] = [],
                        moves: String, reason: GameEndReason, result: GameStatus = .draw) throws {
        func index(_ square: Int) -> Int {
            let row = (square - 1) / 5
            return 10 * row + 2 * ((square - 1) % 5) + (1 - row % 2)
        }
        for rotated in [false, true] {
            func cell(_ square: Int) -> Int { index(rotated ? 51 - square : square) }
            let first: PieceColor = rotated ? .black : .white
            var board = Board(repeating: nil, count: 100)
            for square in white { board[cell(square)] = Piece(color: first, king: true) }
            for square in whiteMen { board[cell(square)] = Piece(color: first, king: false) }
            for square in black { board[cell(square)] = Piece(color: first.opponent, king: true) }

            var game = DraughtsGame(board: board, turn: first)
            for token in moves.split(whereSeparator: { $0.isWhitespace }) {
                try #require(game.status == .playing)
                let squares = token.split(separator: "-").compactMap { Int($0) }
                try #require(squares.count == 2)
                let legal = Engine.legalMoves(board: game.board, color: game.turn)
                let move = try #require(legal.first { $0.from == cell(squares[0]) && $0.to == cell(squares[1]) })
                let played = game.play(move)
                try #require(played)
            }
            let expected = rotated && result == .blackWin ? GameStatus.whiteWin : result
            #expect(game.status == expected)
            #expect(game.endReason == reason)
            if let move = Engine.legalMoves(board: game.board, color: game.turn).first {
                let played = game.play(move)
                #expect(!played)
            }
        }
    }

    @Test func thirdOccurrenceIncludesInitialPosition() throws {
        try replay(white: [1], black: [50], moves: "1-6 50-45 6-1 45-50 1-6 50-45 6-1 45-50", reason: .repetition)
    }

    @Test func loneKingsDrawAfterFiveMovesEach() throws {
        try replay(white: [1], black: [50], moves: """
            1-6 50-45 6-11 45-40 11-6 40-34 6-1 34-30 1-6 30-24
            """, reason: .fiveMoves)
    }

    @Test func captureOnLastAllowedMoveWins() throws {
        try replay(white: [1], black: [50], moves: """
            1-6 50-45 6-11 45-40 11-6 40-34 6-1 34-30 1-34 30-39
            """, reason: .noPieces, result: .blackWin)
    }

    @Test func threePiecesAgainstLoneKingDrawAfterSixteenMovesEach() throws {
        try replay(white: [1, 5], black: [50], whiteMen: [49], moves: """
            1-6 50-45 5-10 45-40 6-1 40-35 1-6 35-30 6-1 30-24 1-6 24-13
            6-1 13-8 1-6 8-2 6-1 2-11 1-6 11-7 6-1 7-16 1-6 16-21
            6-1 21-17 1-6 17-12 6-1 12-3 1-6 3-26
            """, reason: .sixteenMoves)
    }

    @Test func earlyCaptureStartsShorterFiveMoveLimit() throws {
        try replay(white: [1, 5, 6], black: [50], moves: """
            1-7 50-45 5-10 45-1 6-11 1-6 11-7 6-1 7-2 1-6 2-16 6-1
            10-4 1-6
            """, reason: .fiveMoves)
    }

    @Test func lateCaptureCannotExtendOriginalSixteenMoveLimit() throws {
        try replay(white: [1, 5, 6], black: [50], moves: """
            1-7 50-45 6-1 45-50 5-10 50-44 1-6 44-35 6-1 35-30 1-6 30-24
            6-1 24-13 1-6 13-8 6-1 8-2 7-16 2-8 1-6 8-2 6-11 2-8
            10-4 8-2 4-13 2-19 11-6 19-13 6-1 13-8
            """, reason: .sixteenMoves)
    }

    @Test func manMoveRestartsQuietKingCount() throws {
        try replay(white: [1, 5], black: [46, 50], whiteMen: [40], moves: """
            1-7 50-39 7-1 39-33 40-34 33-22 1-6 22-13 6-1 13-8 1-6 8-2
            6-1 2-11 1-6 11-16 6-1 16-21 1-6 21-3 6-1 3-17 1-6 17-26
            6-1 26-31 1-6 31-27 6-1 27-9 1-6 9-4 6-1 4-36 1-6 36-41
            6-1 41-47 1-6 47-42 6-1 42-38 1-6 38-24 6-1 24-20 1-6 20-15
            6-11 15-4 11-7 4-9 7-2 9-3 2-7
            """, reason: .quietKings)
    }

    @Test func captureRestartsQuietKingCount() throws {
        try replay(white: [1, 5, 6], black: [46, 50], moves: """
            1-7 50-45 5-10 45-1 10-4 1-7 4-9 7-1 6-11 1-6 11-7 6-1
            7-2 1-6 2-16 6-1 9-3 1-6 3-8 6-1 8-2 1-6 2-7 6-1
            7-11 1-6 11-50 6-1 16-11 1-6 11-7 6-1 7-2 1-6 2-8 6-1
            8-3 1-6 3-12 6-1 12-17 1-6 17-21 6-1 21-26 1-6 26-31 6-1
            31-27 1-6 27-18 6-1 18-13 1-6
            """, reason: .quietKings)
    }

    @Test func promotionCreatesLoneKingEnding() throws {
        try replay(white: [], black: [50], whiteMen: [6], moves: """
            6-1 50-45 1-6 45-40 6-11 40-45 11-17 45-50 17-21 50-45 21-27
            """, reason: .fiveMoves)
    }

    @Test func kingAndManAgainstLoneKing() throws {
        try replay(white: [1], black: [50], whiteMen: [49], moves: """
            1-6 50-45 6-11 45-40 11-6 40-34 6-1 34-30 1-6 30-24
            """, reason: .fiveMoves)
    }

    @Test func kingAndTwoMenAgainstLoneKing() throws {
        try replay(white: [1], black: [50], whiteMen: [48, 49], moves: """
            1-6 50-45 6-11 45-40 11-6 40-34 6-1 34-30 1-6 30-24 6-1 24-19
            1-6 19-13 6-1 13-8 1-6 8-2 6-1 2-11 1-6 11-7 6-1 7-16
            1-6 16-21 6-1 21-17 1-6 17-12 6-1 12-3
            """, reason: .sixteenMoves)
    }
}
