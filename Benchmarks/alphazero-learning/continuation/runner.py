"""Fork the committed 10k state and stop at cumulative 30k; original run stays intact."""
import argparse,shutil,time,traceback,math
from collections import deque
from search import *
from runtime import *
import importlib.util
spec=importlib.util.spec_from_file_location('pilot_runner',Path(__file__).resolve().parents[1]/'runner.py')
base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
from report import matchup,interval

def sources():
    return base.SOURCES+['Benchmarks/alphazero-learning/continuation/'+n for n in ['search.py','runner.py','launch.py']]
def exam(run,state,model,cfg,suite,mh):
    count=state['games'];folder=run/'evaluations'/str(count);folder.mkdir(parents=True,exist_ok=True)
    opponents={'checkpoint-10000-original-search':run/'models/10000.pt','material-2':2,'material-4':4,'app-easy':-2}
    result={'games_trained':count,'candidate_hash':model_hash(model),'manifest_hash':mh,'opponents':{}}
    for name,op in opponents.items():
        opponent=SearchModel(load_model(op),False) if isinstance(op,Path) else op
        oh=model_hash(opponent.model) if isinstance(opponent,SearchModel) else name
        records=[];n=cfg['eval_batch_games']//2
        for start in range(0,cfg['eval_pairs'],n):
            path=folder/name/f'batch-{start:04d}.json';key={'candidate_hash':result['candidate_hash'],'opponent_hash':oh,'manifest_hash':mh,'pair_start':start}
            if path.exists():
                batch=json.loads(path.read_text());assert all(batch[k]==v for k,v in key.items())
            else:
                base.event(run,'evaluating',games=count,opponent=name,pairs_finished=start,pairs_total=cfg['eval_pairs'])
                batch={**key,**arena_batch(SearchModel(model),opponent,suite['openings'][start:start+n],cfg['simulations'],start)};atomic_json(path,batch)
            records+=batch['games']
        result['opponents'][name]=matchup(records)
    result['tactics_registered']=tactics(SearchModel(model),suite['registered_tactics'],cfg['simulations'])
    result['tactics_fresh']=tactics(SearchModel(model),suite['tactics'],cfg['simulations'])
    # Same weights with old search distinguish learned improvement from search changes.
    result['tactics_fresh_original_search']=tactics(SearchModel(model,False),suite['tactics'],cfg['simulations'])
    atomic_json(folder/'summary.json',result);base.event(run,'evaluation_complete',games=count)

def report(run):
    manifest=json.loads((run/'manifest.json').read_text());cfg=manifest['config']
    latest=json.loads((run/'latest.json').read_text()) if (run/'latest.json').exists() else {'games':10000}
    stages={p.parent.name:json.loads(p.read_text()) for p in sorted((run/'evaluations').glob('*/summary.json'))}
    data={'games':latest['games'],'profile':cfg['profile'],'stages':stages,'parent':manifest['parent'],'decision':'pending'}
    data['health']=json.loads((run/'health.json').read_text()) if (run/'health.json').exists() else {}
    if str(cfg['milestones'][-1]) in stages:
        end=stages[str(cfg['milestones'][-1])];match=end['opponents']['checkpoint-10000-original-search']
        first=stages.get('10000');d=None
        if first:
            d=interval([float(a['correct'])-float(b['correct']) for a,b in zip(end['tactics_fresh'],first['tactics_fresh'])])
        data['fresh_tactics_change_ci95']=d
        data['decision']='evidence_of_progress_review_before_scaling' if match['ci95'][0]>.5 and d is not None and d[0]>=0 and not data['health'].get('warnings') else 'review_plateau_or_tradeoffs_before_scaling'
    atomic_json(run/'results.json',data)
    lines=['# 10,000 → 30,000 盘续训','',f"已提交：{latest['games']} 盘；{data['decision']}。",'',
        '原 10k 检查点完整继承；新增搜索终局证明传播，网络/学习率/每步 128 次搜索保持不变。',
        '固定 10k 对手禁用新搜索，比较的是整体新方案；同时记录相同权重使用原搜索的战术成绩。',
        '旧战术题已经用于诊断，只作跟踪；新题与诊断/确认题不重叠，未进入训练。',
        '未决不算和棋；区间包含所有未决按输/赢的边界，按开局对计算。', '',
        '| 盘数 | 对手 | 胜/和/负/未决 | 已结束得分率 | 保守95%区间 |','|---|---|---|---|---|']
    for stage,s in stages.items():
        for name,r in s['opponents'].items():
            score='—' if r['resolved_score'] is None else f"{r['resolved_score']:.1%}"
            lines.append(f"| {stage} | {name} | {r['wins']}/{r['draws']}/{r['losses']}/{r['unresolved']} | {score} | {r['ci95'][0]:.1%}–{r['ci95'][1]:.1%} |")
    lines+=['','| 盘数 | 旧题 | 新题 | 新题使用原搜索 |','|---|---|---|---|']
    for stage,s in stages.items():
        vals=[f"{sum(r['correct'] for r in s[k])}/{len(s[k])}" for k in ['tactics_registered','tactics_fresh','tactics_fresh_original_search']]
        lines.append(f"| {stage} | {' | '.join(vals)} |")
    lines+=['','评分仍严格要求在题目指定半回合数内获胜；更慢的必胜走法不算对。没有 Scan 或人工棋谱标签。',
            '此为单次有边界探索，不证明人类等级、不自动启动下一轮。原 5k/10k 模型全部保留。']
    (run/'report.md').write_text('\n'.join(lines)+'\n');return data

def main():
    p=argparse.ArgumentParser();p.add_argument('--run-dir',required=True);p.add_argument('--parent',required=True);p.add_argument('--smoke',action='store_true');p.add_argument('--stop-after',type=int);p.add_argument('--report-only',action='store_true');a=p.parse_args()
    run=Path(a.run_dir).resolve();parent=Path(a.parent).resolve();assert run!=parent
    run.mkdir(parents=True,exist_ok=True)
    if a.report_only:report(run);print(base.export(run));return
    if (run/'error.json').exists():
        dest=run/'errors'/f'{time.time_ns()}.json';dest.parent.mkdir(exist_ok=True);shutil.move(run/'error.json',dest)
    _,lib=activate();install_control();torch.set_num_threads(4);assert lib.az_validate(5000)==5000
    cfg=base.config(a.smoke);cfg.update({'profile':'continuation-smoke' if a.smoke else 'continuation-30k','milestones':[10000,10002,10004] if a.smoke else [10000,20000,30000],'solver':True,'learning_rate':.001,'fresh_exam_seed':2026110103})
    fingerprint={f:base.sha(ROOT/f) for f in sources()}
    model=new_model();opt=torch.optim.AdamW(model.parameters(),lr=cfg['learning_rate'],weight_decay=1e-4);rng=np.random.default_rng(0)
    if (run/'manifest.json').exists():
        manifest=json.loads((run/'manifest.json').read_text());assert manifest['config']==cfg and manifest['sources']==fingerprint and manifest['torch']==torch.__version__,'Code/config changed; preserve this run'
        assert digest({k:v for k,v in manifest.items() if k!='manifest_hash'})==manifest['manifest_hash']
        assert Path(manifest['parent']['path'])==parent
        suite=json.loads((run/'suite.json').read_text());assert digest(suite)==manifest['suite_hash']
        state,rows=base.restore(run,model,opt,rng)
    else:
        pl=json.loads((parent/'latest.json').read_text());assert pl['games']==10000,'Require committed 10,000-game parent'
        ps=json.loads((parent/'manifest.json').read_text())
        assert digest({k:v for k,v in ps.items() if k!='manifest_hash'})==ps['manifest_hash']
        assert all(base.sha(ROOT/f)==h for f,h in ps['sources'].items()),'Parent source changed'
        state,rows=base.restore(parent,model,opt,rng);assert state['games']==10000
        parent_model=model_hash(model)
        # Initializing comparison model must not disturb inherited training RNGs.
        cpu=torch.get_rng_state();gpu=torch.mps.get_rng_state()
        assert parent_model==model_hash(load_model(parent/'models/10000.pt'))
        torch.set_rng_state(cpu);torch.mps.set_rng_state(gpu)
        original=json.loads((parent/'suite.json').read_text());fresh=make_suite(cfg['eval_pairs'],4 if a.smoke else 96,cfg['fresh_exam_seed'])
        assert digest(original)==ps['suite_hash']
        suite={'openings':original['openings'][:cfg['eval_pairs']],'registered_tactics':original['tactics'][:4] if a.smoke else original['tactics'],'tactics':fresh['tactics']}
        used={tuple(c['board']) for c in original['tactics']}
        for file in ['diagnostic-suite.json','confirmation-suite.json']:
            other=ROOT/'Benchmarks/alphazero-learning/runs/diagnosis-10k'/file
            if other.exists():used.update(tuple(c['board']) for c in json.loads(other.read_text())['tactics'])
        assert not used & {tuple(c['board']) for c in suite['tactics']},'Fresh exam overlaps development'
        manifest={'schema':1,'config':cfg,'sources':fingerprint,'torch':torch.__version__,'suite_hash':digest(suite),'parent':{'path':str(parent),'checkpoint':pl,'manifest_hash':ps['manifest_hash'],'model_hash':parent_model}}
        manifest['manifest_hash']=digest(manifest)
        atomic_json(run/'suite.json',suite)
        for f in sources():
            dest=run/'source'/f;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/f,dest)
        state={'games':10000,'round':0,'eval_done':[],'positions':0,'truncated':0,'draws':0,'game_hashes':[],'training_steps':0,'selfplay_seconds':0.,'training_seconds':0.}
        base.save_network(run,10000,model);base.checkpoint(run,state,model,opt,rng,rows[-cfg['replay_positions']:])
        atomic_json(run/'manifest.json',manifest)
    replay=deque(rows,maxlen=cfg['replay_positions']);del rows
    base.event(run,'resumed',games=state['games'],target=cfg['milestones'][-1],profile=cfg['profile'])
    while True:
        if state['games'] in cfg['milestones'] and state['games'] not in state['eval_done']:
            cpu=torch.get_rng_state();gpu=torch.mps.get_rng_state()
            base.save_network(run,state['games'],model);exam(run,state,model,cfg,suite,manifest['manifest_hash'])
            torch.set_rng_state(cpu);torch.mps.set_rng_state(gpu)
            state['eval_done'].append(state['games']);base.checkpoint(run,state,model,opt,rng,replay);report(run);base.export(run)
        if state['games']>=cfg['milestones'][-1]:base.event(run,'complete',games=state['games']);report(run);base.export(run);break
        if a.stop_after and state['games']>=a.stop_after:base.event(run,'paused_at_checkpoint',games=state['games']);report(run);base.export(run);break
        if shutil.disk_usage(run).free<5*2**30:raise RuntimeError('Less than 5 GiB free; committed state preserved')
        gate=min(n for n in cfg['milestones'] if n>state['games']);n=min(cfg['wave_games'],gate-state['games'])
        samples,records,stats=selfplay(SearchModel(model),n,cfg['simulations'],rng,lambda info:base.event(run,'selfplay',games=state['games'],target=cfg['milestones'][-1],**info))
        replay.extend(samples);training=base.train_round(model,opt,replay,len(samples),cfg,rng)
        state['games']+=n;state['round']+=1;state['positions']+=len(samples);state['draws']+=stats['draws'];state['truncated']+=stats['truncated'];state['training_steps']+=training['steps'];state['game_hashes'].extend(g['trajectory_sha256'] for g in records)
        state['selfplay_seconds']+=stats['seconds'];state['training_seconds']+=training['seconds']
        atomic_json(run/'selfplay'/f"round-{state['round']:04d}.json",{'round':state['round'],'games_committed':state['games'],'records':records,'selfplay':stats,'training':training})
        base.checkpoint(run,state,model,opt,rng,replay)
        new=state['games']-10000
        duplicate=1-len(set(state['game_hashes']))/new;truncated=state['truncated']/(new+state['truncated'])
        warnings=[]
        if duplicate>.15:warnings.append('duplicate_fraction_above_15_percent')
        if truncated>.10:warnings.append('truncated_fraction_above_10_percent')
        atomic_json(run/'health.json',{'games':state['games'],'new_games':new,'positions':state['positions'],'replay_positions':len(replay),'duplicate_fraction':duplicate,'truncated_fraction':truncated,'draw_fraction':state['draws']/new,'last_training':training,'warnings':warnings})
        base.event(run,'round_committed',games=state['games'],target=cfg['milestones'][-1],remaining_training_hours_estimate=(state['selfplay_seconds']+state['training_seconds'])/new*(cfg['milestones'][-1]-state['games'])/3600)

if __name__=='__main__':
    run=Path(sys.argv[sys.argv.index('--run-dir')+1]).resolve()
    try:main()
    except KeyboardInterrupt:
        latest=json.loads((run/'latest.json').read_text()) if (run/'latest.json').exists() else {'games':10000}
        base.event(run,'interrupted',games=latest['games'])
        if (run/'manifest.json').exists():report(run);base.export(run)
        raise SystemExit(130)
    except Exception:
        atomic_json(run/'error.json',{'traceback':traceback.format_exc()});base.event(run,'error',message='See error.json; committed checkpoint preserved');raise
