#!/usr/bin/env python3
"""Measured local AlphaZero-style capacity pilot, not a strength training run."""
import argparse, ctypes as C, hashlib, json, os, platform, resource, subprocess, time
from pathlib import Path
import numpy as np
import torch
from torch import nn
ROOT=Path(__file__).resolve().parents[2]
OUT=Path(os.environ.get('DRAUGHTS_AZ_BUILD', str(ROOT/'build/alphazero-capacity')))
FP=C.POINTER(C.c_float);IP=C.POINTER(C.c_int32)
def fp(x):return x.ctypes.data_as(FP)
def ip(x):return x.ctypes.data_as(IP)
lib=C.CDLL(str(OUT/'rules.dylib'))
lib.az_init.argtypes=[C.c_int32]
lib.az_select.argtypes=[FP,IP,C.c_int32]
lib.az_expand.argtypes=[FP,FP,C.c_int32]
lib.az_noise.argtypes=[FP]
lib.az_roots.argtypes=[FP,IP,FP,IP]
lib.az_step.argtypes=[IP,IP]
lib.az_validate.argtypes=[C.c_int32];lib.az_validate.restype=C.c_int32
class Residual(nn.Module):
    def __init__(self,c):
        super().__init__();self.body=nn.Sequential(nn.Conv2d(c,c,3,padding=1,bias=False),nn.BatchNorm2d(c),nn.ReLU(),nn.Conv2d(c,c,3,padding=1,bias=False),nn.BatchNorm2d(c))
    def forward(self,x):return torch.relu(x+self.body(x))
class Net(nn.Module):
    def __init__(self,blocks,channels):
        super().__init__()
        self.body=nn.Sequential(nn.Conv2d(8,channels,3,padding=1,bias=False),nn.BatchNorm2d(channels),nn.ReLU(),*[Residual(channels) for _ in range(blocks)])
        self.policy=nn.Sequential(nn.Conv2d(channels,2,1),nn.ReLU(),nn.Flatten(),nn.Linear(200,2550))
        self.value=nn.Sequential(nn.Conv2d(channels,1,1),nn.ReLU(),nn.Flatten(),nn.Linear(100,128),nn.ReLU(),nn.Linear(128,1),nn.Tanh())
    def forward(self,x):
        h=self.body(x);return self.policy(h),self.value(h).squeeze(1)
def emit(x):print(json.dumps(x),flush=True)
def sync():torch.mps.synchronize()
def rss():return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

def play(model,batch,sims,seconds,seed,workers=1):
    rng=np.random.default_rng(seed);lib.az_init(batch);model.eval()
    features=np.zeros((batch,8,10,10),np.float32);active=np.zeros(batch,np.int32)
    ids=np.full((batch,256,21),-1,np.int32);targets=np.zeros((batch,256),np.float32);meta=np.zeros((batch,4),np.int32)
    histories=[[] for _ in range(batch)];samples=[];completed=[]
    stats={'moves':0,'simulations':0,'nn_positions':0,'select_seconds':0.,'infer_seconds':0.,'expand_seconds':0.,'record_seconds':0.,'truncated_games':0,'windows':[]}
    start=time.perf_counter();last=start;lastmoves=0
    last_times={k:0. for k in ["select_seconds","infer_seconds","expand_seconds","record_seconds"]}
    while time.perf_counter()-start<seconds or not completed:
        for s in range(sims):
            t=time.perf_counter();lib.az_select(fp(features),ip(active),workers);stats['select_seconds']+=time.perf_counter()-t
            if active.any():
                t=time.perf_counter()
                with torch.inference_mode():
                    logits,values=model(torch.from_numpy(features).to('mps'))
                    logits=logits.cpu().numpy();values=values.cpu().numpy()
                stats['infer_seconds']+=time.perf_counter()-t;stats['nn_positions']+=batch
                t=time.perf_counter();lib.az_expand(fp(logits),fp(values),workers);stats['expand_seconds']+=time.perf_counter()-t
            stats['simulations']+=batch
            if s==0:
                noise=rng.gamma(1.1,1,size=(batch,256)).astype(np.float32);lib.az_noise(fp(noise))
        t=time.perf_counter();ids.fill(-1);targets.fill(0);lib.az_roots(fp(features),ip(ids),fp(targets),ip(meta))
        choices=np.empty(batch,np.int32)
        for i in range(batch):
            n,turn,ply,terminal=meta[i];assert terminal==2 and n>0
            pi=targets[i,:n].copy();assert pi.sum()>0;pi/=pi.sum()
            histories[i].append((features[i].copy(),ids[i,:n].copy(),pi,int(turn)))
            choices[i]=rng.choice(n,p=pi) if ply<30 else np.argmax(pi)
        result=np.zeros((batch,3),np.int32);lib.az_step(ip(choices),ip(result))
        for i,(outcome,turn,ply) in enumerate(result):
            if outcome!=2:
                for x,a,p,side in histories[i]:samples.append((x,a,p,float(outcome if side==turn else -outcome)))
                completed.append({'plies':int(ply),'outcome_side_to_move':int(outcome)})
                histories[i]=[]
            elif ply>=240:
                stats['truncated_games']+=1;histories[i]=[]
        stats['moves']+=batch;stats['record_seconds']+=time.perf_counter()-t
        now=time.perf_counter()
        if now-last>=30:
            w={'elapsed':now-start,'moves_per_second':(stats['moves']-lastmoves)/(now-last),'completed':len(completed),'rss_bytes':rss()}
            for k in last_times:
                w[k+'_fraction']=(stats[k]-last_times[k])/(now-last);last_times[k]=stats[k]
            if (OUT/'thermal').exists():w['thermal']=json.loads(subprocess.check_output([str(OUT/'thermal')]))
            stats['windows'].append(w);emit({'progress':w});last=now;lastmoves=stats['moves']
        if now-start>max(seconds*3,180) and not completed:break
    stats['seconds']=time.perf_counter()-start;stats['completed_games']=len(completed);stats['completed_plies']=[g['plies'] for g in completed]
    stats['terminal_training_positions']=len(samples);stats['unfinished_positions']=sum(len(h) for h in histories)
    stats['moves_per_second']=stats['moves']/stats['seconds'];stats['simulations_per_second']=stats['simulations']/stats['seconds']
    stats['gpu_allocated_bytes']=torch.mps.current_allocated_memory();stats['gpu_driver_bytes']=torch.mps.driver_allocated_memory();stats['rss_peak_bytes']=rss()
    return samples,stats

def collate(samples,index):
    rows=[samples[i] for i in index];n=max(len(r[1]) for r in rows);b=len(rows)
    x=np.stack([r[0] for r in rows]);ids=np.full((b,n,21),-1,np.int64);pi=np.zeros((b,n),np.float32);mask=np.zeros((b,n),bool)
    z=np.array([r[3] for r in rows],np.float32)
    for i,r in enumerate(rows):k=len(r[1]);ids[i,:k]=r[1];pi[i,:k]=r[2];mask[i,:k]=True
    return [torch.from_numpy(a).to('mps') for a in (x,ids,pi,mask,z)]
def loss_for(model,data):
    x,ids,pi,mask,z=data;logits,v=model(x);b=logits.shape[0]
    gathered=logits.gather(1,ids.clamp_min(0).reshape(b,-1)).reshape(ids.shape)
    action=(gathered*(ids>=0)).sum(-1).masked_fill(~mask,-1e9)
    policy=-(pi*action.log_softmax(-1)).sum(-1).mean();value=(v-z).square().mean()
    return policy+value,policy,value

def train(model,samples,batch,seconds,seed):
    rng=np.random.default_rng(seed);model.train();opt=torch.optim.AdamW(model.parameters(),lr=0.001,weight_decay=1e-4)
    fixed=collate(samples,rng.integers(len(samples),size=batch))
    with torch.no_grad():before=float(loss_for(model,fixed)[0].cpu())
    # Warm optimizer and kernels; separately excluded from timed throughput.
    for _ in range(3):opt.zero_grad(set_to_none=True);loss_for(model,fixed)[0].backward();opt.step()
    sync();start=time.perf_counter();steps=0;losses=[];peak_alloc=0;peak_driver=0
    while time.perf_counter()-start<seconds:
        data=collate(samples,rng.integers(len(samples),size=batch));opt.zero_grad(set_to_none=True)
        loss,p,v=loss_for(model,data)
        peak_alloc=max(peak_alloc,torch.mps.current_allocated_memory());peak_driver=max(peak_driver,torch.mps.driver_allocated_memory())
        loss.backward();opt.step();sync();steps+=1
        if steps%10==0:losses.append(float(loss.detach().cpu()))
    elapsed=time.perf_counter()-start
    with torch.no_grad():after=float(loss_for(model,fixed)[0].cpu())
    assert np.isfinite(after) and all(np.isfinite(losses))
    return {'seconds':elapsed,'steps':steps,'batch':batch,'samples_per_second':steps*batch/elapsed,'forward_peak_allocated_bytes':peak_alloc,'forward_peak_driver_bytes':peak_driver,'before_fixed_batch_loss':before,'after_fixed_batch_loss':after,'losses':losses,'gpu_allocated_bytes':torch.mps.current_allocated_memory(),'gpu_driver_bytes':torch.mps.driver_allocated_memory(),'rss_peak_bytes':rss()}

def main():
    p=argparse.ArgumentParser();p.add_argument('--blocks',type=int,default=4);p.add_argument('--channels',type=int,default=64);p.add_argument('--batch',type=int,default=64);p.add_argument('--sims',type=int,default=128);p.add_argument('--seconds',type=int,default=120);p.add_argument('--train-seconds',type=int,default=30);p.add_argument('--train-batch',type=int,default=256);p.add_argument('--workers',type=int,default=1);p.add_argument('--tag',default='small');p.add_argument('--second-seconds',type=int,default=60);a=p.parse_args()
    torch.set_num_threads(4);torch.manual_seed(20261031);assert torch.backends.mps.is_available()
    checked=lib.az_validate(5000);assert checked==5000,checked
    model=Net(a.blocks,a.channels).to('mps');model.eval()
    x=torch.zeros((a.batch,8,10,10),device='mps')
    with torch.inference_mode():
        for _ in range(8):model(x)
    sync();start=time.perf_counter();runs=0
    with torch.inference_mode():
        while time.perf_counter()-start<5:model(x);sync();runs+=1
    infer=runs*a.batch/(time.perf_counter()-start)
    report={'config':vars(a),'python':platform.python_version(),'torch':torch.__version__,'device':'mps','parameters':sum(x.numel() for x in model.parameters()),'rule_positions_checked':checked,'pure_gpu_inference_positions_per_second':infer,'source_hashes':json.loads((OUT/'source-hashes.json').read_text()),'benchmark_hashes':{n:hashlib.sha256((Path(__file__).parent/n).read_bytes()).hexdigest() for n in ['benchmark.py','Bridge.swift','build.py']},'started_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')}
    emit(report)
    samples,report['selfplay_initial']=play(model,a.batch,a.sims,a.seconds,1337,a.workers)
    emit({'selfplay_initial':report['selfplay_initial']})
    if not samples:raise RuntimeError('No terminal games: do not train on artificial outcomes')
    # Serialize the actual variable-length data, without unsafe pickle or dense float policies.
    offsets=np.cumsum([0]+[len(s[1]) for s in samples]);path=OUT/(a.tag+'-replay.npz')
    t=time.perf_counter();np.savez_compressed(path,x=np.stack([s[0] for s in samples]),ids=np.concatenate([s[1] for s in samples]).astype(np.int16),pi=np.concatenate([s[2] for s in samples]),z=np.array([s[3] for s in samples],np.float32),offsets=offsets)
    report['replay']={'positions':len(samples),'bytes':path.stat().st_size,'write_seconds':time.perf_counter()-t,'bytes_per_position':path.stat().st_size/len(samples)}
    report['training']=train(model,samples,a.train_batch,a.train_seconds,123)
    emit({'training':report['training']})
    checkpoint=OUT/(a.tag+'-checkpoint.pt');torch.save(model.state_dict(),checkpoint)
    restored=Net(a.blocks,a.channels).to('mps');restored.load_state_dict(torch.load(checkpoint,weights_only=True,map_location='mps'));restored.eval();model.eval()
    with torch.inference_mode():torch.testing.assert_close(model(x)[0],restored(x)[0],rtol=0,atol=0)
    report['checkpoint']={'bytes':checkpoint.stat().st_size,'sha256':hashlib.sha256(checkpoint.read_bytes()).hexdigest(),'reload_outputs_equal':True}
    if a.second_seconds:_,report['selfplay_updated']=play(restored,a.batch,a.sims,a.second_seconds,7331,a.workers)
    report['finished_at']=time.strftime('%Y-%m-%dT%H:%M:%S%z')
    dest=ROOT/'Benchmarks/alphazero-capacity'/('result-'+a.tag+'.json');dest.write_text(json.dumps(report,indent=2)+'\n');emit({'result':str(dest)})
if __name__=='__main__':main()
