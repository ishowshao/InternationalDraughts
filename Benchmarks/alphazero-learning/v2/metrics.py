"""Fit of a network on replay rows, and the material-only yardstick it has to beat."""
from runtime import batch_data, torch, np


def material(rows):
    """Material balance for the side to move (king = 3 men) and total piece count."""
    counts = np.unpackbits(np.stack([r[0] for r in rows]), axis=1, count=400).reshape(len(rows), 4, 100).sum(2).astype(int)
    white = counts[:, 0] + 3 * counts[:, 2]; black = counts[:, 1] + 3 * counts[:, 3]
    black_to_move = np.array([r[1][0] for r in rows]) > .5
    return np.where(black_to_move, black - white, white - black), counts.sum(1)


def _cells(diff, pieces):
    return np.clip(diff, -4, 4) + 4, (pieces >= 20).astype(int) + (pieces > 8).astype(int)


def table_fit(rows):
    """Mean result per (material balance, game phase) cell: 27 numbers, no network."""
    diff, pieces = material(rows); z = np.array([r[4] for r in rows])
    total = np.zeros((9, 3)); count = np.zeros((9, 3)); cell = _cells(diff, pieces)
    np.add.at(total, cell, z); np.add.at(count, cell, 1)
    return total / np.maximum(count, 1)


def table_mse(table, rows):
    diff, pieces = material(rows); z = np.array([r[4] for r in rows])
    return float(((table[_cells(diff, pieces)] - z) ** 2).mean())


def fit(model, rows):
    """Value error on all rows; policy KL and top-1 agreement on rows with a real choice."""
    was_training = model.training; model.eval(); value, kl, top, choice = [], [], [], []
    with torch.inference_mode():
        for start in range(0, len(rows), 1024):
            x, ids, pi, mask, z = batch_data(rows[start:start + 1024])
            logits, v = model(x)
            move = (logits.gather(1, ids.clamp_min(0).reshape(len(x), -1)).reshape(ids.shape) * (ids >= 0)).sum(-1).masked_fill(~mask, -1e9)
            logq = move.log_softmax(-1)
            entropy = -(pi * pi.clamp_min(1e-30).log()).sum(-1)
            value.append((v - z).square().cpu().numpy()); kl.append((-(pi * logq).sum(-1) - entropy).cpu().numpy())
            top.append((logq.argmax(-1) == pi.argmax(-1)).float().cpu().numpy()); choice.append((mask.sum(-1) > 1).cpu().numpy())
    model.train(was_training)
    value, kl, top, choice = map(np.concatenate, (value, kl, top, choice))
    return {'value_mse': float(value.mean()), 'policy_kl': float(kl[choice].mean()), 'policy_top1': float(top[choice].mean())}
