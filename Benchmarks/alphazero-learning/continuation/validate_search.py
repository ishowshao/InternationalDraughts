"""Frozen-network comparison of original vs terminal-proof search."""
from search import *
from runtime import *
from report import matchup
RUN=ROOT/'Benchmarks/alphazero-learning/runs/pilot-10k'
OUT=ROOT/'Benchmarks/alphazero-learning/runs/diagnosis-10k'
class SearchModel:
    def __init__(self,model,solver):self.model=model;self.solver=solver
    def eval(self):self.model.eval();return self
    def __call__(self,x):return self.model(x)
original_search=Boards.search
def controlled(self,groups,sims,rng=None):
    flags=np.ones(self.n,np.int32)
    for m,mask in groups:flags[mask]=int(getattr(m,'solver',True))
    rt.lib.az_solver_flags(ip(flags));return original_search(self,groups,sims,rng)
def main():
    torch.set_num_threads(4);old,new=activate();Boards.search=controlled
    assert new.az_validate(5000)==5000
    model=load_model(RUN/'models/10000.pt')
    suites={'registered':json.loads((RUN/'suite.json').read_text()),'diagnostic':json.loads((OUT/'diagnostic-suite.json').read_text()),'confirmation':make_suite(32,96,2026110102)}
    atomic_json(OUT/'confirmation-suite.json',suites['confirmation'])
    results=[]
    for name,suite in suites.items():
        for solver in [False,True]:
            rows=tactics(SearchModel(model,solver),suite['tactics'],128)
            flags=np.zeros(len(rows),np.int32);new.az_solved(ip(flags))
            assert new.az_validate_solved()==1,'Every solved result must have a terminal proof tree'
            result={'suite':name,'solver':solver,'correct':sum(r['correct'] for r in rows),'total':len(rows),'solved_wins':int(np.sum(flags==1)),'solved_outside_test_horizon':int(sum(flag==1 and not row['correct'] for row,flag in zip(rows,flags))),'rows':rows}
            results.append(result);print(json.dumps({k:v for k,v in result.items() if k!='rows'}),flush=True)
    # Solver-disabled generated bridge must match the old bridge exactly.
    rt.lib=old;Boards.search=original_search;before=tactics(model,suites['registered']['tactics'],128)
    rt.lib=new;Boards.search=controlled;after=tactics(SearchModel(model,False),suites['registered']['tactics'],128)
    assert before==after,'Solver-disabled search changed baseline'
    atomic_json(OUT/'solver-tactics.json',results)
    for name,op in [('original-search',SearchModel(model,False)),('material-2',2)]:
        batch=arena_batch(SearchModel(model,True),op,suites['confirmation']['openings'],128,0)
        batch['summary']=matchup(batch['games']);atomic_json(OUT/f'solver-vs-{name}.json',batch)
        print(json.dumps({'opponent':name,**{k:v for k,v in batch['summary'].items() if k not in ['pair_lower','pair_upper']}}),flush=True)
    samples,records,stats=selfplay(SearchModel(model,True),4,128,np.random.default_rng(4242),lambda x:None)
    assert len(records)==4 and all(abs(float(r[3].sum())-1)<1e-5 for r in samples)
    atomic_json(OUT/'solver-smoke.json',{'records':records,'stats':stats,'samples':len(samples),'disabled_equivalence':'PASS','rules_positions':5000})
if __name__=='__main__':main()
