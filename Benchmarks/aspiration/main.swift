import Foundation

let input = try! String(contentsOfFile: CommandLine.arguments[1], encoding: .utf8)
_ = StrongAI.chooseMove(board: Engine.initialBoard(), color: .white, maxDepth: 1, timeLimit: nil)
let strictDepthCheck = CommandLine.arguments.contains("--strict")
var equalShallow = 0, deeperScoreDifferences = 0, tested = 0, referenceChecks = 0
var low = 0, high = 0, narrowNodes = 0, wideNodes = 0
var narrowSeconds = 0.0, wideSeconds = 0.0
func measure(_ board: Board, _ side: PieceColor, _ depth: Int, _ narrow: Bool) -> (StrongAI.Result, Double) {
    let start = DispatchTime.now().uptimeNanoseconds
    let r = StrongAI.chooseMove(board: board, color: side, maxDepth: depth, timeLimit: nil, useAspiration: narrow)
    return (r, Double(DispatchTime.now().uptimeNanoseconds - start) / 1e9)
}
func reference(_ p: StrongAI.Position, _ depth: Int, _ ply: Int, _ ancestors: [StrongAI.Position]) -> Int {
    if p.own == 0 { return -1_000_000 + ply }
    if p.kings != 0 && ancestors.contains(p) { return 0 }
    let moves = p.moves()
    if moves.isEmpty { return -1_000_000 + ply }
    if ply >= 120 || (depth <= 0 && moves[0].captured == 0) { return p.evaluation() }
    return moves.map { -reference(p.applying($0), max(0, depth - (moves.count == 1 ? 0 : 1)), ply + 1, ancestors + [p]) }.max()!
}
for (i, line) in input.split(separator: "\n").enumerated() {
    let text = line.split(separator: " ")[0]
    var board: Board = Array(repeating: nil, count: 100)
    for (s, c) in text.dropFirst().enumerated() {
        if c == "w" || c == "W" || c == "b" || c == "B" {
            board[StrongAI.index(s)] = Piece(color: c == "w" || c == "W" ? .white : .black, king: c == "W" || c == "B")
        }
    }
    let side: PieceColor = text.first == "W" ? .white : .black
    guard Engine.legalMoves(board: board, color: side).count > 1 else { continue }
    // At depth four child searches cannot trigger depth>=4 null/LMR pruning.
    let shallowNarrow = measure(board, side, 4, true).0
    let shallowWide = measure(board, side, 4, false).0
    if shallowNarrow.score == shallowWide.score { equalShallow += 1 }
    if strictDepthCheck {
        precondition(shallowNarrow.score == shallowWide.score, "Strict depth window mismatch")
        if referenceChecks < 24 {
            let p = StrongAI.Position(board, side)
            let exact = p.moves().map { -reference(p.applying($0), 3, 1, [p]) }.max()!
            precondition(shallowNarrow.score == exact, "Strict depth independent minimax mismatch")
            referenceChecks += 1
        }
    }
    precondition(shallowNarrow.completedDepth == shallowWide.completedDepth)
    low += shallowNarrow.aspirationFailLow; high += shallowNarrow.aspirationFailHigh
    var a: (StrongAI.Result, Double)!, b: (StrongAI.Result, Double)!
    if i % 2 == 0 { a = measure(board, side, 6, true); b = measure(board, side, 6, false) }
    else { b = measure(board, side, 6, false); a = measure(board, side, 6, true) }
    if a.0.score != b.0.score { deeperScoreDifferences += 1 }
    narrowNodes += a.0.nodes; wideNodes += b.0.nodes
    narrowSeconds += a.1; wideSeconds += b.1
    tested += 1
}
precondition(low > 0 && high > 0, "Both widening directions must be covered")
let report: [String: Any] = ["positions": tested, "strictDepthCache": strictDepthCheck, "independentDepth4MinimaxChecks": referenceChecks, "identicalDepth4Scores": equalShallow,
    "depth4FailLow": low, "depth4FailHigh": high,
    "depth6ScoreDifferencesWithSelectivePruning": deeperScoreDifferences,
    "depth6NarrowNodes": narrowNodes, "depth6WideNodes": wideNodes,
    "depth6NarrowSeconds": narrowSeconds, "depth6WideSeconds": wideSeconds,
    "depth6SpeedRatio": wideSeconds/narrowSeconds]
let data = try! JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
print(String(data: data, encoding: .utf8)!)
