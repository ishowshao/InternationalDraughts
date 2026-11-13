#!/usr/bin/env python3
"""Offline test of the replay-window hypothesis on the recorded 10k->30k game stream.

Replays the stream in its original order exactly like training did (one wave of games arrives,
then `exposures` sampled value updates per new position from a sliding window), but before a
wave is added the current network is scored on it. Those positions are still unseen, so this
"next-wave" error is a held-out measure at every point of the stream. Value loss only (recorded
games have no visit targets). Run extract_positions.py first.
"""
import argparse, json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from model import *
from runtime import ROOT, Net

p = argparse.ArgumentParser()
p.add_argument('--window', type=int, required=True); p.add_argument('--exposures', type=float, default=4.)
p.add_argument('--canonical', action='store_true'); p.add_argument('--lr', type=float, default=1e-3); p.add_argument('--value-fraction', type=float, default=1.); p.add_argument('--weight-decay', type=float, default=1e-4); p.add_argument('--fresh'); p.add_argument('--tag', required=True)
a = p.parse_args()
OUT = ROOT / 'build/alphazero-v2'
d = np.load(OUT / 'stream.npz'); board, context, z, wave = d['board'], d['context'], d['z'].astype(np.float32), d['wave']


def features(idx_board, idx_context):
    x = np.zeros((len(idx_board), 8, 10, 10), np.float32)
    x[:, :4] = np.unpackbits(idx_board, axis=1, count=400).reshape(-1, 4, 10, 10)
    x[:, 4:] = idx_context[:, :, None, None]
    return torch.from_numpy(x).to('mps')


def material(bd, cx):
    c = np.unpackbits(bd, axis=1, count=400).reshape(-1, 4, 100).sum(2).astype(int)
    w = c[:, 0] + 3 * c[:, 2]; b = c[:, 1] + 3 * c[:, 3]
    return np.where(cx[:, 0] > .5, b - w, w - b), c.sum(1)


def table_fit(md, pc, zz):
    t = np.zeros((9, 3)); n = np.zeros((9, 3)); i = np.clip(md, -4, 4) + 4; j = (pc >= 20).astype(int) + (pc > 8).astype(int)
    np.add.at(t, (i, j), zz); np.add.at(n, (i, j), 1); return t / np.maximum(n, 1)


def table_predict(t, md, pc):
    return t[np.clip(md, -4, 4) + 4, (pc >= 20).astype(int) + (pc > 8).astype(int)]


def predict(model, bd, cx):
    model.eval(); out = []
    with torch.inference_mode():
        for s in range(0, len(bd), 4096): out.append(model(features(bd[s:s + 4096], cx[s:s + 4096]))[1].cpu().numpy())
    return np.concatenate(out)


md, pc = material(board, context)
torch.manual_seed(1); rng = np.random.default_rng(1)
model = (CanonNet() if a.canonical else Net(4, 64)).to('mps')
opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=a.weight_decay)
starts = np.searchsorted(wave, np.arange(wave.max() + 2)); log = []; t0 = time.time()
for w in range(wave.max() + 1):
    lo, hi = starts[w], starts[w + 1]
    if w:
        win = slice(max(0, lo - a.window), lo)
        v = predict(model, board[lo:hi], context[lo:hi])
        tab = table_predict(table_fit(md[win], pc[win], z[win]), md[lo:hi], pc[lo:hi])
        mid = pc[lo:hi] >= 20
        log.append({'wave': w, 'net': float(((v - z[lo:hi]) ** 2).mean()), 'table': float(((tab - z[lo:hi]) ** 2).mean()),
                    'net_ge20': float(((v - z[lo:hi]) ** 2)[mid].mean()), 'table_ge20': float(((tab - z[lo:hi]) ** 2)[mid].mean())})
    model.train(); first = max(0, hi - a.window)
    for _ in range(int(np.ceil((hi - lo) * a.exposures / 256))):
        idx = rng.integers(first, hi, size=256)
        keep = int(round(256 * a.value_fraction))      # forward the whole batch (as joint training does), learn value from a random part
        loss = (model(features(board[idx], context[idx]))[1] - torch.from_numpy(z[idx]).to('mps'))[:keep].square().mean()
        opt.zero_grad(set_to_none=True); loss.backward(); opt.step()
    if w % 20 == 0 and log: print(a.tag, log[-1], round(time.time() - t0), flush=True)
tail = log[-60:]; first = max(0, len(z) - a.window); idx = rng.integers(first, len(z), size=30000)
result = {'tag': a.tag, 'window': a.window, 'exposures': a.exposures, 'canonical': a.canonical, 'lr': a.lr, 'value_fraction': a.value_fraction, 'weight_decay': a.weight_decay,
          'next_wave_mse_last60': {k: float(np.mean([r[k] for r in tail])) for k in ['net', 'table', 'net_ge20', 'table_ge20']},
          'in_window_mse': float(((predict(model, board[idx], context[idx]) - z[idx]) ** 2).mean())}
if a.fresh:
    f = torch.load(a.fresh, weights_only=True)['replay']; fb = f['board'].numpy(); fc = f['context'].numpy(); fz = f['z'].numpy()
    result['fresh_30k_games_mse'] = float(((predict(model, fb, fc) - fz) ** 2).mean())
result['log'] = log
(OUT / f'offline-{a.tag}.json').write_text(json.dumps(result, indent=1))
print(json.dumps({k: v for k, v in result.items() if k != 'log'}))
