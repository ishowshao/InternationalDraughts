"""Equal-budget offline fine-tuning screen. This is not a self-play learning claim."""
from diagnostics import *
import argparse,time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'continuation'))
from search import activate,install_control,SearchModel
from report import matchup
def train(model,opt,rows,seed,lr,augment,steps=1024):
    rng=np.random.default_rng(seed);torch.manual_seed(seed)
    for group in opt.param_groups:group['lr']=lr
    model.train();losses=[];start=time.monotonic()
    for step in range(steps):
        data=batch_data([rows[int(i)] for i in rng.integers(len(rows),size=256)])
        if augment:
            rotated=rotate_batch(data);mask=torch.from_numpy(rng.random(256)<.5).to('mps')
            data=[torch.where(mask.reshape((256,)+(1,)*(x.ndim-1)),y,x) for x,y in zip(data,rotated)]
        total,policy,value=loss_for(model,data);assert torch.isfinite(total).item()
        opt.zero_grad(set_to_none=True);total.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),5.,error_if_nonfinite=True);opt.step()
        losses.append([float(v.detach().cpu()) for v in [total,policy,value]])
        if (step+1)%256==0:print(json.dumps({'kind':'train_screen','augment':augment,'lr':lr,'step':step+1,'loss':np.mean(losses[-256:],axis=0).tolist()}),flush=True)
    model.eval();return {'seconds':time.monotonic()-start,'steps':steps,'last256_mean':np.mean(losses[-256:],axis=0).tolist()}
def main():
    p=argparse.ArgumentParser();p.add_argument('--train-only',action='store_true');a=p.parse_args()
    torch.set_num_threads(4);activate();install_control()
    latest=json.loads((RUN/'latest.json').read_text());source=RUN/'checkpoints'/latest['folder']/'state.pt'
    assert hashlib.sha256(source.read_bytes()).hexdigest()==latest['sha256']
    data=torch.load(source,weights_only=True,map_location='cpu');rows=replay_rows(data['replay'])
    folder=OUT/'screen';folder.mkdir(exist_ok=True)
    manifest={'source_sha256':latest['sha256'],'steps':1024,'batch':256,'seed':2026110105,'variants':{'control_1e3':[.001,False],'control_3e4':[.0003,False],'symmetric_1e3':[.001,True],'symmetric_3e4':[.0003,True]},'scope':'offline screen on already-seen replay, no generalization claim from loss','sources':{f:hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in [__file__,str(Path(__file__).with_name('diagnostics.py'))]}}
    if (folder/'manifest.json').exists():assert json.loads((folder/'manifest.json').read_text())==manifest
    else:atomic_json(folder/'manifest.json',manifest)
    for name,(lr,aug) in manifest['variants'].items():
        if (folder/f'{name}.pt').exists():continue
        model=new_model();model.load_state_dict(data['model']);opt=torch.optim.AdamW(model.parameters(),lr=lr,weight_decay=1e-4);opt.load_state_dict(data['optimizer'])
        stats=train(model,opt,rows,manifest['seed'],lr,aug,manifest['steps'])
        stats['model_hash']=model_hash(model);atomic_json(folder/f'{name}-training.json',stats)
        tmp=folder/f'{name}.tmp';torch.save({'model':model.state_dict(),'optimizer':opt.state_dict()},tmp);os.replace(tmp,folder/f'{name}-resume.pt')
        tmp=folder/f'{name}.tmp';torch.save(model.state_dict(),tmp);os.replace(tmp,folder/f'{name}.pt')
    if a.train_only:return
    # New opening/puzzle seed predeclared above; not the former experiment's exam.
    suite=make_suite(32,96,2026110106);atomic_json(folder/'development-suite.json',suite)
    anchor=load_model(RUN/'models/30000.pt');summary={}
    for name in ['anchor',*manifest['variants']]:
        model=anchor if name=='anchor' else load_model(folder/f'{name}.pt')
        path=folder/f'{name}-exam.json'
        if path.exists():summary[name]=json.loads(path.read_text());continue
        print(json.dumps({'kind':'evaluating_screen','variant':name}),flush=True)
        result={'model_hash':model_hash(model),'tactics':tactics(SearchModel(model),suite['tactics'],128)}
        if name!='anchor':
            arena=arena_batch(SearchModel(model),SearchModel(anchor),suite['openings'],128,0);result['arena']=arena;result['score']=matchup(arena['games'])
        atomic_json(path,result);summary[name]=result
        print(json.dumps({'variant':name,'tactics_correct':sum(r['correct'] for r in result['tactics']),'score':{k:v for k,v in result.get('score',{}).items() if k not in ['pair_lower','pair_upper']}}),flush=True)
    atomic_json(folder/'summary.json',summary)
if __name__=='__main__':main()
