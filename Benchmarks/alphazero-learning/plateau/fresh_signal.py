"""Frozen 128-search control generates 128 new games for value-fit diagnosis.

No optimizer or training. Match the generator's training search budget. Outcomes
are noisy policy-dependent labels, not exact game-theoretic position values.
Novel means absent from the three retained buffers, not all historical training.
"""
from signal_diagnostics import *
from continuation.search import activate, install_control, SearchModel


def key(row):
    return row[0].tobytes() + row[1].tobytes()


def main():
    lock = (ROOT/'build/alphazero-learning/worker.lock').open('a+')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    torch.set_num_threads(4); activate(); install_control()
    dest = OUT/'fresh-signal'; dest.mkdir(exist_ok=True)
    runs = {'parent': OUT/'candidate', 'search512': OUT/'search-study/candidate',
            'search128': OUT/'search-study/control'}
    paths = {n: p/'models'/('32000.pt' if n == 'parent' else '34000.pt') for n, p in runs.items()}
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    manifest = {'games': 128, 'simulations': 128, 'seed': 2026110124, 'generator': 'search128',
                'models': {n: sha(p) for n, p in paths.items()},
                'sources': {str(p.relative_to(ROOT)): sha(p) for p in [Path(__file__),
                    Path(__file__).with_name('signal_diagnostics.py'),
                    Path(__file__).parents[1]/'runtime.py',
                    Path(__file__).parents[1]/'continuation/search.py',
                    ROOT/'build/alphazero-continuation/rules.dylib']},
                'scope': __doc__}
    if (dest/'manifest.json').exists():
        assert json.loads((dest/'manifest.json').read_text()) == manifest
    else:
        atomic_json(dest/'manifest.json', manifest)
    models = {n: load_model(p) for n, p in paths.items()}
    data_path = dest/'fresh.pt'
    if not data_path.exists():
        rows, records, stats = selfplay(SearchModel(models['search128']), 128, 128,
            np.random.default_rng(manifest['seed']),
            lambda s: print(json.dumps({'phase': 'fresh-selfplay', **s}), flush=True))
        payload = {'manifest_hash': digest(manifest), 'replay': replay_tensors(rows),
                   'records': records, 'stats': stats}
        temp = data_path.with_suffix('.tmp'); torch.save(payload, temp); temp.replace(data_path)
    payload = torch.load(data_path, weights_only=True, map_location='cpu')
    assert payload['manifest_hash'] == digest(manifest)
    rows = replay_rows(payload['replay']); records = payload['records']
    assert len(records) == 128 and sum(r['plies'] for r in records) == len(rows)
    offset = 0
    for g in records:
        b = Boards(1)
        for j, choice in enumerate(g['moves']):
            b.roots(); r = rows[offset+j]; count, turn, ply, status = map(int, b.meta[0])
            assert status == 2 and ply == j and 0 <= choice < count
            assert np.array_equal(r[0], np.packbits(b.x[0, :4].astype(np.uint8).reshape(-1)))
            assert np.array_equal(r[1], b.x[0, 4:, 0, 0])
            assert np.array_equal(r[2], b.ids[0, :count])
            assert np.isclose(r[3].sum(), 1) and (r[3] >= 0).all()
            expected = g['outcome_side_to_move'] * (1 if turn == g['terminal_turn'] else -1)
            assert r[4] == expected
            end = b.step([choice])[0]
            assert j == len(g['moves'])-1 or (end[0] == 2 and end[2] < 240)
        assert list(map(int, end)) == [g['outcome_side_to_move'], g['terminal_turn'], g['plies']]
        assert end[0] != 2 and digest(g['moves']) == g['trajectory_sha256']
        offset += g['plies']
    seen = set(); prior_games = set()
    for run in runs.values():
        latest = json.loads((run/'latest.json').read_text())
        p = run/'checkpoints'/latest['folder']/'state.pt'; assert sha(p) == latest['sha256']
        old = torch.load(p, weights_only=True, map_location='cpu')
        seen.update(key(r) for r in replay_rows(old['replay']))
        prior_games.update(old['state']['game_hashes'])
    novelty = np.array([key(r) not in seen for r in rows])
    choice = np.array([len(r[2]) > 1 for r in rows])
    pieces = np.unpackbits(payload['replay']['board'].numpy(), axis=1, count=400).sum(1)
    groups = {'all': np.ones(len(rows), bool), 'choice': choice, 'novel_choice': novelty & choice,
              'pieces_le_8': pieces <= 8, 'pieces_ge_20': pieces >= 20}
    result = {'manifest_hash': digest(manifest), 'data_sha256': sha(data_path), 'audit': 'PASS',
              'games': len(records), 'positions': len(rows), 'stats': payload['stats'],
              'duplicate_trajectories_in_retained_checkpoint_histories': sum(g['trajectory_sha256'] in prior_games for g in records),
              'novel_positions_in_retained_buffers': int(novelty.sum()), 'fits': {}}
    boundaries = np.cumsum([0]+[g['plies'] for g in records])
    for name, model in models.items():
        batches = [row_metrics(model, rows[i:i+256]) for i in range(0, len(rows), 256)]
        metrics = {k: np.concatenate([b[k] for b in batches]) for k in batches[0]}
        assert all(np.isfinite(a).all() for a in metrics.values())
        result['fits'][name] = {n: {'positions': int(m.sum()),
            **{k: float(a[m].mean()) for k, a in metrics.items()}} for n, m in groups.items() if m.any()}
        gm = np.array([metrics['value_mse'][a:b].mean() for a, b in zip(boundaries[:-1], boundaries[1:])])
        rng = np.random.default_rng(2026110125)
        bootstrap = gm[rng.integers(len(gm), size=(10000, len(gm)))].mean(1)
        result['fits'][name]['equal_game_value_mse'] = {'mean': float(gm.mean()),
            'bootstrap_ci95': np.quantile(bootstrap, [.025, .975]).tolist()}
        print(json.dumps({'model': name, 'choice': result['fits'][name]['choice'],
            'equal_game_value_mse': result['fits'][name]['equal_game_value_mse']}), flush=True)
    result['complete'] = True
    atomic_json(dest/'summary.json', result)


if __name__ == '__main__':
    main()
