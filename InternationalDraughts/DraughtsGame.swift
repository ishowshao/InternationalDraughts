// Adjudication of a played game under FMJD Annex 1, articles 6.1–6.4.
struct DraughtsGame {
    private struct Position: Hashable {
        let board: Board
        let turn: PieceColor
    }

    private(set) var board: Board
    private(set) var turn: PieceColor
    private(set) var status = GameStatus.playing

    private var occurrences: [Position: Int]
    private var quietKingPlies = 0
    private var pliesPlayed = 0
    private var endgameDeadline: Int?

    init(board: Board = Engine.initialBoard(), turn: PieceColor = .white) {
        self.board = board
        self.turn = turn
        occurrences = [Position(board: board, turn: turn): 1]
        endgameDeadline = Self.endgameAllowance(board)
    }

    /// The caller selects a complete move from the engine's legal moves.
    mutating func play(_ move: Move) -> Bool {
        guard status == .playing, let piece = board[move.from], piece.color == turn else { return false }
        board = Engine.applyMove(board: board, move: move)
        turn = turn.opponent
        pliesPlayed += 1

        if Engine.legalMoves(board: board, color: turn).isEmpty {
            status = piece.color == .white ? .whiteWin : .blackWin
            return true
        }

        if piece.king && move.captures.isEmpty {
            quietKingPlies += 1
        } else {
            quietKingPlies = 0
            // A capture or a man advancing makes all previous positions unreachable.
            occurrences.removeAll(keepingCapacity: true)
        }
        let position = Position(board: board, turn: turn)
        occurrences[position, default: 0] += 1

        if let allowance = Self.endgameAllowance(board) {
            // The move creating the ending is excluded. A capture can shorten
            // the remaining time, but cannot extend an existing 16-move limit.
            let deadline = pliesPlayed + allowance
            endgameDeadline = min(endgameDeadline ?? deadline, deadline)
        }
        if occurrences[position] == 3 || quietKingPlies == 50 || endgameDeadline == pliesPlayed {
            status = .draw
        }
        return true
    }

    /// Half-moves allowed after reaching a qualifying material balance.
    private static func endgameAllowance(_ board: Board) -> Int? {
        let pieces = board.compactMap { $0 }
        guard (2...4).contains(pieces.count) else { return nil }
        for color in [PieceColor.white, .black] {
            let lone = pieces.filter { $0.color == color }
            guard lone.count == 1, lone[0].king,
                  pieces.contains(where: { $0.color != color && $0.king }) else { continue }
            return pieces.count == 4 ? 32 : 10
        }
        return nil
    }
}
