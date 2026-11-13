"""Check immutable study provenance and replay all committed new games."""
from diagnostics import *
import argparse
def main():
    p=argparse.ArgumentParser();p.add_argument('run_dir');a=p.parse_args();run=Path(a.run_dir)
    manifest=json.loads((run/'manifest.json').read_text());mh=manifest.pop('manifest_hash');assert digest(manifest)==mh
    for name,h in manifest['sources'].items():assert hashlib.sha256((run/'source'/name).read_bytes()).hexdigest()==h
    latest=json.loads((run/'latest.json').read_text());checkpoint=run/'checkpoints'/latest['folder']/'state.pt'
    assert hashlib.sha256(checkpoint.read_bytes()).hexdigest()==latest['sha256']
    state=torch.load(checkpoint,weights_only=True,map_location='cpu');assert state['state']['games']==latest['games']
    count=positions=0;hashes=[]
    for path in sorted((run/'selfplay').glob('round-*.json')):
        r=json.loads(path.read_text())
        if r['round']>latest['round']:continue
        for g in r['records']:
            b=Boards(1)
            for j,c in enumerate(g['moves']):
                b.roots();assert 0<=c<int(b.meta[0,0]);end=b.step([c])[0]
                assert j==len(g['moves'])-1 or (end[0]==2 and end[2]<240)
            outcome,turn,ply=map(int,end)
            assert outcome!=2 and outcome==g['outcome_side_to_move'] and turn==g['terminal_turn'] and ply==g['plies']==len(g['moves'])
            assert digest(g['moves'])==g['trajectory_sha256'];hashes.append(g['trajectory_sha256']);count+=1;positions+=ply
    assert count==latest['games']-manifest['config'].get('start_games',30000) and positions==state['state']['new_positions']
    assert hashes==state['state']['game_hashes']
    replay=state['replay'];assert len(replay['z'])<=manifest['config']['replay_positions']
    assert all(group['lr']==manifest['config']['learning_rate'] for group in state['optimizer']['param_groups'])
    model=Net(4,64);model.load_state_dict(state['model']);final=run/'models'/f"{latest['games']:05d}.pt"
    if final.exists():
        other=Net(4,64);other.load_state_dict(torch.load(final,weights_only=True,map_location='cpu'));assert model_hash(model)==model_hash(other)
    print(json.dumps({'audit':'PASS','new_games_replayed':count,'positions':positions,'committed_games':latest['games'],'replay_positions':len(replay['z'])}))
if __name__=='__main__':main()
