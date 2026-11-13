#!/usr/bin/env python3
"""Rebuild every position of the recorded 10k->30k self-play games (features + final result).

Offline diagnosis input only: the recorded games carry moves but no visit targets, so the
output supports value-only experiments. Output: build/alphazero-v2/stream.npz, in play order.
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime import *

OUT = ROOT / 'build/alphazero-v2'
RUN = ROOT / 'Benchmarks/alphazero-learning/runs/continuation-30k'


def replay_round(games):
    n = len(games); b = Boards(n); live = np.ones(n, bool); ply = 0
    boards = [[] for _ in games]; contexts = [[] for _ in games]; turns = [[] for _ in games]
    while live.any():
        b.enable(live); b.roots(); choices = np.full(n, -1, np.int32)
        for i in np.flatnonzero(live):
            boards[i].append(np.packbits(b.x[i, :4].astype(np.uint8).reshape(-1)))
            contexts[i].append(b.x[i, 4:, 0, 0].copy()); turns[i].append(int(b.meta[i, 1]))
            choices[i] = games[i]['moves'][ply]
        result = b.step(choices); ply += 1
        for i in np.flatnonzero(live):
            if ply == len(games[i]['moves']):
                assert list(map(int, result[i])) == [games[i]['outcome_side_to_move'], games[i]['terminal_turn'], games[i]['plies']]
                live[i] = False
    out = []
    for g, bd, cx, tn in zip(games, boards, contexts, turns):
        z = np.array([g['outcome_side_to_move'] * (1 if t == g['terminal_turn'] else -1) for t in tn], np.int8)
        out.append((np.stack(bd), np.stack(cx).astype(np.float32), z))
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    board, context, z, game, wave = [], [], [], [], []
    files = sorted((RUN / 'selfplay').glob('round-*.json')); count = 0
    for w, path in enumerate(files):
        for bd, cx, zz in replay_round(json.loads(path.read_text())['records']):
            board.append(bd); context.append(cx); z.append(zz)
            game.append(np.full(len(zz), count, np.int32)); wave.append(np.full(len(zz), w, np.int16)); count += 1
        if w % 20 == 0: print(f'wave {w}/{len(files)} games {count}', flush=True)
    np.savez(OUT / 'stream.npz', board=np.concatenate(board), context=np.concatenate(context), z=np.concatenate(z),
             game=np.concatenate(game), wave=np.concatenate(wave))
    print('positions', sum(map(len, z)), 'games', count)


if __name__ == '__main__':
    main()
