#!/usr/bin/env python3
"""Prepare an isolated Scan checkout to emit king-position static-score labels."""
from pathlib import Path
import subprocess,sys
root=Path(sys.argv[1])
assert subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()=='7aae17e7b7bfc47744601afb1ee7655e18983ce5'
p=root/'src/main.cpp';s=p.read_text();assert 'king-samples' not in s
s=s.replace('#include <cmath>','#include <cmath>\n#include <random>\n#include <functional>')
anchor='   if (arg.empty()) { // terminal';assert s.count(anchor)==1
p.write_text(s.replace(anchor,Path(__file__).with_name('king_samples.inc').read_text()+'\n'+anchor))
