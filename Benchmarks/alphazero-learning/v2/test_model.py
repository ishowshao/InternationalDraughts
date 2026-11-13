#!/usr/bin/env python3
"""CanonNet must give a position and its colour-swapped 180-degree rotation the same value and the same move logits."""
import sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
from runtime import Boards, np, torch
from model import new_model

torch.manual_seed(3); model = new_model(); model.train()
with torch.no_grad():                      # move BatchNorm statistics and weights off their symmetric initial values
    for _ in range(20): model(torch.rand(64, 8, 10, 10, device='mps').round())
model.eval(); rng = np.random.default_rng(5); b = Boards(64); checked = 0
for ply in range(60):
    b.roots(); x = b.x.copy(); rot = x.copy(); rot[:, :4] = x[:, [1, 0, 3, 2], ::-1, ::-1]; rot[:, 4] = 1 - x[:, 4]
    with torch.inference_mode():
        la, va = [t.cpu().numpy() for t in model(torch.from_numpy(x).to('mps'))]
        lb, vb = [t.cpu().numpy() for t in model(torch.from_numpy(np.ascontiguousarray(rot)).to('mps'))]
    assert np.allclose(va, vb, atol=1e-5)
    choices = []
    for i in range(64):
        n = int(b.meta[i, 0])
        for ids in b.ids[i, :n]:
            ids = ids[ids >= 0]; mirrored = np.where(ids < 2500, (49 - ids // 50) * 50 + (49 - ids % 50), 2500 + 49 - (ids - 2500))
            assert abs(la[i, ids].sum() - lb[i, mirrored].sum()) < 1e-4; checked += 1
        choices.append(int(rng.integers(n)) if n and b.meta[i, 3] == 2 else -1)
    b.enable(np.array(choices) >= 0); b.step(choices)
    if not b.enabled.any(): break
print(f'PASS: {checked} legal moves over {ply + 1} plies; values and move logits are colour-rotation invariant')
