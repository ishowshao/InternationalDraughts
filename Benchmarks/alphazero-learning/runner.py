#!/usr/bin/env python3
"""Bounded from-zero 1k/5k/10k experiment, atomic round checkpoints and audited exams."""
import argparse,os,json,time,math,hashlib,shutil,uuid,traceback,zipfile
from pathlib import Path
from collections import deque
import numpy as np
from runtime import *
from report import generate,matchup

SOURCES=['Benchmarks/alphazero-learning/'+n for n in ['runner.py','runtime.py','report.py','Native.swift','build.py']]+['Benchmarks/alphazero-capacity/benchmark.py','InternationalDraughts/Engine.swift','InternationalDraughts/StrongAI.swift']
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def config(smoke):
    return {'schema':1,'profile':'smoke' if smoke else 'pilot-10k','milestones':[2,4,6] if smoke else [1000,5000,10000],
            'wave_games':2 if smoke else 128,'simulations':8 if smoke else 128,'replay_positions':512 if smoke else 100000,
            'training_batch':32 if smoke else 256,'exposures_per_new_position':.5 if smoke else 4.,'learning_rate':.001,
            'eval_pairs':2 if smoke else 64,'eval_batch_games':4 if smoke else 64,'puzzles':4 if smoke else 48,
            'seed':20261031,'exam_seed':917263,'max_game_plies':240,'network':[4,64],
            'criteria_version':1,'description':'No teacher labels; fixed evaluation-only material baselines and exact bounded tactical proofs.'}

def event(run,kind,**data):
    obj={'time':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'kind':kind,**data}
    with (run/'events.jsonl').open('a') as f:f.write(json.dumps(obj,allow_nan=False)+'\n')
    print(json.dumps(obj,ensure_ascii=False,allow_nan=False),flush=True)
    atomic_json(run/'status.json',obj)
def save_network(run,games,model):
    path=run/'models'/f'{games:05d}.pt';path.parent.mkdir(exist_ok=True)
    if path.exists():
        check=load_model(path);assert model_hash(check)==model_hash(model),'Immutable milestone model mismatch';del check
    else:
        temp=path.with_suffix('.tmp');torch.save(model.state_dict(),temp);os.replace(temp,path)
    return path

def checkpoint(run,state,model,opt,rng,replay):
    folder=run/'checkpoints';folder.mkdir(exist_ok=True);name=f"{state['games']:05d}-{uuid.uuid4().hex[:12]}"
    temp=folder/('.tmp-'+name);temp.mkdir()
    payload={'schema':1,'state':state,'model':model.state_dict(),'optimizer':opt.state_dict(),'numpy_rng':rng.bit_generator.state,
             'torch_rng':torch.get_rng_state(),'mps_rng':torch.mps.get_rng_state().cpu(),'replay':replay_tensors(list(replay))}
    path=temp/'state.pt'
    with path.open('wb') as f:torch.save(payload,f);f.flush();os.fsync(f.fileno())
    checksum=sha(path);os.replace(temp,folder/name)
    previous=json.loads((run/'latest.json').read_text()) if (run/'latest.json').exists() else None
    if previous:atomic_json(run/'previous.json',previous)
    atomic_json(run/'latest.json',{'folder':name,'sha256':checksum,'games':state['games'],'round':state['round']})
    keep={name,previous['folder'] if previous else name}
    for p in folder.iterdir():
        if p.is_dir() and p.name not in keep:shutil.rmtree(p)

def restore(run,model,opt,rng):
    latest=json.loads((run/'latest.json').read_text());path=run/'checkpoints'/latest['folder']/'state.pt'
    if sha(path)!=latest['sha256']:raise RuntimeError('Checkpoint checksum mismatch. previous.json preserves the prior checkpoint; do not continue with corrupt data.')
    data=torch.load(path,map_location='cpu',weights_only=True)
    assert data['schema']==1
    model.load_state_dict(data['model']);opt.load_state_dict(data['optimizer']);rng.bit_generator.state=data['numpy_rng']
    torch.set_rng_state(data['torch_rng']);torch.mps.set_rng_state(data['mps_rng'])
    return data['state'],replay_rows(data['replay'])

def train_round(model,opt,replay,new_count,cfg,rng):
    rows=list(replay);steps=max(1,math.ceil(new_count*cfg['exposures_per_new_position']/cfg['training_batch']));model.train();values=[];start=time.monotonic();max_grad=0.
    for _ in range(steps):
        data=batch_data([rows[int(i)] for i in rng.integers(len(rows),size=cfg['training_batch'])]);opt.zero_grad(set_to_none=True)
        total,policy,value=loss_for(model,data)
        if not torch.isfinite(total).item():raise RuntimeError('Non-finite training loss')
        total.backward();norm=torch.nn.utils.clip_grad_norm_(model.parameters(),5.,error_if_nonfinite=True);opt.step()
        values.append([float(v.detach().cpu()) for v in (total,policy,value)]);max_grad=max(max_grad,float(norm.cpu()))
    model.eval()
    return {'seconds':time.monotonic()-start,'steps':steps,'exposures':steps*cfg['training_batch'],'loss_mean':np.mean(values,axis=0).tolist(),'last_loss':values[-1],'max_unclipped_gradient_norm':max_grad}

def evaluate(run,games,model,cfg,suite,manifest_hash):
    folder=run/'evaluations'/str(games);folder.mkdir(parents=True,exist_ok=True)
    candidate_hash=model_hash(model);opponents={'material-2':2,'material-4':4}
    if games>0:opponents={'initial':run/'models'/'00000.pt',**opponents}
    earlier=[n for n in cfg['milestones'] if n<games]
    if earlier:opponents[f'checkpoint-{earlier[-1]}']=run/'models'/f'{earlier[-1]:05d}.pt'
    summary={'games_trained':games,'candidate_hash':candidate_hash,'manifest_hash':manifest_hash,'opponents':{}}
    for name,op in opponents.items():
        opponent=load_model(op) if isinstance(op,Path) else op
        opponent_hash=model_hash(opponent) if not isinstance(opponent,int) else f'material-only-depth-{opponent}'
        matchdir=folder/name;matchdir.mkdir(exist_ok=True);records=[];n=cfg['eval_batch_games']//2
        for start in range(0,len(suite['openings']),n):
            path=matchdir/f'batch-{start:04d}.json';key={'candidate_hash':candidate_hash,'opponent_hash':opponent_hash,'manifest_hash':manifest_hash,'simulations':cfg['simulations'],'pair_start':start}
            if path.exists():
                result=json.loads(path.read_text())
                if any(result.get(k)!=v for k,v in key.items()):raise RuntimeError(f'Evaluation provenance mismatch: {path}')
            else:
                event(run,'evaluating',games=games,opponent=name,pairs_finished=start,pairs_total=cfg['eval_pairs'])
                result={**key,**arena_batch(model,opponent,suite['openings'][start:start+n],cfg['simulations'],start)};atomic_json(path,result)
            records.extend(result['games'])
        assert len(records)==2*cfg['eval_pairs'];summary['opponents'][name]=matchup(records)
        if not isinstance(opponent,int):del opponent
    summary['tactics']=tactics(model,suite['tactics'],cfg['simulations']);atomic_json(folder/'summary.json',summary)
    event(run,'evaluation_complete',games=games,scores={k:{x:v[x] for x in ['wins','draws','losses','unresolved','resolved_score','ci95']} for k,v in summary['opponents'].items()})

def export(run):
    target=run/'review-bundle.zip';tmp=target.with_suffix('.tmp')
    committed=json.loads((run/'latest.json').read_text()).get('round',0) if (run/'latest.json').exists() else 0
    with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(run.rglob('*')):
            if not p.is_file() or p in [target,tmp] or 'checkpoints' in p.relative_to(run).parts:continue
            if p.parent.name=='selfplay' and p.name.startswith('round-') and int(p.stem.split('-')[1])>committed:continue
            if p.suffix not in ['.json','.jsonl','.md','.pt','.py','.swift','.txt']:continue
            z.write(p,str(p.relative_to(run)))
    os.replace(tmp,target);return target

def main():
    p=argparse.ArgumentParser();p.add_argument('--run-dir',required=True);p.add_argument('--smoke',action='store_true');p.add_argument('--report-only',action='store_true');p.add_argument('--stop-after',type=int);a=p.parse_args()
    run=Path(a.run_dir).resolve();run.mkdir(parents=True,exist_ok=True)
    if a.report_only:
        generate(run);print(export(run));return
    if (run/'error.json').exists():
        archived=run/'errors'/f'{time.time_ns()}.json';archived.parent.mkdir(exist_ok=True);os.replace(run/'error.json',archived)
    cfg=config(a.smoke);torch.set_num_threads(4);torch.manual_seed(cfg['seed']);assert torch.backends.mps.is_available(),'Apple MPS GPU is required for this experiment'
    fingerprints={path:sha(ROOT/path) for path in SOURCES}
    model=new_model();opt=torch.optim.AdamW(model.parameters(),lr=cfg['learning_rate'],weight_decay=1e-4);rng=np.random.default_rng(cfg['seed'])
    if (run/'manifest.json').exists():
        manifest=json.loads((run/'manifest.json').read_text())
        if manifest['config']!=cfg or manifest['sources']!=fingerprints or manifest['torch']!=torch.__version__:raise RuntimeError('Config/source/PyTorch changed. Preserve this run; use a new --run-dir for changed experiments.')
        suite=json.loads((run/'suite.json').read_text());assert digest(suite)==manifest['suite_hash']
    else:
        event(run,'preparing_exams',games=0,puzzles=cfg['puzzles']);suite=make_suite(cfg['eval_pairs'],cfg['puzzles'],cfg['exam_seed']);atomic_json(run/'suite.json',suite)
        manifest={'schema':1,'config':cfg,'sources':fingerprints,'torch':torch.__version__,'suite_hash':digest(suite),'created':time.strftime('%Y-%m-%dT%H:%M:%S%z')};manifest['manifest_hash']=digest(manifest)
        for path in SOURCES:
            dest=run/'source'/path;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/path,dest)
        atomic_json(run/'manifest.json',manifest)
    checked=lib.az_validate(5000);assert checked==5000
    if (run/'latest.json').exists():state,rows=restore(run,model,opt,rng);replay=deque(rows,maxlen=cfg['replay_positions']);del rows
    else:
        state={'games':0,'round':0,'eval_done':[],'positions':0,'truncated':0,'draws':0,'game_hashes':[],'training_steps':0,'selfplay_seconds':0.,'training_seconds':0.};replay=deque(maxlen=cfg['replay_positions'])
        save_network(run,0,model);checkpoint(run,state,model,opt,rng,replay)
    audit_cpu=torch.get_rng_state();audit_gpu=torch.mps.get_rng_state()
    assert model_hash(load_model(run/'models'/'00000.pt'))==model_hash(new_initial(cfg['seed']))
    torch.set_rng_state(audit_cpu);torch.mps.set_rng_state(audit_gpu)
    event(run,'resumed' if state['games'] else 'started',games=state['games'],target=cfg['milestones'][-1],profile=cfg['profile'])
    while True:
        if state['games'] in [0]+cfg['milestones'] and state['games'] not in state['eval_done']:
            # Eval initialization consumes torch RNG; restore it so exams do not influence training RNG.
            cpu_rng=torch.get_rng_state();gpu_rng=torch.mps.get_rng_state()
            save_network(run,state['games'],model);evaluate(run,state['games'],model,cfg,suite,manifest['manifest_hash'])
            torch.set_rng_state(cpu_rng);torch.mps.set_rng_state(gpu_rng)
            state['eval_done'].append(state['games']);checkpoint(run,state,model,opt,rng,replay);generate(run);export(run)
        if state['games']>=cfg['milestones'][-1]:event(run,'complete',games=state['games']);generate(run);export(run);break
        if a.stop_after is not None and state['games']>=a.stop_after:event(run,'paused_at_checkpoint',games=state['games']);generate(run);export(run);break
        if shutil.disk_usage(run).free<5*2**30:raise RuntimeError('Less than 5 GiB free disk; stopped before next round, checkpoint remains resumable')
        next_gate=min(n for n in cfg['milestones'] if n>state['games']);n=min(cfg['wave_games'],next_gate-state['games'])
        samples,records,stats=selfplay(model,n,cfg['simulations'],rng,lambda info:event(run,'selfplay',games=state['games'],target=cfg['milestones'][-1],**info))
        replay.extend(samples);training=train_round(model,opt,replay,len(samples),cfg,rng)
        state['games']+=n;state['round']+=1;state['positions']+=len(samples);state['truncated']+=stats['truncated'];state['draws']+=stats['draws'];state['game_hashes'].extend(g['trajectory_sha256'] for g in records)
        state['training_steps']+=training['steps'];state['selfplay_seconds']+=stats['seconds'];state['training_seconds']+=training['seconds']
        atomic_json(run/'selfplay'/f"round-{state['round']:04d}.json",{'round':state['round'],'games_committed':state['games'],'records':records,'selfplay':stats,'training':training})
        checkpoint(run,state,model,opt,rng,replay)
        duplicate_fraction=1-len(set(state['game_hashes']))/state['games'];truncated_fraction=state['truncated']/(state['games']+state['truncated'])
        warnings=[]
        if duplicate_fraction>.15:warnings.append('duplicate_game_fraction_above_15_percent')
        if truncated_fraction>.10:warnings.append('truncation_fraction_above_10_percent')
        health={'games':state['games'],'positions_generated':state['positions'],'replay_positions':len(replay),'duplicate_game_fraction':duplicate_fraction,'truncated_games':state['truncated'],'truncated_fraction':truncated_fraction,'draw_fraction':state['draws']/state['games'],'training_steps':state['training_steps'],'last_training':training,'warnings':warnings}
        atomic_json(run/'health.json',health)
        seconds_per_game=(state['selfplay_seconds']+state['training_seconds'])/state['games']
        event(run,'round_committed',games=state['games'],target=cfg['milestones'][-1],replay_positions=len(replay),training_loss=training['loss_mean'],remaining_training_hours_estimate=seconds_per_game*(cfg['milestones'][-1]-state['games'])/3600)
        del samples,records

def new_initial(seed):
    # fork_rng does not include MPS: manual CPU-only state restore keeps this audit non-invasive.
    cpu=torch.get_rng_state();gpu=torch.mps.get_rng_state();torch.manual_seed(seed);m=new_model();torch.set_rng_state(cpu);torch.mps.set_rng_state(gpu);return m

if __name__=='__main__':
    args=sys.argv;run=Path(args[args.index('--run-dir')+1]).resolve()
    try:main()
    except KeyboardInterrupt:
        latest=json.loads((run/'latest.json').read_text()) if (run/'latest.json').exists() else {'games':0}
        event(run,'interrupted',games=latest['games'],message='Resume with the same command; the uncommitted wave is replayed.')
        if (run/'manifest.json').exists():generate(run);export(run)
        raise SystemExit(130)
    except Exception:
        run.mkdir(parents=True,exist_ok=True);atomic_json(run/'error.json',{'traceback':traceback.format_exc(),'time':time.strftime('%Y-%m-%dT%H:%M:%S%z')});event(run,'error',message='See error.json; last committed checkpoint is preserved.');raise
