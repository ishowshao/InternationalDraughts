import subprocess,sys,time,json
from pathlib import Path
root=Path(__file__).resolve().parents[2]
exe=root/'build/alphazero-capacity/venv/bin/python'
cases=[
 ['--tag','small-parallel128','--batch','128','--workers','2','--seconds','300','--train-seconds','30','--second-seconds','60'],
 ['--tag','large','--blocks','10','--channels','128','--seconds','240','--train-seconds','30','--second-seconds','0'],
 ['--tag','small-512','--sims','512','--seconds','180','--train-seconds','20','--second-seconds','0'],
]
for args in cases:
 tag=args[1];print('START',tag,time.strftime('%H:%M:%S'),flush=True)
 with (root/f'build/alphazero-capacity/{tag}.log').open('w') as f:
  subprocess.run([str(exe),str(root/'Benchmarks/alphazero-capacity/benchmark.py'),*args],stdout=f,stderr=subprocess.STDOUT,check=True,cwd=root)
 print('DONE',tag,time.strftime('%H:%M:%S'),flush=True)
