#!/usr/bin/env python3
"""Offline capacity test on the recorded v3 game stream (no new self-play).

Replays runs/v3-50k/waves in order exactly like v3/train.py trained (1M-position window, four
exposures per new position, value from a quarter of each batch, result/root-value target with
the same ramp), but with a network of another size. Every wave is scored before it is trained
on, so the errors are held-out at every point of the stream. If a larger network reaches a
clearly lower unseen value error on the same data, capacity limits the 4x64 network.

  offline_capacity.py --blocks 8 --channels 96 --tag b8c96
  offline_capacity.py --blocks 4 --channels 64 --value-channels 32 --tag b4c64-v32
Writes build/alphazero-v3/capacity/<tag>.json and <tag>.pt (final weights).
"""
import argparse, json, math, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'v2'), str(HERE.parent)]
from runtime import ROOT, np, torch
from model import CanonNet

RUN = HERE.parent / 'runs/v3-50k'
OUT = ROOT / 'build/alphazero-v3/capacity'


def build(blocks, channels, value_channels):
    model = CanonNet(blocks, channels)
    if value_channels != 1:                # the stock value head squeezes the board through ONE 1x1 channel
        nn = torch.nn
        model.net.value = nn.Sequential(nn.Conv2d(channels, value_channels, 1, bias=False), nn.BatchNorm2d(value_channels), nn.ReLU(), nn.Flatten(),
                                        nn.Linear(100 * value_channels, 256), nn.ReLU(), nn.Linear(256, 1), nn.Tanh())
    return model.to('mps')


def load_stream(limit):
    cfg = json.loads((RUN / 'manifest.json').read_text())['config']
    games = [json.loads(l)['games'] for l in (RUN / 'metrics.jsonl').read_text().splitlines()]
    if limit: games = [g for g in games if g <= limit]
    parts = {k: [] for k in ['board', 'context', 'ids', 'pi', 'z', 'q']}; counts = []; sizes = []
    for r in range(1, len(games) + 1):
        w = torch.load(RUN / 'waves' / f'{r:04d}.pt', weights_only=True)
        for k in parts: parts[k].append(w[k].numpy())
        counts.append(np.diff(w['offsets'].numpy())); sizes.append(len(w['z']))
    data = {k: np.concatenate(v) for k, v in parts.items()}
    data['offsets'] = np.concatenate([[0], np.cumsum(np.concatenate(counts))]); data['wave_start'] = np.concatenate([[0], np.cumsum(sizes)])
    return cfg, games, data


def batch(d, idx):
    n = len(idx); o = d['offsets']; m = int((o[idx + 1] - o[idx]).max())
    x = np.zeros((n, 8, 10, 10), np.float32); x[:, :4] = np.unpackbits(d['board'][idx], axis=1, count=400).reshape(n, 4, 10, 10)
    x[:, 4:] = d['context'][idx][:, :, None, None]
    ids = np.full((n, m, 21), -1, np.int64); pi = np.zeros((n, m), np.float32); mask = np.zeros((n, m), bool)
    for i, j in enumerate(idx):
        a, b = o[j], o[j + 1]; ids[i, :b - a] = d['ids'][a:b]; pi[i, :b - a] = d['pi'][a:b]; mask[i, :b - a] = True
    return [torch.from_numpy(v).to('mps') for v in (x, ids, pi, mask, d['z'][idx], d['q'][idx])]


def forward(model, x, ids, mask):
    logits, v = model(x); n = logits.shape[0]
    move = (logits.gather(1, ids.clamp_min(0).reshape(n, -1)).reshape(ids.shape) * (ids >= 0)).sum(-1).masked_fill(~mask, -1e9)
    return move.log_softmax(-1), v


def score(model, d, lo, hi):
    model.eval(); se_z = se_q = kl = choice = 0.
    with torch.inference_mode():
        for s in range(lo, hi, 1024):
            x, ids, pi, mask, z, q = batch(d, np.arange(s, min(hi, s + 1024))); logp, v = forward(model, x, ids, mask)
            real = mask.sum(-1) > 1; entropy = -(pi * pi.clamp_min(1e-30).log()).sum(-1)
            se_z += float((v - z).square().sum()); se_q += float((v - q).square().sum())
            kl += float(((-(pi * logp).sum(-1) - entropy) * real).sum()); choice += float(real.sum())
    return {'value_mse': se_z / (hi - lo), 'value_vs_root_mse': se_q / (hi - lo), 'policy_kl': kl / choice}


def main():
    p = argparse.ArgumentParser(); p.add_argument('--blocks', type=int, required=True); p.add_argument('--channels', type=int, required=True)
    p.add_argument('--value-channels', type=int, default=1); p.add_argument('--tag', required=True); p.add_argument('--limit-games', type=int)
    a = p.parse_args(); OUT.mkdir(parents=True, exist_ok=True)
    cfg, games, d = load_stream(a.limit_games); torch.manual_seed(cfg['seed']); rng = np.random.default_rng(cfg['seed'])
    model = build(a.blocks, a.channels, a.value_channels)
    opt = torch.optim.AdamW(model.parameters(), lr=cfg['learning_rate'], weight_decay=cfg['weight_decay'])
    size = cfg['training_batch']; keep = max(1, round(size * cfg['value_fraction'])); log = []; start = time.monotonic(); train_seconds = 0.
    for w, played in enumerate(games):
        lo, hi = int(d['wave_start'][w]), int(d['wave_start'][w + 1])
        row = {'games': played, **score(model, d, lo, hi)}
        first = max(0, hi - cfg['replay_positions'])
        if w % 8 == 0 and lo - first >= 20000:
            row['window_value_mse'] = window_error(model, d, first, lo, w)
        weight = cfg['q_weight'] * min(1., played / cfg['q_ramp_games']); model.train(); t = time.monotonic()
        for _ in range(max(1, math.ceil((hi - lo) * cfg['exposures_per_new_position'] / size))):
            x, ids, pi, mask, z, q = batch(d, rng.integers(first, hi, size=size)); logp, v = forward(model, x, ids, mask)
            loss = -(pi * logp).sum(-1).mean() + (v - ((1 - weight) * z + weight * q))[:keep].square().mean()
            opt.zero_grad(set_to_none=True); loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(), 5.); opt.step()
        train_seconds += time.monotonic() - t; log.append(row)
        if w % 10 == 0: print(a.tag, json.dumps({k: round(v, 4) for k, v in row.items()}), round(time.monotonic() - start), flush=True)
    bands = {}
    for end in [5000, 10000, 20000, 30000, 40000, 50000]:
        part = [r for r in log if end - 5000 < r['games'] <= end]
        if part: bands[str(end)] = {k: float(np.mean([r[k] for r in part if k in r])) for k in ['value_mse', 'value_vs_root_mse', 'policy_kl', 'window_value_mse']}
    torch.save(model.state_dict(), OUT / f'{a.tag}.pt')
    result = {'tag': a.tag, 'blocks': a.blocks, 'channels': a.channels, 'value_channels': a.value_channels, 'parameters': sum(p.numel() for p in model.parameters()),
              'train_seconds': train_seconds, 'last_5000_games_before': bands, 'waves': log}
    (OUT / f'{a.tag}.json').write_text(json.dumps(result)); print(a.tag, json.dumps(bands, indent=1))


def window_error(model, d, first, lo, seed):
    idx = np.sort(np.random.default_rng(seed).integers(first, lo, size=8192)); model.eval(); total = 0.
    with torch.inference_mode():
        for s in range(0, len(idx), 1024):
            x, ids, pi, mask, z, q = batch(d, idx[s:s + 1024]); total += float((model(x)[1] - z).square().sum())
    return total / len(idx)


if __name__ == '__main__':
    main()
