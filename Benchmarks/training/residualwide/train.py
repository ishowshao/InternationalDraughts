#!/usr/bin/env python3
"""Fit large-pattern residuals around a smaller two-phase pattern prior."""
import argparse, hashlib, json
from pathlib import Path
import numpy as np
from scipy.sparse import csr_matrix, hstack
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
prior=np.frombuffer(Path('Benchmarks/experiments/phase/PhasePatterns.bin').read_bytes(),dtype='<i2').astype(np.int64)
smallPatches=np.array([[r*5+c//2 for r in range(row,row+4) for c in range(col,col+4) if (r+c)%2] for row in range(0,7,2) for col in range(0,7,2)])
smallPowers=3**np.arange(8,dtype=np.int32)
phase=np.clip(((b!=0).sum(axis=1)-8)/32,0,1).astype(np.float32)
priorHeads=np.zeros((2,n),dtype=np.float64)
for i,patch in enumerate(smallPatches):
    normal=(b[:,patch]*smallPowers).sum(axis=1)+i*6561
    reverse=(np.array([0,2,1],dtype=np.uint8)[b[:,49-patch]]*smallPowers).sum(axis=1)+i*6561
    for head in range(2):
        priorHeads[head] += (prior[head*16*6561+normal]-prior[head*16*6561+reverse])/20
priorPrediction=priorHeads[0]*(1-phase)+priorHeads[1]*phase
oldError=priorPrediction[validation]+material[validation]-targets[validation]
residual -= priorPrediction
base=x
x=hstack([base.multiply((1-phase)[:,None]),base.multiply(phase[:,None])],format='csr')
count *= 2
fit=lsmr(x[~validation],residual[~validation],damp=3,atol=1e-5,btol=1e-5,maxiter=180,show=True)
w=fit[0]
# Embed every small-window prior exactly into a containing larger window.
# The exported file therefore uses the existing large-pattern runtime only.
embedded=np.zeros(count,dtype=np.int64)
codes=np.arange(59049,dtype=np.int32)
for head in range(2):
    for row in range(4):
        wideRow=2*row if row<3 else 5
        smallCodes=codes%6561 if row<3 else codes//9
        for col in range(4):
            smallOffset=(head*16+row*4+col)*6561
            wideOffset=(head*24+wideRow*4+col)*59049
            embedded[wideOffset:wideOffset+59049] += prior[smallOffset+smallCodes]
assert np.max(np.abs(x @ (embedded.astype(np.float64)/20)-priorPrediction)) < 1e-6, 'Prior embedding mismatch'
quantRaw=np.rint(w*20).astype(np.int64)+embedded
assert np.max(np.abs(quantRaw))<32768, 'Quantization would clip prior or residual'
quant=quantRaw.astype('<i2')
error=x[validation]@(quant.astype(np.float64)/20)+material[validation]-targets[validation]
Path(a.output).write_bytes(quant.tobytes())
report={'samples':n,'trainingPositions':int((~validation).sum()),'validationPositions':int(validation.sum()),'validationRMSE':float(np.sqrt(np.mean(error**2))),'validationMAE':float(np.mean(abs(error))),'parameters':count,'bytes':len(quant.tobytes()),'ridgeDamping':3,'iterations':int(fit[2]),'split':'entire game, global board deduplication','phaseKnots':[8,40],'priorModelSHA256':hashlib.sha256(Path('Benchmarks/experiments/phase/PhasePatterns.bin').read_bytes()).hexdigest(),'method':'ridge residual with exactly embedded smaller-pattern prior','smallPhasePriorValidationRMSE':float(np.sqrt(np.mean(oldError**2))),'sourceSHA256':hashlib.sha256(Path(a.samples).read_bytes()).hexdigest(),'modelSHA256':hashlib.sha256(quant.tobytes()).hexdigest(),'patterns':patches.tolist()}
Path(a.output+'.json').write_text(json.dumps(report,indent=2)+'\n')
fixtures=[]
for i in np.flatnonzero(validation)[:32]:
    heads=[int(quant[h*24*59049+indices[i,:24]].astype(np.int64).sum()-quant[h*24*59049+indices[i,24:]].astype(np.int64).sum()) for h in range(2)]
    t=int(np.clip((b[i]!=0).sum()-8,0,32))
    score=int(2000*((b[i]==1).sum()-(b[i]==2).sum())+int((heads[0]*(32-t)+heads[1]*t)/32))
    fixtures.append({'position':'W'+raw[i].decode(),'score':score})
Path(a.output+'.golden.json').write_text(json.dumps(fixtures,indent=2)+'\n')
print(json.dumps({k:v for k,v in report.items() if k!='patterns'},indent=2),flush=True)
