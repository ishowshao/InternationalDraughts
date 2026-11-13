#!/usr/bin/env python3
"""From-zero self-play training, v2: fixes the value-memorisation plateau of the 10k/30k runs.

Changes against runner.py / continuation/runner.py (search, rules, 128 simulations, network size,
optimiser and exposures per position are deliberately unchanged):
  * replay window 1,000,000 positions (was 100,000, about 780 games sharing one label each);
  * the result label of a position is learned from a quarter of its exposures (see loss());
  * side-to-move canonical network input (model.CanonNet);
  * every new wave is scored BEFORE it is trained on: unseen-data value error next to a
    27-cell material table, so memorisation shows up in metrics.jsonl instead of staying hidden;
  * milestone ladder: each milestone plays the previous one over 128 colour-swapped openings.
Replay is persisted as one file per wave, so checkpoints stay small with the larger window.
"""
import argparse, fcntl, json, math, os, shutil, sys, time, traceback, uuid
from collections import deque
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import runtime as rt
from runtime import (ROOT, Boards, arena_batch, atomic_json, batch_data, digest, ip, model_hash, np,
                     replay_rows, replay_tensors, selfplay, tactics, torch)
import continuation.search as cs
from report import matchup
from model import load_model, new_model
import metrics

OLD = ROOT / 'Benchmarks/alphazero-learning/runs/continuation-30k'
SOURCES = [HERE / n for n in ['runner.py', 'model.py', 'metrics.py']] + [HERE.parent / n for n in ['runtime.py', 'report.py', 'Native.swift', 'continuation/search.py']] + \
          [ROOT / n for n in ['Benchmarks/alphazero-capacity/benchmark.py', 'InternationalDraughts/Engine.swift', 'InternationalDraughts/StrongAI.swift']]


def config(smoke):
    return {'schema': 2, 'profile': 'v2-smoke' if smoke else 'v2-30k',
            'milestones': [4, 8, 12] if smoke else [1000, 5000, 10000, 20000, 30000],
            'wave_games': 4 if smoke else 128, 'simulations': 8 if smoke else 128,
            'replay_positions': 600 if smoke else 1_000_000, 'training_batch': 32 if smoke else 256,
            'exposures_per_new_position': 4., 'value_fraction': .25, 'learning_rate': 1e-3, 'weight_decay': 1e-4,
            'eval_pairs': 2 if smoke else 64, 'ladder_pairs': 4 if smoke else 128, 'eval_batch_pairs': 2 if smoke else 32,
            'seed': 2026111101, 'opening_seed': 2026111102, 'network': [4, 64], 'canonical_input': True, 'solver_search': True}


def sha(path):
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def event(run, kind, **data):
    obj = {'time': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'kind': kind, **data}
    with (run / 'events.jsonl').open('a') as f: f.write(json.dumps(obj, allow_nan=False) + '\n')
    print(json.dumps(obj, ensure_ascii=False), flush=True)
    atomic_json(run / 'status.json', obj)


def atomic_torch(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_suffix('.tmp')
    with tmp.open('wb') as f: torch.save(payload, f); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)


def checkpoint(run, state, model, opt, rng):
    name = f"{state['games']:05d}-{uuid.uuid4().hex[:8]}.pt"; path = run / 'checkpoints' / name
    atomic_torch(path, {'state': state, 'model': model.state_dict(), 'optimizer': opt.state_dict(), 'numpy_rng': rng.bit_generator.state,
                        'torch_rng': torch.get_rng_state(), 'mps_rng': torch.mps.get_rng_state().cpu()})
    previous = json.loads((run / 'latest.json').read_text()) if (run / 'latest.json').exists() else None
    atomic_json(run / 'latest.json', {'file': name, 'sha256': sha(path), 'games': state['games'], 'round': state['round']})
    keep = {name, previous['file'] if previous else name}
    for p in (run / 'checkpoints').iterdir():
        if p.name not in keep: p.unlink()


def restore(run, model, opt, rng, cfg):
    latest = json.loads((run / 'latest.json').read_text()); path = run / 'checkpoints' / latest['file']
    if sha(path) != latest['sha256']: raise RuntimeError('Checkpoint checksum mismatch; not continuing with corrupt data')
    data = torch.load(path, map_location='cpu', weights_only=True)
    model.load_state_dict(data['model']); opt.load_state_dict(data['optimizer']); rng.bit_generator.state = data['numpy_rng']
    torch.set_rng_state(data['torch_rng']); torch.mps.set_rng_state(data['mps_rng'])
    waves = []; total = 0
    for r in range(data['state']['round'], 0, -1):          # newest first until the window is full
        rows = replay_rows(torch.load(run / 'waves' / f'{r:04d}.pt', weights_only=True)); waves.append(rows); total += len(rows)
        if total >= cfg['replay_positions']: break
    return data['state'], [row for rows in reversed(waves) for row in rows]


def loss(model, data, value_rows):
    """Policy cross-entropy on the whole batch; value error on its first `value_rows` rows only.

    All positions of a game share one result label, so the value head memorises games long before
    the policy overfits. Batches are sampled at random, so the first rows are a random subset:
    the policy keeps its exposures while each position's result is seen about a quarter as often.
    """
    x, ids, pi, mask, z = data; logits, v = model(x); n = logits.shape[0]
    move = (logits.gather(1, ids.clamp_min(0).reshape(n, -1)).reshape(ids.shape) * (ids >= 0)).sum(-1).masked_fill(~mask, -1e9)
    policy = -(pi * move.log_softmax(-1)).sum(-1).mean(); value = (v - z)[:value_rows].square().mean()
    return policy + value, policy, value


def train_round(model, opt, replay, new_count, cfg, rng):
    value_rows = max(1, round(cfg['training_batch'] * cfg['value_fraction']))
    rows = list(replay); steps = max(1, math.ceil(new_count * cfg['exposures_per_new_position'] / cfg['training_batch']))
    model.train(); losses = []; start = time.monotonic()
    for _ in range(steps):
        data = batch_data([rows[int(i)] for i in rng.integers(len(rows), size=cfg['training_batch'])])
        total, policy, value = loss(model, data, value_rows)
        if not torch.isfinite(total).item(): raise RuntimeError('Non-finite training loss')
        opt.zero_grad(set_to_none=True); total.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 5., error_if_nonfinite=True); opt.step()
        losses.append([float(v.detach().cpu()) for v in (total, policy, value)])
    model.eval()
    return {'seconds': time.monotonic() - start, 'steps': steps, 'loss_mean': np.mean(losses, axis=0).tolist()}


def make_suite(cfg, smoke):
    """First openings and the tactics are the 30k run's, so old and new numbers share one exam."""
    old = json.loads((OLD / 'suite.json').read_text()); openings = [list(o) for o in old['openings'][:cfg['eval_pairs']]]
    seen = {tuple(o) for o in openings}; rng = np.random.default_rng(cfg['opening_seed'])
    while len(openings) < cfg['ladder_pairs']:
        b = Boards(1); path = []
        for _ in range([6, 8, 10, 12][len(openings) % 4]):
            b.roots(); k = int(rng.integers(int(b.meta[0, 0]))); rt.lib.az_apply_prefix(ip(np.array([k], np.int32))); path.append(k)
        if tuple(path) not in seen: seen.add(tuple(path)); openings.append(path)
    return {'openings': openings, 'tactics': old['tactics'][:4] if smoke else old['tactics']}


def evaluate(run, games, model, cfg, suite, manifest_hash):
    folder = run / 'evaluations' / str(games); candidate = cs.SearchModel(model); candidate_hash = model_hash(model)
    done = [m for m in cfg['milestones'] if m < games]
    opponents = {'material-4': (4, cfg['eval_pairs']), 'app-easy': (-2, cfg['eval_pairs'])}
    if (OLD / 'models/30000.pt').exists() and not cfg['profile'].endswith('smoke'): opponents['old-30000'] = (OLD / 'models/30000.pt', cfg['eval_pairs'])
    opponents[f'checkpoint-{done[-1]}' if done else 'initial'] = (run / 'models' / f'{done[-1] if done else 0:05d}.pt', cfg['ladder_pairs'] if done else cfg['eval_pairs'])
    if games == cfg['milestones'][-1] and len(done) >= 2:       # the 30k-vs-10k rung asked for explicitly
        opponents[f'checkpoint-{done[-2]}'] = (run / 'models' / f'{done[-2]:05d}.pt', cfg['ladder_pairs'])
    summary = {'games_trained': games, 'candidate_hash': candidate_hash, 'opponents': {}}
    for name, (op, pairs) in opponents.items():
        if isinstance(op, Path):
            net = rt.load_model(op) if name.startswith('old-') else load_model(op)
            opponent = cs.SearchModel(net); opponent_hash = model_hash(net)
        else:
            opponent = op; opponent_hash = name
        records = []
        for start in range(0, pairs, cfg['eval_batch_pairs']):
            path = folder / name / f'batch-{start:04d}.json'
            key = {'candidate_hash': candidate_hash, 'opponent_hash': opponent_hash, 'manifest_hash': manifest_hash, 'pair_start': start}
            if path.exists():
                batch = json.loads(path.read_text()); assert all(batch[k] == v for k, v in key.items()), f'provenance mismatch {path}'
            else:
                event(run, 'evaluating', games=games, opponent=name, pairs_finished=start, pairs_total=pairs)
                batch = {**key, **arena_batch(candidate, opponent, suite['openings'][start:start + cfg['eval_batch_pairs']], cfg['simulations'], start)}
                atomic_json(path, batch)
            records += batch['games']
        summary['opponents'][name] = matchup(records)
    summary['tactics'] = tactics(candidate, suite['tactics'], cfg['simulations'])
    atomic_json(folder / 'summary.json', summary)
    event(run, 'evaluation_complete', games=games, scores={k: [v['wins'], v['draws'], v['losses'], v['unresolved']] for k, v in summary['opponents'].items()})


def report(run):
    stages = {int(p.parent.name): json.loads(p.read_text()) for p in (run / 'evaluations').glob('*/summary.json')}
    lines = ['# AlphaZero v2：大回放窗口 + 行棋方规范化输入', '',
             '得分率按已结束对局计；区间为按开局对计算的保守 95% 区间（未决分别按负/胜计入两端）。', '',
             '| 盘数 | 对手 | 胜/和/负/未决 | 得分率 | 保守95%区间 |', '|---|---|---|---|---|']
    for games in sorted(stages):
        for name, r in stages[games]['opponents'].items():
            score = '—' if r['resolved_score'] is None else f"{r['resolved_score']:.1%}"
            lines.append(f"| {games} | {name} | {r['wins']}/{r['draws']}/{r['losses']}/{r['unresolved']} | {score} | {r['ci95'][0]:.1%}–{r['ci95'][1]:.1%} |")
    lines += ['', '| 盘数 | 战术题（严格限定步数） |', '|---|---|']
    lines += [f"| {g} | {sum(t['correct'] for t in stages[g]['tactics'])}/{len(stages[g]['tactics'])} |" for g in sorted(stages)]
    if (run / 'metrics.jsonl').exists():
        rows = [json.loads(l) for l in (run / 'metrics.jsonl').read_text().splitlines()]
        lines += ['', '## 未见过对局上的拟合（每波训练前打分）', '', '| 截至盘数 | 网络价值误差 | 子力查表误差 | 窗口内价值误差 | 策略 KL | 和棋率 | 平均步数 |', '|---|---|---|---|---|---|---|']
        for end in sorted(stages) or [rows[-1]['games']]:
            part = [r for r in rows if end - 1000 < r['games'] <= end and r.get('table_mse') is not None]
            if part:
                mean = lambda k: float(np.mean([r[k] for r in part]))
                lines.append(f"| {end} | {mean('value_mse'):.3f} | {mean('table_mse'):.3f} | {mean('window_value_mse'):.3f} | {mean('policy_kl'):.3f} | {mean('draw_fraction'):.1%} | {mean('mean_plies'):.0f} |")
        lines += ['', '每行为该里程碑前最近 1,000 盘的平均。网络误差低于查表误差，才说明价值头学到了子力以外的东西；窗口内误差远低于未见过误差即为记忆化。']
    (run / 'report.md').write_text('\n'.join(lines) + '\n')


def main():
    p = argparse.ArgumentParser(); p.add_argument('--run-dir', required=True); p.add_argument('--smoke', action='store_true')
    p.add_argument('--stop-after', type=int); p.add_argument('--report-only', action='store_true'); a = p.parse_args()
    run = Path(a.run_dir).resolve(); run.mkdir(parents=True, exist_ok=True)
    if a.report_only: report(run); return
    lock = (ROOT / 'build/alphazero-learning/worker.lock').open('a+')
    try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError: raise SystemExit('Another training process holds worker.lock')
    if not (cs.BUILD / 'rules.dylib').exists(): cs.build()
    cs.activate(); cs.install_control(); torch.set_num_threads(4)
    assert rt.lib.az_validate(5000) == 5000
    cfg = config(a.smoke); torch.manual_seed(cfg['seed'])
    fingerprints = {str(f.relative_to(ROOT)): sha(f) for f in SOURCES}
    model = new_model(*cfg['network']); rng = np.random.default_rng(cfg['seed'])
    opt = torch.optim.AdamW(model.parameters(), lr=cfg['learning_rate'], weight_decay=cfg['weight_decay'])
    if (run / 'manifest.json').exists():
        manifest = json.loads((run / 'manifest.json').read_text())
        if manifest['config'] != cfg or manifest['sources'] != fingerprints: raise RuntimeError('Config or source changed; keep this run and use a new --run-dir')
        suite = json.loads((run / 'suite.json').read_text()); assert digest(suite) == manifest['suite_hash']
        state, rows = restore(run, model, opt, rng, cfg)
    else:
        suite = make_suite(cfg, a.smoke); atomic_json(run / 'suite.json', suite)
        manifest = {'schema': 2, 'config': cfg, 'sources': fingerprints, 'torch': torch.__version__, 'suite_hash': digest(suite)}
        manifest['manifest_hash'] = digest(manifest)
        for f in SOURCES:
            dest = run / 'source' / f.relative_to(ROOT); dest.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(f, dest)
        state = {'games': 0, 'round': 0, 'eval_done': [], 'positions': 0, 'truncated': 0, 'draws': 0, 'training_steps': 0, 'selfplay_seconds': 0., 'training_seconds': 0.}
        rows = []; atomic_torch(run / 'models/00000.pt', model.state_dict()); checkpoint(run, state, model, opt, rng); atomic_json(run / 'manifest.json', manifest)
    replay = deque(rows, maxlen=cfg['replay_positions']); del rows
    event(run, 'resumed' if state['games'] else 'started', games=state['games'], target=cfg['milestones'][-1], replay_positions=len(replay))
    while True:
        if state['games'] in cfg['milestones'] and state['games'] not in state['eval_done']:
            cpu = torch.get_rng_state(); gpu = torch.mps.get_rng_state()     # exams must not perturb training randomness
            path = run / 'models' / f"{state['games']:05d}.pt"
            if not path.exists(): atomic_torch(path, model.state_dict())
            evaluate(run, state['games'], model, cfg, suite, manifest['manifest_hash'])
            torch.set_rng_state(cpu); torch.mps.set_rng_state(gpu)
            state['eval_done'].append(state['games']); checkpoint(run, state, model, opt, rng); report(run)
        if state['games'] >= cfg['milestones'][-1]: event(run, 'complete', games=state['games']); report(run); break
        if a.stop_after is not None and state['games'] >= a.stop_after: event(run, 'paused_at_checkpoint', games=state['games']); report(run); break
        if shutil.disk_usage(run).free < 5 * 2 ** 30: raise RuntimeError('Less than 5 GiB free disk; checkpoint remains resumable')
        gate = min(m for m in cfg['milestones'] if m > state['games']); n = min(cfg['wave_games'], gate - state['games'])
        samples, records, stats = selfplay(cs.SearchModel(model), n, cfg['simulations'], rng,
                                           lambda info: event(run, 'selfplay', games=state['games'], target=cfg['milestones'][-1], **info))
        # Score the wave while it is still unseen, against a material table fitted on the window.
        unseen = metrics.fit(model, samples); window = None; table = None
        if len(replay) >= 20000:
            sample = [replay[int(i)] for i in np.random.default_rng(state['round']).integers(len(replay), size=20000)]
            table = metrics.table_mse(metrics.table_fit(sample), samples); window = metrics.fit(model, sample)['value_mse']
        state['round'] += 1
        atomic_torch(run / 'waves' / f"{state['round']:04d}.pt", replay_tensors(samples))
        replay.extend(samples); training = train_round(model, opt, replay, len(samples), cfg, rng)
        state['games'] += n; state['positions'] += len(samples); state['truncated'] += stats['truncated']; state['draws'] += stats['draws']
        state['training_steps'] += training['steps']; state['selfplay_seconds'] += stats['seconds']; state['training_seconds'] += training['seconds']
        row = {'games': state['games'], **unseen, 'table_mse': table, 'window_value_mse': window, 'draw_fraction': stats['draws'] / n,
               'mean_plies': len(samples) / n, 'truncated': stats['truncated'], 'train_loss': training['loss_mean'], 'replay_positions': len(replay)}
        atomic_json(run / 'selfplay' / f"round-{state['round']:04d}.json", {'round': state['round'], 'games_committed': state['games'], 'records': records, 'selfplay': stats, 'training': training, 'unseen_fit': row})
        checkpoint(run, state, model, opt, rng)
        with (run / 'metrics.jsonl').open('a') as f: f.write(json.dumps(row) + '\n')
        hours = (state['selfplay_seconds'] + state['training_seconds']) / state['games'] * (cfg['milestones'][-1] - state['games']) / 3600
        event(run, 'round_committed', remaining_training_hours_estimate=hours, **{k: v for k, v in row.items() if k != 'train_loss'})


if __name__ == '__main__':
    run = Path(sys.argv[sys.argv.index('--run-dir') + 1]).resolve()
    try: main()
    except KeyboardInterrupt:
        event(run, 'interrupted', message='Resume with the same command; the uncommitted wave is replayed.'); raise SystemExit(130)
    except Exception:
        atomic_json(run / 'error.json', {'traceback': traceback.format_exc(), 'time': time.strftime('%Y-%m-%dT%H:%M:%S%z')}); raise
