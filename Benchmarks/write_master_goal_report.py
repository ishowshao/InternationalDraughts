#!/usr/bin/env python3
"""Build the complete, non-selective report after the frozen 40-game run."""
import json
from collections import Counter
from pathlib import Path
root=Path(__file__).resolve().parent
load=lambda name:json.loads((root/name).read_text())
h=load('summary-master-final-holdout.json');d=load('summary-master-phase-null-vs-scan.json');old=load('summary-master-vs-scan.json')
assert h['games']==40 and d['games']==20
combined=Counter(h['adjudicated'])+Counter(d['adjudicated'])
score=(combined.get('win',0)+combined.get('draw',0)/2)/60*100
passed=h['adjudicatedScorePercent']>30 and score>30
fmt=lambda s: ' / '.join(str(s.get(k,0)) for k in ['win','draw','loss','capped'])
experiments=[('原大师','master-vs-scan'),('王棋学习候选','master-king-vs-scan'),('W1 扩大棋形','master-wide-vs-scan'),('K1 王棋缓存评分','master-kingtt-vs-scan'),('N1 原模型＋空步','master-null-vs-scan'),('P1 分阶段4×4','master-phase-vs-scan'),('P2 分阶段5×4','master-phasewide-vs-scan'),('P3 小棋形先验＋大棋形修正','master-residualwide-vs-scan'),('N2 P2＋带复核空步','master-phase-null-vs-scan')]
rows=[]
for label,name in experiments:
 s=load('summary-'+name+'.json')
 rows.append(f"| {label} | {fmt(s['adjudicated'])} | {s['adjudicatedScorePercent']:.1f}% | [原始对局](results-{name}.jsonl) |")
raw=[json.loads(line) for line in (root/'results-master-final-holdout.jsonl').read_text().splitlines()]
probes=sum(x.get('nullProbes',0) for g in raw for x in g['decisions'] if x['candidate'])
cutoffs=sum(x.get('nullCutoffs',0) for g in raw for x in g['decisions'] if x['candidate'])
ms=h['masterBeforeAdjudication'];ss=h['scanBeforeAdjudication']
result={'independent':h['adjudicated'],'independentGames':40,'independentScorePercent':h['adjudicatedScorePercent'],'development':d['adjudicated'],'developmentGames':20,'developmentScorePercent':d['adjudicatedScorePercent'],'combined':dict(combined),'combinedGames':60,'combinedScorePercent':score,'bothTargetsPassed':passed,'nullProbes':probes,'nullCutoffs':cutoffs}
(root/'summary-master-goal.json').write_text(json.dumps(result,indent=2)+'\n')
detail='\n'.join(f"| {x['opening']} | {x['color']} | {x['outcome']} | {x['effectivePlies']} | {x['rule']} |" for x in h['adjudicationDetails'])
text=f'''# 大师 vs Scan 3.1：30%+ 目标复测

日期：2026-10-31。状态：**{'本轮实测达到预先确定的独立及合计得分门槛' if passed else '尚未达到独立及合计得分门槛，目标未完成'}**。没有提交或发布 App Store。

## 结果

从大师视角，胜1、和0.5、负0；达到半步上限且规则复核后仍未决的对局单列，保守计0分，不伪装成和棋。

| 对照 | 盘数 | 胜 / 和 / 负 / 未决 | 得分率 |
|---|---:|---|---:|
| 原大师 vs Scan（原开发开局） | 20 | {fmt(old['adjudicated'])} | {old['adjudicatedScorePercent']:.1f}% |
| 当前候选 vs Scan（开发组） | 20 | {fmt(d['adjudicated'])} | {d['adjudicatedScorePercent']:.1f}% |
| 当前候选 vs Scan（独立组） | 40 | {fmt(h['adjudicated'])} | {h['adjudicatedScorePercent']:.1f}% |
| 当前候选合计 | 60 | {fmt(combined)} | {score:.2f}% |

开发组为反复使用的0–9号开局，不能当作盲测。独立组为预先登记的1000–1019号开局，每组交换颜色；算法、模型、时限在看到独立结果前冻结，40盘全部纳入，没有中途调参或提前停止。开发组最佳为27.5%时，决定先验证泛化而非继续针对20盘调参；在读取独立结果前明确要求独立组与60盘合计都超过30%。登记见 [复测计划](master-holdout-plan.json)，冻结实现见 [元数据](metadata-master-final-holdout.json)。

这证明的是上述条件下的样本得分，不是长期真实胜率的统计保证，也不换算Elo。旧大师原基线没有与本轮交错重跑；未在独立开局上重测旧大师。开发组和独立组分开报告，避免把自适应调参的数据当作独立证据。

## 当前候选实现

- 普通子使用独立训练的分阶段5×4棋形表：24个区域、每区10个有效格、两个阶段头，按剩余子数8至40线性插值；2,834,352个Int16参数，5,668,704字节。运行时先折叠旋转/颜色交换贡献，再做查表。原205 KiB模型仍保留，供王棋模型特征与资源缺失回退使用。
- 使用此前训练的63特征、三个阶段的王棋评估（189个Float32参数，756字节）。训练误差改善不直接等于实战提升，失败候选完整保留。
- 带复核的空步剪枝仅用于无王、双方至少5个子、当前无强制吃子、非主变窗口、深度至少4、静态分比界限高200搜索单位的局面。假想换手后对方也无强制吃子才探测；探测通过后再以真实行棋方进行缩减深度复核。空步不作为合法走法返回，不用于王棋或稀疏残局。
- 其余保持原搜索：PVS、原迟着缩减、每步65,536条目缓存；不复用王棋缓存分数，不保留前一盘搜索状态。走法生成和原棋形查表的等价提速保留。

“复核”是选择性搜索的风险控制，不是数学上证明每次剪枝正确。独立组实际记录 {probes:,} 次空步探测、{cutoffs:,} 次通过复核的截断，证明这项路径确实被执行。

## 训练与资源来源

使用固定Scan 3.1提交的静态评分输出作为离线监督标签，不是深度搜索标签、完美残局答案或完整强度自我对弈。约200万请求样本去重为1,983,709个棋盘；按整盘生成游戏留出，1,781,145训练、202,564验证，相同棋盘不跨组。当前采用P2模型，验证RMSE13.0040（普通子=100），并未采用RMSE更低但实战更差的P3残差模型。训练未使用比赛棋谱。

当前模型SHA256：`0ed5bf77cda732ab06e2135df4adfecbf8fa2119ecb7e95100b3e667126e9109`。训练源码、参数、原始数据指纹和重现方法见 [P2训练说明](training/phasewide/README.md)。App只包含项目的Swift实现和拟合资源，不包含Scan可执行文件、源码或原版权重文件。

## 比赛条件

Apple M3 Max、macOS27.0.1，本机CPU，Swift `-O`；双方单线程、每步目标300ms。不是iPhone真机性能测试。比赛期间没有同时训练、编译或运行模拟器测试。

Scan为原版3.1，固定提交 `7aae17e7b7bfc47744601afb1ee7655e18983ce5`，原版权重；`book=false, bb-size=0, threads=1, tt-size=24`，不ponder，提供实际行棋历史，局内保留缓存。双方没有强制同内存：Scan约256MiB置换表，当前大师65,536条目。此成绩不代表Scan配齐开局/残局库后的上限。

每步经独立规则引擎检查合法性，最终无合法走法判负；三次重复与50半步仅王移动无吃子判和，240半步上限未决。复核脚本按前一轮同样的FMJD2024特殊残局16/5步条件判定，原始与复核结果均保留。规则来源及限制见 [最初对照报告](master-vs-scan-report.md)。

| 独立组实际指标 | 大师 | Scan |
|---|---:|---:|
| 平均单步（含强制单招） | {ms['meanMilliseconds']:.1f} ms | {ss['meanMilliseconds']:.1f} ms |
| 最长单步 | {ms['maxMilliseconds']:.1f} ms | {ss['maxMilliseconds']:.1f} ms |
| 非强制走法完成深度中位数 | {ms['medianNonforcedDepth']} | {ss['medianNonforcedDepth']} |
| 各自报告节点/秒 | {ms['nodesPerSecond']/1e6:.2f} M | {ss['nodesPerSecond']/1e6:.2f} M |

节点与深度定义不同，不据此换算计算能力倍数；耗时排除特殊残局复核判和后的继续行棋。限时对局受系统负载影响，不保证重跑棋谱相同。

## 验证

- 6,500个规则差分局面、24组浅层独立Minimax抽样（无合法走法样本跳过）、10,000个原棋形等价检查、独立Python投影数值和颜色反对称核对通过。Minimax检查是2–3层稀疏局面，不直接证明空步剪枝的深层正确性。
- Release/iPhone17/iOS26.2模拟器：16项单元测试、1项中英文大师实际落子UI测试通过；包含新模型资源与推理核对、空步在普通子中盘实际触发、在王棋局面禁用。结果包 `build/MasterGoal-Tests.xcresult`。
- 三次新进程冷启动选招分别0.300057292、0.300106042、0.300100792秒，均完成10层。并未仅测预热后的模型。
- 最终独立组之前只增加诊断计数/Scan info日志、清理未使用App资源，没有改变开发组N2的权重和搜索参数；最终源代码与二进制指纹在冻结元数据中。

## 全部开发实验

| 实验 | 胜 / 和 / 负 / 未决 | 得分率 | 数据 |
|---|---|---:|---|
{chr(10).join(rows)}

所有已完成对局均保留。更早的搜索缓存/缩减实验见 [未采用实验](master-search-v2-report.md)。这些小样本不支持精确分摊各改动的收益，也不把失败实验从总研究记录中删除。

## 独立组逐盘结果

| 开局 | 大师颜色 | 结果 | 有效半步 | 原因 |
|---|---|---|---:|---|
{detail}

## 复现

先按 [Scan准备说明](master-vs-scan-report.md) 准备原版对手，再保持机器空闲顺序执行：

```sh
Benchmarks/run.sh --verify-only
CANDIDATE=strong OPPONENT=scan PAIRS=20 START_PAIR=1000 OPENING_PLIES=6 \\
  build/ai-benchmark > build/master-holdout-rerun.jsonl
python3 Benchmarks/summarize_scan.py build/master-holdout-rerun.jsonl
```

完整独立棋谱：[JSONL](results-master-final-holdout.jsonl)；[复核汇总](summary-master-final-holdout.json)；[目标汇总](summary-master-goal.json)。
'''
(root/'master-30pct-report.md').write_text(text)
print(json.dumps(result,indent=2))
