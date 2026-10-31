"""Cheap native-search invariants; independent of neural strength."""
import ctypes as C
import numpy as np
from benchmark import lib, fp, ip
assert lib.az_validate(5000)==5000
b=8;lib.az_init(b)
x=np.zeros((b,8,10,10),np.float32);active=np.zeros(b,np.int32)
logits=np.zeros((b,2550),np.float32);values=np.zeros(b,np.float32)
for _ in range(16):
    lib.az_select(fp(x),ip(active),1)
    assert np.all(active==1)
    lib.az_expand(fp(logits),fp(values),1)
ids=np.full((b,256,21),-1,np.int32);pi=np.zeros((b,256),np.float32);meta=np.zeros((b,4),np.int32)
lib.az_roots(fp(x),ip(ids),fp(pi),ip(meta))
assert np.all(meta[:,0]==9) and np.all(meta[:,1:3]==0)
assert np.all(pi.sum(1)==15),pi.sum(1)
assert np.all(x[:,:4].sum((1,2,3))==40)
choices=pi.argmax(1).astype(np.int32);result=np.zeros((b,3),np.int32)
lib.az_step(ip(choices),ip(result))
assert np.all(result==[2,1,1])
lib.az_select(fp(x),ip(active),2)
assert np.all(active==1) and np.all(x[:,4]==1)
print('PASS: 5000 rule positions, backup sign, initial legal actions, visit accounting, board encoding, side switch, parallel selection')
