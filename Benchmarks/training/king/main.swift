import Foundation
let input = CommandLine.arguments[1], output = CommandLine.arguments[2]
let lines = try! String(contentsOfFile: input, encoding: .utf8).split(separator: "\n")
var rows = Data()
let baselineTemplate = MasterV1.Position(Array(repeating: nil, count: 100), .white)
var count=0
var seen = Set<String>()
for line in lines {
    let fields=line.split(separator: " ")
    guard fields.count == 3, fields[0].count == 51,
          let target=Float(fields[1]), let group=Float(fields[2]) else { continue }
    guard seen.insert(String(fields[0].dropFirst())).inserted else { continue }
    let chars=Array(fields[0].dropFirst())
    var white:UInt64=0, black:UInt64=0, kings:UInt64=0
    for s in 0..<50 { let c=chars[s], bit=UInt64(1)<<s
        if c == "w" || c == "W" { white |= bit }
        if c == "b" || c == "B" { black |= bit }
        if c == "W" || c == "B" { kings |= bit }
    }
    var features=[Float](repeating: 0, count: KingEvaluation.featureCount*3)
    let (a,b,t)=KingEvaluation.phase((white|black).nonzeroBitCount)
    KingEvaluation.visit(white: white, black: black, kings: kings) { index,value in
        features[a*KingEvaluation.featureCount+index] += Float(value*(1-t))
        features[b*KingEvaluation.featureCount+index] += Float(value*t)
    }
    var baseline = baselineTemplate
    baseline.white=white;baseline.black=black;baseline.kings=kings
    features.append(target);features.append(group);features.append(Float(baseline.evaluation())/20)
    for value in features { var bits=value.bitPattern.littleEndian; withUnsafeBytes(of:&bits) { rows.append(contentsOf:$0) } }
    count += 1
}
try! rows.write(to: URL(fileURLWithPath: output))
print("feature rows \(count)")
