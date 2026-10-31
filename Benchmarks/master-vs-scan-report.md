# 当前大师对原版 Scan 3.1 实测

实测日期：2026-10-31。当前 App 源码版本 `3326738f25542eba13476095424c80730914efe9`，没有修改大师算法或权重。

## 结果

从大师视角，20 盘：**2 胜、3 和、15 负**；得分率 **17.5%**（胜 1、和 0.5、负 0）。原始裁判结果：`{'loss': 15, 'draw': 3, 'win': 2}`。未决：0。

| 指标 | 当前大师 | Scan 3.1 |
|---|---:|---:|
| 平均每步实际用时 | 241.0 ms | 225.2 ms |
| 最长单步 | 300.2 ms | 309.8 ms |
| 非唯一走法完成深度中位数 | 9 | 20 |
| 各自引擎报告节点 / 秒 | 2.13 M | 8.80 M |

深度、节点定义随引擎的延伸和剪枝方式不同，不能直接等价为看得远多少倍或单节点性能倍数。用时统计包含强制单招，排除了复核判和之后的行棋。

## 固定实验条件

- 本机 Apple M3 Max，macOS 27.0.1；顺序运行棋局，双方交替搜索，均单线程。不是 iPhone 性能测试。
- 大师使用实际 `StrongAI.chooseMove` 默认 300 ms / 最大 32 决策层和当前 205 KiB 模型。`swiftc -O`。
- Scan 3.1 固定上游提交 `7aae17e7b7bfc47744601afb1ee7655e18983ce5`，由 Git archive 导出干净副本，65 个源码/数据/配置文件与上游逐字节比对一致。没有训练适配代码或棋力修改；C++14 / Clang `-O3` 原生编译。
- Scan 通过 Hub-2 协议作为独立进程参与。`variant=normal, threads=1, book=false, bb-size=0, tt-size=24`，每步 `level move-time=0.3`，不 ponder；原版权重。
- Scan 使用默认 2^24 条目（256 MiB）的置换表，局内保留并收到真实行棋历史；大师保留 App 的每次搜索新建 65,536 条目置换表及搜索路径重复检测，不额外增强历史感知。这是相同时间预算比较，不是相同内存或相同功能消融实验。
- 10 组开局各交换颜色。第 0 组标准初始局面，1–9 组按已有基准的固定种子 7000 + 组号随机走 6 个合法半步。预先确定 20 盘，未挑选或删除结果。该小型开局集并非正式竞赛开局套件。
- 每步检查 App 与 Legacy 规则走法集合相同；Scan 返回的出发格、终点和完整吃子集合必须匹配合法走法。多条飞王路径如起终点及吃子集合一致，使用其中一条等价路径。

## 裁判与特殊残局复核

实时裁判使用无合法走法判负、三次重复、50 个仅王移动且无吃子的半步判和；240 半步上限标记未决，不冒充和棋。无投降阈值或评估分数裁决。

保存完整原始棋谱，再按 [FMJD Annex 1（2024）6.3、6.4](https://www.fmjd.org/downloads/FMJD_Annexes_2024_8-sig.pdf) 重放复核特殊残局：三子含王对单王最多双方各 16 步；单王独占大对角线时各 5 步；二子含王或单王对单王各 5 步。计数从局面出现后开始，吃子不重置已启动的 16 步计数，适用更早截止点；截止步形成无子或无合法走法的胜局优先。

大对角线条件在复核中定义为单王位于 PDN 5–46 对角线，且对手没有棋子在该线。复核结果及具体截止半步保存于汇总 JSON；原始棋谱不裁剪、不覆盖。训练和 App 本身没有随本实验修改。

## 逐盘结果

| 开局 | 大师颜色 | 原始结果 | 复核结果 | 有效半步 | 结束原因 |
|---|---|---|---|---:|---|
| 0 | white | loss | loss | 132 | no legal moves |
| 0 | black | loss | loss | 181 | no legal moves |
| 1 | white | draw | draw | 147 | 6.3: sole occupation of long diagonal, 5 moves each |
| 1 | black | loss | loss | 133 | no legal moves |
| 2 | white | loss | loss | 132 | no legal moves |
| 2 | black | draw | draw | 136 | threefold repetition |
| 3 | white | loss | loss | 100 | no legal moves |
| 3 | black | loss | loss | 115 | no legal moves |
| 4 | white | loss | loss | 84 | no legal moves |
| 4 | black | win | win | 188 | no legal moves |
| 5 | white | loss | loss | 126 | no legal moves |
| 5 | black | loss | loss | 103 | no legal moves |
| 6 | white | loss | loss | 110 | no legal moves |
| 6 | black | loss | loss | 131 | no legal moves |
| 7 | white | loss | loss | 110 | no legal moves |
| 7 | black | draw | draw | 114 | threefold repetition |
| 8 | white | loss | loss | 98 | no legal moves |
| 8 | black | win | win | 118 | no legal moves |
| 9 | white | loss | loss | 112 | no legal moves |
| 9 | black | loss | loss | 117 | no legal moves |

## 解读

本轮支持 Scan 在这个时间预算和开局集上明显强于当前大师。关闭开局库和残局库之后仍成立，因此差距不只来自数据库。没有做搜索/评估/内存消融实验，不能把差距全部归因于模型大小或训练样本。20 盘与 10 组配对开局不足以给出稳定 Elo 差，也不代表 Scan 配齐数据库、长时间思考后的上限。

## 复现

```sh
git clone https://github.com/rhalbersma/scan.git build/scan-original
git -C build/scan-original checkout 7aae17e7b7bfc47744601afb1ee7655e18983ce5
make -C build/scan-original/src -j8 CXX=clang++ \
  CXXFLAGS='-pthread -std=c++14 -fno-rtti -O3 -DNDEBUG' LDFLAGS='-pthread -O3'
CANDIDATE=strong OPPONENT=scan PAIRS=10 Benchmarks/run.sh > build/master-vs-scan-rerun.jsonl
python3 Benchmarks/summarize_scan.py build/master-vs-scan-rerun.jsonl
```

限时搜索受机器负载影响，重复运行不保证棋谱完全相同。原始日志见 `results-master-vs-scan.jsonl`，汇总见 `summary-master-vs-scan.json`，编译配置及源码/模型哈希见 `metadata-master-vs-scan.json`。未将 Scan 源码、权重或二进制加入 App 或本仓库发布文件。
