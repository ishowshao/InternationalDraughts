"""Development-only search budget comparison, including independently checked wins.

Strict puzzle scores remain unchanged. A proven slower win is reported separately;
no puzzle labels are used for learning and this is not an independent strength exam.
"""
from diagnostics import *
import runtime as rt
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'continuation'))
from search import activate,install_control,SearchModel

def main():
    torch.set_num_threads(4);activate();install_control()
    suite_path=OUT/'screen/development-suite.json'
    cases=json.loads(suite_path.read_text())['tactics']
    result={'purpose':'development diagnostic, not confirmation',
            'suite_sha256':hashlib.sha256(suite_path.read_bytes()).hexdigest(),
            'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'results':{}}
    for name,path in [('anchor',RUN/'models/30000.pt'),
                      ('warmup',OUT/'candidate/models/30000.pt'),
                      ('candidate',OUT/'candidate/models/32000.pt')]:
        model=load_model(path);result['results'][name]={'model_hash':model_hash(model),'budgets':{}}
        for sims in [128,256,512,1024]:
            start=time.monotonic()
            rows=tactics(SearchModel(model),cases,sims)
            # tactics leaves the searched trees alive. Query the activated library,
            # not the original runtime library imported before activate().
            proof=np.full(len(cases),2,np.int32)
            rt.lib.az_choice_proof(ip(proof))
            assert rt.lib.az_validate_solved()==1
            for row,p in zip(rows,proof):row['chosen_move_tree_proof']=int(p)
            metrics={'strict_correct':sum(r['correct'] for r in rows),
                     'proven_wins':int((proof==1).sum()),
                     'strict_fail_but_proven_win':sum(not r['correct'] and r['chosen_move_tree_proof']==1 for r in rows),
                     'seconds':time.monotonic()-start,'cases':len(cases)}
            result['results'][name]['budgets'][str(sims)]={**metrics,'rows':rows}
            atomic_json(OUT/'search-diagnostics.json',result)
            print(json.dumps({'model':name,'simulations':sims,**metrics}),flush=True)
    result['complete']=True;atomic_json(OUT/'search-diagnostics.json',result)

if __name__=='__main__':main()
