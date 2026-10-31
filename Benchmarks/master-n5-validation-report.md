# N5 独立验证：未达到30%+目标

2026-10-31。本轮没有提交或发布。门槛为独立40盘和开发+独立合计60盘的得分率均超过30%。结果未通过。

| 样本 | 胜 | 和 | 负 | 得分率 |
|---|---:|---:|---:|---:|
| 开发20盘，开局0–9 | 4 | 3 | 13 | 27.5% |
| 独立40盘，开局2000–2019 | 6 | 7 | 27 | 23.75% |
| 合计60盘 | 10 | 10 | 40 | 25% |

双方交换颜色，每步300ms、单线程，原版Scan3.1关闭开局/残局库。开发组反复用于实验选择，不能当盲测。独立组在读取结果前登记，完整40盘，无中途调参、删局或延长样本凑过线。样本得分不是长期真实胜率或Elo。独立组2000–2019现在已经被观察，不能再次声称是新盲测。

N5基于P2模型与带复核空步，保留N4每局独立Session、262144条目TT；优化叶节点走法生成、原地排序、精确棋盘键缓存条目由96降至48字节。普通子模型/王棋模型与N2一致，训练说明见 [P2](training/phasewide/README.md) 与 [王棋](training/king/README.md)。

N5在1200局面的固定深度检查中，走法与20,658,910个搜索节点均与N4一致；96次Session决策的走法、节点、跨步缓存命中也一致。微基准约1.69倍提速，开发组实际吞吐约3.71M节点/秒。提速没有带来达到目标的实战得分，不能将微基准当作棋力证明。见 [等价检查](equivalence/README.md)。

CLI规则、浅层Minimax、模型黄金值检查通过；Release App 17单元+2UI通过（`build/MasterLeaf-Tests.xcresult`），包含中英文大师实际落子与重开局后旧回复隔离。App包、基准、源码目录中的三个模型哈希一致。独立赛后已核验全部冻结指纹与40个唯一开局/颜色组合。

完整证据：

- [预登记计划](master-leaf-holdout-plan.json)
- [冻结配置与最终审计](metadata-master-leaf-holdout.json)
- [独立完整棋谱](results-master-leaf-holdout.jsonl)
- [规则复核及耗时](summary-master-leaf-holdout.json)
- [60盘验收汇总](summary-master-leaf-validation.json)
- N5源快照：`experiments/leaf/StrongAI.swift.snapshot`、`main.swift.snapshot`

规则判定与FMJD特殊残局复核沿用 [首轮对照](master-vs-scan-report.md)，原始结果与复核结果均保留。不同引擎的深度/节点定义不同；未在iPhone真机上测量棋力或耗时。
