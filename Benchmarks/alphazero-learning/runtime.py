"""Shared native search, packed replay, deterministic arenas. No teacher in self-play."""
import os,sys,json,time,hashlib,ctypes as C
from pathlib import Path
import numpy as np
from collections import OrderedDict
ROOT=Path(__file__).resolve().parents[2]
os.environ['DRAUGHTS_AZ_BUILD']=str(ROOT/'build/alphazero-learning')
sys.path.insert(0,str(ROOT/'Benchmarks/alphazero-capacity'))
from benchmark import Net,lib,fp,ip,loss_for,torch
UP=C.POINTER(C.c_uint64)
def up(x):return x.ctypes.data_as(UP)
lib.az_enabled.argtypes=[C.POINTER(C.c_int32)]
lib.az_boards.argtypes=[UP];lib.az_load_boards.argtypes=[UP]
lib.az_apply_prefix.argtypes=[C.POINTER(C.c_int32)]
lib.az_baseline.argtypes=[C.c_int32,C.POINTER(C.c_int32)]
lib.az_proof.argtypes=[UP,C.c_int32,C.POINTER(C.c_int32)];lib.az_proof.restype=C.c_int32
lib.az_make_puzzles.argtypes=[C.c_uint64,C.c_int32,C.c_int32,UP,C.POINTER(C.c_int32)];lib.az_make_puzzles.restype=C.c_int32

def atomic_json(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.tmp')
    with tmp.open('w') as f:json.dump(data,f,indent=2,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)
def digest(data):return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def model_hash(model):
    h=hashlib.sha256()
    for k,v in sorted(model.state_dict().items()):h.update(k.encode());h.update(v.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()
def new_model():return Net(4,64).to('mps')
def load_model(path):
    model=new_model();model.load_state_dict(torch.load(path,map_location='cpu',weights_only=True));model.eval();return model

class EvaluationCache:
    """Bounded, per-search-session cache of full-input network outputs only.

    Never merges tree nodes/history. Tensor versions invalidate cached outputs
    after optimizer steps, checkpoint loads, or explicit parameter/buffer edits.
    """
    def __init__(self,capacity,max_batch=4):
        self.capacity=capacity;self.max_batch=max_batch;self.entries=OrderedDict();self.versions={}
        self.stats={'requested':0,'evaluated':0,'hits':0,'batch_duplicates':0,'invalidations':0,'batch_bypass_rows':0}
    def prepare(self,model):
        owner=getattr(model,'cache_model',model)
        if not self.capacity or not isinstance(owner,torch.nn.Module):return None
        version=tuple((id(t),t._version) for t in list(owner.parameters())+list(owner.buffers()))
        if owner in self.versions and self.versions[owner]!=version:
            for k in list(self.entries):
                if k[0] is owner:del self.entries[k]
            self.stats['invalidations']+=1
        self.versions[owner]=version
        return owner
    def evaluate(self,model,owner,x):
        self.stats['requested']+=len(x)
        # On local MPS, large batches amortize inference well; Python cache
        # lookup/copy/scatter costs more than the saved compute. Keep caching
        # for small batches (including the tail of a selfplay wave).
        bypass=owner is not None and self.max_batch is not None and len(x)>self.max_batch
        if owner is None or bypass:
            if bypass:self.stats['batch_bypass_rows']+=len(x)
            with torch.inference_mode():p,v=model(torch.from_numpy(x).to('mps'))
            self.stats['evaluated']+=len(x)
            return p.cpu().numpy(),v.cpu().numpy()
        outputs=[None]*len(x);missing=OrderedDict()
        for i,row in enumerate(x):
            key=(owner,row.tobytes()) # All eight planes, including draw/repetition context.
            if key in self.entries:
                outputs[i]=self.entries[key];self.entries.move_to_end(key);self.stats['hits']+=1
            elif key in missing:
                missing[key].append(i);self.stats['batch_duplicates']+=1
            else:missing[key]=[i]
        if missing:
            indices=[positions[0] for positions in missing.values()]
            with torch.inference_mode():p,v=model(torch.from_numpy(x[indices]).to('mps'))
            p=p.cpu().numpy();v=v.cpu().numpy();self.stats['evaluated']+=len(indices)
            for j,(key,positions) in enumerate(missing.items()):
                value=(p[j].copy(),float(v[j]));self.entries[key]=value
                for i in positions:outputs[i]=value
                while len(self.entries)>self.capacity:self.entries.popitem(last=False)
        return np.stack([o[0] for o in outputs]),np.asarray([o[1] for o in outputs],np.float32)

class Boards:
    def __init__(self,n,*,skip_forced=True,cache_capacity=4096,cache_max_batch=4):
        if cache_capacity<0:raise ValueError('Negative cache capacity')
        if cache_max_batch is not None and cache_max_batch<1:raise ValueError('Invalid cache batch limit')
        self.n=n;lib.az_init(n)
        self.enabled=np.ones(n,bool);self.skip_forced=skip_forced
        self.evaluation_cache=EvaluationCache(cache_capacity,cache_max_batch)
        self.search_stats={'forced_roots_skipped':0,'forced_iterations_skipped':0}
        self.x=np.zeros((n,8,10,10),np.float32);self.active=np.zeros(n,np.int32)
        self.ids=np.full((n,256,21),-1,np.int32);self.pi=np.zeros((n,256),np.float32);self.meta=np.zeros((n,4),np.int32)
    def roots(self):
        self.ids.fill(-1);self.pi.fill(0);lib.az_roots(fp(self.x),ip(self.ids),fp(self.pi),ip(self.meta));return self.meta
    def enable(self,mask):
        self.enabled=np.asarray(mask,bool).copy();lib.az_enabled(ip(self.enabled.astype(np.int32)))
    def search(self,groups,sims,rng=None):
        # Each group owns the WHOLE search for its real move, including opponent leaf turns.
        if sims<2:raise ValueError('Search needs at least two iterations')
        owners=[]
        for model,_ in groups:
            model.eval();owners.append(self.evaluation_cache.prepare(model))
        self.roots();original_enabled=self.enabled.copy()
        covered=np.zeros(self.n,bool)
        for _,mask in groups:covered|=mask
        forced=original_enabled & covered & (self.meta[:,0]==1) & (self.meta[:,3]==2) & self.skip_forced
        self.search_stats['forced_roots_skipped']+=int(forced.sum())
        self.search_stats['forced_iterations_skipped']+=int(forced.sum())*sims
        # Consume the same noise RNG draws even if every active root is forced.
        noise=rng.gamma(1.1,1,size=(self.n,256)).astype(np.float32) if rng is not None else None
        logits=np.zeros((self.n,2550),np.float32);values=np.zeros(self.n,np.float32)
        self.enable(original_enabled & ~forced)
        try:
            if self.enabled.any():
                for j in range(sims):
                    lib.az_select(fp(self.x),ip(self.active),1)
                    for (model,mask),owner in zip(groups,owners):
                        idx=np.flatnonzero(mask & (self.active!=0))
                        if len(idx):
                            p,v=self.evaluation_cache.evaluate(model,owner,self.x[idx]);logits[idx]=p;values[idx]=v
                    lib.az_expand(fp(logits),fp(values),1)
                    if j==0 and noise is not None:lib.az_noise(fp(noise))
        finally:self.enable(original_enabled)
        self.roots()
        # Compatibility target mass, NOT performed visits. Normalization gives
        # the exact sole-action policy; final game outcomes still supervise value.
        self.pi[forced,0]=sims-1
    def step(self,choices):
        result=np.zeros((self.n,3),np.int32);lib.az_step(ip(np.asarray(choices,np.int32)),ip(result));return result
    def prefixes(self,prefixes):
        for ply in range(max(map(len,prefixes),default=0)):
            a=np.array([x[ply] if ply<len(x) else -1 for x in prefixes],np.int32);lib.az_apply_prefix(ip(a))
        self.roots()

def pack_row(x,ids,pi,z):
    return (np.packbits(x[:4].astype(np.uint8).reshape(-1)),x[4:,0,0].copy(),ids.astype(np.int16),pi.astype(np.float32),float(z))
def batch_data(rows):
    n=len(rows);m=max(len(r[2]) for r in rows)
    x=np.zeros((n,8,10,10),np.float32);x[:,:4]=np.unpackbits(np.stack([r[0] for r in rows]),axis=1,count=400).reshape(n,4,10,10)
    x[:,4:]=np.stack([r[1] for r in rows])[:,:,None,None]
    ids=np.full((n,m,21),-1,np.int64);pi=np.zeros((n,m),np.float32);mask=np.zeros((n,m),bool)
    for i,r in enumerate(rows):k=len(r[2]);ids[i,:k]=r[2];pi[i,:k]=r[3];mask[i,:k]=True
    z=np.array([r[4] for r in rows],np.float32)
    return [torch.from_numpy(a).to('mps') for a in (x,ids,pi,mask,z)]
def replay_tensors(rows):
    if not rows:return {}
    return {k:torch.from_numpy(v) for k,v in {
        'board':np.stack([r[0] for r in rows]),'context':np.stack([r[1] for r in rows]),
        'ids':np.concatenate([r[2] for r in rows]),'pi':np.concatenate([r[3] for r in rows]),
        'offsets':np.cumsum([0]+[len(r[2]) for r in rows]),'z':np.array([r[4] for r in rows],np.float32)}.items()}
def replay_rows(packed):
    if not packed:return []
    d={k:v.numpy() for k,v in packed.items()};o=d['offsets']
    return [(d['board'][i],d['context'][i],d['ids'][o[i]:o[i+1]],d['pi'][o[i]:o[i+1]],float(d['z'][i])) for i in range(len(o)-1)]

def selfplay(model,n,sims,rng,progress):
    b=Boards(n);live=np.ones(n,bool);hist=[[] for _ in range(n)];moves=[[] for _ in range(n)]
    records=[];samples=[];truncated=0;start=time.monotonic();last=start;attempts=0
    while live.any():
        b.enable(live);b.search([(model,live)],sims,rng)
        choices=np.full(n,-1,np.int32)
        for i in np.flatnonzero(live):
            count,turn,ply,status=b.meta[i];assert status==2
            p=b.pi[i,:count].copy();assert p.sum()==sims-1;p/=p.sum()
            hist[i].append(pack_row(b.x[i],b.ids[i,:count],p,turn))
            choices[i]=rng.choice(count,p=p) if ply<30 else np.argmax(p);moves[i].append(int(choices[i]))
        result=b.step(choices)
        for i in np.flatnonzero(live):
            outcome,turn,ply=map(int,result[i])
            if outcome!=2:
                samples.extend((a,c,ids,p,float(outcome if side==turn else -outcome)) for a,c,ids,p,side in hist[i])
                records.append({'moves':moves[i],'plies':ply,'outcome_side_to_move':outcome,'terminal_turn':turn,'trajectory_sha256':digest(moves[i])})
                live[i]=False;hist[i]=[];moves[i]=[];attempts+=1
            elif ply>=240:
                truncated+=1;attempts+=1;hist[i]=[];moves[i]=[]
                if truncated>max(20,n):raise RuntimeError('Too many truncated games; inspect draw/learning behavior')
        now=time.monotonic()
        if now-last>=30:progress({'wave_finished':len(records),'wave_target':n,'wave_seconds':now-start,'truncated':truncated});last=now
    assert len(records)==n
    return samples,records,{'seconds':time.monotonic()-start,'truncated':truncated,'draws':sum(g['outcome_side_to_move']==0 for g in records),'positions':len(samples)}

def make_suite(pairs,puzzles,seed):
    rng=np.random.default_rng(seed);openings=[]
    for i in range(pairs):
        b=Boards(1);path=[]
        for _ in range([6,8,10,12][i%4]):
            b.roots();k=int(rng.integers(int(b.meta[0,0])));lib.az_apply_prefix(ip(np.array([k],np.int32)));path.append(k)
        openings.append(path)
    cases=[]
    for depth in [3,5]:
        count=puzzles//2;boards=np.zeros((count,4),np.uint64);flags=np.zeros((count,256),np.int32)
        found=lib.az_make_puzzles(seed+depth,count,depth,up(boards),ip(flags))
        if found!=count:raise RuntimeError(f'Only generated {found}/{count} certified tactical puzzles at depth {depth}')
        for board,win in zip(boards,flags):
            check=np.zeros(256,np.int32);n=lib.az_proof(up(board),depth,ip(check));assert n>1 and np.array_equal(check,win)
            cases.append({'board':[int(x) for x in board],'depth':depth,'winning_indices':np.flatnonzero(win).tolist(),'legal_count':n})
    return {'seed':seed,'openings':openings,'tactics':cases,'tactical_goal':'find a move forcing a terminal win within 3 or 5 plies; shallower wins excluded'}

def arena_batch(candidate,opponent,openings,sims,pair_start):
    prefixes=[p for p in openings for _ in range(2)];b=Boards(len(prefixes));b.prefixes(prefixes)
    colors=np.tile(np.array([0,1]),len(openings));live=np.ones(b.n,bool);traces=[[] for _ in prefixes];results=[None]*b.n;start=time.monotonic()
    while live.any():
        b.roots();own=live & (b.meta[:,1]==colors);other=live & ~own
        choices=np.full(b.n,-1,np.int32)
        if isinstance(opponent,int):
            b.enable(other);lib.az_baseline(opponent,ip(choices));b.enable(own)
            if own.any():b.search([(candidate,own)],sims)
        else:
            b.enable(live);b.search([(candidate,own),(opponent,other)],sims)
        for i in np.flatnonzero(own if isinstance(opponent,int) else live):choices[i]=int(np.argmax(b.pi[i,:b.meta[i,0]]))
        b.enable(live)
        for i in np.flatnonzero(live):traces[i].append(int(choices[i]))
        end=b.step(choices)
        for i in np.flatnonzero(live):
            outcome,turn,ply=map(int,end[i])
            if outcome!=2 or ply>=240:
                score=None if outcome==2 else (0.5 if outcome==0 else (1.0 if (outcome==1)==(turn==colors[i]) else 0.0))
                results[i]={'pair':int(pair_start+i//2),'candidate_color':int(colors[i]),'score':score,'reason':'ply_limit_unresolved' if outcome==2 else ('draw_rule' if outcome==0 else 'no_legal_move'),'plies':ply,'prefix':prefixes[i],'moves':traces[i]}
                live[i]=False
    return {'games':results,'seconds':time.monotonic()-start}

def tactics(model,cases,sims):
    b=Boards(len(cases));boards=np.array([c['board'] for c in cases],np.uint64);lib.az_load_boards(up(boards));live=np.ones(len(cases),bool)
    b.search([(model,live)],sims)
    results=[]
    for i,c in enumerate(cases):
        choice=int(np.argmax(b.pi[i,:b.meta[i,0]]));assert int(b.meta[i,0])==c['legal_count']
        results.append({'index':i,'depth':c['depth'],'chosen':choice,'correct':choice in c['winning_indices'],'visits':b.pi[i,:b.meta[i,0]].astype(int).tolist()})
    return results
