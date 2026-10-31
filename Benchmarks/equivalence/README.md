# N5等价提速检查

基线为 `../experiments/session/StrongAI.swift.snapshot`（N4），仅重命名为LeafBaselineAI并暴露Entry stride；当前App StrongAI为N5。两者使用相同P2和KingEvaluation资源。

输入为校准工具生成的1200个普通子局面 `build/search-calibration-positions.txt`；每局一个位置，无对Scan比赛结果用于挑选。固定深度6、无时间限制，轮流先运行基线和新版。检查走法、节点、深度、空步探测及截断数量完全一致。另外8个固定种子游戏，共96次带Session的连续决策，深度5，对照走法、节点、跨步分数命中。

结果 `../leaf-equivalence-results.json`：20,658,910节点完全一致，基线8.446秒，新版4.992秒（1.692倍）；连续决策0.174秒对0.107秒（1.615倍）。Entry stride为96/48字节。短微基准存在计时噪声，不能直接换算棋力或保证所有局面都提速。普通子固定深度样本不覆盖全部王棋搜索状态；CLI的6500局面生成器包含王棋并独立核对吃子/可动性。

编译命令：
```sh
swiftc -O InternationalDraughts/Engine.swift InternationalDraughts/AdvancedAI.swift InternationalDraughts/StrongAI.swift InternationalDraughts/PatternEvaluation.swift InternationalDraughts/KingEvaluation.swift InternationalDraughts/PhaseWidePatternEvaluation.swift build/LeafBaselineAI.swift Benchmarks/equivalence/main.swift -o build/leaf-equivalence
build/leaf-equivalence build/search-calibration-positions.txt
```
