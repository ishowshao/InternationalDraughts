"""Read-only compact report for the frozen search-budget experiment.

Status files report last committed state, not whether a process is alive.
Wall-clock efficiency and equal-inference playing strength are separate outputs.
"""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
RUN=ROOT/'Benchmarks/alphazero-learning/runs/plateau-study/search-study'

def read(path):
    return json.loads(path.read_text()) if path.exists() else None

def report():
    manifest=read(RUN/'manifest.json')
    if manifest is None:return {'started':False}
    plan=manifest['plan']
    result={'last_pipeline_status':read(RUN/'status.json'),
            'process_liveness':'not inferred from files',
            'arms':{},'strength_conclusion':'pending'}
    for role,simulations in plan['arms'].items():
        run=RUN/role;latest=read(run/'latest.json')
        if latest is None:
            result['arms'][role]={'started':False};continue
        rounds=[read(p) for p in sorted((run/'selfplay').glob('round-*.json'))]
        rounds=[r for r in rounds if r['round']<=latest['round']]
        games=latest['games']-32000
        seconds=sum(r['selfplay']['seconds']+r['training']['seconds'] for r in rounds)
        stats={'committed_games':latest['games'],'new_games':games,'search_simulations':simulations,
               'target_new_games':plan['additional_games_each'],
               'measured_selfplay_training_seconds':seconds,
               'new_positions':sum(sum(g['plies'] for g in r['records']) for r in rounds),
               'updates':sum(r['training']['steps'] for r in rounds),
               'last_status':read(run/'status.json'),'health':read(run/'health.json')}
        assert sum(len(r['records']) for r in rounds)==games
        if games:
            stats['seconds_per_committed_game']=seconds/games
            stats['remaining_training_hours_estimate']=seconds/games*(plan['additional_games_each']-games)/3600
        result['arms'][role]=stats
    summary=read(RUN/'summary.json')
    if summary:
        result['opponents']={k:{key:value for key,value in v.items() if key not in ['pair_lower','pair_upper']}
                             for k,v in summary['opponents'].items()}
        if summary.get('complete'):
            assert set(summary['opponents'])==set(plan['evaluation']['primary_opponents'])
            expected=plan['evaluation']['fresh_opening_pairs_per_opponent']*2
            assert all(r['games']==expected for r in summary['opponents'].values())
            passed=all(r['ci95'][0]>.5 and r['score_bounds'][0]>=.55 for r in summary['opponents'].values())
            assert passed==summary['criterion_met']
            result['strength_conclusion']='fixed primary criterion passed' if passed else 'fixed primary criterion not met'
            result['replay_audit']=summary['replay_audit']
    return result

if __name__=='__main__':print(json.dumps(report(),ensure_ascii=False,indent=2))
