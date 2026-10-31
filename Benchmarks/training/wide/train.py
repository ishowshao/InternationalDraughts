#!/usr/bin/env python3
"""Fit independent 5x4 man patterns; hold out entire generated games."""
import argparse, hashlib, json
from pathlib import Path
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.linalg import lsmr
p=argparse.ArgumentParser(); p.add_argument('samples');p.add_argument('output');a=p.parse_args()
boards=[];targets=[];games=[]
for line in Path(a.samples).read_text().splitlines():
    f=line.split()
    if len(f)!=3 or len(f[0])!=51:continue
    if any(c not in 'ewb' for c in f[0][1:]):continue
    boards.append(f[0][1:].encode());targets.append(float(f[1]));games.append(int(f[2]))
raw=np.array(boards,dtype='S50');del boards
raw,unique=np.unique(raw,return_index=True)
targets=np.asarray(targets,dtype=np.float32)[unique];games=np.asarray(games,dtype=np.int32)[unique]
b=np.frombuffer(raw.tobytes(),dtype=np.uint8).reshape(-1,50)
b=np.where(b==ord('w'),1,np.where(b==ord('b'),2,0)).astype(np.uint8)
patches=np.array([[r*5+c//2 for r in range(row,row+5) for c in range(col,col+4) if (r+c)%2] for row in range(6) for col in range(0,7,2)])
powers=3**np.arange(10,dtype=np.int32);n=len(b);count=24*59049
indices=np.empty((n,48),dtype=np.int32)
for i,patch in enumerate(patches):
    indices[:,i]=(b[:,patch]*powers).sum(axis=1)+i*59049
    reverse=np.array([0,2,1],dtype=np.uint8)[b[:,49-patch]]
    indices[:,i+24]=(reverse*powers).sum(axis=1)+i*59049
values=np.empty((n,48),dtype=np.float32);values[:,:24]=1;values[:,24:]=-1
x=csr_matrix((values.ravel(),indices.ravel(),np.arange(n+1,dtype=np.int64)*48),shape=(n,count))
material=100*((b==1).sum(axis=1)-(b==2).sum(axis=1));residual=targets-material
rng=np.random.default_rng(9021031);ids=np.unique(games);heldout=ids[rng.random(len(ids))<0.1];validation=np.isin(games,heldout)
print(f'Unique {n}; training {(~validation).sum()}; validation {validation.sum()}',flush=True)
fit=lsmr(x[~validation],residual[~validation],damp=3,atol=1e-5,btol=1e-5,maxiter=180,show=True)
w=fit[0];quant=np.rint(w*20).clip(-32768,32767).astype('<i2')
error=x[validation]@(quant.astype(np.float64)/20)+material[validation]-targets[validation]
Path(a.output).write_bytes(quant.tobytes())
report={'samples':n,'trainingPositions':int((~validation).sum()),'validationPositions':int(validation.sum()),'validationRMSE':float(np.sqrt(np.mean(error**2))),'validationMAE':float(np.mean(abs(error))),'parameters':count,'bytes':len(quant.tobytes()),'ridgeDamping':3,'iterations':int(fit[2]),'split':'entire game, global board deduplication','sourceSHA256':hashlib.sha256(Path(a.samples).read_bytes()).hexdigest(),'modelSHA256':hashlib.sha256(quant.tobytes()).hexdigest(),'patterns':patches.tolist()}
Path(a.output+'.json').write_text(json.dumps(report,indent=2)+'\n')
fixtures=[]
for i in np.flatnonzero(validation)[:32]:
    score=int(2000*((b[i]==1).sum()-(b[i]==2).sum())+quant[indices[i,:24]].astype(np.int64).sum()-quant[indices[i,24:]].astype(np.int64).sum())
    fixtures.append({'position':'W'+raw[i].decode(),'score':score})
Path(a.output+'.golden.json').write_text(json.dumps(fixtures,indent=2)+'\n')
print(json.dumps({k:v for k,v in report.items() if k!='patterns'},indent=2),flush=True)
