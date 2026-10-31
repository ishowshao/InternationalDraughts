import Foundation

// Compile LeafBaselineAI from the frozen pre-optimization StrongAI snapshot.
let lines = try! String(contentsOfFile: CommandLine.arguments[1], encoding: .utf8).split(separator: "\n")
_ = StrongAI.chooseMove(board: Engine.initialBoard(), color: .white, maxDepth: 1, timeLimit: nil)
_ = LeafBaselineAI.chooseMove(board: Engine.initialBoard(), color: .white, maxDepth: 1, timeLimit: nil)
_ = KingEvaluation.evaluate(white: 1 << 35, black: 1 << 10, kings: 1 << 35)
var newTime = 0.0, oldTime = 0.0, totalNodes = 0, positions = 0
func measure<T>(_ time: inout Double, _ work: () -> T) -> T {
    let start = DispatchTime.now().uptimeNanoseconds
    let result = work()
    time += Double(DispatchTime.now().uptimeNanoseconds - start) / 1e9
    return result
}
for (i, line) in lines.enumerated() {
    let text = line.split(separator: " ")[0]
    var board: Board = Array(repeating: nil, count: 100)
    for (s, c) in text.dropFirst().enumerated() {
        if c == "w" || c == "W" || c == "b" || c == "B" {
            board[StrongAI.index(s)] = Piece(color: c == "w" || c == "W" ? .white : .black, king: c == "W" || c == "B")
        }
    }
    let color: PieceColor = text.first == "W" ? .white : .black
    var current: StrongAI.Result!
    var previous: LeafBaselineAI.Result!
    if i % 2 == 0 {
        current = measure(&newTime) { StrongAI.chooseMove(board: board, color: color, maxDepth: 6, timeLimit: nil) }
        previous = measure(&oldTime) { LeafBaselineAI.chooseMove(board: board, color: color, maxDepth: 6, timeLimit: nil) }
    } else {
        previous = measure(&oldTime) { LeafBaselineAI.chooseMove(board: board, color: color, maxDepth: 6, timeLimit: nil) }
        current = measure(&newTime) { StrongAI.chooseMove(board: board, color: color, maxDepth: 6, timeLimit: nil) }
    }
    precondition(current.move?.path == previous.move?.path && current.nodes == previous.nodes, "Search changed for \(text)")
    precondition(current.completedDepth == previous.completedDepth && current.nullProbes == previous.nullProbes && current.nullCutoffs == previous.nullCutoffs)
    positions += 1; totalNodes += current.nodes
}
var sessionDecisions = 0
var sessionNewTime = 0.0, sessionOldTime = 0.0
for game in 0..<8 {
    let currentSession = StrongAI.Session(), oldSession = LeafBaselineAI.Session()
    var board = Engine.initialBoard(), side = PieceColor.white
    var seed = UInt64(51300 + game)
    func randomMove(_ moves: [Move]) -> Move {
        seed = seed &* 6364136223846793005 &+ 1
        return moves[Int(seed % UInt64(moves.count))]
    }
    for _ in 0..<6 {
        let moves = Engine.legalMoves(board: board, color: side)
        if moves.isEmpty { break }
        board = Engine.applyMove(board: board, move: randomMove(moves)); side = side.opponent
    }
    for _ in 0..<12 {
        guard !Engine.legalMoves(board: board, color: side).isEmpty else { break }
        let a = measure(&sessionNewTime) { StrongAI.chooseMove(board: board, color: side, maxDepth: 5, timeLimit: nil, session: currentSession) }
        let b = measure(&sessionOldTime) { LeafBaselineAI.chooseMove(board: board, color: side, maxDepth: 5, timeLimit: nil, session: oldSession) }
        precondition(a.move?.path == b.move?.path && a.nodes == b.nodes && a.reusedScores == b.reusedScores, "Persistent search changed")
        sessionDecisions += 1
        board = Engine.applyMove(board: board, move: a.move!); side = side.opponent
        let replies = Engine.legalMoves(board: board, color: side)
        if replies.isEmpty { break }
        board = Engine.applyMove(board: board, move: randomMove(replies)); side = side.opponent
    }
}
let report: [String: Any] = ["positions": positions, "fixedDepth": 6, "identicalNodes": totalNodes,
    "baselineSeconds": oldTime, "optimizedSeconds": newTime, "speedRatio": oldTime / newTime,
    "baselineEntryBytes": LeafBaselineAI.transpositionEntryStride, "optimizedEntryBytes": StrongAI.transpositionEntryStride,
    "sessionDecisionsCompared": sessionDecisions, "sessionBaselineSeconds": sessionOldTime,
    "sessionOptimizedSeconds": sessionNewTime, "sessionSpeedRatio": sessionOldTime / sessionNewTime, "movesNodesAndCacheHitsIdentical": true]
let output = try! JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
print(String(data: output, encoding: .utf8)!)
