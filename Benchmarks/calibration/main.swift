import Foundation
let shallowDepth = CommandLine.arguments.count > 2 ? Int(CommandLine.arguments[2])! : 2
let deepDepth = CommandLine.arguments.count > 3 ? Int(CommandLine.arguments[3])! : 6
let lines = try! String(contentsOfFile: CommandLine.arguments[1], encoding: .utf8).split(separator: "\n")
for line in lines {
    let f = line.split(separator: " ")
    var board: Board = Array(repeating: nil, count: 100)
    for (s, c) in f[0].dropFirst().enumerated() {
        if c == "w" || c == "b" { board[StrongAI.index(s)] = Piece(color: c == "w" ? .white : .black, king: false) }
    }
    let side: PieceColor = f[0].first == "W" ? .white : .black
    let shallow = SearchProbe.probe(board: board, color: side, depth: shallowDepth)
    let deep = SearchProbe.probe(board: board, color: side, depth: deepDepth)
    print("\(f[0]) \(f[1]) \(shallow) \(deep)")
    fflush(stdout)
}
