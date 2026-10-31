"""Read-only continuation records and terminal-score audit; no model inference."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from runtime import *
from report import matchup
from collections import Counter
run=Path(sys.argv[1]);read=lambda p:json.loads(p.read_text())
m=read(run/'manifest.json');mh=m.pop('manifest_hash');assert digest(m)==mh
suite=read(run/'suite.json');assert digest(suite)==m['suite_hash']
for f,h in m['sources'].items():assert hashlib.sha256((run/'source'/f).read_bytes()).hexdigest()==h
hashes={}
for f in (run/'models').glob('*.pt'):
    h=hashlib.sha256()
    for k,v in sorted(torch.load(f,map_location='cpu',weights_only=True).items()):h.update(k.encode());h.update(v.numpy().tobytes())
    hashes[int(f.stem)]=h.hexdigest()
assert hashes[10000]==m['parent']['model_hash']
def replay(g):
    b=Boards(1);b.prefixes([g.get('prefix',[])])
    for j,c in enumerate(g['moves']):
        b.roots();assert 0<=c<int(b.meta[0,0]);end=b.step([c])[0]
        assert j==len(g['moves'])-1 or (end[0]==2 and end[2]<240)
    outcome,turn,ply=map(int,end);assert ply==g['plies']==len(g['moves'])+len(g.get('prefix',[]))
    if 'score' in g:
        score=None if outcome==2 else (.5 if outcome==0 else float((outcome==1)==(turn==g['candidate_color'])))
        assert score==g['score'] and (outcome!=2 or ply==240)
    else:assert outcome!=2 and outcome==g['outcome_side_to_move'] and turn==g['terminal_turn'] and digest(g['moves'])==g['trajectory_sha256']
evaluated=trained=0
for p in sorted((run/'evaluations').glob('*/summary.json')):
    stage=int(p.parent.name);s=read(p);assert s['candidate_hash']==hashes[stage] and s['manifest_hash']==mh
    for opponent,summary in s['opponents'].items():
        records=[]
        for f in sorted((p.parent/opponent).glob('batch-*.json')):
            b=read(f);assert b['candidate_hash']==hashes[stage] and b['manifest_hash']==mh
            assert b['opponent_hash']==(hashes[10000] if opponent.startswith('checkpoint-') else opponent)
            records+=b['games']
        assert Counter((g['pair'],g['candidate_color']) for g in records)==Counter((i,c) for i in range(m['config']['eval_pairs']) for c in [0,1])
        assert matchup(records)==summary
        for g in records:assert g['prefix']==suite['openings'][g['pair']];replay(g);evaluated+=1
    for key,cases in [('tactics_registered',suite['registered_tactics']),('tactics_fresh',suite['tactics']),('tactics_fresh_original_search',suite['tactics'])]:
        assert len(s[key])==len(cases)
        for row,case in zip(s[key],cases):assert row['correct']==(row['chosen'] in case['winning_indices'])
latest=read(run/'latest.json')
for f in sorted((run/'selfplay').glob('round-*.json')):
    data=read(f)
    if data['round']>latest['round']:continue
    for g in data['records']:replay(g);trained+=1
assert trained==latest['games']-10000
print(json.dumps({'audit':'PASS','inherited_games':10000,'new_training_games_replayed':trained,'evaluation_games_replayed':evaluated,'model_hashes_verified':len(hashes)}))
