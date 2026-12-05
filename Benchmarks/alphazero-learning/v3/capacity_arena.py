#!/usr/bin/env python3
"""Step 2 of the capacity test: play the offline-trained networks of offline_capacity.py.

  capacity_arena.py CANDIDATE OPPONENT [--pairs 128] [--simulations 128] [--opponent-simulations N]
A name is a tag under build/alphazero-v3/capacity (b4c64, b8c96, ...) or `v3-50k` for the real run's
final model. Colour-swapped pairs on the v3 exam openings; prints W/D/L and the conservative interval.
"""
import argparse, json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'v2'), str(HERE.parent)]
import runtime as rt
from runtime import ROOT, np, torch
import continuation.search as cs
from report import matchup
from model import load_model
from offline_capacity import build, OUT, RUN


def load(name):
    if name == 'v3-50k': return load_model(RUN / 'models/50000.pt')
    info = json.loads((OUT / f'{name}.json').read_text()); model = build(info['blocks'], info['channels'], info['value_channels'])
    model.load_state_dict(torch.load(OUT / f'{name}.pt', map_location='cpu', weights_only=True)); return model.eval()


def arena(candidate, opponent, openings, sims, opponent_sims, start):
    """runtime.arena_batch for two networks, but each side may search with its own budget."""
    if sims == opponent_sims: return rt.arena_batch(candidate, opponent, openings, sims, start)['games']
    prefixes = [p for p in openings for _ in range(2)]; b = rt.Boards(len(prefixes)); b.prefixes(prefixes)
    colors = np.tile(np.array([0, 1]), len(openings)); live = np.ones(b.n, bool); results = [None] * b.n
    while live.any():
        b.roots(); own = live & (b.meta[:, 1] == colors); other = live & ~own; choices = np.full(b.n, -1, np.int32)
        for model, mask, n in ((candidate, own, sims), (opponent, other, opponent_sims)):
            if mask.any():
                b.enable(mask); b.search([(model, mask)], n)
                for i in np.flatnonzero(mask): choices[i] = int(np.argmax(b.pi[i, :b.meta[i, 0]]))
        b.enable(live); end = b.step(choices)
        for i in np.flatnonzero(live):
            outcome, turn, ply = map(int, end[i])
            if outcome != 2 or ply >= 240:
                score = None if outcome == 2 else (0.5 if outcome == 0 else (1.0 if (outcome == 1) == (turn == colors[i]) else 0.0))
                results[i] = {'pair': int(start + i // 2), 'candidate_color': int(colors[i]), 'score': score, 'plies': ply}; live[i] = False
    return results


def main():
    p = argparse.ArgumentParser(); p.add_argument('candidate'); p.add_argument('opponent'); p.add_argument('--pairs', type=int, default=128)
    p.add_argument('--simulations', type=int, default=128); p.add_argument('--opponent-simulations', type=int); a = p.parse_args()
    cs.activate(); cs.install_control(); other = a.opponent_simulations or a.simulations
    openings = json.loads((RUN / 'suite.json').read_text())['openings'][:a.pairs]
    candidate = cs.SearchModel(load(a.candidate)); opponent = cs.SearchModel(load(a.opponent)); games = []
    for start in range(0, a.pairs, 32): games += arena(candidate, opponent, openings[start:start + 32], a.simulations, other, start)
    r = matchup(games); name = f'{a.candidate}@{a.simulations}-vs-{a.opponent}@{other}'
    (OUT / f'arena-{name}.json').write_text(json.dumps({'summary': r, 'games': games}))
    print(f"{name}: {r['wins']}/{r['draws']}/{r['losses']}/{r['unresolved']}  {r['resolved_score']:.1%}  ci {r['ci95'][0]:.1%}-{r['ci95'][1]:.1%}", flush=True)


if __name__ == '__main__':
    main()
