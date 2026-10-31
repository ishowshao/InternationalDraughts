import Foundation

/// Small independently fitted linear evaluator for positions containing kings.
/// Ordinary-man pattern knowledge remains active after a promotion.
enum KingEvaluation {
    static let featureCount = 63
    private static let weights: [Double]? = {
        guard let url = Bundle.main.url(forResource: "KingEvaluation", withExtension: "bin"),
              let data = try? Data(contentsOf: url), data.count == featureCount * 3 * 4 else { return nil }
        return stride(from: 0, to: data.count, by: 4).map { i in
            let bits = UInt32(data[i]) | UInt32(data[i+1]) << 8 | UInt32(data[i+2]) << 16 | UInt32(data[i+3]) << 24
            return Double(Float(bitPattern: bits))
        }
    }()
    static var isAvailable: Bool { weights != nil }
    static func phase(_ count: Int) -> (Int, Int, Double) {
        if count <= 4 { return (0, 0, 0) }
        if count < 12 { return (0, 1, Double(count - 4) / 8) }
        if count < 24 { return (1, 2, Double(count - 12) / 12) }
        return (2, 2, 0)
    }
    static func evaluate(white: UInt64, black: UInt64, kings: UInt64) -> Int? {
        guard let weights else { return nil }
        let (a, b, t) = phase((white | black).nonzeroBitCount)
        var score = 0.0
        visit(white: white, black: black, kings: kings) { index, value in
            score += (weights[a * featureCount + index] * (1 - t) + weights[b * featureCount + index] * t) * value
        }
        return Int((score * 20).rounded())
    }
    private static func bit(_ s: Int) -> UInt64 { UInt64(1) << s }
    private static let adjacent: [[Int]] = (0..<50).map { s in
        let i = StrongAI.index(s), r = i / 10, c = i % 10
        return [(-1,-1),(-1,1),(1,-1),(1,1)].map { dr, dc in
            let y=r+dr, x=c+dc
            return (0..<10).contains(y) && (0..<10).contains(x) ? y*5+x/2 : -1
        }
    }
    /// Sparse antisymmetric features shared by the trainer and runtime.
    static func visit(white: UInt64, black: UInt64, kings: UInt64, emit: (Int, Double) -> Void) {
        let occupied = white | black, wm = white & ~kings, bm = black & ~kings
        let menDifference = wm.nonzeroBitCount - bm.nonzeroBitCount
        emit(0, Double(menDifference))
        emit(1, Double((white & kings).nonzeroBitCount - (black & kings).nonzeroBitCount))
        emit(2, Double((white & kings != 0 ? 1 : 0) - (black & kings != 0 ? 1 : 0)))
        let patterns = PatternEvaluation.evaluate(white: wm, black: bm) ?? (menDifference * 2000)
        emit(3, Double(patterns) / 2000 - Double(menDifference))
        emit(12, Double((black & kings == 0 ? (white & kings).nonzeroBitCount : 0)
            - (white & kings == 0 ? (black & kings).nonzeroBitCount : 0)))
        for isBlack in [false, true] {
            let own = isBlack ? black : white, enemy = isBlack ? white : black
            let sign = isBlack ? -1.0 : 1.0
            var threats: UInt64 = 0, opponents = enemy
            while opponents != 0 {
                let from = opponents.trailingZeroBitCount; opponents &= opponents - 1
                for d in 0..<4 {
                    var target = adjacent[from][d]
                    while target >= 0 && occupied & bit(target) == 0 {
                        let landing = adjacent[target][d]
                        if landing >= 0 && occupied & bit(landing) == 0 { threats |= bit(target) }
                        if kings & bit(from) == 0 { break }
                        target = landing
                    }
                }
            }
            var remaining = own, advance = 0, support = 0, safe = 0, unsafe = 0
            var nearest = 0, diagonal = 0, balance = 0, mobility = 0
            while remaining != 0 {
                let s = remaining.trailingZeroBitCount; remaining &= remaining - 1
                let i = StrongAI.index(s), r = i / 10, c = i % 10
                balance += 2*c-9
                if kings & bit(s) != 0 {
                    emit(13 + (isBlack ? 49-s : s), sign)
                    if r+c == 9 { diagonal += 1 }
                    var distance = 9, enemies = enemy
                    while enemies != 0 {
                        let e=enemies.trailingZeroBitCount; enemies &= enemies-1
                        let ei=StrongAI.index(e)
                        distance=min(distance,max(abs(r-ei/10),abs(c-ei%10)))
                    }
                    nearest += distance
                    for d in 0..<4 {
                        var to=adjacent[s][d]
                        while to >= 0 && occupied & bit(to) == 0 {
                            if threats & bit(to) == 0 { safe += 1 } else { unsafe += 1 }
                            to=adjacent[to][d]
                        }
                    }
                } else {
                    advance += isBlack ? r : 9-r
                    let back=isBlack ? 0 : 2, forward=isBlack ? 2 : 0
                    for d in back..<(back+2) { let to=adjacent[s][d]; if to >= 0 && own & bit(to) != 0 { support += 1 } }
                    for d in forward..<(forward+2) { let to=adjacent[s][d]; if to >= 0 && occupied & bit(to) == 0 { mobility += 1 } }
                }
            }
            for (index, value) in [(4,advance),(5,support),(6,safe),(7,unsafe),(8,nearest),(9,diagonal),(10,abs(balance)),(11,mobility)] {
                emit(index, sign * Double(value))
            }
        }
    }
}
