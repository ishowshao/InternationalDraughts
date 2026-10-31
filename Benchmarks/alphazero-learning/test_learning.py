"""Integration checks for outcome perspective, packed replay and real checkpoint restore."""
import tempfile,json
from pathlib import Path
import numpy as np
from runtime import *
from runner import checkpoint,restore,train_round,config
from report import matchup

def run():
    torch.set_num_threads(4);torch.manual_seed(77)
    assert lib.az_validate(5000)==5000
    b=Boards(2);b.roots();old=b.x.copy();b.enable([1,0]);choice=np.full(2,-1,np.int32);lib.az_baseline(2,ip(choice));end=b.step(choice)
    assert end[0,2]==1 and end[1,0]==3
    b.roots();assert b.meta[0,1]==1 and b.meta[1,1]==0
    samples=[]
    for i in range(2):
        n=int(b.meta[i,0]);samples.append(pack_row(b.x[i],b.ids[i,:n],np.ones(n,np.float32)/n,(-1.)**i))
    packed=replay_tensors(samples);roundtrip=replay_rows(packed);restored_features=batch_data(roundtrip)[0].cpu().numpy()
    np.testing.assert_array_equal(restored_features,b.x)
    model=new_model();opt=torch.optim.AdamW(model.parameters(),lr=.001);rng=np.random.default_rng(999)
    train_round(model,opt,samples,2,config(True),rng);before=model_hash(model)
    with tempfile.TemporaryDirectory() as t:
        path=Path(t);checkpoint(path,{'games':2,'round':1},model,opt,rng,samples)
        expected_np=rng.random(8);expected_cpu=torch.rand(8);expected_mps=torch.rand(8,device='mps').cpu()
        m=new_model();o=torch.optim.AdamW(m.parameters(),lr=.7);r=np.random.default_rng(123)
        state,rows=restore(path,m,o,r)
        assert state['games']==2 and model_hash(m)==before and len(rows)==2
        np.testing.assert_array_equal(r.random(8),expected_np);torch.testing.assert_close(torch.rand(8),expected_cpu,rtol=0,atol=0)
        torch.testing.assert_close(torch.rand(8,device='mps').cpu(),expected_mps,rtol=0,atol=0)
        assert o.param_groups[0]['lr']==.001 and len(o.state)==len(opt.state)>0
        for a,bb in zip(o.state.values(),opt.state.values()):
            for key,value in a.items():
                if isinstance(value,torch.Tensor):torch.testing.assert_close(value.cpu(),bb[key].cpu(),rtol=0,atol=0)
        # Corruption must be detected rather than silently resuming incorrect state.
        latest=json.loads((path/'latest.json').read_text());file=path/'checkpoints'/latest['folder']/'state.pt'
        with file.open('ab') as f:f.write(b'corruption')
        try:restore(path,m,o,r);raise AssertionError('Corruption not detected')
        except RuntimeError as e:assert 'checksum' in str(e)
    suite=make_suite(2,4,917263);scores=arena_batch(model,model,suite['openings'],8,0)['games']
    for pair in range(2):
        rows=[g for g in scores if g['pair']==pair]
        assert rows[0]['moves']==rows[1]['moves'],'Paired identical opponents should play the same moves'
        assert (rows[0]['score'] is None and rows[1]['score'] is None) or sum(g['score'] for g in rows)==1
    wins=[{'pair':i//2,'score':1.} for i in range(128)];ci=matchup(wins)['ci95'];assert .9<ci[0]<1 and ci[1]==1
    print('PASS: 5000 rule positions; disabled slots; unexpanded baseline moves; packed replay; model/optimizer/CPU+MPS+NumPy RNG restore; corruption rejection; paired color/outcome symmetry; finite-sample interval guard')
if __name__=='__main__':run()
