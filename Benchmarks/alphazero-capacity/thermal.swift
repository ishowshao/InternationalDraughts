import Foundation
let t=ProcessInfo.processInfo.thermalState
let names:[ProcessInfo.ThermalState:String]=[.nominal:"nominal",.fair:"fair",.serious:"serious",.critical:"critical"]
print("{\"time\":\"\(ISO8601DateFormatter().string(from:Date()))\",\"thermal\":\"\(names[t] ?? "unknown")\",\"low_power\":\(ProcessInfo.processInfo.isLowPowerModeEnabled)}")
