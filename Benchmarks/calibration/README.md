# 浅深搜索误差校准与 N3

从此前200万教师生成普通子局面中，固定种子40401随机选游戏，再每个游戏随机选一个双方各至少5子的局面，最多1200个。与比赛开局/胜负结果独立生成，但来自模型训练所用语料，并非独立模型泛化测试。

`SearchProbe.swift` 是P2无空步版本的搜索副本，仅重命名类型并导出根评分；保留原PVS/迟着缩减，不把深层输出视为完美值。每个位置分别跑2/6层和3/7层，共1200组；排除一组终局量级分数后，1199组用于连续分数误差统计。统计时查看了全体误差，没有声称统计留出盲测。

以浅层分数减深层分数的97.5百分位，加100搜索单位后向上取整至100：2/6层余量1600，3/7层余量1500（普通子2000）。元数据见 `metadata.json`，原始位置/评分在build目录，文件哈希可核对。

N3只在6或7层、非主变窗口、无王、双方至少5子、当前无强制吃子且不止一种走法时尝试。若静态分不低于beta减余量，则以beta加余量为界进行减4层探测；探测通过时返回beta。探测子树禁用空步及再次概率剪枝，保留原搜索其他行为。不是数学上可靠的界限，样本内超出余量比例也不是实战错误率；是否采用由完整对局决定。

```sh
python3 Benchmarks/calibration/sample.py build/wide-samples.txt build/search-calibration-positions.txt
swiftc -O InternationalDraughts/Engine.swift InternationalDraughts/AdvancedAI.swift \
 InternationalDraughts/StrongAI.swift InternationalDraughts/PatternEvaluation.swift \
 InternationalDraughts/KingEvaluation.swift InternationalDraughts/PhaseWidePatternEvaluation.swift \
 Benchmarks/calibration/SearchProbe.swift Benchmarks/calibration/main.swift -o build/search-calibration
# build目录需要App对应的三个bin资源（Benchmarks/run.sh会复制）。
build/search-calibration build/search-calibration-positions.txt 2 6 > build/search-calibration-scores.txt
build/search-calibration build/search-calibration-positions.txt 3 7 > build/search-calibration-3-7.txt
```
