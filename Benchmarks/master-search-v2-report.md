# 开发实验：搜索优化版（未采用）

日期：2026-10-31。旧大师基线：App 提交 `3326738f25542eba13476095424c80730914efe9`。本次使用独立 Swift 实现，没有翻译或链接 Scan 源码；Scan 仅作为独立对手进程。

本实验对 Scan 只有 5% 得分率，低于原版 17.5%，因此不作为最终大师实现。缓存与选择性搜索调整已撤回；保留数据和源码补丁供审计。

## 实测结果

全部从当前大师/对应候选视角统计：

| 比较 | 盘数 | 胜 / 和 / 负 | 得分率 |
|---|---:|---|---:|
| 旧大师 vs Scan（上一轮基线） | 20 | 2 胜 / 3 和 / 15 负 | 17.5% |
| 新大师 vs Scan（相同开局） | 20 | 1 胜 / 0 和 / 19 负 | 5.0% |
| 新大师 vs 旧大师（新开局） | 12 | 5 胜 / 3 和 / 4 负 | 54.2% |

得分率是胜 1、和 0.5、负 0，不是纯胜率。最终评估开始前固定代码及参数，没有根据途中结果调整实现、删除或重选对局。20 盘小样本不足以断言稳定 Elo 差或长期胜率；基线 Scan 对局来自前一轮，并非与本轮交错重跑。

## 修改内容

1. 将棋形表的旋转、颜色交换预先合并到对称区域，运行时用位提取和三进制查表求值。10,000 个随机局面与旧实现逐值相等；原始模型文件和评分尺度保持一致。
2. 使用预计算位掩码先筛选可吃子的普通子，再执行完整连吃生成；保留最大吃子优先、被吃棋子阻挡、落点升王规则。
3. 置换表从 65,536 扩大至 262,144 条目。同局通过独立 Session 保留搜索结果及衰减后的历史排序，新局创建新 Session；锁保护重叠调用，后台搜索不会覆盖新局状态。
4. 普通子局面继续使用精确棋盘匹配的缓存分数。王棋局面新增当前搜索调用和祖先路径的 64 位上下文标识，仅上下文匹配时复用分数；不同历史不能仅凭同棋盘复用。上下文散列与常规哈希同样有理论碰撞概率，并非形式化无碰撞证明。
5. App 和基准均将实际行棋历史预索引为重复局面集合传入搜索，在搜索评分中对已出现两次的局面再次出现按和棋处理；保留搜索路径中的循环处理。
6. 调整晚序安静走法的缩减条件和幅度，改善结果时重新进行完整深度搜索；吃子、升王不缩减。

此次没有重新训练模型，`DraughtsPatterns.bin` 仍为 209,952 字节，SHA-256 为 `30f23c8c9a9585d6b6f93ad549367ba6a43423b629bcef566e54e3da6c45b48b`。

## 实验设计

- Apple M3 Max，本机 CPU；Swift `-O`，原版 Scan 3.1 C++14 / Clang `-O3`。双方单线程、每步目标 300 ms，顺序运行，未同时跑编译或模拟器测试。
- Scan 固定提交 `7aae17e7b7bfc47744601afb1ee7655e18983ce5`；原版权重，关闭开局库与残局库，默认 `tt-size=24`，提供真实行棋历史。与前一轮完全相同的 Scan 二进制。
- 第一阶段开发试打使用开局 30–35、8 个随机半步，12 盘；当时尚未加入局内 Session 和王棋路径缓存，结果 6 胜、2 和、4 负。该数据仅用于开发，不并入最终胜率。
- 加入 Session 后发现线性历史检索开销，中途停止第二组开发试验；完整保存已结束的 4 盘（1 胜、1 和、2 负），另有 1 盘未完成，不作为验收结果。随后改为等价的重复局面集合索引，重新通过规则、参考搜索和 14 项 Release 单元测试。
- 冻结后新旧大师验收：开局 300–305，每个开局随机 10 个半步，交换颜色，共 12 盘。旧大师由原提交的源码快照编译，保留原始逐格棋形评估和每步新建搜索。
- 冻结后 Scan 复测：开局 0–9、交换颜色，共 20 盘；0 是标准初始局面，其余为固定种子随机 6 个合法半步，和上一轮基线一致，未用于本轮开发试打。
- 相同时间预算，不强制相同内存；新版大师 262,144 个缓存条目，Scan 16,777,216 个条目。不是 iPhone 实机性能测量，也不是搜索/评估/缓存的完整消融实验。

## 实际用时与搜索统计（新大师 vs Scan）

| 指标 | 新大师 | Scan |
|---|---:|---:|
| 平均每步 | 237.0 ms | 223.7 ms |
| 最长单步 | 300.1 ms | 309.3 ms |
| 非唯一走法完成深度中位数 | 10 | 20.0 |
| 各自报告节点 / 秒 | 2.86 M | 8.99 M |

不同引擎的深度和节点定义不同，不据此声称计算能力的线性倍数。用时含强制单招，排除复核判和后的继续行棋。

## 判定与验证

实时检查合法走法、无棋可走判负、三次重复及 25 回合仅王移动无吃子判和，240 半步上限单独记未决。使用同一 `summarize_scan.py` 重放复核 FMJD 2024 特殊残局限步；详见 [第一轮报告](master-vs-scan-report.md)。原始结果和复核结果均保留，不用评估分数提前判胜。

- 6,500 个规则差分局面，包括人造王棋局面；24 组独立穷举 Minimax 对照检查通过（无合法走法样本跳过）。
- 10,000 个随机普通子棋盘的新旧棋形分数一致。
- Release iPhone 17 / iOS 26.2 模拟器：14 项单元测试通过，含新增 Session 复用、独立会话、超时合法回退检查。
- 中英文大师选择、实际应手 UI 测试通过。
- 新模型训练、App Store 版本号变更及发布不属于本次改动。

## Scan 对局明细

| 开局 | 新大师颜色 | 复核结果 | 有效半步 | 结束原因 |
|---|---|---|---:|---|
| 0 | white | loss | 116 | no legal moves |
| 0 | black | loss | 125 | no legal moves |
| 1 | white | loss | 122 | no legal moves |
| 1 | black | loss | 117 | no legal moves |
| 2 | white | loss | 102 | no legal moves |
| 2 | black | loss | 119 | no legal moves |
| 3 | white | loss | 106 | no legal moves |
| 3 | black | loss | 113 | no legal moves |
| 4 | white | loss | 98 | no legal moves |
| 4 | black | win | 94 | no legal moves |
| 5 | white | loss | 130 | no legal moves |
| 5 | black | loss | 99 | no legal moves |
| 6 | white | loss | 122 | no legal moves |
| 6 | black | loss | 119 | no legal moves |
| 7 | white | loss | 108 | no legal moves |
| 7 | black | loss | 141 | no legal moves |
| 8 | white | loss | 104 | no legal moves |
| 8 | black | loss | 171 | no legal moves |
| 9 | white | loss | 120 | no legal moves |
| 9 | black | loss | 115 | no legal moves |

## 复现

先按 [Scan 基准说明](master-vs-scan-report.md) 准备未修改的 Scan。保持本机空闲，顺序运行：

```sh
Benchmarks/run.sh --verify-only
CANDIDATE=strong OPPONENT=master-v1 PAIRS=6 START_PAIR=300 OPENING_PLIES=10 \
  build/ai-benchmark > build/master-v2-vs-v1-rerun.jsonl
CANDIDATE=strong OPPONENT=scan PAIRS=10 START_PAIR=0 OPENING_PLIES=6 \
  build/ai-benchmark > build/master-v2-vs-scan-rerun.jsonl
python3 Benchmarks/summarize_scan.py build/master-v2-vs-v1-rerun.jsonl
python3 Benchmarks/summarize_scan.py build/master-v2-vs-scan-rerun.jsonl
```

原始日志：`results-master-search-v2-vs-v1.jsonl`、`results-master-search-v2-vs-scan.jsonl`。汇总：`summary-master-search-v2-vs-v1.json`、`summary-master-search-v2-vs-scan.json`。冻结配置与代码指纹：`metadata-master-search-v2.json`。限时对局受机器负载影响，不保证重跑棋谱完全相同。
