import Foundation
let input = try! String(contentsOfFile: CommandLine.arguments[1], encoding: .utf8)
let positions: [(UInt64, UInt64)] = input.split(separator: "\n").map { line in
    var white: UInt64 = 0, black: UInt64 = 0
    for (s, c) in line.split(separator: " ")[0].dropFirst().enumerated() {
        if c == "w" { white |= UInt64(1) << s }
        if c == "b" { black |= UInt64(1) << s }
    }
    return (white, black)
}
precondition(PhasePatternEvaluation.isAvailable && PhaseWidePatternEvaluation.isAvailable)
_ = PhasePatternEvaluation.evaluate(white: positions[0].0, black: positions[0].1)
_ = PhaseWidePatternEvaluation.evaluate(white: positions[0].0, black: positions[0].1)
func measure(_ wide: Bool) -> (Double, Int) {
    var checksum = 0
    let start = DispatchTime.now().uptimeNanoseconds
    for _ in 0..<1000 {
        for (w, b) in positions {
            checksum &+= wide ? PhaseWidePatternEvaluation.evaluate(white: w, black: b)! : PhasePatternEvaluation.evaluate(white: w, black: b)!
        }
    }
    return (Double(DispatchTime.now().uptimeNanoseconds - start)/1e9, checksum)
}
var small = 0.0, large = 0.0, smallSum = 0, largeSum = 0
for round in 0..<6 {
    let order = round % 2 == 0 ? [false, true] : [true, false]
    for wide in order {
        let (seconds, checksum) = measure(wide)
        if wide { large += seconds; largeSum &+= checksum }
        else { small += seconds; smallSum &+= checksum }
    }
}
let report: [String: Any] = ["evaluationsPerModel": positions.count*6000,
    "P1Seconds": small, "P2Seconds": large, "speedRatio": large/small,
    "P1Checksum": smallSum, "P2Checksum": largeSum, "warmModelLookupOnly": true]
let data = try! JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
print(String(data: data, encoding: .utf8)!)
