"""Regression checks for forced roots and model-aware inference caching."""
import json,time
import numpy as np
import runtime as rt
from continuation.search import activate,install_control,SearchModel


def run():
    activate();install_control();rt.torch.set_num_threads(4)
    run=rt.ROOT/'Benchmarks/alphazero-learning/runs/plateau-study/search-study/control'
    model=rt.load_model(run/'models/34000.pt')
    records=json.loads((run/'selfplay/round-0001.json').read_text())['records'][:2]
    # Cache key covers context, owner, model updates; eviction is bounded.
    b=rt.Boards(1);b.roots();x=b.x.copy();cache=rt.EvaluationCache(2)
    owner=cache.prepare(model);p,v=cache.evaluate(model,owner,np.repeat(x,3,axis=0))
    assert cache.stats['evaluated']==1 and cache.stats['batch_duplicates']==2
    p2,v2=cache.evaluate(model,owner,x)
    np.testing.assert_array_equal(p[:1],p2);np.testing.assert_array_equal(v[:1],v2)
    different=x.copy();different[:,6]=1/3
    cache.evaluate(model,owner,different);assert cache.stats['evaluated']==2
    other=rt.new_model().eval();cache.evaluate(other,cache.prepare(other),x)
    assert cache.stats['evaluated']==3 and len(cache.entries)==2
    with rt.torch.no_grad():next(model.parameters()).add_(.0001)
    owner=cache.prepare(model);assert cache.stats['invalidations']==1
    cache.evaluate(model,owner,x);assert cache.stats['evaluated']==4
    model.load_state_dict(rt.torch.load(run/'models/34000.pt',weights_only=True,map_location='cpu'))
    cache.prepare(model);assert cache.stats['invalidations']==2
    large=rt.EvaluationCache(2);large.evaluate(model,large.prepare(model),np.repeat(x,5,axis=0))
    assert large.stats['batch_bypass_rows']==5 and large.stats['evaluated']==5 and not large.entries
    model_hash=rt.model_hash(model)
    results={}
    for name,skip,capacity in [('baseline',False,0),('forced',True,0),('cached',False,4096),('both',True,4096)]:
        b=rt.Boards(2,skip_forced=skip,cache_capacity=capacity)
        rng=np.random.default_rng(2026110322);snapshots=[];start=time.monotonic();forced=0
        for ply in range(max(len(r['moves']) for r in records)):
            live=np.array([ply<len(r['moves']) for r in records]);b.enable(live);b.roots()
            forced+=int(((b.meta[:,0]==1)&live).sum())
            b.search([(SearchModel(model),live)],128,rng)
            for i in np.flatnonzero(live):
                count=int(b.meta[i,0]);assert b.pi[i,:count].sum()==127
                snapshots.append((b.x[i].copy(),b.pi[i,:count].copy()))
            end=b.step([r['moves'][ply] if ply<len(r['moves']) else -1 for r in records])
            for i,r in enumerate(records):
                if ply==len(r['moves'])-1:
                    assert end[i].tolist()==[r['outcome_side_to_move'],r['terminal_turn'],r['plies']]
        results[name]={'seconds':time.monotonic()-start,'forced':forced,
                       'cache':dict(b.evaluation_cache.stats),'search':dict(b.search_stats)}
        if name=='baseline':reference=snapshots;reference_rng=rng.bit_generator.state
        else:
            assert reference_rng==rng.bit_generator.state
            assert len(reference)==len(snapshots)
            for (x,p),(xx,pp) in zip(reference,snapshots):
                np.testing.assert_array_equal(x,xx);np.testing.assert_array_equal(p,pp)
        print(json.dumps({name:results[name]}),flush=True)
    assert results['forced']['cache']['evaluated']<results['baseline']['cache']['evaluated']
    assert results['cached']['cache']['evaluated']<results['baseline']['cache']['evaluated']
    assert results['both']['cache']['evaluated']<results['forced']['cache']['evaluated']
    # All-forced roots need no NN; disabled slot and enabled state must survive.
    prefix=[];b=rt.Boards(1)
    for move in records[0]['moves']:
        b.roots()
        if b.meta[0,0]==1:break
        prefix.append(move);b.step([move])
    b=rt.Boards(2);b.prefixes([prefix,[]]);b.enable([True,False])
    b.search([(SearchModel(model),np.array([True,False]))],128,np.random.default_rng(8))
    assert b.evaluation_cache.stats['evaluated']==0 and b.pi[0,0]==127
    assert b.enabled.tolist()==[True,False]
    assert b.step([0,0])[1,0]==3
    # Two owners with identical inputs must not share outputs; cache survives wrappers.
    b=rt.Boards(2);b.search([(SearchModel(model),np.array([True,False])),
                           (SearchModel(other),np.array([False,True]))],8)
    assert len(b.evaluation_cache.versions)==2
    assert rt.model_hash(model)==model_hash
    result={'pass':True,'scope':'2 archived complete games, 128 iterations, training root noise; exact features, visit targets, RNG and terminal results across four modes',
            'results':results}
    rt.atomic_json(rt.ROOT/'build/alphazero-search-efficiency/regression.json',result)
    print('PASS: cache isolation/invalidation/eviction; context keys; forced and disabled roots; exact search targets and outcome replay; no model mutation')


if __name__=='__main__':run()
