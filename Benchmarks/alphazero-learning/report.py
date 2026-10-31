"""Pre-registered paired bootstrap reporting, no chess strength inferred from loss."""
import json,math
from pathlib import Path
import numpy as np
from runtime import atomic_json

def interval(values,seed=7321):
    a=np.asarray(values,float);rng=np.random.default_rng(seed)
    if len(a)<2:return [0.,1.]
    means=a[rng.integers(len(a),size=(10000,len(a)))].mean(1)
    return [float(x) for x in np.quantile(means,[.025,.975])]
def matchup(games):
    pairs={}
    for g in games:pairs.setdefault(g['pair'],[]).append(g['score'])
    assert all(len(v)==2 for v in pairs.values())
    lower=[sum(0 if s is None else s for s in v)/2 for _,v in sorted(pairs.items())]
    upper=[sum(1 if s is None else s for s in v)/2 for _,v in sorted(pairs.items())]
    values=[g['score'] for g in games if g['score'] is not None]
    def wilson(p,n):
        z=1.959963984540054;den=1+z*z/n;center=(p+z*z/(2*n))/den;radius=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
        return [max(0.,center-radius),min(1.,center+radius)]
    low=min(interval(lower)[0],wilson(float(np.mean(lower)),len(lower))[0]);high=max(interval(upper)[1],wilson(float(np.mean(upper)),len(upper))[1])
    return {'games':len(games),'wins':sum(v==1 for v in values),'draws':sum(v==.5 for v in values),'losses':sum(v==0 for v in values),'unresolved':len(games)-len(values),'resolved_score':float(np.mean(values)) if values else None,'score_bounds':[float(np.mean(lower)),float(np.mean(upper))],'ci95':[low,high],'pair_lower':lower,'pair_upper':upper}
def delta(a,b):
    return [interval(np.array(a['pair_lower'])-np.array(b['pair_upper']))[0],interval(np.array(a['pair_upper'])-np.array(b['pair_lower']))[1]]
def generate(run):
    run=Path(run);manifest=json.loads((run/'manifest.json').read_text());cfg=manifest['config'];stages={}
    for stage in [0]+cfg['milestones']:
        p=run/'evaluations'/str(stage)/'summary.json'
        if p.exists():stages[str(stage)]=json.loads(p.read_text())
    verdicts={};m=cfg['milestones'];initial=stages.get('0')
    def beat(s):return s['ci95'][0]>.5 and s['score_bounds'][0]>=.55 and s['unresolved']/s['games']<=.05
    if str(m[0]) in stages:
        s=stages[str(m[0])]['opponents']['initial'];verdicts['stage1']='pass' if beat(s) else ('regression' if s['ci95'][1]<.5 else 'inconclusive')
    if str(m[1]) in stages and str(m[0]) in stages:
        cur=stages[str(m[1])];prev=stages[str(m[0])];s=cur['opponents'][f'checkpoint-{m[0]}']
        ds=[delta(cur['opponents'][k],prev['opponents'][k]) for k in ['material-2','material-4']]
        regression=s['ci95'][1]<.45 or any(d[1]<-.05 for d in ds)
        stable=s['ci95'][0]>=.45 and all(d[0]>=-.05 for d in ds) and beat(cur['opponents']['initial'])
        verdicts['stage2']='regression' if regression else ('pass' if stable else 'inconclusive')
        cur['fixed_opponent_change_ci95']=dict(zip(['material-2','material-4'],ds))
    if str(m[2]) in stages and initial:
        cur=stages[str(m[2])];x=np.array([r['correct'] for r in cur['tactics']],float);y=np.array([r['correct'] for r in initial['tactics']],float)
        d=interval(x-y);cur['tactics_change_ci95']=d
        improved=(x-y).mean()>=.10 and d[0]>0
        verdicts['stage3']='pass' if beat(cur['opponents']['material-2']) and improved else 'inconclusive'
        if cur['opponents']['material-2']['ci95'][1]<.5:cur['simple_baseline_not_yet_beaten']=True
    health=json.loads((run/'health.json').read_text()) if (run/'health.json').exists() else {}
    decision='pending'
    if len(verdicts)==3:
        decision='continue_bounded_experiment' if all(v=='pass' for v in verdicts.values()) and not health.get('warnings') else ('investigate_regression' if 'regression' in verdicts.values() else 'insufficient_evidence_do_not_scale_yet')
    result={'schema':1,'profile':cfg['profile'],'decision':decision,'verdicts':verdicts,'stages':stages,'health':health,'manifest_hash':manifest['manifest_hash']}
    atomic_json(run/'results.json',result)
    latest=json.loads((run/'latest.json').read_text()) if (run/'latest.json').exists() else {'games':0}
    lines=['# AlphaZero 三阶段学习验证','',f"配置：{cfg['profile']}；已提交恢复点：{latest['games']} 盘；判定：**{decision}**。",'',
        '固定阈值在训练前登记。置信区间按交换先后手的开局对进行 10,000 次 bootstrap，并取与开局对 Wilson 区间的外包络，避免全胜/全和时区间退化；截断局不算和棋，分别按失败/胜利计入保守区间。多个比较为探索性诊断，没有进行总体多重比较校正；不能换算成人类 Elo。','',
        '| 阶段 | 对手 | 胜/和/负/未决 | 得分率（已结束局） | 保守 95% 区间 |','|---|---|---|---|---|']
    for stage,s in stages.items():
        for name,r in s['opponents'].items():
            score='—' if r['resolved_score'] is None else f"{r['resolved_score']:.1%}"
            lines.append(f"| {stage} | {name} | {r['wins']}/{r['draws']}/{r['losses']}/{r['unresolved']} | {score} | {r['ci95'][0]:.1%}–{r['ci95'][1]:.1%} |")
    lines+=['','## 独立战术题','', '| 阶段 | 3 ply | 5 ply | 总计 |','|---|---|---|---|']
    for stage,s in stages.items():
        parts=[]
        for depth in [3,5,None]:
            a=[r for r in s['tactics'] if depth is None or r['depth']==depth];parts.append(f"{sum(r['correct'] for r in a)}/{len(a)}")
        lines.append(f"| {stage} | {' | '.join(parts)} |")
    lines+=['','## 判读','',f"- {m[0]:,} 盘阶段：{verdicts.get('stage1','pending')}",f"- {m[1]:,} 盘阶段：{verdicts.get('stage2','pending')}",f"- {m[2]:,} 盘阶段：{verdicts.get('stage3','pending')}",
    '- pass：达到预先规定的门槛；inconclusive：证据不足，并不等于路线无效；regression：出现有统计支持的退步信号。',
    '- 简单对手是仅计子力的固定深度 2/4 alpha-beta，不代表现有困难/大师，也不代表人类等级。',
    '- 战术题要求在指定 3/5 个半回合内强制获胜，非棋谱来源，不进入训练；若初始模型已接近满分，存在天花板效应，应视为进步证据不足。',
    '- smoke 是链路验收，盘数、搜索和考试样本都很少，其判定不能用于棋力决策。','', '## 健康指标','', '```json',json.dumps(health,ensure_ascii=False,indent=2),'```','']
    (run/'report.md').write_text('\n'.join(lines))
    return result
