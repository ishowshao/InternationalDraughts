"""Check whether selected training actually reduces the measured symmetry gap."""
from diagnostics import *
torch.set_num_threads(4)
latest=json.loads((RUN/'latest.json').read_text());data=torch.load(RUN/'checkpoints'/latest['folder']/'state.pt',weights_only=True,map_location='cpu');rows=replay_rows(data['replay'])
rng=np.random.default_rng(2026110104);indices=rng.choice(len(rows),4096,replace=False);results={}
for name,path in [('anchor',RUN/'models/30000.pt'),('control_3e4',OUT/'screen/control_3e4.pt'),('symmetric_3e4',OUT/'screen/symmetric_3e4.pt')]:
    model=load_model(path);metrics=[]
    for start in range(0,len(indices),256):
        batch=batch_data([rows[int(i)] for i in indices[start:start+256]])
        a,v,q=evaluate(model,batch);b,rv,rq=evaluate(model,rotate_batch(batch))
        metrics.append({'value_mse':a['value_mse'],'rotated_value_mse':b['value_mse'],'symmetry_value_mae':float(np.abs(v-rv).mean()),'symmetry_policy_l1':float(np.abs(q-rq).sum(1).mean())})
    results[name]={k:float(np.mean([m[k] for m in metrics])) for k in metrics[0]};results[name]['model_hash']=model_hash(model)
    print(json.dumps({name:results[name]}),flush=True)
atomic_json(OUT/'post-screen-diagnostics.json',results)
