"""Summarize measured results; do not confuse sample exposure rate with unique data."""
from pathlib import Path
import json,statistics
base=Path(__file__).resolve().parent
results=[json.loads(p.read_text()) for p in sorted(base.glob('result-*.json'))]
def sustained(r):
 rates=[]
 for k in ['selfplay_initial','selfplay_updated']:
  if k not in r:continue
  p=r[k];rates.append(p['moves_per_second'])
  if p['seconds']>=120 and len(p['windows'])>=3:rates.append(statistics.mean(w['moves_per_second'] for w in p['windows'][-3:]))
 return min(rates)
lines=['# 本地 AlphaZero 端到端算力评估','',
'设备：Apple M3 Max，16 核 CPU（12P+4E）、40 核 GPU、128 GB 统一内存；macOS 27.0.1，接电。原始结果包含 Python/PyTorch 版本、配置和源文件哈希。','',
'## 实测结果','',
'每个决策步都执行指定次数的 PUCT 模拟，包含首次根节点展开；不跳过唯一合法走法，不复用上一步搜索树。网络为 FP32。表中自我对弈包含 CPU 搜索、规则计算、数据传输、GPU 推理和记录创建；训练包括实际样本整理、前向、反向与优化器更新。','',
'| 配置 | 参数 | 批量棋局 | 搜索/步 | 初始对弈步/秒 | 更新后步/秒 | 训练样本曝光/秒 | 初始完整盘数 |',
'|---|---:|---:|---:|---:|---:|---:|---:|']
for r in results:
 c=r['config'];a=r['selfplay_initial'];u=r.get('selfplay_updated');t=r['training']
 lines.append(f"| {c['tag']} ({c['blocks']}×{c['channels']}) | {r['parameters']:,} | {c['batch']} | {c['sims']} | {a['moves_per_second']:.1f} | {u['moves_per_second']:.1f}"+f" | {t['samples_per_second']:.0f} | {a['completed_games']} |" if u else f"| {c['tag']} ({c['blocks']}×{c['channels']}) | {r['parameters']:,} | {c['batch']} | {c['sims']} | {a['moves_per_second']:.1f} | 未测 | {t['samples_per_second']:.0f} | {a['completed_games']} |")
lines+=['','## 预算换算（不是已完成的长期训练）','',
'假设：平均每盘 100–200 个单方决策步；每产生一条新局面做 4 次训练样本曝光；自我对弈与训练串行；另加 25% 预算余量用于评测、存取、持续负载和系统波动。这个余量是规划假设，不是实测保证。','',
'对弈速度取初始/更新阶段均速，以及持续至少两分钟阶段最后三个窗口均速中的较低者，避免用开头峰值乐观外推。计算：小时 = 盘数 × 每盘步数 × (1/对弈步速 + 4/训练样本速率) / 3600 × 1.25。训练曝光是重采样已有数据，不代表同等数量的新局面。','',
'| 配置 | 1 万盘 | 10 万盘 | 100 万盘 | 24 小时盘数（按 150 步/盘） |','|---|---:|---:|---:|---:|']
summary=[]
for r in results:
 c=r['config'];s=sustained(r);t=r['training']['samples_per_second'];per=(1/s+4/t)*1.25
 hours=lambda n:[n*p*per/3600 for p in [100,200]]
 fmt=lambda h:f'{h[0]:.1f}–{h[1]:.1f} 小时'
 lines.append(f"| {c['tag']} | {fmt(hours(10000))} | {fmt(hours(100000))} | {hours(1000000)[0]/24:.1f}–{hours(1000000)[1]/24:.1f} 天 | {86400/(150*per):,.0f} |")
 summary.append({'tag':c['tag'],'conservative_measured_moves_per_second':s,'hours_100k_games_100_to_200_plies':hours(100000),'projected_games_per_day_150_plies':86400/(150*per)})
lines+=['','## 各阶段与稳定性','']
for r in results:
 a=r['selfplay_initial'];c=r['config'];wins=a['windows'];rates=[w['moves_per_second'] for w in wins]
 lines += [f"### {c['tag']}",'',f"- 初始自我对弈 {a['seconds']:.1f} 秒，{a['moves']:,} 个决策步，{a['simulations']:,} 次模拟；完整棋局平均 {statistics.mean(a['completed_plies']):.1f} 步。",f"- 完整棋局提供 {a['terminal_training_positions']:,} 条可训练记录；测量结束时仍在进行的 {a['unfinished_positions']:,} 条没有用于本轮训练；240 步上限中止 {a['truncated_games']} 盘。",f"- 纯 GPU 推理 {r['pure_gpu_inference_positions_per_second']:,.0f} 局面/秒，不等于完整搜索速度。",f"- 耗时：GPU 调用/传输 {a['infer_seconds']/a['seconds']:.1%}，CPU 选叶/规则 {a['select_seconds']/a['seconds']:.1%}，展开/回传 {a['expand_seconds']/a['seconds']:.1%}，记录 {a['record_seconds']/a['seconds']:.1%}。"]
 if rates:lines.append(f"- 30 秒窗口对弈步速范围 {min(rates):.1f}–{max(rates):.1f}/秒；首窗 {rates[0]:.1f}，末窗 {rates[-1]:.1f}。")
 t=r['training'];lines += [f"- 训练 {t['steps']} 步 × batch {t['batch']}，{t['seconds']:.1f} 秒。固定训练批次损失 {t['before_fixed_batch_loss']:.3f} → {t['after_fixed_batch_loss']:.3f}，只验证优化有效，不证明棋力进步。",f"- 进程峰值 RSS {t['rss_peak_bytes']/2**30:.2f} GiB；训练前向采样的 MPS driver 内存 {t.get('forward_peak_driver_bytes',t['gpu_driver_bytes'])/2**30:.2f} GiB。二者口径不同，不能相加，也不是整机内存占用。",f"- 压缩记录 {r['replay']['bytes_per_position']:.1f} 字节/局面，写入 {r['replay']['write_seconds']:.3f} 秒；当前棋局高度可压缩，不能保证长期相同比例。",f"- 网络检查点 {r['checkpoint']['bytes']/2**20:.2f} MiB，重载后输出逐值一致。",'']
lines += ['## 验证与范围','',
'- 5000 个确定性局面中，原生位棋盘合法走法与应用结果对照 App 数组规则实现一致；另测回传符号、初始合法动作、访问计数、编码、换边与并行选叶。',
'- 随机初始化；未读取 Scan、当前大师评估权重、棋谱、残局库或其他教师标签。',
'- 训练目标来自终局胜负和 MCTS 访问分布，完成网络更新、保存、重载；部分配置继续使用更新模型生成新棋局。',
'- 策略头为完整走法的结构化评分（起终点＋被吃棋子集合），不是论文的原样动作编码；网络仅编码当前重复次数和和棋计数，没有完整历史平面。搜索保留精确历史。',
'- 对齐强制最大吃子与末端升王；实现三次重复、50 个王棋无吃子半回合及少子期限。仍需正式产品级规则与长局专项验收，不能凭此宣称完整 AlphaZero 产品已就绪。',
'- 这是初始/早期模型的吞吐实验，没有进行独立棋力验证。强模型的树形、平均棋局长度及数据重复率可能变化。',
'- 数据暂存为内存数组，尚未实现有界回放池；保存的是网络权重与缓冲区，不含优化器/随机数状态。它是容量测量原型，不是可直接运行数周的训练系统。',
'- 未使用半精度、唯一合法着法跳过搜索、搜索树复用和异步 GPU 请求流水线；实测是已达到的基线，不是硬件极限。',
'- 最长单段为分钟级，不是 24 小时耐久测试。24 小时/百万盘数字均为明确假设下的外推。',
'- 仅新增 Benchmarks/alphazero-capacity 和忽略的 build 产物，未修改 App AI、提交或发布。','']
phases=[r[k] for r in results for k in ['selfplay_initial','selfplay_updated'] if k in r]
totals={'configurations':len(results),'completed_games':sum(p['completed_games'] for p in phases),'moves':sum(p['moves'] for p in phases),'simulations':sum(p['simulations'] for p in phases),'selfplay_seconds':sum(p['seconds'] for p in phases),'training_seconds':sum(r['training']['seconds'] for r in results),'terminal_training_positions':sum(p['terminal_training_positions'] for p in phases),'truncated_games':sum(p['truncated_games'] for p in phases)}
(base/'totals.json').write_text(json.dumps(totals,indent=2)+'\n')
lines[4:4]=[f"累计 {totals['configurations']} 组配置，{totals['completed_games']:,} 盘完整对局，{totals['moves']:,} 次真实落子，{totals['simulations']:,} 次搜索模拟；有效计时约 {(totals['selfplay_seconds']+totals['training_seconds'])/60:.1f} 分钟。不同配置有重复起点，不能把累计盘数当作独立训练数据规模。",'',
'结论：本机可以承担小网络的从零自我对弈实验。建议从 4 个残差块、64 通道、128 次搜索/步起步，初期预算限定为一周，并以独立对弈进步决定是否扩大。达到 Scan 棋力所需的数据量仍未知，不能由吞吐量推导。','',
'工程预算：小网络 10 万盘的较好配置外推约 15–29 小时，考虑其他配置的持续波动，实际安排 1–2 天较稳妥；大网络或小网络 512 次搜索约 52–105 小时。均基于下面明确列出的训练曝光与棋局长度假设。','']
(base/'report.md').write_text('\n'.join(lines));(base/'capacity-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
