"""Read-only current replay fit, train/eval mismatch and color-symmetry diagnostics."""
import sys,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from runtime import *
RUN=ROOT/'Benchmarks/alphazero-learning/runs/continuation-30k'
OUT=ROOT/'Benchmarks/alphazero-learning/runs/plateau-study';OUT.mkdir(exist_ok=True)
def rotate_batch(data):
    x,ids,pi,mask,z=data
    x=x.clone();x[:,:4]=x[:,[1,0,3,2]].flip((-2,-1));x[:,4]=1-x[:,4]
    out=ids.clone();move=(ids>=0)&(ids<2500);capture=ids>=2500
    out[move]=(49-ids[move]//50)*50+(49-ids[move]%50);out[capture]=2500+(49-(ids[capture]-2500))
    return [x,out,pi,mask,z]
def evaluate(model,data):
    x,ids,pi,mask,z=data
    with torch.inference_mode():
        p,v=model(x);a=(p.gather(1,ids.clamp_min(0).reshape(len(x),-1)).reshape(ids.shape)*(ids>=0)).sum(-1).masked_fill(~mask,-1e9)
        logp=a.log_softmax(-1);q=logp.exp()
        return {'policy_ce':float(-(pi*logp).sum(-1).mean().cpu()),'value_mse':float((v-z).square().mean().cpu()),'value_mae':float((v-z).abs().mean().cpu()),'value_mean':float(v.mean().cpu()),'value_abs':float(v.abs().mean().cpu()),'policy_entropy':float(-(q*logp).sum(-1).mean().cpu())},v.cpu().numpy(),q.cpu().numpy()
def main():
    torch.set_num_threads(4);rng=np.random.default_rng(2026110104)
    latest=json.loads((RUN/'latest.json').read_text());path=RUN/'checkpoints'/latest['folder']/'state.pt'
    assert hashlib.sha256(path.read_bytes()).hexdigest()==latest['sha256']
    ckpt=torch.load(path,weights_only=True,map_location='cpu');rows=replay_rows(ckpt['replay'])
    model=load_model(RUN/'models/30000.pt');bits=np.unpackbits(ckpt['replay']['board'].numpy(),axis=1,count=400).reshape(-1,4,100);pieces=bits.sum((1,2));kings=bits[:,2:].sum((1,2))
    results={}
    for name,indices in [('all',np.arange(len(rows))),('few_pieces',np.flatnonzero(pieces<=4)),('many_pieces',np.flatnonzero(pieces>=20)),('kings',np.flatnonzero(kings>0))]:
        chosen=rng.choice(indices,min(4096,len(indices)),replace=False);metrics=[]
        for start in range(0,len(chosen),256):
            data=batch_data([rows[int(i)] for i in chosen[start:start+256]]);model.eval()
            regular,v,q=evaluate(model,data);rotated,rv,rq=evaluate(model,rotate_batch(data))
            train_model=copy.deepcopy(model).train();train_mode,_,_=evaluate(train_model,data)
            metrics.append({'eval':regular,'rotated':rotated,'train_mode':train_mode,'symmetry_value_mae':float(np.mean(np.abs(v-rv))),'symmetry_policy_l1':float(np.abs(q-rq).sum(1).mean())})
        result={k:{kk:float(np.mean([m[k][kk] for m in metrics])) for kk in metrics[0][k]} for k in ['eval','rotated','train_mode']}
        result.update({k:float(np.mean([m[k] for m in metrics])) for k in ['symmetry_value_mae','symmetry_policy_l1']});result['population']=len(indices)
        results[name]=result;print(json.dumps({name:result}),flush=True)
    atomic_json(OUT/'replay-diagnostics.json',{'checkpoint_sha256':latest['sha256'],'model_hash':model_hash(model),'results':results})
if __name__=='__main__':main()
