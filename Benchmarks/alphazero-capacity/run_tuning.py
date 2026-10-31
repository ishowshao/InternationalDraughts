import subprocess,time
from pathlib import Path
root=Path(__file__).resolve().parents[2];exe=root/'build/alphazero-capacity/venv/bin/python'
cases=[
 ['--tag','small-serial128','--batch','128','--seconds','180','--train-seconds','20','--second-seconds','0'],
 ['--tag','large-parallel128','--blocks','10','--channels','128','--batch','128','--workers','2','--seconds','180','--train-seconds','20','--second-seconds','0'],
 ['--tag','small-512-parallel128','--sims','512','--batch','128','--workers','2','--seconds','180','--train-seconds','20','--second-seconds','0'],
]
deadline=time.monotonic()+900
while not (root/'Benchmarks/alphazero-capacity/result-small-512.json').exists():
 if time.monotonic()>deadline:raise TimeoutError('Baseline suite did not complete')
 if 'Traceback' in (root/'build/alphazero-capacity/suite.log').read_text():raise RuntimeError('Baseline suite failed')
 time.sleep(2)
for args in cases:
 tag=args[1];print('START',tag,time.strftime('%H:%M:%S'),flush=True)
 with (root/f'build/alphazero-capacity/{tag}.log').open('w') as f:
  subprocess.run([str(exe),str(root/'Benchmarks/alphazero-capacity/benchmark.py'),*args],stdout=f,stderr=subprocess.STDOUT,check=True,cwd=root)
 print('DONE',tag,time.strftime('%H:%M:%S'),flush=True)
