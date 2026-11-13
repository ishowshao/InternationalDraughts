"""Post-experiment replay signal audit; descriptive, not a held-out strength test.

Evaluate identical samples under parent and both trained models. Own-buffer fit
is in-sample; cross-buffer errors also mix distribution and target differences.
No training, search, or production checkpoint mutation.
"""
from diagnostics import *
import fcntl


def row_metrics(model, rows):
    x, ids, pi, mask, z = batch_data(rows)
    with torch.inference_mode():
        p, v = model(x)
        logits = (p.gather(1, ids.clamp_min(0).reshape(len(x), -1))
                  .reshape(ids.shape) * (ids >= 0)).sum(-1).masked_fill(~mask, -1e9)
        logq = logits.log_softmax(-1)
        entropy = -(pi * pi.clamp_min(1e-30).log()).sum(-1)
        ce = -(pi * logq).sum(-1)
        top = logq.argmax(-1)
        values = {'policy_kl': ce - entropy, 'target_entropy': entropy,
                  'value_mse': (v-z).square(), 'value_abs': v.abs(),
                  'target_mass_at_network_top': pi.gather(1, top[:, None])[:, 0],
                  'top_agreement': (top == pi.argmax(-1)).float()}
        return {k: a.cpu().numpy() for k, a in values.items()}


def main():
    lock = (ROOT/'build/alphazero-learning/worker.lock').open('a+')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    torch.set_num_threads(4)
    dest = OUT/'search-study'
    assert json.loads((dest/'summary.json').read_text())['complete']
    runs = {'parent': OUT/'candidate', 'search512': dest/'candidate', 'search128': dest/'control'}
    paths = {name: run/'models'/('32000.pt' if name == 'parent' else '34000.pt')
             for name, run in runs.items()}
    models = {name: load_model(path) for name, path in paths.items()}
    result = {'purpose': __doc__, 'seed': 2026110123, 'sample_size': 8192,
              'source_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'model_sha256': {n: hashlib.sha256(p.read_bytes()).hexdigest() for n, p in paths.items()},
              'buffers': {}}
    for name, run in runs.items():
        latest = json.loads((run/'latest.json').read_text())
        path = run/'checkpoints'/latest['folder']/'state.pt'
        assert hashlib.sha256(path.read_bytes()).hexdigest() == latest['sha256']
        packed = torch.load(path, weights_only=True, map_location='cpu')['replay']
        rows = replay_rows(packed)
        pieces = np.unpackbits(packed['board'].numpy(), axis=1, count=400).sum(1)
        legal = np.diff(packed['offsets'].numpy())
        z = packed['z'].numpy()
        groups = {'all': np.ones(len(rows), bool), 'forced': legal == 1,
                  'choice': legal > 1, 'pieces_le_8': pieces <= 8,
                  'pieces_9_19': (pieces > 8) & (pieces < 20), 'pieces_ge_20': pieces >= 20}
        population = {key: {'count': int(mask.sum()),
                           'draw_fraction': float((z[mask] == 0).mean()) if mask.any() else None}
                      for key, mask in groups.items()}
        rng = np.random.default_rng(result['seed'])
        selected = rng.choice(len(rows), min(result['sample_size'], len(rows)), replace=False)
        fits = {}
        for model_name, model in models.items():
            batches = [row_metrics(model, [rows[int(i)] for i in selected[start:start+256]])
                       for start in range(0, len(selected), 256)]
            metrics = {k: np.concatenate([b[k] for b in batches]) for k in batches[0]}
            assert all(np.isfinite(a).all() for a in metrics.values())
            fits[model_name] = {key: {'samples': int(mask[selected].sum()),
                **{k: float(a[mask[selected]].mean()) for k, a in metrics.items()}}
                for key, mask in groups.items() if mask[selected].any()}
        result['buffers'][name] = {'checkpoint_sha256': latest['sha256'],
            'sample_indices_sha256': hashlib.sha256(selected.tobytes()).hexdigest(),
            'population': population, 'fits': fits}
        print(json.dumps({'buffer': name, 'population': population,
            'choice_fit': {m: f['choice'] for m, f in fits.items()}}), flush=True)
        atomic_json(dest/'signal-diagnostics.json', result)
    result['complete'] = True
    atomic_json(dest/'signal-diagnostics.json', result)


if __name__ == '__main__':
    main()
