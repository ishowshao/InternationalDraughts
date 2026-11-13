#!/usr/bin/env python3
"""From-zero self-play training, v3: v2 plus search root values in the value target.

v2 stopped the value head from memorising games, but past 30k games it only stayed a little ahead
of a material table: one result label per game is a very noisy teacher. Here every position also
records the value its own search arrived at (mean backed-up value at the root, or the proven
result), and the value head learns (1 - w) * game result + w * root value. w ramps from 0 to
`q_weight` over the first `q_ramp_games` games, because a fresh network's root values are empty.
Everything else (search, rules, network, optimiser, window, exposures, value_fraction) is v2's.

Each milestone plays material-4, the v2 checkpoint with the same number of games, and the
previous milestone. Unseen-data errors are still measured against the plain game result.
"""
import argparse, fcntl, json, math, shutil, subprocess, sys, time, traceback
from collections import deque
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'v2'), str(HERE.parent)]
import runtime as rt
from runtime import ROOT, Boards, arena_batch, atomic_json, batch_data, digest, fp, model_hash, np, pack_row, replay_rows, replay_tensors, tactics, torch
import continuation.search as cs
import importlib.util
_spec = importlib.util.spec_from_file_location('v2_runner', HERE.parent / 'v2/runner.py')   # plain `runner` is the 10k pilot's
v2 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(v2)
from report import matchup
from model import load_model, new_model
import metrics

V2RUN = HERE.parent / 'runs/v2-30k'
SOURCES = [Path(__file__).resolve()] + v2.SOURCES
ROOT_VALUES = '''
@_cdecl("az_root_values") public func rootValues(_ out:UnsafeMutablePointer<Float>) {
    for i in games.indices {
        let n=games[i].root
        if games[i].useSolver, let known=n.solved {out[i]=Float(known);continue}
        let visits=n.expanded ? n.visits.reduce(0,+):0
        out[i]=visits>0 ? Float(n.sums.reduce(0,+)/Double(visits)):Float.nan
    }
}
'''


def config(smoke):
    return {'schema': 3, 'profile': 'v3-smoke' if smoke else 'v3-50k',
            'milestones': [4, 8, 12] if smoke else [1000, 5000, 10000, 20000, 30000, 40000, 50000],
            'extra_rungs': {'12': 4} if smoke else {'30000': 10000, '50000': 30000},
            'wave_games': 4 if smoke else 128, 'simulations': 8 if smoke else 128,
            'replay_positions': 600 if smoke else 1_000_000, 'training_batch': 32 if smoke else 256,
            'exposures_per_new_position': 4., 'value_fraction': .25, 'q_weight': .5, 'q_ramp_games': 8 if smoke else 5000,
            'learning_rate': 1e-3, 'weight_decay': 1e-4,
            'eval_pairs': 2 if smoke else 64, 'ladder_pairs': 4 if smoke else 128, 'eval_batch_pairs': 2 if smoke else 32,
            'seed': 2026111201, 'network': [4, 64], 'canonical_input': True, 'solver_search': True}


def build_native():
    """v2's proof-search library plus one export: the root value of every game's last search."""
    cs.BUILD = ROOT / 'build/alphazero-v3'
    if not (cs.BUILD / 'rules.dylib').exists():
        cs.BUILD.mkdir(parents=True, exist_ok=True); cs.build()
        native = cs.BUILD / 'Native.swift'; native.write_text(native.read_text() + ROOT_VALUES)
        subprocess.run(['swiftc', '-O', '-emit-library', '-module-name', 'AZRootValues', str(ROOT / 'InternationalDraughts/Engine.swift'),
                        str(cs.BUILD / 'Position.swift'), str(native), '-o', str(cs.BUILD / 'rules.dylib')], check=True)
    cs.activate(); cs.install_control()
    rt.lib.az_root_values.argtypes = [rt.C.POINTER(rt.C.c_float)]


def selfplay(model, n, sims, rng, progress):
    """runtime.selfplay with the root value kept per position; rows are (board, context, ids, pi, z, q)."""
    b = Boards(n); live = np.ones(n, bool); hist = [[] for _ in range(n)]; moves = [[] for _ in range(n)]; roots = np.zeros(n, np.float32)
    records = []; samples = []; truncated = 0; start = time.monotonic(); last = start
    while live.any():
        b.enable(live); b.search([(model, live)], sims, rng); rt.lib.az_root_values(fp(roots))
        choices = np.full(n, -1, np.int32)
        for i in np.flatnonzero(live):
            count, turn, ply, status = b.meta[i]; assert status == 2
            p = b.pi[i, :count].copy(); assert p.sum() == sims - 1; p /= p.sum()
            q = math.nan if count == 1 else float(roots[i]); assert count == 1 or math.isfinite(q)   # forced moves are not searched
            hist[i].append((pack_row(b.x[i], b.ids[i, :count], p, turn), q))
            choices[i] = rng.choice(count, p=p) if ply < 30 else np.argmax(p); moves[i].append(int(choices[i]))
        result = b.step(choices)
        for i in np.flatnonzero(live):
            outcome, turn, ply = map(int, result[i])
            if outcome != 2:
                rows = []; following = None
                for (a, c, ids, p, side), q in reversed(hist[i]):
                    z = float(outcome if side == turn else -outcome)
                    if math.isnan(q): q = z if following is None else -following   # forced: the reply's search, seen from here
                    following = q; rows.append((a, c, ids, p, z, float(np.clip(q, -1, 1))))
                samples.extend(reversed(rows))
                records.append({'moves': moves[i], 'plies': ply, 'outcome_side_to_move': outcome, 'terminal_turn': turn, 'trajectory_sha256': digest(moves[i])})
                live[i] = False; hist[i] = []; moves[i] = []
            elif ply >= 240:
                truncated += 1; hist[i] = []; moves[i] = []
                if truncated > max(20, n): raise RuntimeError('Too many truncated games; inspect draw/learning behavior')
        now = time.monotonic()
        if now - last >= 30: progress({'wave_finished': len(records), 'wave_target': n, 'wave_seconds': now - start, 'truncated': truncated}); last = now
    assert len(records) == n
    return samples, records, {'seconds': time.monotonic() - start, 'truncated': truncated, 'draws': sum(g['outcome_side_to_move'] == 0 for g in records), 'positions': len(samples)}


def wave_tensors(rows):
    return {**replay_tensors(rows), 'q': torch.tensor([r[5] for r in rows], dtype=torch.float32)}


def wave_rows(packed):
    q = packed.pop('q').tolist()
    return [r + (qi,) for r, qi in zip(replay_rows(packed), q)]


def restore(run, model, opt, rng, cfg):
    latest = json.loads((run / 'latest.json').read_text()); path = run / 'checkpoints' / latest['file']
    if v2.sha(path) != latest['sha256']: raise RuntimeError('Checkpoint checksum mismatch; not continuing with corrupt data')
    data = torch.load(path, map_location='cpu', weights_only=True)
    model.load_state_dict(data['model']); opt.load_state_dict(data['optimizer']); rng.bit_generator.state = data['numpy_rng']
    torch.set_rng_state(data['torch_rng']); torch.mps.set_rng_state(data['mps_rng'])
    waves = []; total = 0
    for r in range(data['state']['round'], 0, -1):          # newest first until the window is full
        rows = wave_rows(torch.load(run / 'waves' / f'{r:04d}.pt', weights_only=True)); waves.append(rows); total += len(rows)
        if total >= cfg['replay_positions']: break
    return data['state'], [row for rows in reversed(waves) for row in rows]


def q_weight(cfg, games):
    return cfg['q_weight'] * min(1., games / cfg['q_ramp_games'])


def train_round(model, opt, replay, new_count, cfg, rng, weight):
    value_rows = max(1, round(cfg['training_batch'] * cfg['value_fraction']))
    rows = list(replay); steps = max(1, math.ceil(new_count * cfg['exposures_per_new_position'] / cfg['training_batch']))
    model.train(); losses = []; start = time.monotonic()
    for _ in range(steps):
        batch = [rows[int(i)] for i in rng.integers(len(rows), size=cfg['training_batch'])]
        x, ids, pi, mask, z = batch_data(batch); q = torch.tensor([r[5] for r in batch], dtype=torch.float32, device='mps')
        total, policy, value = v2.loss(model, (x, ids, pi, mask, (1 - weight) * z + weight * q), value_rows)
        if not torch.isfinite(total).item(): raise RuntimeError('Non-finite training loss')
        opt.zero_grad(set_to_none=True); total.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 5., error_if_nonfinite=True); opt.step()
        losses.append([float(v.detach().cpu()) for v in (total, policy, value)])
    model.eval()
    return {'seconds': time.monotonic() - start, 'steps': steps, 'loss_mean': np.mean(losses, axis=0).tolist()}


def evaluate(run, games, model, cfg, suite, manifest_hash):
    folder = run / 'evaluations' / str(games); candidate = cs.SearchModel(model); candidate_hash = model_hash(model)
    done = [m for m in cfg['milestones'] if m < games]; rival = V2RUN / 'models' / f'{games:05d}.pt'
    opponents = {'material-4': (4, cfg['eval_pairs'])}
    if rival.exists() and not cfg['profile'].endswith('smoke'): opponents[f'v2-{games}'] = (rival, cfg['ladder_pairs'])
    opponents[f'checkpoint-{done[-1]}' if done else 'initial'] = (run / 'models' / f'{done[-1] if done else 0:05d}.pt', cfg['ladder_pairs'] if done else cfg['eval_pairs'])
    extra = cfg['extra_rungs'].get(str(games))
    if extra: opponents[f'checkpoint-{extra}'] = (run / 'models' / f'{extra:05d}.pt', cfg['ladder_pairs'])
    summary = {'games_trained': games, 'candidate_hash': candidate_hash, 'opponents': {}}
    for name, (op, pairs) in opponents.items():
        if isinstance(op, Path): net = load_model(op); opponent = cs.SearchModel(net); opponent_hash = model_hash(net)
        else: opponent = op; opponent_hash = name
        records = []
        for start in range(0, pairs, cfg['eval_batch_pairs']):
            path = folder / name / f'batch-{start:04d}.json'
            key = {'candidate_hash': candidate_hash, 'opponent_hash': opponent_hash, 'manifest_hash': manifest_hash, 'pair_start': start}
            if path.exists():
                batch = json.loads(path.read_text()); assert all(batch[k] == v for k, v in key.items()), f'provenance mismatch {path}'
            else:
                v2.event(run, 'evaluating', games=games, opponent=name, pairs_finished=start, pairs_total=pairs)
                batch = {**key, **arena_batch(candidate, opponent, suite['openings'][start:start + cfg['eval_batch_pairs']], cfg['simulations'], start)}
                atomic_json(path, batch)
            records += batch['games']
        summary['opponents'][name] = matchup(records)
    summary['tactics'] = tactics(candidate, suite['tactics'], cfg['simulations'])
    atomic_json(folder / 'summary.json', summary)
    v2.event(run, 'evaluation_complete', games=games, scores={k: [v['wins'], v['draws'], v['losses'], v['unresolved']] for k, v in summary['opponents'].items()})


def report(run):
    stages = {int(p.parent.name): json.loads(p.read_text()) for p in (run / 'evaluations').glob('*/summary.json')}
    lines = ['# AlphaZero v3：价值目标掺入搜索根估值', '',
             '得分率按已结束对局计；区间为按开局对计算的保守 95% 区间（未决分别按负/胜计入两端）。v2-N 为 v2 方案训练同样盘数的模型。', '',
             '| 盘数 | 对手 | 胜/和/负/未决 | 得分率 | 保守95%区间 |', '|---|---|---|---|---|']
    for games in sorted(stages):
        for name, r in stages[games]['opponents'].items():
            score = '—' if r['resolved_score'] is None else f"{r['resolved_score']:.1%}"
            lines.append(f"| {games} | {name} | {r['wins']}/{r['draws']}/{r['losses']}/{r['unresolved']} | {score} | {r['ci95'][0]:.1%}–{r['ci95'][1]:.1%} |")
    lines += ['', '| 盘数 | 战术题（严格限定步数） |', '|---|---|']
    lines += [f"| {g} | {sum(t['correct'] for t in stages[g]['tactics'])}/{len(stages[g]['tactics'])} |" for g in sorted(stages)]
    if (run / 'metrics.jsonl').exists():
        rows = [json.loads(l) for l in (run / 'metrics.jsonl').read_text().splitlines()]
        lines += ['', '## 未见过对局上的拟合（每波训练前打分，均对照实际对局结果）', '',
                  '| 截至盘数 | 网络价值误差 | 搜索根估值误差 | 子力查表误差 | 窗口内价值误差 | 策略 KL | 和棋率 | 平均步数 |', '|---|---|---|---|---|---|---|---|']
        for end in sorted(stages) or [rows[-1]['games']]:
            part = [r for r in rows if end - 1000 < r['games'] <= end and r.get('table_mse') is not None]
            if part:
                mean = lambda k: float(np.mean([r[k] for r in part]))
                lines.append(f"| {end} | {mean('value_mse'):.3f} | {mean('root_mse'):.3f} | {mean('table_mse'):.3f} | {mean('window_value_mse'):.3f} | {mean('policy_kl'):.3f} | {mean('draw_fraction'):.1%} | {mean('mean_plies'):.0f} |")
        lines += ['', '每行为该里程碑前最近 1,000 盘的平均。根估值误差低于网络误差，说明搜索给出的估值比网络直接输出更接近实际结果，值得学。']
    (run / 'report.md').write_text('\n'.join(lines) + '\n')


def main():
    p = argparse.ArgumentParser(); p.add_argument('--run-dir', required=True); p.add_argument('--smoke', action='store_true')
    p.add_argument('--stop-after', type=int); p.add_argument('--report-only', action='store_true'); a = p.parse_args()
    run = Path(a.run_dir).resolve(); run.mkdir(parents=True, exist_ok=True)
    if a.report_only: report(run); return
    lock = (ROOT / 'build/alphazero-learning/worker.lock').open('a+')
    try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError: raise SystemExit('Another training process holds worker.lock')
    build_native(); torch.set_num_threads(4)
    assert rt.lib.az_validate(5000) == 5000
    cfg = config(a.smoke); torch.manual_seed(cfg['seed'])
    fingerprints = {str(f.relative_to(ROOT)): v2.sha(f) for f in SOURCES}
    model = new_model(*cfg['network']); rng = np.random.default_rng(cfg['seed'])
    opt = torch.optim.AdamW(model.parameters(), lr=cfg['learning_rate'], weight_decay=cfg['weight_decay'])
    if (run / 'manifest.json').exists():
        manifest = json.loads((run / 'manifest.json').read_text())
        if manifest['config'] != cfg or manifest['sources'] != fingerprints: raise RuntimeError('Config or source changed; keep this run and use a new --run-dir')
        suite = json.loads((run / 'suite.json').read_text()); assert digest(suite) == manifest['suite_hash']
        state, rows = restore(run, model, opt, rng, cfg)
    else:
        suite = json.loads((V2RUN / 'suite.json').read_text())      # the same exam as v2
        if a.smoke: suite = {'openings': suite['openings'][:cfg['ladder_pairs']], 'tactics': suite['tactics'][:4]}
        atomic_json(run / 'suite.json', suite)
        manifest = {'schema': 3, 'config': cfg, 'sources': fingerprints, 'torch': torch.__version__, 'suite_hash': digest(suite)}
        manifest['manifest_hash'] = digest(manifest)
        for f in SOURCES:
            dest = run / 'source' / f.relative_to(ROOT); dest.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(f, dest)
        state = {'games': 0, 'round': 0, 'eval_done': [], 'positions': 0, 'truncated': 0, 'draws': 0, 'training_steps': 0, 'selfplay_seconds': 0., 'training_seconds': 0.}
        rows = []; v2.atomic_torch(run / 'models/00000.pt', model.state_dict()); v2.checkpoint(run, state, model, opt, rng); atomic_json(run / 'manifest.json', manifest)
    replay = deque(rows, maxlen=cfg['replay_positions']); del rows
    v2.event(run, 'resumed' if state['games'] else 'started', games=state['games'], target=cfg['milestones'][-1], replay_positions=len(replay))
    while True:
        if state['games'] in cfg['milestones'] and state['games'] not in state['eval_done']:
            cpu = torch.get_rng_state(); gpu = torch.mps.get_rng_state()     # exams must not perturb training randomness
            path = run / 'models' / f"{state['games']:05d}.pt"
            if not path.exists(): v2.atomic_torch(path, model.state_dict())
            evaluate(run, state['games'], model, cfg, suite, manifest['manifest_hash'])
            torch.set_rng_state(cpu); torch.mps.set_rng_state(gpu)
            state['eval_done'].append(state['games']); v2.checkpoint(run, state, model, opt, rng); report(run)
        if state['games'] >= cfg['milestones'][-1]: v2.event(run, 'complete', games=state['games']); report(run); break
        if a.stop_after is not None and state['games'] >= a.stop_after: v2.event(run, 'paused_at_checkpoint', games=state['games']); report(run); break
        if shutil.disk_usage(run).free < 5 * 2 ** 30: raise RuntimeError('Less than 5 GiB free disk; checkpoint remains resumable')
        gate = min(m for m in cfg['milestones'] if m > state['games']); n = min(cfg['wave_games'], gate - state['games'])
        samples, records, stats = selfplay(cs.SearchModel(model), n, cfg['simulations'], rng,
                                           lambda info: v2.event(run, 'selfplay', games=state['games'], target=cfg['milestones'][-1], **info))
        # Score the wave while it is still unseen, against a material table fitted on the window.
        unseen = metrics.fit(model, samples); window = None; table = None
        root_mse = float(np.mean([(r[5] - r[4]) ** 2 for r in samples]))
        if len(replay) >= 20000:
            sample = [replay[int(i)] for i in np.random.default_rng(state['round']).integers(len(replay), size=20000)]
            table = metrics.table_mse(metrics.table_fit(sample), samples); window = metrics.fit(model, sample)['value_mse']
        state['round'] += 1
        v2.atomic_torch(run / 'waves' / f"{state['round']:04d}.pt", wave_tensors(samples))
        weight = q_weight(cfg, state['games'] + n)
        replay.extend(samples); training = train_round(model, opt, replay, len(samples), cfg, rng, weight)
        state['games'] += n; state['positions'] += len(samples); state['truncated'] += stats['truncated']; state['draws'] += stats['draws']
        state['training_steps'] += training['steps']; state['selfplay_seconds'] += stats['seconds']; state['training_seconds'] += training['seconds']
        row = {'games': state['games'], **unseen, 'root_mse': root_mse, 'table_mse': table, 'window_value_mse': window, 'q_weight': weight,
               'draw_fraction': stats['draws'] / n, 'mean_plies': len(samples) / n, 'truncated': stats['truncated'], 'train_loss': training['loss_mean'], 'replay_positions': len(replay)}
        atomic_json(run / 'selfplay' / f"round-{state['round']:04d}.json", {'round': state['round'], 'games_committed': state['games'], 'records': records, 'selfplay': stats, 'training': training, 'unseen_fit': row})
        v2.checkpoint(run, state, model, opt, rng)
        with (run / 'metrics.jsonl').open('a') as f: f.write(json.dumps(row) + '\n')
        hours = (state['selfplay_seconds'] + state['training_seconds']) / state['games'] * (cfg['milestones'][-1] - state['games']) / 3600
        v2.event(run, 'round_committed', remaining_training_hours_estimate=hours, **{k: v for k, v in row.items() if k != 'train_loss'})


if __name__ == '__main__':
    run = Path(sys.argv[sys.argv.index('--run-dir') + 1]).resolve()
    try: main()
    except KeyboardInterrupt:
        v2.event(run, 'interrupted', message='Resume with the same command; the uncommitted wave is replayed.'); raise SystemExit(130)
    except Exception:
        atomic_json(run / 'error.json', {'traceback': traceback.format_exc(), 'time': time.strftime('%Y-%m-%dT%H:%M:%S%z')}); raise
