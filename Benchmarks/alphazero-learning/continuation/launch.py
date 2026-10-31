import sys,subprocess,fcntl,time
from pathlib import Path
root=Path(__file__).resolve().parents[3];here=Path(__file__).resolve().parent
args=sys.argv[1:]
if '--run-dir' not in args:
    name='continuation-smoke-'+time.strftime('%Y%m%d-%H%M%S') if '--smoke' in args else 'continuation-30k'
    args+=['--run-dir',str(root/'Benchmarks/alphazero-learning/runs'/name)]
if '--parent' not in args:args+=['--parent',str(root/'Benchmarks/alphazero-learning/runs/pilot-10k')]
run=Path(args[args.index('--run-dir')+1])
if '--status' in args:
    p=run/'status.json';print(p.read_text() if p.exists() else '尚未启动续训');raise SystemExit(0)
lockpath=root/'build/alphazero-learning/worker.lock';lockpath.parent.mkdir(parents=True,exist_ok=True);lock=lockpath.open('a+')
try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
except BlockingIOError:raise SystemExit('已有训练任务运行；请用 --status 查看。')
python=root/'build/alphazero-capacity/venv/bin/python'
if not python.exists():raise SystemExit('未找到已完成 10k 实验使用的 Python 环境。')
if '--report-only' not in args:subprocess.run([str(python),str(here/'search.py')],check=True)
command=[str(python),'-u',str(here/'runner.py'),*args]
if '--report-only' not in args:command=['caffeinate','-i',*command]
child=subprocess.Popen(command,cwd=root)
try:code=child.wait()
except KeyboardInterrupt:
    try:code=child.wait(timeout=60)
    except subprocess.TimeoutExpired:child.terminate();code=child.wait()
raise SystemExit(code)
