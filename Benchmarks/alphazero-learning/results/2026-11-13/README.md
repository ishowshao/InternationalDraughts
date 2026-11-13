# 2026-11-13：v2 / v3 重训结果存档

`runs/` 不入库，这里保存两次从零重训的小体积证据：

- `v2-30k/`：大回放窗口 + 行棋方规范化输入 + 价值损失取四分之一样本，训练到 5 万盘
  （30k 后由 `v2/extend.py` 续训，`manifest-30000.json` 为续训前的原始 manifest）。
- `v3-50k/`：在 v2 基础上把搜索根估值掺入价值目标，训练到 5 万盘。
- `vs-app-hard/`：各模型对 App 困难模式（`AdvancedAI`，最深 12 层、每步 0.3 秒）的棋谱，
  由 `v2/vs_hard.py` 生成；文件名标明模型与每步模拟次数。

每个目录含 `report.md`（汇总表）、`manifest.json`（配置与源码指纹）、`metrics.jsonl`
（每波训练前在未见过对局上的拟合）、`suite.json`（评测开局与战术题）、
各里程碑的 `evaluations/<盘数>/summary.json`，以及最终模型 `models/50000.pt`。
逐盘棋谱、回放数据、中间检查点和其余里程碑模型只保留在本机 `runs/` 下。
