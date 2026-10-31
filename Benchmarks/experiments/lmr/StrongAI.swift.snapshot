import Foundation

/// CPU-only engine with optional per-game search memory.
/// The UI's rules engine remains the authority for the returned full capture path.
enum StrongAI {
    final class Session {
        fileprivate let lock = NSLock()
        fileprivate var search: Search?
    }

    struct Result {
        let move: Move?
        let completedDepth: Int
        let nodes: Int
        var nullProbes: Int = 0
        var nullCutoffs: Int = 0
        var probCutProbes: Int = 0
        var probCutCutoffs: Int = 0
        var reusedScores: Int = 0
        var score: Int? = nil
        var aspirationFailLow: Int = 0
        var aspirationFailHigh: Int = 0
        var doubleReductions: Int = 0
        var doubleResearches: Int = 0
    }

    static func chooseMove(board: Board, color: PieceColor,
                           maxDepth: Int = 32, timeLimit: Double? = 0.3,
                           session: Session? = nil, useAspiration: Bool = true) -> Result {
        session?.lock.lock()
        defer { session?.lock.unlock() }
        let start = DispatchTime.now().uptimeNanoseconds
        let legal = Engine.legalMoves(board: board, color: color)
        guard let fallback = legal.first else { return Result(move: nil, completedDepth: 0, nodes: 0) }
        if legal.count == 1 { return Result(move: fallback, completedDepth: 0, nodes: 0) }
        if let timeLimit, timeLimit <= 0 { return Result(move: fallback, completedDepth: 0, nodes: 0) }
        let search: Search
        if let existing = session?.search {
            search = existing
            search.begin(start: start, seconds: timeLimit)
        } else {
            search = Search(start: start, seconds: timeLimit)
            session?.search = search
        }
        let result = search.run(Position(board, color), maxDepth: maxDepth, useAspiration: useAspiration)
        let move = result.move.flatMap { chosen in
            legal.first { CompactMove($0) == chosen }
        } ?? fallback
        return Result(move: move, completedDepth: result.depth, nodes: search.nodes,
                      nullProbes: search.nullProbes, nullCutoffs: search.nullCutoffs, reusedScores: search.reusedScores,
                      score: result.score, aspirationFailLow: search.aspirationFailLow, aspirationFailHigh: search.aspirationFailHigh,
                      doubleReductions: search.doubleReductions, doubleResearches: search.doubleResearches)
    }

    // Numbering is 0...49, corresponding to PDN 1...50. No sentinel bits.
    static func square(_ index: Int) -> Int { index / 10 * 5 + index % 10 / 2 }
    static func index(_ square: Int) -> Int { square / 5 * 10 + (square % 5) * 2 + (1 - square / 5 % 2) }
    private static func bit(_ square: Int) -> UInt64 { UInt64(1) << square }
    private static let neighbors: [[Int]] = (0..<50).map { s in
        let i = index(s), r = i / 10, c = i % 10
        return [(-1, -1), (-1, 1), (1, -1), (1, 1)].map { dr, dc in
            let nr = r + dr, nc = c + dc
            return (0..<10).contains(nr) && (0..<10).contains(nc) ? nr * 5 + nc / 2 : -1
        }
    }

    private struct StepMask {
        let origins: UInt64
        let step: Int
        let blackForward: Bool
    }
    private static let stepMasks: [StepMask] = {
        var result: [StepMask] = []
        for direction in 0..<4 { for parity in 0..<2 {
            var origins: UInt64 = 0, step = 0
            for from in 0..<50 where (from / 5) % 2 == parity {
                let to = neighbors[from][direction]
                if to >= 0 { origins |= bit(from); step = to - from }
            }
            result.append(StepMask(origins: origins, step: step, blackForward: direction >= 2))
        }}
        return result
    }()

    private struct JumpMask {
        let origins: UInt64
        let step: Int
        let landing: Int
    }
    private static let jumpMasks: [JumpMask] = {
        var result: [JumpMask] = []
        for direction in 0..<4 { for parity in 0..<2 {
            var mask: UInt64 = 0, step = 0, landing = 0
            for from in 0..<50 where (from / 5) % 2 == parity {
                let middle = neighbors[from][direction]
                guard middle >= 0 else { continue }
                let end = neighbors[middle][direction]
                guard end >= 0 else { continue }
                mask |= bit(from); step = middle - from; landing = end - from
            }
            result.append(JumpMask(origins: mask, step: step, landing: landing))
        }}
        return result
    }()
    @inline(__always) private static func aligned(_ bits: UInt64, by delta: Int) -> UInt64 {
        delta >= 0 ? bits >> delta : bits << (-delta)
    }

    struct CompactMove: Equatable {
        let from: Int
        let to: Int
        let captured: UInt64
        init(from: Int, to: Int, captured: UInt64 = 0) {
            self.from = from; self.to = to; self.captured = captured
        }
        init(_ move: Move) {
            from = square(move.from); to = square(move.to)
            captured = move.captures.reduce(UInt64(0)) { $0 | bit(square($1)) }
        }
        var historyIndex: Int { from * 50 + to }
    }

    struct Position: Equatable {
        var white: UInt64 = 0
        var black: UInt64 = 0
        var kings: UInt64 = 0
        var blackTurn: Bool
        init(_ board: Board, _ color: PieceColor) {
            blackTurn = color == .black
            for s in 0..<50 {
                guard let p = board[index(s)] else { continue }
                if p.color == .white { white |= bit(s) } else { black |= bit(s) }
                if p.king { kings |= bit(s) }
            }
        }
        var own: UInt64 { blackTurn ? black : white }
        var enemy: UInt64 { blackTurn ? white : black }
        var occupied: UInt64 { white | black }
        // Exact board comparison protects TT lookups, even if hashes collide.
        var hash: UInt64 {
            var z = white &* 0x9e3779b97f4a7c15 ^ black &* 0xbf58476d1ce4e5b9
            z ^= kings &* 0x94d049bb133111eb
            z ^= blackTurn ? 0xd6e8feb86659fd93 : 0
            z = (z ^ (z >> 30)) &* 0xbf58476d1ce4e5b9
            return z ^ (z >> 27)
        }
        func applying(_ move: CompactMove) -> Position {
            var p = self
            let origin = bit(move.from), destination = bit(move.to)
            let crowned = kings & origin != 0 || (blackTurn ? move.to >= 45 : move.to < 5)
            if blackTurn {
                p.black = (black & ~origin) | destination
                p.white &= ~move.captured
            } else {
                p.white = (white & ~origin) | destination
                p.black &= ~move.captured
            }
            p.kings &= ~(origin | move.captured)
            if crowned { p.kings |= destination }
            p.blackTurn.toggle()
            return p
        }

        // Only used after ruling out captures, so an adjacent empty square is
        // sufficient for both a man and a flying king to have a legal quiet move.
        func hasQuietMove() -> Bool {
            let empty = ~occupied
            for mask in stepMasks {
                let eligible = blackTurn == mask.blackForward ? own : own & kings
                if eligible & mask.origins & aligned(empty, by: mask.step) != 0 { return true }
            }
            return false
        }

        func moves(capturesOnly: Bool = false) -> [CompactMove] {
            var result: [CompactMove] = []
            var maxCaptures = 0
            // Identify men that can begin a capture with eight masked operations.
            // Full recursive majority-capture generation still handles each candidate.
            var candidates: UInt64 = 0
            for mask in jumpMasks {
                candidates |= mask.origins & aligned(enemy, by: mask.step)
                    & aligned(~occupied, by: mask.landing)
            }
            var pieces = own & (candidates | kings)
            while pieces != 0 {
                let from = pieces.trailingZeroBitCount
                pieces &= pieces - 1
                let occupied = self.occupied & ~bit(from)
                capture(from: from, at: from, king: kings & bit(from) != 0,
                        occupied: occupied, captured: 0, count: 0,
                        maximum: &maxCaptures, result: &result)
            }
            if maxCaptures > 0 || capturesOnly { return result }
            pieces = own
            while pieces != 0 {
                let from = pieces.trailingZeroBitCount
                pieces &= pieces - 1
                let king = kings & bit(from) != 0
                for direction in (king ? 0 : (blackTurn ? 2 : 0))..<(king ? 4 : (blackTurn ? 4 : 2)) {
                    var to = neighbors[from][direction]
                    while to >= 0 && occupied & bit(to) == 0 {
                        result.append(CompactMove(from: from, to: to))
                        if !king { break }
                        to = neighbors[to][direction]
                    }
                }
            }
            return result
        }

        private func capture(from: Int, at: Int, king: Bool, occupied: UInt64,
                             captured: UInt64, count: Int,
                             maximum: inout Int, result: inout [CompactMove]) {
            var extended = false
            for d in 0..<4 {
                var target = neighbors[at][d]
                if king {
                    while target >= 0 && occupied & bit(target) == 0 { target = neighbors[target][d] }
                }
                guard target >= 0, enemy & bit(target) != 0, captured & bit(target) == 0 else { continue }
                var landing = neighbors[target][d]
                while landing >= 0 && occupied & bit(landing) == 0 {
                    extended = true
                    // Captured pieces remain blockers until the entire move ends.
                    // A man never becomes a flying king in the middle of a capture.
                    capture(from: from, at: landing, king: king, occupied: occupied,
                            captured: captured | bit(target), count: count + 1,
                            maximum: &maximum, result: &result)
                    if !king { break }
                    landing = neighbors[landing][d]
                }
            }
            if !extended && count > 0 && count >= maximum {
                if count > maximum { maximum = count; result.removeAll(keepingCapacity: true) }
                result.append(CompactMove(from: from, to: at, captured: captured))
            }
        }

        func evaluation() -> Int {
            if kings == 0, let learned = PhaseWidePatternEvaluation.evaluate(white: white, black: black)
                ?? PatternEvaluation.evaluate(white: white, black: black) {
                return blackTurn ? -learned : learned
            }
            if kings != 0, let learned = KingEvaluation.evaluate(white: white, black: black, kings: kings) {
                return blackTurn ? -learned : learned
            }
            var score = 0
            for isBlack in [false, true] {
                let pieces = isBlack ? black : white
                var remaining = pieces
                var value = 0
                while remaining != 0 {
                    let s = remaining.trailingZeroBitCount
                    remaining &= remaining - 1
                    let r = s / 5, c = index(s) % 10
                    let advance = isBlack ? r : 9 - r
                    if kings & bit(s) != 0 {
                        value += 6200 + 15 * (18 - abs(2 * r - 9) - abs(2 * c - 9))
                        for d in 0..<4 {
                            var to = neighbors[s][d]
                            while to >= 0 && occupied & bit(to) == 0 {
                                value += 12
                                to = neighbors[to][d]
                            }
                        }
                    } else {
                        value += 2000 + advance * 60 + 10 * (9 - abs(2 * c - 9))
                        let back = isBlack ? 0 : 2
                        for d in back..<(back + 2) {
                            let to = neighbors[s][d]
                            if to >= 0 && pieces & bit(to) != 0 { value += 100 }
                        }
                        let forward = isBlack ? 2 : 0
                        for d in forward..<(forward + 2) {
                            let to = neighbors[s][d]
                            if to >= 0 && occupied & bit(to) == 0 { value += 40 }
                        }
                        if advance >= 7 { value += (advance - 6) * 140 }
                    }
                }
                score += isBlack ? value : -value
            }
            return blackTurn ? score : -score
        }
    }

    // Exact board keys with narrower metadata; no probabilistic hash-only hits.
    private struct Entry {
        var white: UInt64 = 0 // turn is stored in the otherwise unused top bit
        var black: UInt64 = 0
        var kings: UInt64 = 0
        var captured: UInt64 = 0
        var score: Int32 = 0
        var generation: UInt32 = 0
        var from: UInt8 = 255
        var to: UInt8 = 0
        var depth: Int8 = -1
        var bound: Int8 = 0
        init() {}
        init(position: Position, move: CompactMove?, score: Int, depth: Int, bound: Int, generation: UInt32) {
            white = position.white | (position.blackTurn ? UInt64(1) << 63 : 0)
            black = position.black; kings = position.kings
            if let move { from = UInt8(move.from); to = UInt8(move.to); captured = move.captured }
            self.score = Int32(score); self.depth = Int8(depth)
            self.bound = Int8(bound); self.generation = generation
        }
        func matches(_ p: Position) -> Bool {
            depth >= 0 && white == (p.white | (p.blackTurn ? UInt64(1) << 63 : 0))
                && black == p.black && kings == p.kings
        }
        var move: CompactMove? {
            from == 255 ? nil : CompactMove(from: Int(from), to: Int(to), captured: captured)
        }
    }
    static var transpositionEntryStride: Int { MemoryLayout<Entry>.stride }
    private struct Timeout: Error {}
    fileprivate final class Search {
        var deadline: UInt64?
        var nodes = 0
        var reusedScores = 0
        var aspirationFailLow = 0
        var aspirationFailHigh = 0
        var doubleReductions = 0
        var doubleResearches = 0
        private var previousGenerationLimit: UInt32 = 0
        var nullProbes = 0
        var nullCutoffs = 0
        private var table = [Entry](repeating: Entry(), count: 1 << 18)
        private var history = [Int](repeating: 0, count: 5000)
        private var killers = [CompactMove?](repeating: nil, count: 128)
        private var ancestors: [Position] = []
        private var generation: UInt32 = 0
        private let win = 1_000_000
        init(start: UInt64, seconds: Double?) {
            deadline = seconds.map { start + UInt64(min(86400, max(0, $0)) * 1e9) }
        }
        func begin(start: UInt64, seconds: Double?) {
            deadline = seconds.map { start + UInt64(min(86400, max(0, $0)) * 1e9) }
            nodes = 0; nullProbes = 0; nullCutoffs = 0; reusedScores = 0
            aspirationFailLow = 0; aspirationFailHigh = 0
            doubleReductions = 0; doubleResearches = 0
            previousGenerationLimit = generation
            ancestors.removeAll(keepingCapacity: true)
            killers = [CompactMove?](repeating: nil, count: 128)
            for i in history.indices { history[i] /= 2 }
        }
        private func checkTime() throws {
            if let deadline, DispatchTime.now().uptimeNanoseconds >= deadline { throw Timeout() }
        }
        func run(_ position: Position, maxDepth: Int, useAspiration: Bool) -> (move: CompactMove?, depth: Int, score: Int?) {
            let moves = position.moves()
            var best = moves.first
            var completed = 0
            var completedScore: Int?
            for depth in 1...max(1, min(64, maxDepth)) {
                generation &+= 1
                do {
                    try checkTime()
                    let center = completedScore ?? 0
                    var radius = useAspiration && depth >= 3 && abs(center) < win - 128 ? 400 : 2 * win + 2
                    while true {
                        let lower = max(-win - 1, center - radius)
                        let upper = min(win + 1, center + radius)
                        let result = try root(position, moves: moves, depth: depth,
                                              lower: lower, upper: upper, preferred: best)
                        if result.score <= lower || result.score >= upper {
                            // Bounds are not completed iteration scores. Widen and
                            // repeat at the SAME depth; timeout preserves the last
                            // wholly completed iteration, including its move.
                            if result.score <= lower { aspirationFailLow += 1 }
                            else { aspirationFailHigh += 1 }
                            radius = min(2 * win + 2, radius * 4)
                            continue
                        }
                        best = result.move; completed = depth; completedScore = result.score
                        break
                    }
                    if let score = completedScore, score > win - 128 { break }
                } catch { break }
            }
            return (best, completed, completedScore)
        }
        private func root(_ position: Position, moves: [CompactMove], depth: Int,
                          lower: Int, upper: Int, preferred: CompactMove?) throws -> (move: CompactMove?, score: Int) {
            var alpha = lower
            var bestScore = -win - 1
            var bestMove: CompactMove?
            ancestors = [position]
            let sorted = ordered(moves, position, preferred: preferred, ply: 0)
            for (i, move) in sorted.enumerated() {
                try checkTime()
                let child = position.applying(move)
                var score: Int
                if i == 0 {
                    score = try -search(child, depth - 1, -upper, -alpha, ply: 1)
                } else {
                    score = try -search(child, depth - 1, -alpha - 1, -alpha, ply: 1)
                    if score > alpha && score < upper {
                        score = try -search(child, depth - 1, -upper, -alpha, ply: 1)
                    }
                }
                if score > bestScore { bestScore = score; bestMove = move }
                alpha = max(alpha, score)
                if alpha >= upper { break }
            }
            return (bestMove, bestScore)
        }
        private func search(_ p: Position, _ depth: Int, _ inputAlpha: Int, _ beta: Int, ply: Int, allowNull: Bool = true) throws -> Int {
            nodes += 1
            if nodes & 255 == 0 { try checkTime() }
            if p.own == 0 { return -win + ply }
            // A repeated search-path position is treated as a draw to avoid cycles.
            // Scores are not cached in king positions: repetition depends on history.
            if p.kings != 0 && ancestors.contains(p) { return 0 }
            let slot = Int(p.hash & UInt64(table.count - 1))
            let cached = table[slot]
            let hit = cached.matches(p)
            let cacheScore = p.kings == 0
            if hit && cacheScore && Int(cached.depth) >= depth {
                let cachedScore = Int(cached.score)
                let score = cachedScore > win - 128 ? cachedScore - ply :
                    (cachedScore < -win + 128 ? cachedScore + ply : cachedScore)
                if cached.bound == 0 || (cached.bound > 0 && score >= beta) || (cached.bound < 0 && score <= inputAlpha) {
                    if cached.generation <= previousGenerationLimit { reusedScores += 1 }
                    return score
                }
            }
            let leaf = depth <= 0 || ply >= 120
            let moves = p.moves(capturesOnly: leaf)
            if moves.isEmpty {
                if leaf && p.hasQuietMove() { return p.evaluation() }
                return -win + ply
            }
            let capture = moves[0].captured != 0
            if ply >= 120 { return p.evaluation() }
            // Verified null-move pruning is confined to quiet, man-only middlegames.
            // Passing is only a bound probe, never a move returned to the caller.
            // Avoid sparse endings and positions where passing permits a forced capture.
            if allowNull && depth >= 4 && beta == inputAlpha + 1 && !capture && p.kings == 0
                && p.own.nonzeroBitCount >= 5 && p.enemy.nonzeroBitCount >= 5
                && abs(beta) < win - 128 && p.evaluation() >= beta + 200 {
                var passed = p
                passed.blackTurn.toggle()
                let replies = passed.moves()
                if !replies.isEmpty && replies[0].captured == 0 {
                    nullProbes += 1
                    let reducedDepth = max(0, depth - 3 - depth / 6)
                    let probe = try -search(passed, reducedDepth, -beta, -beta + 1, ply: ply + 1, allowNull: false)
                    if probe >= beta {
                        // Recheck the real side to move before accepting the cutoff.
                        let verified = try search(p, reducedDepth, beta - 1, beta, ply: ply, allowNull: false)
                        if verified >= beta { nullCutoffs += 1; return beta }
                    }
                }
            }
            ancestors.append(p)
            defer { ancestors.removeLast() }
            let sorted = ordered(moves, p, preferred: hit ? cached.move : nil, ply: ply)
            var alpha = inputAlpha
            var best = -win - 1
            var bestMove: CompactMove?
            for (i, move) in sorted.enumerated() {
                let child = p.applying(move)
                // A forced reply does not consume a decision ply. The absolute ply
                // guard and repetition check still bound king cycles.
                let nextDepth = max(0, depth - (moves.count == 1 ? 0 : 1))
                var score: Int
                if i == 0 {
                    score = try -search(child, nextDepth, -beta, -alpha, ply: ply + 1)
                } else {
                    // Only late quiet moves are reduced. Any improvement is verified
                    // at full depth; captures and promotions are never reduced.
                    let reduce = depth >= 4 && i >= 4 && !capture && child.kings == p.kings && beta == inputAlpha + 1
                    // One additional reduced ply only for late man middlegame moves.
                    let double = reduce && depth >= 6 && i >= 6 && p.kings == 0
                        && p.own.nonzeroBitCount >= 5 && p.enemy.nonzeroBitCount >= 5
                    let reduction = double ? 2 : (reduce ? 1 : 0)
                    if double { doubleReductions += 1 }
                    score = try -search(child, max(0, nextDepth - reduction), -alpha - 1, -alpha, ply: ply + 1)
                    if reduce && score > alpha {
                        if double { doubleResearches += 1 }
                        score = try -search(child, nextDepth, -alpha - 1, -alpha, ply: ply + 1)
                    }
                    if score > alpha && score < beta { score = try -search(child, nextDepth, -beta, -alpha, ply: ply + 1) }
                }
                if score > best { best = score; bestMove = move }
                if score > alpha { alpha = score }
                if alpha >= beta {
                    if !capture {
                        killers[ply] = move
                        let h = (p.blackTurn ? 2500 : 0) + move.historyIndex
                        history[h] = min(100_000, history[h] + max(1, depth * depth))
                    }
                    break
                }
            }
            if !hit || depth >= Int(cached.depth) || cached.generation != generation {
                let stored = best > win - 128 ? best + ply : (best < -win + 128 ? best - ply : best)
                table[slot] = Entry(position: p, move: bestMove, score: stored, depth: depth,
                                    bound: best <= inputAlpha ? -1 : (best >= beta ? 1 : 0), generation: generation)
            }
            return best
        }
        private func ordered(_ moves: [CompactMove], _ p: Position, preferred: CompactMove?, ply: Int) -> [CompactMove] {
            if moves.count < 2 { return moves }
            var ranked = moves.enumerated().map { i, move -> (Int, Int, CompactMove) in
                var value = history[(p.blackTurn ? 2500 : 0) + move.historyIndex]
                if move == preferred { value += 10_000_000 }
                if move == killers[ply] { value += 200_000 }
                value += (move.captured & p.kings).nonzeroBitCount * 500_000
                if p.kings & bit(move.from) == 0 && (p.blackTurn ? move.to >= 45 : move.to < 5) { value += 300_000 }
                return (value, i, move)
            }
            ranked.sort { $0.0 == $1.0 ? $0.1 < $1.1 : $0.0 > $1.0 }
            return ranked.map { $0.2 }
        }
    }
}
