"""Post-exam development tactics: strict horizon and tree-proven wins separately.

No training, model selection, or changes to the frozen primary success criterion.
Run after search_pipeline.py terminates; use the shared worker lock.
"""
from diagnostics import *
import fcntl
import runtime as rt
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'continuation'))
from search import activate,install_control,SearchModel

def main():
    dest=OUT/'search-study'
    summary=json.loads((dest/'summary.json').read_text())
    assert summary.get('complete') and summary['replay_audit']=='PASS: all 2048 games'
    lock=(ROOT/'build/alphazero-learning/worker.lock').open('a+')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    torch.set_num_threads(4);activate();install_control()
    suite=OUT/'screen/development-suite.json'
    cases=json.loads(suite.read_text())['tactics']
    paths={'candidate':dest/'candidate/models/34000.pt',
           'matched-128-control-34000':dest/'control/models/34000.pt',
           'inherited-32000':OUT/'candidate/models/32000.pt'}
    result={'purpose':'Post-exam development diagnostic, not independent strength evidence',
            'simulations':128,'cases':len(cases),'primary_criterion_met':summary['criterion_met'],
            'suite_sha256':hashlib.sha256(suite.read_bytes()).hexdigest(),
            'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'models':{}}
    for name,path in paths.items():
        sha=hashlib.sha256(path.read_bytes()).hexdigest()
        assert summary['provenance']['models'][name]==sha
        model=load_model(path);rows=tactics(SearchModel(model),cases,128)
        proof=np.full(len(cases),2,np.int32);rt.lib.az_choice_proof(ip(proof))
        assert rt.lib.az_validate_solved()==1
        for row,p in zip(rows,proof):row['chosen_move_tree_proof']=int(p)
        counts={'strict_correct':sum(r['correct'] for r in rows),
                'proven_wins':int((proof==1).sum()),
                'strict_fail_but_proven_win':sum(not r['correct'] and r['chosen_move_tree_proof']==1 for r in rows)}
        result['models'][name]={'sha256':sha,'model_hash':model_hash(model),**counts,'rows':rows}
        print(json.dumps({'model':name,**counts}),flush=True)
    atomic_json(dest/'secondary-tactics.json',result)

if __name__=='__main__':main()
