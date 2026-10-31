#!/usr/bin/env python3
"""Own a process lock during environment setup, build and the child run."""
import os,sys,subprocess,fcntl,time
from pathlib import Path
root=Path(__file__).resolve().parents[2];base=root/'build/alphazero-learning';base.mkdir(parents=True,exist_ok=True)
args=sys.argv[1:]
if '--run-dir' not in args:
    name=('smoke-'+time.strftime('%Y%m%d-%H%M%S')) if '--smoke' in args else 'pilot-10k'
    args+=['--run-dir',str(root/'Benchmarks/alphazero-learning/runs'/name)]
if '--status' in args:
    run=Path(args[args.index('--run-dir')+1]);status=run/'status.json';print(status.read_text() if status.exists() else '尚未启动');raise SystemExit(0)
lock=(base/'worker.lock').open('a+')
try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
except BlockingIOError:raise SystemExit('已有训练进程运行。可用 --status 查看进度，暂停后再导出报告。')
venv=root/'build/alphazero-capacity/venv';python=venv/'bin/python'
if '--report-only' not in args:
    if not python.exists():subprocess.run([sys.executable,'-m','venv',str(venv)],check=True)
    probe=subprocess.run([str(python),'-c','import torch,numpy; assert torch.__version__=="2.15.0"'],capture_output=True)
    if probe.returncode:subprocess.run([str(python),'-m','pip','install','-r',str(root/'Benchmarks/alphazero-capacity/requirements-lock.txt')],check=True)
    subprocess.run([sys.executable,str(root/'Benchmarks/alphazero-learning/build.py')],check=True)
command=[str(python),'-u',str(root/'Benchmarks/alphazero-learning/runner.py'),*args]
if '--report-only' not in args:command=['caffeinate','-i',*command]
child=subprocess.Popen(command,cwd=root)
try:code=child.wait()
except KeyboardInterrupt:
    try:code=child.wait(timeout=60)
    except subprocess.TimeoutExpired:child.terminate();code=child.wait()
raise SystemExit(code)
