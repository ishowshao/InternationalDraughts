"""Serial search-budget experiment with a frozen, fixed-size independent exam."""
from replicate import fresh_openings,position_key
from evaluate import *
import fcntl,subprocess

DEST=OUT/'search-study'
HERE=Path(__file__).resolve().parent
PY=ROOT/'build/alphazero-capacity/venv/bin/python'

def run():
    DEST.mkdir(exist_ok=True)
    lock=(DEST/'pipeline.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    plan=json.loads((HERE/'search-plan.json').read_text())
    assert json.loads((OUT/'search-smoke-validation.json').read_text())['pass']
    sources=[HERE/n for n in ['search_pipeline.py','search_study.py','study.py','diagnostics.py','audit_study.py','evaluate.py','replicate.py','search-plan.json']]
    sources += [ROOT/'Benchmarks/alphazero-learning'/n for n in ['runtime.py','runner.py','report.py','Native.swift','continuation/search.py']]
    sources += [ROOT/'InternationalDraughts'/n for n in ['Engine.swift','StrongAI.swift']]
    sources += [ROOT/'build/alphazero-continuation/rules.dylib']
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    manifest={'plan':plan,'parent':json.loads((OUT/'candidate/latest.json').read_text()),
              'sources':{str(p.relative_to(ROOT)):sha(p) for p in sources}}
    if (DEST/'manifest.json').exists():assert json.loads((DEST/'manifest.json').read_text())==manifest
    else:
        atomic_json(DEST/'manifest.json',manifest)
        for p in sources:
            dst=DEST/'source'/p.relative_to(ROOT);dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(p.read_bytes())
    torch.set_num_threads(4);activate();install_control()
    suite_path=DEST/'suite.json'
    if suite_path.exists():
        suite=json.loads(suite_path.read_text());assert suite['manifest_hash']==digest(manifest)
    else:
        excluded=set()
        for path in (ROOT/'Benchmarks/alphazero-learning/runs').glob('**/*suite*.json'):
            for opening in json.loads(path.read_text()).get('openings',[]):excluded.add(position_key(opening))
        openings=[]
        for offset in range(20):
            for opening in fresh_openings(plan['evaluation']['seed']+offset):
                key=position_key(opening)
                if key not in excluded:excluded.add(key);openings.append(opening)
                if len(openings)==512:break
            if len(openings)==512:break
        assert len(openings)==512
        suite={'manifest_hash':digest(manifest),'openings':openings}
        atomic_json(suite_path,suite)
    def phase(name,cmd):
        assert all(sha(ROOT/p)==h for p,h in manifest['sources'].items())
        atomic_json(DEST/'status.json',{'phase':name,'status':'running','time':time.strftime('%Y-%m-%dT%H:%M:%S%z')})
        print(json.dumps({'phase':name,'command':cmd}),flush=True)
        with (DEST/f'{name}.log').open('a') as log:
            result=subprocess.run(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        if result.returncode:
            atomic_json(DEST/'status.json',{'phase':name,'status':'error','exit_code':result.returncode})
            raise SystemExit(result.returncode)
    for role,sims in plan['arms'].items():
        phase(role+'-training',[str(PY),'-u',str(HERE/'search_study.py'),'--simulations',str(sims),'--run-dir',str(DEST/role),'--additional-games','2000'])
        phase(role+'-audit',[str(PY),str(HERE/'audit_study.py'),str(DEST/role)])
    worker=(ROOT/'build/alphazero-learning/worker.lock').open('a+');fcntl.flock(worker,fcntl.LOCK_EX|fcntl.LOCK_NB)
    paths={'candidate':DEST/'candidate/models/34000.pt','inherited-32000':OUT/'candidate/models/32000.pt',
           'matched-128-control-34000':DEST/'control/models/34000.pt'}
    models={k:load_model(p) for k,p in paths.items()}
    provenance={'manifest_hash':digest(manifest),'suite_hash':digest(suite),'models':{k:sha(p) for k,p in paths.items()}}
    summary={'provenance':provenance,'opponents':{}};audited=0
    for opponent in plan['evaluation']['primary_opponents']:
        rows=[]
        for start in range(0,512,32):
            path=DEST/'evaluation'/opponent/f'batch-{start:04d}.json'
            if path.exists():batch=json.loads(path.read_text());assert batch['provenance']==provenance
            else:
                batch={'provenance':provenance,**arena_batch(SearchModel(models['candidate']),SearchModel(models[opponent]),suite['openings'][start:start+32],128,start)}
                atomic_json(path,batch)
            for game in batch['games']:replay(game);audited+=1
            rows.extend(batch['games'])
            atomic_json(DEST/'status.json',{'phase':'evaluating','opponent':opponent,'pairs_finished':start+32,'pairs_total':512,'replayed_games':audited})
        summary['opponents'][opponent]=matchup(rows)
        atomic_json(DEST/'summary.json',summary)
    summary['criterion_met']=all(r['ci95'][0]>.5 and r['score_bounds'][0]>=.55 for r in summary['opponents'].values())
    summary['replay_audit']=f'PASS: all {audited} games';summary['complete']=True
    atomic_json(DEST/'summary.json',summary)
    atomic_json(DEST/'status.json',{'phase':'finished','status':'complete','criterion_met':summary['criterion_met'],'games':audited})

if __name__=='__main__':run()
