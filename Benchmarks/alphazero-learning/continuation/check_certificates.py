"""Independently prove selected actions from the searched tree, including old search."""
from search import *
from runtime import *
OUT=ROOT/'Benchmarks/alphazero-learning/runs/diagnosis-10k'
RUN=ROOT/'Benchmarks/alphazero-learning/runs/pilot-10k'
activate();install_control();torch.set_num_threads(4)
model=load_model(RUN/'models/10000.pt');results=[]
reference=json.loads((OUT/'solver-tactics.json').read_text())
for name,path in [('registered',RUN/'suite.json'),('diagnostic',OUT/'diagnostic-suite.json'),('confirmation',OUT/'confirmation-suite.json')]:
    suite=json.loads(path.read_text())
    for solver in [False,True]:
        rows=tactics(SearchModel(model,solver),suite['tactics'],128)
        prior=next(r for r in reference if r['suite']==name and r['solver']==solver)
        assert rows==prior['rows'],'Optimized search changed results'
        proofs=np.zeros(len(rows),np.int32);rt.lib.az_choice_proof(ip(proofs))
        assert rt.lib.az_validate_solved()==1
        solved=np.zeros(len(rows),np.int32);rt.lib.az_solved(ip(solved))
        if solver:assert np.all(proofs[solved==1]==1),'Solver did not select a proven winning child'
        result={'suite':name,'solver':solver,'strict_correct':sum(r['correct'] for r in rows),'total':len(rows),'chosen_move_proven_win':int(np.sum(proofs==1)),'chosen_move_proven_loss':int(np.sum(proofs==-1)),'tree_proofs':proofs.tolist()}
        results.append(result);print(json.dumps({k:v for k,v in result.items() if k!='tree_proofs'}),flush=True)
atomic_json(OUT/'selected-move-certificates.json',results)
