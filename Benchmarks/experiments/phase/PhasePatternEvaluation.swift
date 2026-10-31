import Foundation

/// Independently fitted 4x4 tables interpolated by remaining piece count.
enum PhasePatternEvaluation {
    private static let configurations = 6561 // 3^8: empty, white man, black man
    private static let patches: [[Int]] = {
        var result: [[Int]] = []
        for row in stride(from: 0, through: 6, by: 2) {
            for col in stride(from: 0, through: 6, by: 2) {
                var squares: [Int] = []
                for r in row..<(row + 4) {
                    for c in col..<(col + 4) where (r + c) % 2 == 1 { squares.append(r * 5 + c / 2) }
                }
                result.append(squares)
            }
        }
        return result
    }()
    private static let weights: [Int16]? = {
        guard let url = Bundle.main.url(forResource: "PhasePatterns", withExtension: "bin"),
              let data = try? Data(contentsOf: url), data.count == 32 * configurations * 2 else { return nil }
        // Explicit little-endian decoding avoids alignment and platform assumptions.
        return stride(from: 0, to: data.count, by: 2).map {
            Int16(bitPattern: UInt16(data[$0]) | UInt16(data[$0 + 1]) << 8)
        }
    }()

    static var isAvailable: Bool { weights != nil }

    // Fold the rotated/color-swapped half into the opposite patch once.
    // Each phase is folded independently before interpolation.
    private static let folded: [Int32]? = {
        guard let weights else { return nil }
        var output = [Int32](repeating: 0, count: weights.count)
        for patch in 0..<32 {
            for code in 0..<configurations {
                var remaining = code, reverse = 0
                for _ in 0..<8 {
                    let digit = remaining % 3
                    reverse = reverse * 3 + (digit == 0 ? 0 : 3 - digit)
                    remaining /= 3
                }
                output[patch * configurations + code] = Int32(weights[patch * configurations + code])
                    - Int32(weights[(patch / 16 * 16 + 15 - patch % 16) * configurations + reverse])
            }
        }
        return output
    }()
    private static let ternary: [Int] = (0..<256).map { bits in
        var value = 0, power = 1
        for i in 0..<8 { if bits & (1 << i) != 0 { value += power }; power *= 3 }
        return value
    }
    @inline(__always) private static func packed(_ bits: UInt64) -> Int {
        Int((bits & 3) | ((bits >> 3) & 12) | ((bits >> 6) & 48) | ((bits >> 9) & 192))
    }
    /// White-relative, one man = 2000. Phase knots at 8 and 40 pieces.
    static func evaluate(white: UInt64, black: UInt64) -> Int? {
        guard let folded else { return nil }
        var late = 0, early = 0
        for row in 0..<4 {
            for column in 0..<4 {
                let shift = row * 10 + column
                let code = ternary[packed(white >> shift)] + 2 * ternary[packed(black >> shift)]
                let offset = (row * 4 + column) * configurations + code
                late += Int(folded[offset])
                early += Int(folded[16 * configurations + offset])
            }
        }
        let phase = min(32, max(0, (white | black).nonzeroBitCount - 8))
        return 2000 * (white.nonzeroBitCount - black.nonzeroBitCount)
            + (late * (32 - phase) + early * phase) / 32
    }
}
