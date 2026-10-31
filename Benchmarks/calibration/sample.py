#!/usr/bin/env python3
"""One random quiet man position per selected teacher-generated game."""
import random, sys
from pathlib import Path
rng=random.Random(40401);previous=None;selected=False;choice=None;seen=0;rows=[]
for line in open(sys.argv[1]):
    f=line.split()
    if len(f)!=3 or len(f[0])!=51:continue
    game=int(f[2]);board=f[0][1:]
    if game!=previous:
        if choice is not None:rows.append(choice)
        previous=game;selected=rng.randrange(20)==0;choice=None;seen=0
    if not selected or board.count('w')<5 or board.count('b')<5:continue
    seen+=1
    if rng.randrange(seen)==0:choice=(f[0],game)
if choice is not None:rows.append(choice)
rng.shuffle(rows);rows=rows[:1200]
Path(sys.argv[2]).write_text(''.join(f'{p} {g}\n' for p,g in rows))
print('independent generated games',len(rows))
