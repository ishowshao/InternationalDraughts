# 大师 vs Scan 3.1：N8 完整验证

2026-10-31。**本轮未通过预定门槛，目标未完成**。只修改本地候选，没有提交、推送或发布App Store。

## 实测结果

胜1分、和0.5分、负0分；达到240半步且规则复核后仍未决的局面单列，保守计0分。

| 样本 | 盘数 | 胜 / 和 / 负 / 未决 | 得分率 |
|---|---:|---|---:|
| 原大师，同一开发开局 | 20 | 2 / 3 / 15 / 0 | 17.5% |
| N8开发组 | 20 | 4 / 6 / 10 / 0 | 35.00% |
| N8独立组 | 40 | 5 / 12 / 23 / 0 | 27.50% |
| N8合计 | 60 | 9 / 18 / 33 / 0 | 30.00% |

独立组纯胜率为12.5%，合计纯胜率为15.0%。得分率包含和棋贡献，不能称为纯胜率。

开发组0–9号开局已反复用于选算法，不是盲测。独立组4000–4019号开局，每组交换颜色，在任何结果出现前登记并冻结实现，完整40盘全部计入，没有中途调参、删局或追加比赛凑过线。门槛预先定义为独立40盘和合计60盘的得分率均>30%。见 [预登记](master-lmr-holdout-plan.json)、[冻结指纹](metadata-master-lmr-holdout.json)。

这只是本轮固定条件下的样本得分，不保证长期真实得分率稳定超过30%，不换算Elo。反复开发及多轮候选验证也限制了统计推断；之前未通过的独立验证全部保留：N2在1000–1019开局26.25%，N5在2000–2019开局23.75%，N6在3000–3019开局为18.75%（含1盘未决保守计0）。分别见 [N2](master-n2-validation-report.md)、[N5](master-n5-validation-report.md)、[N6](master-n6-validation-report.md)。旧大师没有在本轮独立开局上交错重测，不能把不同开局组的百分比差当成精确提升。

## 当前本地实现

- 普通子采用P2分阶段5×4棋形评估：24区域、每区10有效格、两个阶段头，8至40子线性插值；2,834,352个Int16参数，共5,668,704字节。按旋转交换颜色反对称折叠查表。原205KiB模型保留，供王棋特征和资源缺失时回退使用。
- 王棋使用独立拟合的63特征、三个阶段头，共189个Float32参数、756字节。
- 保留PVS、强制应招延伸、吃子静态搜索、历史/杀手排序、迟着缩减。带复核空步仅在无王、双方至少5子、无强制吃子、深度>=4、非主变窗口且静态分超过beta+200时尝试；假想换手后也无吃子，缩减深度探测后再验证真实行棋方。
- N4每局独立Session保留缓存与衰减历史。262144个精确棋盘键条目，每个48字节（约12MiB）；王棋缓存仅用于排序，不复用评分。重开局释放当前Session，异步旧回复仍受代数隔离。
- N5叶节点只生成吃子，用位棋盘检测无吃子时是否有合法静着；排序原地执行，缓存元数据压缩。与N4固定深度等价提速的证据见 [检查](equivalence/README.md)，不能将这个等价结论扩展到N6全部搜索。
- N6从第3层起以上一完整层评分±400搜索。fail-low/high时半径乘4、同层重算，超时仍采用上一完整层结果；全过程共用原300ms预算。独立组记录3,992次低端扩窗、1,734次高端扩窗，13,509,628次跨步评分命中，3,445,410次空步探测、3,091,818次通过复核的截断。

- N8仅在原晚序缩减条件已满足、深度>=6、第7招起、无王且双方至少5子时，先缩减两层；改善alpha后按完整深度复查，其余晚序招仍缩减一层。新增缩减在本轮独立组实际触发2,132,469次、完整深度复查19,347次。吃子与升王不参与缩减。

“复核”不是数学上证明选择性剪枝总是正确。更深缓存评分复用、迟着缩减及空步会改变固定名义深度的实际搜索视野。窄窗口的隔离验证：诊断副本只复用同深度缓存，1200局面4层窄/宽窗评分相同，24局面与独立Minimax一致，覆盖两种扩窗；生产配置6层有15/1200评分不同。完整方法见 [窗口验证](aspiration/README.md)。

App中困难继续使用AdvancedAI；大师通过实际Engine接口调用StrongAI，并使用每局Session。没有修改难度名称或提高每步预算。

## 模型来源

P2由独立训练代码拟合固定原版Scan3.1的静态评分输出，不是复制其权重文件，也不是完美残局答案或深度搜索标签。约200万样本请求去重为1,983,709棋盘；按整盘生成游戏留出，1,781,145训练、202,564验证，无相同棋盘跨组，不使用本轮比赛棋谱。P2验证RMSE13.0040（普通子100分）；没有采用误差更低但实战较差的P3。模型误差不等于棋力。

[P2训练说明](training/phasewide/README.md)、[王棋训练说明](training/king/README.md)。P2 SHA256 `0ed5bf77cda732ab06e2135df4adfecbf8fa2119ecb7e95100b3e667126e9109`。App只包含项目Swift实现与拟合资源，Scan进程和原版权重仅用于外部训练/基准，未打包进App。

## 比赛条件与实际性能

Apple M3 Max、macOS27.0.1、Swift优化编译；双方单线程、每步目标300ms。比赛期间无并行训练、编译或模拟器测试。不是iPhone真机性能/棋力测量。

Scan3.1固定提交 `7aae17e7b7bfc47744601afb1ee7655e18983ce5`，原版权重，book=false、bb-size=0、threads=1、tt-size=24、不ponder，提供实际行棋历史。Scan约256MiB置换表，双方未强制相同内存。这不代表配齐开局/残局库后的Scan上限。

| 独立组指标 | 大师 | Scan |
|---|---:|---:|
| 平均单步（含唯一合法招） | 241.14ms | 233.66ms |
| 最长单步 | 300.28ms | 317.36ms |
| 非强制走法完成深度中位数 | 11 | 20 |
| 各自报告节点/秒 | 3.31M | 7.63M |

不同引擎深度/节点定义不同，不换算计算能力倍数。上表排除规则复核已判和后的继续行棋。限时搜索受机器负载影响，不保证重跑得到相同棋谱。

每步经独立规则引擎核对完整合法走法集合，无合法走法判负；三次重复、50半步仅王移动无吃子判和，240半步未决。离线复核FMJD2024特殊残局16/5步条件，原始和复核数据均保存。来源和限制见 [首轮报告](master-vs-scan-report.md)。

## 验证与审计

- CLI：6500规则差分局面、原棋形10000等价检查、模型独立投影黄金值、浅层Minimax及Session隔离检查通过。
- N6阶段完成的1200窗口比较、24独立Minimax参考与扩窗覆盖通过，明确区分诊断副本与生产配置。
- Release App：18单元+2UI通过，包含中英文大师实际落子和重开局后丢弃旧回复。结果包 `build/MasterLMR-Tests.xcresult`。
- 完整40盘唯一开局/颜色组合、冻结源码/模型/可执行文件指纹及App/基准模型一致性在最终审计中核对。

## 全部开发实验

| 实验 | 胜 / 和 / 负 / 未决 | 得分率 | 完整数据 |
|---|---|---:|---|
| 原大师 | 2 / 3 / 15 / 0 | 17.5% | [棋谱](results-master-vs-scan.jsonl) |
| 王棋学习 | 1 / 3 / 16 / 0 | 12.5% | [棋谱](results-master-king-vs-scan.jsonl) |
| W1 大棋形 | 1 / 2 / 17 / 0 | 10.0% | [棋谱](results-master-wide-vs-scan.jsonl) |
| K1 王棋缓存 | 2 / 1 / 16 / 1 | 12.5% | [棋谱](results-master-kingtt-vs-scan.jsonl) |
| N1 原模型＋空步 | 1 / 4 / 15 / 0 | 15.0% | [棋谱](results-master-null-vs-scan.jsonl) |
| P1 分阶段4×4 | 4 / 2 / 14 / 0 | 25.0% | [棋谱](results-master-phase-vs-scan.jsonl) |
| P2 分阶段5×4 | 3 / 4 / 13 / 0 | 25.0% | [棋谱](results-master-phasewide-vs-scan.jsonl) |
| P3 残差大棋形 | 3 / 3 / 14 / 0 | 22.5% | [棋谱](results-master-residualwide-vs-scan.jsonl) |
| N2 P2＋带复核空步 | 4 / 3 / 13 / 0 | 27.5% | [棋谱](results-master-phase-null-vs-scan.jsonl) |
| N3 概率剪枝 | 3 / 3 / 14 / 0 | 22.5% | [棋谱](results-master-probcut-vs-scan.jsonl) |
| N4 局内缓存 | 2 / 7 / 11 / 0 | 27.5% | [棋谱](results-master-session-vs-scan.jsonl) |
| N5 等价提速 | 4 / 3 / 13 / 0 | 27.5% | [棋谱](results-master-leaf-vs-scan.jsonl) |
| N6 窄窗口 | 4 / 5 / 11 / 0 | 32.5% | [棋谱](results-master-aspiration-vs-scan.jsonl) |
| N7 较小模型 | 3 / 5 / 12 / 0 | 27.5% | [棋谱](results-master-smallphase-vs-scan.jsonl) |
| N8 中盘晚序两层缩减 | 4 / 6 / 10 / 0 | 35.0% | [棋谱](results-master-lmr-vs-scan.jsonl) |

更早的失败搜索改动见 [历史实验](master-search-v2-report.md)。没有删除未采用的结果。这些样本不支持把总提升精确归因到单一改动。

## 独立组逐盘结果

| 开局 | 大师颜色 | 结果 | 有效半步 | 原因 |
|---|---|---|---:|---|
| 4000 | white | loss | 114 | no legal moves |
| 4000 | black | win | 118 | no legal moves |
| 4001 | white | loss | 120 | no legal moves |
| 4001 | black | draw | 191 | 6.4: 5 moves each |
| 4002 | white | loss | 132 | no legal moves |
| 4002 | black | loss | 177 | no legal moves |
| 4003 | white | draw | 164 | 6.4: 5 moves each |
| 4003 | black | draw | 129 | 6.3: sole occupation of long diagonal, 5 moves each |
| 4004 | white | win | 145 | no legal moves |
| 4004 | black | loss | 125 | no legal moves |
| 4005 | white | draw | 154 | 6.3: sole occupation of long diagonal, 5 moves each |
| 4005 | black | loss | 119 | no legal moves |
| 4006 | white | draw | 124 | 6.3: sole occupation of long diagonal, 5 moves each |
| 4006 | black | loss | 111 | no legal moves |
| 4007 | white | draw | 111 | 6.3: sole occupation of long diagonal, 5 moves each |
| 4007 | black | loss | 103 | no legal moves |
| 4008 | white | draw | 166 | threefold repetition |
| 4008 | black | loss | 185 | no legal moves |
| 4009 | white | loss | 160 | no legal moves |
| 4009 | black | draw | 219 | 25 king-only moves each without capture |
| 4010 | white | loss | 166 | no legal moves |
| 4010 | black | loss | 123 | no legal moves |
| 4011 | white | win | 123 | no legal moves |
| 4011 | black | loss | 129 | no legal moves |
| 4012 | white | loss | 110 | no legal moves |
| 4012 | black | draw | 118 | 6.4: 5 moves each |
| 4013 | white | loss | 114 | no legal moves |
| 4013 | black | draw | 135 | 6.4: 5 moves each |
| 4014 | white | win | 109 | no legal moves |
| 4014 | black | loss | 105 | no legal moves |
| 4015 | white | draw | 132 | 6.4: 5 moves each |
| 4015 | black | draw | 130 | 6.4: 5 moves each |
| 4016 | white | loss | 140 | no legal moves |
| 4016 | black | loss | 99 | no legal moves |
| 4017 | white | loss | 94 | no legal moves |
| 4017 | black | win | 136 | no legal moves |
| 4018 | white | loss | 124 | no legal moves |
| 4018 | black | loss | 147 | no legal moves |
| 4019 | white | loss | 160 | no legal moves |
| 4019 | black | loss | 115 | no legal moves |

## 复现

按 [首轮报告](master-vs-scan-report.md) 准备原Scan3.1，再保持机器空闲顺序执行：

```sh
Benchmarks/run.sh --verify-only
CANDIDATE=strong OPPONENT=scan PAIRS=20 START_PAIR=4000 OPENING_PLIES=6 \
  build/ai-benchmark > build/master-aspiration-rerun.jsonl
python3 Benchmarks/summarize_scan.py build/master-aspiration-rerun.jsonl
```

复现必须使用本报告冻结实现；历史快照见 `experiments/lmr/`。完整 [独立棋谱](results-master-lmr-holdout.jsonl)、[复核统计](summary-master-lmr-holdout.json)、[验收汇总](summary-master-lmr-validation.json)。
