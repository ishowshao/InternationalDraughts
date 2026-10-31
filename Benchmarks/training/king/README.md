# 王棋评估训练

保留普通子模型 `DraughtsPatterns.bin`。在有王棋的局面中，新增 63 个反对称特征（包含原普通子棋形残差、子力、王棋位置、活动范围、受威胁落点、与敌子距离等），按总子数 4、12、24 三个节点线性插值，共 189 个 Float32 参数，756 字节。运行时权重来自本项目拟合，不复制 Scan 的原版权重。

教师是固定提交 `7aae17e7b7bfc47744601afb1ee7655e18983ce5` 的 Scan 3.1，训练工具使用其静态评分输出。采样固定种子 20261031，包含有王棋、当前行棋方无强制吃子的局面。采样通过带随机探索的吃子搜索选招，不是完整 Scan 搜索对局或胜负标签。采样请求 120,000 个位置，最后一局会继续完成；全局按棋盘去重后为 116,343 个。

按整盘采样游戏 ID 划分训练/验证，且相同棋盘（不区分行棋方）只保留一次。104,872 个训练位置，11,471 个验证位置。模型没有截距，所有特征在交换颜色并旋转棋盘后取反，保证评分反对称。训练使用标准化特征、岭回归（惩罚 25），导出小端 Float32。

留出数据对教师评分的 RMSE 为 67.60（普通子 = 100），旧手工王棋评估为 145.45。误差改善不直接等于棋力提升，应以独立对局为准。训练记录和数据/模型哈希见 `model-metadata.json`，独立 Python 投影的推理核对位置见 `golden.json`。

Swift 的 `KingEvaluation.visit` 同时供特征导出和运行时使用，避免两套特征定义漂移。Python 只拟合参数；App 不需要 Python、Scan 或网络。

## 复现

在项目根目录，使用独立临时目录（不要覆盖比赛用 Scan）：

```sh
git clone https://github.com/rhalbersma/scan.git build/scan-king-reproduce
git -C build/scan-king-reproduce checkout 7aae17e7b7bfc47744601afb1ee7655e18983ce5
python3 Benchmarks/training/king/prepare_teacher.py build/scan-king-reproduce
make -C build/scan-king-reproduce/src -j8 CXX=clang++ \
  CXXFLAGS='-pthread -std=c++14 -fno-rtti -O3 -DNDEBUG' LDFLAGS='-pthread -O3'
(cd build/scan-king-reproduce && ./src/scan king-samples > ../king-reproduced.txt)
swiftc -O InternationalDraughts/Engine.swift InternationalDraughts/AdvancedAI.swift \
  InternationalDraughts/StrongAI.swift InternationalDraughts/PatternEvaluation.swift \
  InternationalDraughts/KingEvaluation.swift InternationalDraughts/PhaseWidePatternEvaluation.swift Benchmarks/MasterV1.swift \
  Benchmarks/PatternEvaluationV1.swift Benchmarks/training/king/main.swift -o build/king-features
cp InternationalDraughts/DraughtsPatterns.bin build/DraughtsPatterns.bin
build/king-features build/king-reproduced.txt build/king-reproduced-features.bin
python3 Benchmarks/training/king/train.py build/king-reproduced-features.bin build/KingEvaluation-reproduced.bin
```

同一模型结构下重训后，必须重新核对推理和棋力，不能只根据回归误差替换 App 资源。
