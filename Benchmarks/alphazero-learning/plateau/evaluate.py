"""Frozen confirmation exam, with provenance, batch resume and terminal replay audit."""
from diagnostics import *
import argparse
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'continuation'))
from search import activate,install_control,SearchModel
from report import matchup,interval
def replay(g):
    b=Boards(1);b.prefixes([g['prefix']])
    for j,c in enumerate(g['moves']):
        b.roots();assert 0<=c<int(b.meta[0,0]);end=b.step([c])[0]
        assert j==len(g['moves'])-1 or (end[0]==2 and end[2]<240)
    outcome,turn,ply=map(int,end);score=None if outcome==2 else (.5 if outcome==0 else float((outcome==1)==(turn==g['candidate_color'])))
    assert score==g['score'] and ply==g['plies'] and (outcome!=2 or ply==240)
def confirmation():
    p=OUT/'confirmation-suite.json'
    if p.exists():return json.loads(p.read_text())
    development=json.loads((OUT/'screen/development-suite.json').read_text())
    def equivalents(board):
        w,b,k,t=board;reverse=lambda x:int(format(x,'050b')[::-1],2)
        return {tuple(board),(reverse(b),reverse(w),reverse(k),1-t)}
    excluded=set()
    for c in development['tactics']:excluded.update(equivalents(c['board']))
    for path in [RUN/'suite.json',ROOT/'Benchmarks/alphazero-learning/runs/pilot-10k/suite.json',ROOT/'Benchmarks/alphazero-learning/runs/diagnosis-10k/diagnostic-suite.json',ROOT/'Benchmarks/alphazero-learning/runs/diagnosis-10k/confirmation-suite.json']:
        if path.exists():
            for c in json.loads(path.read_text())['tactics']:excluded.update(equivalents(c['board']))
    suite=make_suite(64,96,2026110107);openings=suite['openings'];chosen={3:[],5:[]};seeds=[]
    for offset in range(20):
        seed=2026110107+offset;seeds.append(seed)
        if offset:suite=make_suite(0,96,seed)
        for c in suite['tactics']:
            key=tuple(c['board']);depth=c['depth']
            if key not in excluded and len(chosen[depth])<48:chosen[depth].append(c);excluded.update(equivalents(c['board']))
        if all(len(v)==48 for v in chosen.values()):break
    assert all(len(v)==48 for v in chosen.values())
    result={'seed':2026110107,'puzzle_generation_seeds':seeds,'openings':openings,'tactics':chosen[3]+chosen[5],'deduplication':'exact and 180-degree color-exchanged equivalents excluded, including within confirmation suite','purpose':'confirmation, no tactical labels used for training or development selection'}
    atomic_json(p,result);return result
def main():
    p=argparse.ArgumentParser();p.add_argument('--candidate',required=True);p.add_argument('--control',required=True);p.add_argument('--start',required=True);p.add_argument('--out',required=True);a=p.parse_args()
    torch.set_num_threads(4);activate();install_control();suite=confirmation()
    candidate=load_model(Path(a.candidate));control=load_model(Path(a.control));anchor=load_model(RUN/'models/30000.pt');start_model=load_model(Path(a.start))
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    key={'candidate_hash':model_hash(candidate),'control_hash':model_hash(control),'anchor_hash':model_hash(anchor),'start_hash':model_hash(start_model),'suite_hash':digest(suite),'simulations':128,'sources':{str(f.relative_to(ROOT)):hashlib.sha256(f.read_bytes()).hexdigest() for f in [Path(__file__),Path(__file__).parents[1]/'continuation/search.py',Path(__file__).parents[1]/'runtime.py']}}
    if (out/'manifest.json').exists():assert json.loads((out/'manifest.json').read_text())==key
    else:atomic_json(out/'manifest.json',key)
    summary={'manifest':key,'opponents':{}};replayed=0
    for name,op in [('frozen-30000',SearchModel(anchor)),('matched-control',SearchModel(control)),('post-warmup-start',SearchModel(start_model)),('app-easy',-2),('material-4',4)]:
        rows=[]
        for start in range(0,64,32):
            path=out/name/f'batch-{start:04d}.json'
            if path.exists():batch=json.loads(path.read_text());assert batch['manifest_hash']==digest(key)
            else:
                print(json.dumps({'kind':'confirmation','opponent':name,'pairs_finished':start}),flush=True)
                batch={'manifest_hash':digest(key),**arena_batch(SearchModel(candidate),op,suite['openings'][start:start+32],128,start)};atomic_json(path,batch)
            rows+=batch['games']
        for g in rows:replay(g);replayed+=1
        summary['opponents'][name]=matchup(rows)
        print(json.dumps({'opponent':name,**{k:v for k,v in summary['opponents'][name].items() if k not in ['pair_lower','pair_upper']}}),flush=True)
    summary['tactics']={name:tactics(SearchModel(model),suite['tactics'],128) for name,model in [('candidate',candidate),('control',control),('anchor',anchor),('start',start_model)]}
    for name in ['control','anchor','start']:
        diff=[int(x['correct'])-int(y['correct']) for x,y in zip(summary['tactics']['candidate'],summary['tactics'][name])]
        summary[f'tactics_change_vs_{name}']={'mean':float(np.mean(diff)),'ci95':interval(diff)}
    summary['replay_audit']=f'PASS: all {replayed} games'
    atomic_json(out/'summary.json',summary)
if __name__=='__main__':main()
