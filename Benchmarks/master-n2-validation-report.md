# 大师 vs Scan 3.1：30%+ 目标复测

日期：2026-10-31。状态：**尚未达到独立及合计得分门槛，目标未完成**。没有提交或发布 App Store。

## 结果

从大师视角，胜1、和0.5、负0；达到半步上限且规则复核后仍未决的对局单列，保守计0分，不伪装成和棋。

| 对照 | 盘数 | 胜 / 和 / 负 / 未决 | 得分率 |
|---|---:|---|---:|
| 原大师 vs Scan（原开发开局） | 20 | 2 / 3 / 15 / 0 | 17.5% |
| 当前候选 vs Scan（开发组） | 20 | 4 / 3 / 13 / 0 | 27.5% |
| 当前候选 vs Scan（独立组） | 40 | 6 / 9 / 25 / 0 | 26.2% |
| 当前候选合计 | 60 | 10 / 12 / 38 / 0 | 26.67% |

开发组为反复使用的0–9号开局，不能当作盲测。独立组为预先登记的1000–1019号开局，每组交换颜色；算法、模型、时限在看到独立结果前冻结，40盘全部纳入，没有中途调参或提前停止。开发组最佳为27.5%时，决定先验证泛化而非继续针对20盘调参；在读取独立结果前明确要求独立组与60盘合计都超过30%。登记见 [复测计划](master-holdout-plan.json)，冻结实现见 [元数据](metadata-master-final-holdout.json)。

这证明的是上述条件下的样本得分，不是长期真实胜率的统计保证，也不换算Elo。旧大师原基线没有与本轮交错重跑；未在独立开局上重测旧大师。开发组和独立组分开报告，避免把自适应调参的数据当作独立证据。

## 当前候选实现

- 普通子使用独立训练的分阶段5×4棋形表：24个区域、每区10个有效格、两个阶段头，按剩余子数8至40线性插值；2,834,352个Int16参数，5,668,704字节。运行时先折叠旋转/颜色交换贡献，再做查表。原205 KiB模型仍保留，供王棋模型特征与资源缺失回退使用。
- 使用此前训练的63特征、三个阶段的王棋评估（189个Float32参数，756字节）。训练误差改善不直接等于实战提升，失败候选完整保留。
- 带复核的空步剪枝仅用于无王、双方至少5个子、当前无强制吃子、非主变窗口、深度至少4、静态分比界限高200搜索单位的局面。假想换手后对方也无强制吃子才探测；探测通过后再以真实行棋方进行缩减深度复核。空步不作为合法走法返回，不用于王棋或稀疏残局。
- 其余保持原搜索：PVS、原迟着缩减、每步65,536条目缓存；不复用王棋缓存分数，不保留前一盘搜索状态。走法生成和原棋形查表的等价提速保留。

“复核”是选择性搜索的风险控制，不是数学上证明每次剪枝正确。独立组实际记录 2,853,805 次空步探测、2,532,546 次通过复核的截断，证明这项路径确实被执行。

## 训练与资源来源

使用固定Scan 3.1提交的静态评分输出作为离线监督标签，不是深度搜索标签、完美残局答案或完整强度自我对弈。约200万请求样本去重为1,983,709个棋盘；按整盘生成游戏留出，1,781,145训练、202,564验证，相同棋盘不跨组。当前采用P2模型，验证RMSE13.0040（普通子=100），并未采用RMSE更低但实战更差的P3残差模型。训练未使用比赛棋谱。

当前模型SHA256：`0ed5bf77cda732ab06e2135df4adfecbf8fa2119ecb7e95100b3e667126e9109`。训练源码、参数、原始数据指纹和重现方法见 [P2训练说明](training/phasewide/README.md)。App只包含项目的Swift实现和拟合资源，不包含Scan可执行文件、源码或原版权重文件。

## 比赛条件

Apple M3 Max、macOS27.0.1，本机CPU，Swift `-O`；双方单线程、每步目标300ms。不是iPhone真机性能测试。比赛期间没有同时训练、编译或运行模拟器测试。

Scan为原版3.1，固定提交 `7aae17e7b7bfc47744601afb1ee7655e18983ce5`，原版权重；`book=false, bb-size=0, threads=1, tt-size=24`，不ponder，提供实际行棋历史，局内保留缓存。双方没有强制同内存：Scan约256MiB置换表，当前大师65,536条目。此成绩不代表Scan配齐开局/残局库后的上限。

每步经独立规则引擎检查合法性，最终无合法走法判负；三次重复与50半步仅王移动无吃子判和，240半步上限未决。复核脚本按前一轮同样的FMJD2024特殊残局16/5步条件判定，原始与复核结果均保留。规则来源及限制见 [最初对照报告](master-vs-scan-report.md)。

| 独立组实际指标 | 大师 | Scan |
|---|---:|---:|
| 平均单步（含强制单招） | 243.3 ms | 232.7 ms |
| 最长单步 | 300.2 ms | 309.7 ms |
| 非强制走法完成深度中位数 | 10 | 20.0 |
| 各自报告节点/秒 | 2.65 M | 8.57 M |

节点与深度定义不同，不据此换算计算能力倍数；耗时排除特殊残局复核判和后的继续行棋。限时对局受系统负载影响，不保证重跑棋谱相同。

## 验证

- 6,500个规则差分局面、24组浅层独立Minimax抽样（无合法走法样本跳过）、10,000个原棋形等价检查、独立Python投影数值和颜色反对称核对通过。Minimax检查是2–3层稀疏局面，不直接证明空步剪枝的深层正确性。
- Release/iPhone17/iOS26.2模拟器：16项单元测试、1项中英文大师实际落子UI测试通过；包含新模型资源与推理核对、空步在普通子中盘实际触发、在王棋局面禁用。结果包 `build/MasterGoal-Tests.xcresult`。
- 三次新进程冷启动选招分别0.300057292、0.300106042、0.300100792秒，均完成10层。并未仅测预热后的模型。
- 最终独立组之前只增加诊断计数/Scan info日志、清理未使用App资源，没有改变开发组N2的权重和搜索参数；最终源代码与二进制指纹在冻结元数据中。

## 全部开发实验

| 实验 | 胜 / 和 / 负 / 未决 | 得分率 | 数据 |
|---|---|---:|---|
| 原大师 | 2 / 3 / 15 / 0 | 17.5% | [原始对局](results-master-vs-scan.jsonl) |
| 王棋学习候选 | 1 / 3 / 16 / 0 | 12.5% | [原始对局](results-master-king-vs-scan.jsonl) |
| W1 扩大棋形 | 1 / 2 / 17 / 0 | 10.0% | [原始对局](results-master-wide-vs-scan.jsonl) |
| K1 王棋缓存评分 | 2 / 1 / 16 / 1 | 12.5% | [原始对局](results-master-kingtt-vs-scan.jsonl) |
| N1 原模型＋空步 | 1 / 4 / 15 / 0 | 15.0% | [原始对局](results-master-null-vs-scan.jsonl) |
| P1 分阶段4×4 | 4 / 2 / 14 / 0 | 25.0% | [原始对局](results-master-phase-vs-scan.jsonl) |
| P2 分阶段5×4 | 3 / 4 / 13 / 0 | 25.0% | [原始对局](results-master-phasewide-vs-scan.jsonl) |
| P3 小棋形先验＋大棋形修正 | 3 / 3 / 14 / 0 | 22.5% | [原始对局](results-master-residualwide-vs-scan.jsonl) |
| N2 P2＋带复核空步 | 4 / 3 / 13 / 0 | 27.5% | [原始对局](results-master-phase-null-vs-scan.jsonl) |

所有已完成对局均保留。更早的搜索缓存/缩减实验见 [未采用实验](master-search-v2-report.md)。这些小样本不支持精确分摊各改动的收益，也不把失败实验从总研究记录中删除。

## 独立组逐盘结果

| 开局 | 大师颜色 | 结果 | 有效半步 | 原因 |
|---|---|---|---:|---|
| 1000 | white | draw | 121 | threefold repetition |
| 1000 | black | loss | 125 | no legal moves |
| 1001 | white | loss | 92 | no legal moves |
| 1001 | black | win | 96 | no legal moves |
| 1002 | white | loss | 118 | no legal moves |
| 1002 | black | loss | 111 | no legal moves |
| 1003 | white | win | 101 | no legal moves |
| 1003 | black | loss | 89 | no legal moves |
| 1004 | white | win | 167 | no legal moves |
| 1004 | black | loss | 89 | no legal moves |
| 1005 | white | loss | 100 | no legal moves |
| 1005 | black | win | 174 | no legal moves |
| 1006 | white | loss | 126 | no legal moves |
| 1006 | black | draw | 216 | 25 king-only moves each without capture |
| 1007 | white | win | 121 | no legal moves |
| 1007 | black | loss | 99 | no legal moves |
| 1008 | white | loss | 126 | no legal moves |
| 1008 | black | loss | 127 | no legal moves |
| 1009 | white | draw | 131 | 6.3: sole occupation of long diagonal, 5 moves each |
| 1009 | black | loss | 129 | no legal moves |
| 1010 | white | loss | 124 | no legal moves |
| 1010 | black | loss | 143 | no legal moves |
| 1011 | white | draw | 169 | threefold repetition |
| 1011 | black | loss | 117 | no legal moves |
| 1012 | white | win | 109 | no legal moves |
| 1012 | black | loss | 109 | no legal moves |
| 1013 | white | loss | 122 | no legal moves |
| 1013 | black | draw | 156 | 6.3: 16 moves each |
| 1014 | white | loss | 104 | no legal moves |
| 1014 | black | loss | 163 | no legal moves |
| 1015 | white | loss | 108 | no legal moves |
| 1015 | black | draw | 138 | threefold repetition |
| 1016 | white | draw | 138 | 6.4: 5 moves each |
| 1016 | black | loss | 137 | no legal moves |
| 1017 | white | loss | 156 | no legal moves |
| 1017 | black | draw | 124 | 6.4: 5 moves each |
| 1018 | white | loss | 190 | no legal moves |
| 1018 | black | loss | 91 | no legal moves |
| 1019 | white | loss | 138 | no legal moves |
| 1019 | black | draw | 219 | threefold repetition |

## 复现

先按 [Scan准备说明](master-vs-scan-report.md) 准备原版对手，再保持机器空闲顺序执行：

```sh
Benchmarks/run.sh --verify-only
CANDIDATE=strong OPPONENT=scan PAIRS=20 START_PAIR=1000 OPENING_PLIES=6 \
  build/ai-benchmark > build/master-holdout-rerun.jsonl
python3 Benchmarks/summarize_scan.py build/master-holdout-rerun.jsonl
```

完整独立棋谱：[JSONL](results-master-final-holdout.jsonl)；[复核汇总](summary-master-final-holdout.json)；[目标汇总](summary-master-goal.json)。
