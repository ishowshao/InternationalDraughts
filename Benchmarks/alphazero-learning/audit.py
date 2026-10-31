"""Read-only replay audit; no training or neural inference. Run after pausing."""
import argparse
from collections import Counter
from runtime import *
from report import matchup

def main():
    p=argparse.ArgumentParser();p.add_argument('run_dir');a=p.parse_args();run=Path(a.run_dir)
    read=lambda path:json.loads(path.read_text())
    manifest=read(run/'manifest.json');mh=manifest.pop('manifest_hash');assert digest(manifest)==mh
    suite=read(run/'suite.json');assert digest(suite)==manifest['suite_hash']
    for name,expected in manifest['sources'].items():
        assert hashlib.sha256((run/'source'/name).read_bytes()).hexdigest()==expected,name
    hashes={}
    for path in (run/'models').glob('*.pt'):
        state=torch.load(path,map_location='cpu',weights_only=True);h=hashlib.sha256()
        for k,v in sorted(state.items()):h.update(k.encode());h.update(v.contiguous().numpy().tobytes())
        hashes[int(path.stem)]=h.hexdigest()
    def replay(g):
        b=Boards(1);prefix=g.get('prefix',[]);b.prefixes([prefix]);end=None
        for j,choice in enumerate(g['moves']):
            b.roots();assert 0<=choice<int(b.meta[0,0]),'Illegal recorded move'
            end=b.step([choice])[0]
            assert j==len(g['moves'])-1 or (end[0]==2 and end[2]<240),'Moves after game ended'
        assert end is not None and int(end[2])==g['plies']==len(prefix)+len(g['moves'])
        outcome,turn,ply=map(int,end)
        if 'score' in g:
            score=None if outcome==2 else (.5 if outcome==0 else float((outcome==1)==(turn==g['candidate_color'])))
            assert score==g['score'] and (outcome!=2 or ply==240),'Incorrect recorded score'
        else:
            assert outcome!=2 and outcome==g['outcome_side_to_move'] and turn==g['terminal_turn']
            assert digest(g['moves'])==g['trajectory_sha256']
    evaluated=0
    for folder in (run/'evaluations').iterdir():
        if not (folder/'summary.json').exists():continue
        summary=read(folder/'summary.json');stage=int(folder.name)
        assert summary['candidate_hash']==hashes[stage] and summary['manifest_hash']==mh
        for opponent,expected in summary['opponents'].items():
            records=[]
            oh=('material-only-depth-'+opponent.split('-')[-1] if opponent.startswith('material-') else hashes[0 if opponent=='initial' else int(opponent.split('-')[-1])])
            for path in sorted((folder/opponent).glob('batch-*.json')):
                batch=read(path);assert batch['candidate_hash']==hashes[stage] and batch['opponent_hash']==oh and batch['manifest_hash']==mh
                records+=batch['games']
            assert Counter((g['pair'],g['candidate_color']) for g in records)==Counter((i,c) for i in range(manifest['config']['eval_pairs']) for c in [0,1])
            assert matchup(records)==expected
            for g in records:
                assert g['prefix']==suite['openings'][g['pair']];replay(g);evaluated+=1
        for row in summary['tactics']:
            case=suite['tactics'][row['index']]
            assert row['correct']==(row['chosen'] in case['winning_indices'])
    latest=read(run/'latest.json');trained=0
    for path in sorted((run/'selfplay').glob('round-*.json')):
        data=read(path)
        if data['round']>latest['round']:continue
        for g in data['records']:replay(g);trained+=1
    assert trained==latest['games']
    print(json.dumps({'audit':'PASS','training_games_replayed':trained,'evaluation_games_replayed':evaluated,'model_hashes_verified':len(hashes),'source_and_suite_hashes':'verified'}))

if __name__=='__main__':main()
