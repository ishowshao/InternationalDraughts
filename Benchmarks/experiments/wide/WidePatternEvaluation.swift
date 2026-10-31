import Foundation

/// Independently fitted 5x4 man patterns (ten playable squares per window).
/// KingEvaluation continues to use its original 4x4 feature model.
enum WidePatternEvaluation {
    private static let configurations = 59049
    private static let folded: [Int32]? = {
        guard let url = Bundle.main.url(forResource: "WidePatterns", withExtension: "bin"),
              let data = try? Data(contentsOf: url), data.count == 24 * configurations * 2 else { return nil }
        let weights: [Int16] = stride(from: 0, to: data.count, by: 2).map {
            Int16(bitPattern: UInt16(data[$0]) | UInt16(data[$0 + 1]) << 8)
        }
        var reverse = [Int](repeating: 0, count: configurations)
        for code in 0..<configurations {
            var remaining = code, result = 0
            for _ in 0..<10 {
                let digit = remaining % 3
                result = result * 3 + (digit == 0 ? 0 : 3 - digit)
                remaining /= 3
            }
            reverse[code] = result
        }
        var result = [Int32](repeating: 0, count: weights.count)
        for patch in 0..<24 {
            for code in 0..<configurations {
                result[patch * configurations + code] = Int32(weights[patch * configurations + code])
                    - Int32(weights[(23 - patch) * configurations + reverse[code]])
            }
        }
        return result
    }()
    static var isAvailable: Bool { folded != nil }
    private static let ternary: [Int] = (0..<1024).map { bits in
        var result = 0, power = 1
        for i in 0..<10 { if bits & (1 << i) != 0 { result += power }; power *= 3 }
        return result
    }
    @inline(__always) private static func packed(_ bits: UInt64) -> Int {
        Int((bits & 3) | ((bits >> 3) & 12) | ((bits >> 6) & 48)
            | ((bits >> 9) & 192) | ((bits >> 12) & 768))
    }
    static func evaluate(white: UInt64, black: UInt64) -> Int? {
        guard let folded else { return nil }
        var value = 2000 * (white.nonzeroBitCount - black.nonzeroBitCount)
        for row in 0..<6 {
            for column in 0..<4 {
                let shift = row * 5 + column
                let code = ternary[packed(white >> shift)] + 2 * ternary[packed(black >> shift)]
                value += Int(folded[(row * 4 + column) * configurations + code])
            }
        }
        return value
    }
}
