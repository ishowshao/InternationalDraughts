"""Final cross-arm comparability audit, separate from per-game replay audits."""
import hashlib,json
from pathlib import Path
import torch

ROOT=Path(__file__).resolve().parents[3]
RUN=ROOT/'Benchmarks/alphazero-learning/runs/plateau-study/search-study'

def read(path):return json.loads(path.read_text())
def digest(data):return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def audit():
    pipeline=read(RUN/'manifest.json');plan=pipeline['plan']
    if not all((RUN/role/'manifest.json').exists() for role in plan['arms']):
        return {'audit':'pending','reason':'Both arms have not started'}
    arms={role:read(RUN/role/'manifest.json') for role in plan['arms']}
    a,b=arms['candidate'],arms['control']
    assert a['config'].keys()==b['config'].keys()
    assert a['source_checkpoint']==b['source_checkpoint']==pipeline['parent']
    assert a['source_run']==b['source_run']
    assert a['sources']==b['sources'],'Training sources differ between arms'
    differences={k for k in a['config'] if a['config'][k]!=b['config'][k]}
    assert differences=={'simulations','requested_simulations'},differences
    for role,m in arms.items():
        assert digest({k:v for k,v in m.items() if k!='manifest_hash'})==m['manifest_hash']
        assert m['config']['simulations']==m['config']['requested_simulations']==plan['arms'][role]
        assert not m['config']['smoke']
        assert m['config']['additional_games']==plan['additional_games_each']==2000
        for path,sha in m['sources'].items():
            assert hashlib.sha256((RUN/role/'source'/path).read_bytes()).hexdigest()==sha
            if path in pipeline['sources']:assert pipeline['sources'][path]==sha
    start=ROOT/'Benchmarks/alphazero-learning/runs/plateau-study/candidate/models/32000.pt'
    original=torch.load(start,weights_only=True,map_location='cpu')
    for role in arms:
        inherited=torch.load(RUN/role/'models/32000.pt',weights_only=True,map_location='cpu')
        assert inherited.keys()==original.keys()
        assert all(torch.equal(original[k],inherited[k]) for k in original)
    result={'comparability':'PASS','allowed_config_differences':sorted(differences),
            'initial_networks':'bit-identical to common parent','shared_parent':pipeline['parent'],
            'audit':'pending','reason':'Training or evaluation incomplete'}
    if not all(read(RUN/role/'latest.json')['games']==34000 for role in arms):return result
    for role in arms:
        lines=(RUN/f'{role}-audit.log').read_text().strip().splitlines()
        last=json.loads(lines[-1]);assert last['audit']=='PASS' and last['new_games_replayed']==2000
    summary=read(RUN/'summary.json') if (RUN/'summary.json').exists() else {}
    if not summary.get('complete'):return result
    assert summary['provenance']['manifest_hash']==digest(pipeline)
    assert summary['provenance']['suite_hash']==digest(read(RUN/'suite.json'))
    for name,path in {'candidate':RUN/'candidate/models/34000.pt',
                      'inherited-32000':start,
                      'matched-128-control-34000':RUN/'control/models/34000.pt'}.items():
        assert hashlib.sha256(path.read_bytes()).hexdigest()==summary['provenance']['models'][name]
    assert set(summary['opponents'])==set(plan['evaluation']['primary_opponents'])
    assert all(r['games']==1024 for r in summary['opponents'].values())
    assert summary['replay_audit']=='PASS: all 2048 games'
    passed=all(r['ci95'][0]>.5 and r['score_bounds'][0]>=.55 for r in summary['opponents'].values())
    assert summary['criterion_met']==passed
    result.update(audit='PASS',reason='Comparable training and fixed evaluation completed',criterion_met=passed)
    return result

if __name__=='__main__':print(json.dumps(audit(),indent=2))
