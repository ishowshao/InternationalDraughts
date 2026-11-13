"""Bounded, resumable continued self-play for an explicitly selected screen variant."""
from diagnostics import *
import argparse,fcntl,importlib.util,math,shutil,time,traceback
from collections import deque
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'continuation'))
from search import activate,install_control,SearchModel
spec=importlib.util.spec_from_file_location('pilot_base',Path(__file__).resolve().parents[1]/'runner.py');base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
def train_round(model,opt,replay,new_positions,augment,seed,smoke):
    # Separate augmentation RNG: enabling symmetry does not alter sampled replay indices.
    samples=np.random.default_rng(seed);transforms=np.random.default_rng(seed+100000)
    rows=list(replay);batch=32 if smoke else 256;steps=max(1,math.ceil(new_positions*(.5 if smoke else 4)/batch));model.train();losses=[];start=time.monotonic()
    for step in range(steps):
        data=batch_data([rows[int(i)] for i in samples.integers(len(rows),size=batch)])
        if augment:
            rotated=rotate_batch(data);mask=torch.from_numpy(transforms.random(batch)<.5).to('mps')
            data=[torch.where(mask.reshape((batch,)+(1,)*(x.ndim-1)),y,x) for x,y in zip(data,rotated)]
        total,policy,value=loss_for(model,data);assert torch.isfinite(total).item()
        opt.zero_grad(set_to_none=True);total.backward();norm=torch.nn.utils.clip_grad_norm_(model.parameters(),5.,error_if_nonfinite=True);opt.step()
        losses.append([float(v.detach().cpu()) for v in [total,policy,value]])
    model.eval();return {'seconds':time.monotonic()-start,'steps':steps,'exposures':steps*batch,'loss_mean':np.mean(losses,axis=0).tolist(),'last_gradient_norm':float(norm.cpu())}
def main():
    p=argparse.ArgumentParser();p.add_argument('--variant',required=True);p.add_argument('--run-dir',required=True);p.add_argument('--additional-games',type=int,default=2000);p.add_argument('--stop-after',type=int);p.add_argument('--smoke',action='store_true');a=p.parse_args()
    assert a.additional_games>0
    run=Path(a.run_dir).resolve();run.mkdir(parents=True,exist_ok=True)
    lock=(ROOT/'build/alphazero-learning/worker.lock').open('a+')
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:raise RuntimeError('Another training process holds worker.lock')
    activate();install_control();torch.set_num_threads(4)
    screen=OUT/'screen';sm=json.loads((screen/'manifest.json').read_text());lr,augment=sm['variants'][a.variant]
    warmup=screen/f'{a.variant}-resume.pt';parent=json.loads((RUN/'latest.json').read_text());assert parent['games']==30000
    cfg={'variant':a.variant,'additional_games':a.additional_games,'wave_games':2 if a.smoke else 128,'simulations':8 if a.smoke else 128,'replay_positions':512 if a.smoke else 100000,'seed':2026110108,'learning_rate':lr,'augmentation':augment,'smoke':a.smoke,'warmup_steps':sm['steps']}
    paths=sorted(set([ROOT/f for f in base.SOURCES]+[Path(__file__),Path(__file__).with_name('diagnostics.py'),Path(__file__).parents[1]/'continuation/search.py']))
    manifest={'config':cfg,'source_checkpoint':parent,'screen_manifest_hash':digest(sm),'warmup_sha256':base.sha(warmup),'sources':{str(f.relative_to(ROOT)):base.sha(f) for f in paths}}
    manifest['manifest_hash']=digest(manifest)
    model=new_model();opt=torch.optim.AdamW(model.parameters(),lr=lr,weight_decay=1e-4);rng=np.random.default_rng(cfg['seed'])
    if (run/'manifest.json').exists():
        assert json.loads((run/'manifest.json').read_text())==manifest,'Study config/source changed'
        state,rows=base.restore(run,model,opt,rng)
    else:
        source=RUN/'checkpoints'/parent['folder']/'state.pt';assert base.sha(source)==parent['sha256']
        inherited=torch.load(source,weights_only=True,map_location='cpu');weights=torch.load(warmup,weights_only=True,map_location='cpu')
        model.load_state_dict(weights['model']);opt.load_state_dict(weights['optimizer']);rows=replay_rows(inherited['replay'])[-cfg['replay_positions']:]
        for g in opt.param_groups:assert g['lr']==lr
        torch.manual_seed(cfg['seed']);model.eval()
        state={'games':30000,'round':0,'new_positions':0,'truncated':0,'draws':0,'selfplay_seconds':0.,'training_seconds':0.,'training_steps':0,'game_hashes':[]}
        for f in paths:
            dst=run/'source'/f.relative_to(ROOT);dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(f,dst)
        base.save_network(run,30000,model);base.checkpoint(run,state,model,opt,rng,rows);atomic_json(run/'manifest.json',manifest)
    replay=deque(rows,maxlen=cfg['replay_positions']);del rows
    target=30000+a.additional_games;base.event(run,'resumed',games=state['games'],target=target,variant=a.variant)
    while state['games']<target:
        if a.stop_after is not None and state['games']>=a.stop_after:base.event(run,'paused_at_checkpoint',games=state['games']);return
        if shutil.disk_usage(run).free<5*2**30:raise RuntimeError('Disk below 5 GiB; checkpoint preserved')
        checkpoint_gate=min(target,((state['games']-30000)//1000+1)*1000+30000)
        n=min(cfg['wave_games'],checkpoint_gate-state['games'])
        rows,records,stats=selfplay(SearchModel(model),n,cfg['simulations'],rng,lambda x:base.event(run,'selfplay',games=state['games'],target=target,variant=a.variant,**x))
        replay.extend(rows);training=train_round(model,opt,replay,len(rows),augment,cfg['seed']+state['round'],a.smoke)
        state['games']+=n;state['round']+=1;state['new_positions']+=len(rows);state['truncated']+=stats['truncated'];state['draws']+=stats['draws'];state['selfplay_seconds']+=stats['seconds'];state['training_seconds']+=training['seconds'];state['training_steps']+=training['steps'];state['game_hashes'].extend(g['trajectory_sha256'] for g in records)
        atomic_json(run/'selfplay'/f"round-{state['round']:04d}.json",{'round':state['round'],'games_committed':state['games'],'records':records,'selfplay':stats,'training':training})
        base.checkpoint(run,state,model,opt,rng,replay)
        if state['games']==checkpoint_gate:base.save_network(run,state['games'],model)
        count=state['games']-30000
        atomic_json(run/'health.json',{'games':state['games'],'new_games':count,'new_positions':state['new_positions'],'training_steps':state['training_steps'],'replay_positions':len(replay),'draw_fraction':state['draws']/count,'truncation_fraction':state['truncated']/(state['truncated']+count),'duplicate_fraction':1-len(set(state['game_hashes']))/count,'training':training})
        base.event(run,'round_committed',games=state['games'],target=target,variant=a.variant,remaining_training_hours_estimate=(state['selfplay_seconds']+state['training_seconds'])/count*(target-state['games'])/3600)
    base.event(run,'complete',games=state['games'],variant=a.variant)
if __name__=='__main__':
    run=Path(sys.argv[sys.argv.index('--run-dir')+1])
    try:main()
    except KeyboardInterrupt:
        latest=json.loads((run/'latest.json').read_text()) if (run/'latest.json').exists() else {'games':30000};base.event(run,'interrupted',games=latest['games']);raise SystemExit(130)
    except Exception:
        atomic_json(run/'error.json',{'traceback':traceback.format_exc()});raise
