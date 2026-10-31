import Foundation

/// Separate unmodified Scan process, using its documented Hub-2 protocol.
final class ScanOpponent {
    let process = Process()
    let input = Pipe(), output = Pipe()
    var buffer = Data()
    var initial = ""
    var history: [String] = []
    init(directory: String) {
        process.executableURL = URL(fileURLWithPath: directory + "/src/scan")
        process.currentDirectoryURL = URL(fileURLWithPath: directory)
        process.arguments = ["hub"]
        process.standardInput = input; process.standardOutput = output
        process.standardError = FileHandle.standardError
        try! process.run()
        send("hub")
        while line() != "wait" {}
        for (name, value) in [("variant", "normal"), ("book", "false"), ("bb-size", "0"), ("threads", "1"), ("tt-size", "24")] {
            send("set-param name=\(name) value=\(value)")
        }
        send("init")
        while line() != "ready" {}
    }
    func send(_ text: String) { input.fileHandleForWriting.write(Data((text + "\n").utf8)) }
    func line() -> String {
        while true {
            if let newline = buffer.firstIndex(of: 10) {
                let text = String(data: buffer[..<newline], encoding: .utf8)!.trimmingCharacters(in: .whitespacesAndNewlines)
                buffer.removeSubrange(...newline)
                precondition(!text.hasPrefix("error"), text)
                return text
            }
            let chunk = output.fileHandleForReading.availableData
            precondition(!chunk.isEmpty, "Scan exited unexpectedly")
            buffer.append(chunk)
        }
    }
    static func square(_ i: Int) -> Int { i / 10 * 5 + i % 10 / 2 + 1 }
    func newGame(_ board: Board, _ side: PieceColor) {
        initial = side == .white ? "W" : "B"
        for r in 0..<10 { for c in 0..<10 where (r + c) % 2 == 1 {
            if let p = board[r * 10 + c] {
                initial += p.color == .white ? (p.king ? "W" : "w") : (p.king ? "B" : "b")
            } else { initial += "e" }
        }}
        history = []; send("new-game")
    }
    func record(_ move: Move) {
        let numbers = [Self.square(move.from), Self.square(move.to)] + move.captures.map(Self.square)
        history.append(numbers.map(String.init).joined(separator: move.captures.isEmpty ? "-" : "x"))
    }
    func choose(legal: [Move], seconds: Double) -> (move: Move, depth: Int, nodes: Int, info: String, notation: String) {
        send("pos pos=\(initial) moves=\"\(history.joined(separator: " "))\"")
        send("level move-time=\(seconds)")
        send("go think")
        var depth = 0, nodes = 0, info = ""
        while true {
            let text = line()
            if text.hasPrefix("info ") {
                info = text
                for field in text.split(separator: " ") {
                    if field.hasPrefix("depth=") { depth = Int(field.dropFirst(6)) ?? depth }
                    if field.hasPrefix("nodes=") { nodes = Int(field.dropFirst(6)) ?? nodes }
                }
            }
            if text.hasPrefix("done ") {
                let notation = String(text.split(separator: " ").first(where: { $0.hasPrefix("move=") })!.dropFirst(5))
                let nums = notation.split(whereSeparator: { $0 == "-" || $0 == "x" }).map { Int($0)! }
                precondition(nums.count >= 2)
                let matches = legal.filter { Self.square($0.from) == nums[0] && Self.square($0.to) == nums[1] && $0.captures.map(Self.square).sorted() == Array(nums.dropFirst(2)).sorted() }
                precondition(!matches.isEmpty, "Scan move not legal: \(notation)")
                // Different flying-king paths with identical endpoints/captured set have the same resulting board.
                return (matches[0], depth, nodes, info, notation)
            }
        }
    }
    func close() { send("quit"); process.waitUntilExit(); precondition(process.terminationStatus == 0) }
}
