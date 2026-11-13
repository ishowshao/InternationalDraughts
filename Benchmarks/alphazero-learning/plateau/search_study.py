"""Frozen 128/512-search continuation from the same full 32k checkpoint."""
from study import *

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--simulations',type=int,choices=[128,512],required=True)
    p.add_argument('--run-dir',required=True)
    p.add_argument('--additional-games',type=int,default=2000)
    p.add_argument('--stop-after',type=int)
    p.add_argument('--smoke',action='store_true')
    a=p.parse_args();assert a.additional_games>0
    run=Path(a.run_dir).resolve();run.mkdir(parents=True,exist_ok=True)
    lock=(ROOT/'build/alphazero-learning/worker.lock').open('a+')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    activate();install_control();torch.set_num_threads(4)
    parent_run=OUT/'candidate';parent=json.loads((parent_run/'latest.json').read_text())
    assert parent['games']==32000
    cfg={'start_games':32000,'additional_games':a.additional_games,
         'wave_games':2 if a.smoke else 128,'simulations':(8 if a.simulations==128 else 32) if a.smoke else a.simulations,
         'requested_simulations':a.simulations,'replay_positions':512 if a.smoke else 100000,
         'seed':2026110121,'learning_rate':.0003,'augmentation':True,'smoke':a.smoke,
         'exposures_per_new_position':.5 if a.smoke else 4,'batch_size':32 if a.smoke else 256}
    paths=sorted(set([ROOT/f for f in base.SOURCES]+[Path(__file__),Path(__file__).with_name('study.py'),Path(__file__).with_name('diagnostics.py'),Path(__file__).parents[1]/'continuation/search.py']))
    manifest={'config':cfg,'source_checkpoint':parent,'source_run':str(parent_run.relative_to(ROOT)),
              'sources':{str(f.relative_to(ROOT)):base.sha(f) for f in paths}}
    manifest['manifest_hash']=digest(manifest)
    model=new_model();opt=torch.optim.AdamW(model.parameters(),lr=cfg['learning_rate'],weight_decay=1e-4);rng=np.random.default_rng(cfg['seed'])
    if (run/'manifest.json').exists():
        assert json.loads((run/'manifest.json').read_text())==manifest,'Config/source changed'
        state,rows=base.restore(run,model,opt,rng)
    else:
        _,rows=base.restore(parent_run,model,opt,rng)
        rows=rows[-cfg['replay_positions']:]
        # Both arms get exactly the same inherited network/AdamW/replay and fresh
        # experiment RNG. No reset of learned optimizer moments or warmup.
        rng=np.random.default_rng(cfg['seed']);torch.manual_seed(cfg['seed'])
        assert all(g['lr']==cfg['learning_rate'] for g in opt.param_groups)
        state={'games':32000,'round':0,'new_positions':0,'truncated':0,'draws':0,
               'selfplay_seconds':0.,'training_seconds':0.,'training_steps':0,'game_hashes':[]}
        for f in paths:
            dst=run/'source'/f.relative_to(ROOT);dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(f,dst)
        model.eval();base.save_network(run,32000,model)
        base.checkpoint(run,state,model,opt,rng,rows);atomic_json(run/'manifest.json',manifest)
    replay=deque(rows,maxlen=cfg['replay_positions']);del rows
    target=32000+a.additional_games
    base.event(run,'resumed',games=state['games'],target=target,simulations=cfg['simulations'])
    while state['games']<target:
        if a.stop_after is not None and state['games']>=a.stop_after:
            base.event(run,'paused_at_checkpoint',games=state['games']);return
        if shutil.disk_usage(run).free<5*2**30:raise RuntimeError('Disk below 5 GiB')
        gate=min(target,((state['games']-32000)//1000+1)*1000+32000)
        n=min(cfg['wave_games'],gate-state['games'])
        rows,records,stats=selfplay(SearchModel(model),n,cfg['simulations'],rng,
            lambda x:base.event(run,'selfplay',games=state['games'],target=target,**x))
        replay.extend(rows)
        training=train_round(model,opt,replay,len(rows),True,cfg['seed']+state['round'],a.smoke)
        state['games']+=n;state['round']+=1;state['new_positions']+=len(rows)
        state['truncated']+=stats['truncated'];state['draws']+=stats['draws']
        state['selfplay_seconds']+=stats['seconds'];state['training_seconds']+=training['seconds']
        state['training_steps']+=training['steps'];state['game_hashes'].extend(g['trajectory_sha256'] for g in records)
        atomic_json(run/'selfplay'/f"round-{state['round']:04d}.json",{'round':state['round'],'games_committed':state['games'],'records':records,'selfplay':stats,'training':training})
        base.checkpoint(run,state,model,opt,rng,replay)
        if state['games']==gate:base.save_network(run,state['games'],model)
        count=state['games']-32000
        atomic_json(run/'health.json',{'games':state['games'],'new_games':count,
            'new_positions':state['new_positions'],'training_steps':state['training_steps'],
            'draw_fraction':state['draws']/count,'truncation_fraction':state['truncated']/(state['truncated']+count),
            'duplicate_fraction':1-len(set(state['game_hashes']))/count,'training':training})
        base.event(run,'round_committed',games=state['games'],target=target,
            remaining_training_hours_estimate=(state['selfplay_seconds']+state['training_seconds'])/count*(target-state['games'])/3600)
    base.event(run,'complete',games=state['games'])

if __name__=='__main__':main()
