# 大师第二版：学习王棋评估与 Scan 3.1 复测

日期：2026-10-31。旧大师基线为提交 `3326738f25542eba13476095424c80730914efe9`。最终实现保留原来的搜索策略，加入等价提速和新训练的王棋评估；未采用中途表现退步的缓存/选择性搜索实验。

## 最终结果

从对应大师视角，胜 1、和 0.5、负 0：

| 对比 | 盘数 | 胜 / 和 / 负 | 得分率 |
|---|---:|---|---:|
| 旧大师 vs Scan（上一轮） | 20 | 2 胜 / 3 和 / 15 负 | 17.5% |
| 新大师 vs Scan（相同开局） | 20 | 1 胜 / 3 和 / 16 负 | 12.5% |
| 新大师 vs 旧大师（另一批开局） | 12 | 3 胜 / 9 和 / 0 负 | 62.5% |

**结论：这版对旧大师直接交手占优，但对 Scan 的得分率由 17.5% 降至 12.5%，本轮没有证实缩小差距。样本小，不能断言真实棋力必然下降，也不能用直接对战旧大师的优势宣称全面增强。当前保留为本地候选，尚未发布，不建议仅凭这组结果发布为更强的大师。**

最终候选固定后没有中途调参或删掉已完成对局。Scan 对比复用原来的 10 组开局，便于对照，但这是多次使用的开发基准，不能声称完全盲测；旧大师基线来自前一轮，没有交错重跑。12 盘直接对比使用未参加此前开发试打的开局 400–405（各随机 10 个合法半步，交换颜色）。小样本不足以证明长期稳定胜率或换算可靠 Elo。

## 最终采用的改动

1. **普通子评分提速**：预先将旋转/颜色交换的棋形权重折叠到对应区域，运行时用位提取和三进制查表。10,000 个随机棋盘与旧评分逐值一致。原始 `DraughtsPatterns.bin` 没有改动。
2. **吃子生成提速**：先用预计算位掩码筛选能够开始吃子的普通子，再递归生成完整连吃。保留最大吃子优先、被吃棋子阻挡、最终落点升王等规则。
3. **王棋局面学习评估**：升王后继续使用已有普通子棋形信息，再结合子力、王棋位置、活动范围、受威胁落点、与敌子的距离等 63 个反对称特征。按总子数 4、12、24 三个阶段节点插值，共 189 个 Float32 参数，仅增加 756 字节资源。

搜索仍为原版 PVS、原版迟着缩减、每步独立 65,536 条目置换表；王棋位置不复用缓存分数。没有保留失败实验中的 Session、扩大缓存或新的缩减幅度。新模型的参数来自本项目拟合，Scan 仅在离线训练中输出评分、在比赛中作为独立进程；App 不包含其源码、可执行文件或原版权重文件。

## 王棋训练

- 固定 Scan 3.1 提交 `7aae17e7b7bfc47744601afb1ee7655e18983ce5` 的静态评分作为监督标签；不是深度搜索标签或完美残局答案。
- 固定采样种子 20261031，带探索的吃子搜索选招，记录有王棋且当前方无强制吃子的局面。
- 按棋盘全局去重后 **116,343** 个局面；**104,872** 训练，**11,471** 验证。按整盘采样游戏划分，避免同局相邻位置泄漏；同一棋盘不同时出现在两组。
- 普通子为 100 分的尺度下，留出局面的教师评分 RMSE：原手工评估 **145.45**，新模型 **67.60**。这是回归误差，不直接代表棋力。
- 特征导出和运行时共享 Swift 特征定义；Python 独立拟合并投影，32 个固定局面的 Swift 整数推理与独立投影误差不超过 1 个搜索评分单位。
- 重现方法、数据和模型指纹见 [训练说明](training/king/README.md)。

## 保留的失败试验

- 提速、扩大每步缓存、调整缩减：开发组 12 盘对旧大师 6 胜、2 和、4 负。
- 加入局内 Session 与王棋路径缓存：发现线性历史检索开销后中止，保留 4 盘完整开发结果（1 胜、1 和、2 负），另有一盘未完成。
- 将历史检索改为集合索引后，完整跑完新旧大师 12 盘（5 胜、3 和、4 负）与 Scan 20 盘（1 胜、0 和、19 负）。由于对 Scan 明显退步，撤回这些搜索改动。详见 [失败实验报告](master-search-v2-report.md) 和 `experiments/master-search-v2.patch`。

这些实验不混入最终候选的胜率，也不能据此把最终增益精确分摊到各项改动。

## 比赛条件与实际用时

- Apple M3 Max、macOS 27.0.1；本机 CPU，对局顺序运行，双方单线程、每步目标 300 ms，不同时编译、训练或跑模拟器测试。不是 iPhone 实机性能数据。
- 当前大师 `swiftc -O`、最大 32 决策层，旧大师为原提交快照 `MasterV1.swift` 和 `PatternEvaluationV1.swift`。
- Scan 3.1 原版代码和权重，Clang C++14 `-O3`，`book=false, bb-size=0, threads=1, tt-size=24`。原版二进制与第一轮完全相同，提供真实行棋历史，局内保留缓存，不 ponder。
- 相同时间预算，不强制相同内存：大师 65,536 条目缓存，Scan 16,777,216 条目。Scan 未使用开局库和残局库，结果不代表它配齐数据库后的上限。

| 指标（新大师 vs Scan） | 新大师 | Scan |
|---|---:|---:|
| 平均每步实际用时 | 244.9 ms | 226.2 ms |
| 最长单步 | 300.2 ms | 309.4 ms |
| 非唯一走法完成深度中位数 | 9 | 20 |
| 各自报告节点 / 秒 | 2.72 M | 8.93 M |

各引擎深度与节点定义不同，不据此换算计算能力倍数。用时含强制单招，排除复核判和后的继续行棋。

## 判定和验证

每步验证合法性及新旧规则走法集合。无合法走法判负、三次重复及 25 回合仅王移动无吃子判和；240 半步上限标记未决。使用与前一轮相同的 `summarize_scan.py` 复核 FMJD 2024 特殊残局限步，原始日志完整保留，不用评估分数提前判胜。规则细节见 [第一轮报告](master-vs-scan-report.md)。

- 6,500 个规则差分局面（包含王棋局面），24 组独立 Minimax 参考检查（无合法走法样本跳过）通过。
- 10,000 个普通子棋盘的新旧棋形评分一致；32 个王棋推理固定样本通过独立投影核对。
- iPhone 17 / iOS 26.2 模拟器、Release 构建：14 项单元测试与 1 项中英文大师实际落子 UI 测试全部通过；包含新王棋模型打包、独立投影与颜色反对称核对。结果包：`build/MasterKing-Tests.xcresult`。没有进行 iPhone 真机性能测试。

## Scan 对局明细

| 开局 | 新大师颜色 | 复核结果 | 有效半步 | 结束原因 |
|---|---|---|---:|---|
| 0 | white | loss | 158 | no legal moves |
| 0 | black | loss | 123 | no legal moves |
| 1 | white | loss | 106 | no legal moves |
| 1 | black | loss | 101 | no legal moves |
| 2 | white | loss | 130 | no legal moves |
| 2 | black | loss | 107 | no legal moves |
| 3 | white | loss | 110 | no legal moves |
| 3 | black | draw | 129 | 6.4: 5 moves each |
| 4 | white | loss | 86 | no legal moves |
| 4 | black | win | 136 | no legal moves |
| 5 | white | draw | 159 | 6.3: sole occupation of long diagonal, 5 moves each |
| 5 | black | loss | 103 | no legal moves |
| 6 | white | loss | 134 | no legal moves |
| 6 | black | loss | 111 | no legal moves |
| 7 | white | loss | 128 | no legal moves |
| 7 | black | draw | 183 | 6.4: 5 moves each |
| 8 | white | loss | 98 | no legal moves |
| 8 | black | loss | 137 | no legal moves |
| 9 | white | loss | 132 | no legal moves |
| 9 | black | loss | 117 | no legal moves |

## 复现最终候选

先按 [Scan 基准说明](master-vs-scan-report.md) 准备比赛用原版 Scan。保持本机空闲，顺序运行：

```sh
Benchmarks/run.sh --verify-only
CANDIDATE=strong OPPONENT=master-v1 PAIRS=6 START_PAIR=400 OPENING_PLIES=10 \
  build/ai-benchmark > build/master-king-vs-v1-rerun.jsonl
CANDIDATE=strong OPPONENT=scan PAIRS=10 START_PAIR=0 OPENING_PLIES=6 \
  build/ai-benchmark > build/master-king-vs-scan-rerun.jsonl
python3 Benchmarks/summarize_scan.py build/master-king-vs-v1-rerun.jsonl
python3 Benchmarks/summarize_scan.py build/master-king-vs-scan-rerun.jsonl
```

原始日志为 `results-master-king-vs-v1.jsonl`、`results-master-king-vs-scan.jsonl`；汇总为对应 `summary-*.json`；冻结配置与源码/模型哈希见 `metadata-master-king.json`。限时对局受机器负载影响，不保证重跑棋谱完全相同。
