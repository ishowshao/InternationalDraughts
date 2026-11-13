"""Serial bounded candidate/control training, audits and untouched confirmation."""
import sys,json,hashlib,subprocess,fcntl,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];HERE=Path(__file__).resolve().parent
OUT=ROOT/'Benchmarks/alphazero-learning/runs/plateau-study';PY=ROOT/'build/alphazero-capacity/venv/bin/python'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def write(path,data):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,indent=2)+'\n');tmp.replace(path)
lock=(OUT/'pipeline.lock').open('a+')
try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
except BlockingIOError:raise SystemExit('Study pipeline already running')
selection=json.loads((OUT/'selection.json').read_text());assert selection['additional_games_each']==2000 and selection['confirmation_checkpoint']==32000
sources=[*HERE.glob('*.py'),HERE/'plan.json',HERE.parent/'runtime.py',HERE.parent/'runner.py',HERE.parent/'Native.swift',HERE.parent/'continuation/search.py',ROOT/'Benchmarks/alphazero-capacity/benchmark.py',ROOT/'InternationalDraughts/Engine.swift',ROOT/'InternationalDraughts/StrongAI.swift']
manifest={'selection_sha256':sha(OUT/'selection.json'),'confirmation_sha256':sha(OUT/'confirmation-suite.json'),'sources':{str(p.relative_to(ROOT)):sha(p) for p in sorted(sources)}}
if (OUT/'pipeline-manifest.json').exists():assert json.loads((OUT/'pipeline-manifest.json').read_text())==manifest,'Pipeline changed; preserve current study'
else:write(OUT/'pipeline-manifest.json',manifest)
def phase(name,command):
    assert sha(OUT/'selection.json')==manifest['selection_sha256'] and sha(OUT/'confirmation-suite.json')==manifest['confirmation_sha256']
    assert all(sha(ROOT/p)==h for p,h in manifest['sources'].items()),'Sources changed between arms'
    status={'phase':name,'status':'running','time':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'command':command};write(OUT/'pipeline-status.json',status);print(json.dumps(status),flush=True)
    with (OUT/f'{name}.log').open('a') as log:
        child=subprocess.Popen(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        try:code=child.wait()
        except KeyboardInterrupt:
            try:code=child.wait(timeout=30)
            except subprocess.TimeoutExpired:child.terminate();code=child.wait()
            status.update(status='interrupted',exit_code=code);write(OUT/'pipeline-status.json',status);raise
    if code:
        status.update(status='error',exit_code=code);write(OUT/'pipeline-status.json',status);raise SystemExit(code)
    status.update(status='complete',exit_code=0);write(OUT/'pipeline-status.json',status)
for role in ['candidate','control']:
    run=OUT/role
    phase(role+'-training',[str(PY),'-u',str(HERE/'study.py'),'--variant',selection[role],'--run-dir',str(run),'--additional-games','2000'])
    phase(role+'-audit',[str(PY),str(HERE/'audit_study.py'),str(run)])
worker=(ROOT/'build/alphazero-learning/worker.lock').open('a+')
fcntl.flock(worker,fcntl.LOCK_EX|fcntl.LOCK_NB)
phase('confirmation',[str(PY),'-u',str(HERE/'evaluate.py'),'--candidate',str(OUT/'candidate/models/32000.pt'),'--control',str(OUT/'control/models/32000.pt'),'--start',str(OUT/'candidate/models/30000.pt'),'--out',str(OUT/'confirmation')])
write(OUT/'pipeline-status.json',{'phase':'finished','status':'complete','message':'Training/exams completed; goal achievement still requires result review','time':time.strftime('%Y-%m-%dT%H:%M:%S%z')})
