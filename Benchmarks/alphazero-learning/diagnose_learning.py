"""Read-only ablations on registered and fresh diagnostic puzzles; no training."""
from runtime import *
RUN=ROOT/'Benchmarks/alphazero-learning/runs/pilot-10k'
OUT=ROOT/'Benchmarks/alphazero-learning/runs/diagnosis-10k';OUT.mkdir(exist_ok=True)
class Ablation:
    def __init__(self,model,mode):self.model=model;self.mode=mode
    def eval(self):self.model.eval();return self
    def __call__(self,x):
        p,v=self.model(x)
        if self.mode=='uniform':p=torch.zeros_like(p)
        if self.mode=='zero_value':v=torch.zeros_like(v)
        if self.mode=='temperature2':p=p/2
        return p,v
def main():
    torch.set_num_threads(4)
    suite=json.loads((RUN/'suite.json').read_text())
    fresh=make_suite(16,96,2026110101)
    assert not ({tuple(x['board']) for x in suite['tactics']} & {tuple(x['board']) for x in fresh['tactics']})
    atomic_json(OUT/'diagnostic-suite.json',fresh)
    results=[]
    for stage in [0,1000,5000,10000]:
        model=load_model(RUN/'models'/f'{stage:05d}.pt')
        for name,cases in [('registered',suite['tactics']),('fresh_diagnostic',fresh['tactics'])]:
            for mode in ['full','uniform','zero_value','temperature2']:
                rows=tactics(Ablation(model,mode),cases,128)
                result={'stage':stage,'suite':name,'mode':mode,'simulations':128,'correct':sum(r['correct'] for r in rows),'total':len(rows),'rows':rows}
                results.append(result);print(json.dumps({k:v for k,v in result.items() if k!='rows'}),flush=True)
        atomic_json(OUT/'ablations.json',results)
    model=load_model(RUN/'models/10000.pt')
    for name,cases in [('registered',suite['tactics']),('fresh_diagnostic',fresh['tactics'])]:
        rows=tactics(model,cases,512);results.append({'stage':10000,'suite':name,'mode':'full','simulations':512,'correct':sum(r['correct'] for r in rows),'total':len(rows),'rows':rows})
    atomic_json(OUT/'ablations.json',results)
    latest=json.loads((RUN/'latest.json').read_text());data=torch.load(RUN/'checkpoints'/latest['folder']/'state.pt',weights_only=True,map_location='cpu')
    packed=data['replay'];bits=np.unpackbits(packed['board'].numpy(),axis=1,count=400).reshape(-1,4,100)
    counts=bits.sum((1,2));kings=bits[:,2:].sum((1,2));off=packed['offsets'].numpy();pi=packed['pi'].numpy()
    entropy=np.array([-np.sum(pi[a:b]*np.log(np.maximum(pi[a:b],1e-20))) for a,b in zip(off[:-1],off[1:])])
    replay={'size':len(counts),'pieces_quantiles':np.quantile(counts,[0,.1,.5,.9,1]).tolist(),'four_or_fewer_fraction':float(np.mean(counts<=4)),'eight_or_fewer_fraction':float(np.mean(counts<=8)),'any_king_fraction':float(np.mean(kings>0)),'mean_policy_entropy':float(entropy.mean()),'single_legal_fraction':float(np.mean(np.diff(off)==1)),'z_counts':dict(zip(*[x.tolist() for x in np.unique(packed['z'].numpy(),return_counts=True)]))}
    # Fixed-trajectory rollup: no learning loss claimed as strength evidence.
    rounds=[json.loads(p.read_text()) for p in sorted((RUN/'selfplay').glob('round-*.json'))]
    rollups=[]
    for low,high in [(0,1000),(1000,5000),(5000,10000)]:
        rr=[r for r in rounds if low<r['games_committed']<=high];games=[g for r in rr for g in r['records']]
        rollups.append({'range':[low,high],'games':len(games),'mean_plies':float(np.mean([g['plies'] for g in games])),'draw_fraction':float(np.mean([g['outcome_side_to_move']==0 for g in games])),'last_loss':rr[-1]['training']['loss_mean']})
    atomic_json(OUT/'data-diagnosis.json',{'replay':replay,'rollups':rollups});print(json.dumps(replay),flush=True)
if __name__=='__main__':main()
