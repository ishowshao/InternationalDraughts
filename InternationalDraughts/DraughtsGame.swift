// Adjudication of a played game under FMJD Annex 1, articles 6.1–6.4.
import Foundation

enum GameEndReason {
    case noPieces, blocked, repetition, quietKings, fiveMoves, sixteenMoves

    var explanation: String {
        switch self {
        case .noPieces: return String(localized: "All opposing pieces were captured.")
        case .blocked: return String(localized: "The opponent has no legal move.")
        case .repetition: return String(localized: "The same position occurred three times with the same side to move.")
        case .quietKings: return String(localized: "Each side made 25 king moves without a capture or a man moving.")
        case .fiveMoves: return String(localized: "Each side played 5 more moves in the five-move ending.")
        case .sixteenMoves: return String(localized: "Each side played 16 more moves in the sixteen-move ending.")
        }
    }
}

struct DraughtsGame {
    private struct Position: Hashable {
        let board: Board
        let turn: PieceColor
    }

    private(set) var board: Board
    private(set) var turn: PieceColor
    private(set) var status = GameStatus.playing

    private(set) var endReason: GameEndReason?
    private var endgameReason: GameEndReason?
    private var occurrences: [Position: Int]
    private var quietKingPlies = 0
    private var pliesPlayed = 0
    private var endgameDeadline: Int?

    init(board: Board = Engine.initialBoard(), turn: PieceColor = .white) {
        self.board = board
        self.turn = turn
        occurrences = [Position(board: board, turn: turn): 1]
        updateEndgameDeadline()
    }

    /// The caller selects a complete move from the engine's legal moves.
    mutating func play(_ move: Move) -> Bool {
        guard status == .playing, let piece = board[move.from], piece.color == turn else { return false }
        board = Engine.applyMove(board: board, move: move)
        turn = turn.opponent
        pliesPlayed += 1

        if Engine.legalMoves(board: board, color: turn).isEmpty {
            endReason = board.contains { $0?.color == turn } ? .blocked : .noPieces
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

        updateEndgameDeadline()
        if occurrences[position] == 3 {
            endReason = .repetition
        } else if endgameDeadline == pliesPlayed {
            endReason = endgameReason
        } else if quietKingPlies == 50 {
            endReason = .quietKings
        }
        if endReason != nil { status = .draw }
        return true
    }

    private mutating func updateEndgameDeadline() {
        guard let allowance = Self.endgameAllowance(board) else { return }
        // The move creating the ending is excluded. A capture may shorten the deadline.
        let deadline = pliesPlayed + allowance
        if let existing = endgameDeadline, existing <= deadline { return }
        endgameDeadline = deadline
        endgameReason = allowance == 10 ? .fiveMoves : .sixteenMoves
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
