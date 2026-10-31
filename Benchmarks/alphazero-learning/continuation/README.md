# 从 10,000 盘续训至累计 30,000 盘

正式夜间训练由用户启动，本次诊断不启动完整 20,000 盘增量任务。

在仓库根目录运行：

```sh
./Benchmarks/alphazero-learning/continue-30k.sh
```

默认从 `runs/pilot-10k` 的完整 10,000 盘检查点分支到 `runs/continuation-30k`。
继承模型、BatchNorm、AdamW 动量/步数、CPU/MPS/NumPy RNG、100,000 条回放。
原实验不改写；先评测新搜索搭配原 10k 权重，再继续产生 **20,000 盘新棋局**。
到累计 20,000 和 30,000 盘保存模型、评测，30,000 完成后自动退出。

查看进度、恢复和导出：

```sh
./Benchmarks/alphazero-learning/continue-30k.sh --status
# 前台 Ctrl+C 暂停；再次执行启动命令从最近完整批次恢复。
./Benchmarks/alphazero-learning/continue-30k.sh --report-only
```

接电；脚本用 caffeinate 防空闲睡眠。关闭终端也继续运行：

```sh
nohup ./Benchmarks/alphazero-learning/continue-30k.sh > /tmp/draughts-az-30k.log 2>&1 &
```

预计需预留约 6–8 小时，依据上一轮实测外推，并非保证。
新搜索和棋局长度可能改变速度。状态中的 ETA 只计剩余自我对弈及训练，不含评测/保存。
旧版 `run.sh` 仍是原来的 10k 实验入口，不会自动延长。

## 本轮只改一项搜索行为

在已有 MCTS 树内传播精确终局证明：某走法让对手进入已证明必败节点，就保留为必胜走法；
只有所有合法应对都已解决时才证明必败或和棋。未知节点仍由神经网络与 PUCT 处理。
已证明必胜时选择必胜分支；有其他选择时避免已证明必败的分支。必胜根的训练策略目标聚焦于
搜索找到的必胜走法。证明只来自搜索实际走到的规则终局，不读取战术答案、残局库或其他 AI。
每步仍是 128 次模拟，不额外嵌入有界穷举。网络、学习率 0.001、回放容量、采样、曝光次数保持不变。

不会把这项修改描述成已经提高整体棋力：冻结 10k 权重的 64 盘对照是 26 胜、14 和、24 负，
尚无统计显著优势。短战术题正确率略改善；存在“超过题目指定深度才获胜”被严格评分判错的情况。
搜索结果使用终局证明树和独立树遍历双重检查；旧搜索关闭新功能时，访问分布与原版逐项一致。

## 考试

- 64 个固定开局，交换颜色，每个对手 128 盘。
- 固定对手：原 10k 权重＋原搜索、material-2、material-4、App 实际简单模式（随机同分选择保留）。
- 新旧方案均每步 128 次模拟；对 10k 对手的比较衡量整个方案，不单独归因于训练。
- 原 48 道题已用于诊断，只作跟踪；另固定 96 道未用于调参的新题，排除诊断/确认题重叠。
- 新题同时测“当前权重＋新搜索”和“当前权重＋原搜索”，帮助区分权重与搜索带来的变化。
- 保留严格 3/5 半回合胜题口径。更慢的必胜走法仍不计对，不追改旧成绩。
- 每个检查点都保留完整棋局、模型与区间。240 半回合仍未结束标为未决，不冒充和棋。

这次没有未经改动的 30k 平行训练组，无法严格分离“新增盘数”和“新搜索训练目标”的因果贡献。
证据不足或健康异常时不自动扩张预算。默认执行完用户指定的 30k；数值异常/数据损坏/磁盘不足则停止。

结果目录 `Benchmarks/alphazero-learning/runs/continuation-30k/` 中查看 `report.md`、`results.json`、
`health.json`；`review-bundle.zip` 包含新棋局、模型及源码快照，并记录原实验检查点哈希。
完整父实验保留在 `pilot-10k`，分享时如需核验最初 10k 棋局也应保留其包。

暂停或结束后只读复核：

```sh
build/alphazero-capacity/venv/bin/python Benchmarks/alphazero-learning/continuation/audit.py Benchmarks/alphazero-learning/runs/continuation-30k
```

短程验收（只新增 4 盘，不运行夜间正式任务）：

```sh
./Benchmarks/alphazero-learning/continue-30k.sh --smoke --run-dir /tmp/az-cont-smoke --stop-after 10000
./Benchmarks/alphazero-learning/continue-30k.sh --smoke --run-dir /tmp/az-cont-smoke --stop-after 10002
./Benchmarks/alphazero-learning/continue-30k.sh --smoke --run-dir /tmp/az-cont-smoke
```
