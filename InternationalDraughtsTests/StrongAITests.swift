import Testing
@testable import InternationalDraughts

@MainActor
struct StrongAITests {
    @Test func sessionReusesScoresAndNewSessionStartsClean() {
        let board = Engine.initialBoard()
        let session = StrongAI.Session()
        let first = StrongAI.chooseMove(board: board, color: .white, maxDepth: 4, timeLimit: nil, session: session)
        let repeated = StrongAI.chooseMove(board: board, color: .white, maxDepth: 4, timeLimit: nil, session: session)
        let fresh = StrongAI.chooseMove(board: board, color: .white, maxDepth: 4, timeLimit: nil, session: StrongAI.Session())
        #expect(first.reusedScores == 0)
        #expect(repeated.reusedScores > 0)
        #expect(fresh.reusedScores == 0)
        #expect(Engine.legalMoves(board: board, color: .white).contains { $0.path == repeated.move?.path })
        #expect(StrongAI.chooseMove(board: Array(repeating: nil, count: 100), color: .white, session: session).move == nil)
    }

    @Test func phaseWideEvaluationIsBundledAndMatchesIndependentProjection() throws {
        #expect(PhaseWidePatternEvaluation.isAvailable)
        let fixtures: [(String, Int)] = [
            ("Wbbbbbbbbbbbbbbbbbbbbeeeeeeeeeewweeewwwwwwwwwwwwwww", -8385),
            ("Wbbbbbbbbbbbbbbbbbbbbeeeeeeeeeewwweewwwewwwwwwwwwww", -8321),
            ("Wbbbbbbbbbbbbbbbbbbbeeeeeeeweeeeweewwwwwwwwwwwwwwww", -3165),
            ("Wbbbbbbbbbbbbbbbbbbbeeeeeeeweeeewwewwwewwwwwwwwwwww", -3028),
            ("Wbbbbbbbbbbbbbbbbbbbeeeeeeeweeeewwewwwwewwwwwwwwwww", -2996),
            ("Wbbbbbbbbbbbbbbbbbbebeeeeeeeweeweeewwwwwwwwwwwwwwww", -2903),
            ("Wbbbbbbbbbbbbbbbbbbebeeeeeeeweeweewwwwwewwwwwwwwwww", -2821),
            ("Wbbbbbbbbbbbbbbbbbbeebeebeeeeeeweweeewwwwwwwwwwwwww", -10466)
        ]
        for (position, expected) in fixtures {
            var white: UInt64 = 0, black: UInt64 = 0
            for (s, c) in position.dropFirst().enumerated() {
                if c == "w" { white |= UInt64(1) << s }
                if c == "b" { black |= UInt64(1) << s }
            }
            func rotate(_ bits: UInt64) -> UInt64 {
                (0..<50).reduce(0) { $0 | (bits & (UInt64(1) << $1) != 0 ? UInt64(1) << (49 - $1) : 0) }
            }
            #expect(try #require(PhaseWidePatternEvaluation.evaluate(white: white, black: black)) == expected)
            #expect(PhaseWidePatternEvaluation.evaluate(white: rotate(black), black: rotate(white)) == -expected)
        }
    }

    @Test func deeperLateReductionIsUsedOnlyInManMiddlegames() throws {
        let board = Engine.initialBoard()
        let searched = StrongAI.chooseMove(board: board, color: .white, maxDepth: 8, timeLimit: nil)
        #expect(searched.doubleReductions > 0)
        #expect(searched.doubleResearches <= searched.doubleReductions)
        #expect(Engine.legalMoves(board: board, color: .white).contains { $0.path == searched.move?.path })
        var ending: Board = Array(repeating: nil, count: 100)
        ending[54] = Piece(color: .white, king: true)
        ending[21] = Piece(color: .black, king: true)
        let result = StrongAI.chooseMove(board: ending, color: .white, maxDepth: 6, timeLimit: nil)
        #expect(result.doubleReductions == 0)
        #expect(try #require(result.move).path.count >= 2)
    }

    @Test func verifiedNullMoveIsUsedInMiddlegameAndDisabledWithKings() throws {
        let board = Engine.initialBoard()
        let searched = StrongAI.chooseMove(board: board, color: .white, maxDepth: 6, timeLimit: nil)
        #expect(searched.nullProbes > 0)
        #expect(searched.nullCutoffs <= searched.nullProbes)
        #expect(Engine.legalMoves(board: board, color: .white).contains { $0.path == searched.move?.path })
        var kingsOnly: Board = Array(repeating: nil, count: 100)
        kingsOnly[54] = Piece(color: .white, king: true)
        kingsOnly[21] = Piece(color: .black, king: true)
        let ending = StrongAI.chooseMove(board: kingsOnly, color: .white, maxDepth: 3, timeLimit: nil)
        #expect(ending.nullProbes == 0)
        #expect(ending.nullCutoffs == 0)
        #expect(try #require(ending.move).path.count >= 2)
    }

    @Test func learnedEvaluationIsBundledAndColorSymmetric() throws {
        #expect(PatternEvaluation.isAvailable)
        let white: UInt64 = (1 << 31) | (1 << 36) | (1 << 42)
        let black: UInt64 = (1 << 3) | (1 << 11) | (1 << 18)
        func rotate(_ bits: UInt64) -> UInt64 {
            (0..<50).reduce(UInt64(0)) { result, s in
                result | (bits & (UInt64(1) << s) != 0 ? UInt64(1) << (49 - s) : 0)
            }
        }
        let value = try #require(PatternEvaluation.evaluate(white: white, black: black))
        #expect(value == 220) // Independently decoded and evaluated by the Python trainer.
        #expect(PatternEvaluation.evaluate(white: rotate(black), black: rotate(white)) == -value)
    }

    @Test func learnedKingEvaluationMatchesIndependentProjection() throws {
        #expect(KingEvaluation.isAvailable)
        let fixtures: [(String, Int)] = [
            ("WWeeeeeeeeeeeeebeeeBeeeeewebeweeeeeeeeweeeeeeeeeeee", 1167),
            ("BeeeeeeeeeeeeeWbeeeeeebeeewbeweeeweweeewwwweeeeewwe", 23594),
            ("WebebBeebeebeeebeeweeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee", -16130),
            ("BeebeebbeeeeebeeeeeeewebeweeeeeeeBeeeeeeeeeeebeeeee", -20588),
            ("BbbbWebbbebbeebbebeebbeeeeeeweewweeweewewwwwweewwww", 11560)
        ]
        for (position, expected) in fixtures {
            var white: UInt64 = 0, black: UInt64 = 0, kings: UInt64 = 0
            for (s, c) in position.dropFirst().enumerated() {
                let bit = UInt64(1) << s
                if c == "w" || c == "W" { white |= bit }
                if c == "b" || c == "B" { black |= bit }
                if c == "W" || c == "B" { kings |= bit }
            }
            func rotate(_ bits: UInt64) -> UInt64 {
                (0..<50).reduce(0) { $0 | (bits & (UInt64(1) << $1) != 0 ? UInt64(1) << (49 - $1) : 0) }
            }
            let value = try #require(KingEvaluation.evaluate(white: white, black: black, kings: kings))
            #expect(abs(value - expected) <= 1)
            #expect(KingEvaluation.evaluate(white: rotate(black), black: rotate(white), kings: rotate(kings)) == -value)
        }
    }

    @Test func compulsoryRecaptureIsSearchedAtDepthOne() throws {
        for color in [PieceColor.white, .black] {
            var board: Board = Array(repeating: nil, count: 100)
            board[color == .black ? 32 : 67] = Piece(color: color, king: false)
            board[color == .black ? 54 : 45] = Piece(color: color.opponent, king: false)
            let result = StrongAI.chooseMove(board: board, color: color, maxDepth: 1, timeLimit: nil)
            #expect(try #require(result.move).to == (color == .black ? 41 : 58))
            #expect(result.completedDepth == 1)
        }
    }

    @Test func timeoutAndForcedPromotion() throws {
        let initial = Engine.initialBoard()
        let timeout = StrongAI.chooseMove(board: initial, color: .white, timeLimit: 0)
        #expect(timeout.completedDepth == 0)
        #expect(Engine.legalMoves(board: initial, color: .white).contains { $0.path == timeout.move?.path })
        var board: Board = Array(repeating: nil, count: 100)
        #expect(StrongAI.chooseMove(board: board, color: .white).move == nil)
        board[80] = Piece(color: .black, king: false)
        let move = try #require(StrongAI.chooseMove(board: board, color: .black).move)
        #expect(move.to == 91)
        #expect(Engine.applyMove(board: board, move: move)[91]?.king == true)
    }

    @Test func compactRulesMatchFullPathsAndPromotion() {
        // King-rich positions exercise flying capture landings, captured-piece
        // blockers, loops back through the vacated origin and majority capture.
        let fixtures: [[Int: Piece]] = [
            [54: Piece(color: .white, king: true), 43: Piece(color: .black, king: false),
             21: Piece(color: .black, king: true), 45: Piece(color: .black, king: false),
             67: Piece(color: .black, king: false), 65: Piece(color: .black, king: true)],
            [21: Piece(color: .white, king: false), 12: Piece(color: .black, king: false),
             14: Piece(color: .black, king: false), 36: Piece(color: .black, king: true)]
        ]
        for fixture in fixtures {
            var board: Board = Array(repeating: nil, count: 100)
            for (i, piece) in fixture { board[i] = piece }
            for color in [PieceColor.white, .black] {
                let compact = StrongAI.Position(board, color)
                let legal = Engine.legalMoves(board: board, color: color)
                let generated = compact.moves()
                #expect(generated.allSatisfy { m in legal.contains { StrongAI.CompactMove($0) == m } })
                for move in legal {
                    #expect(generated.contains(StrongAI.CompactMove(move)))
                    #expect(compact.applying(StrongAI.CompactMove(move)) == StrongAI.Position(Engine.applyMove(board: board, move: move), color.opponent))
                }
            }
        }
    }
}
