"""Side-to-move canonical network.

The native bridge encodes the board from White's side with a turn plane, so the old network had
to learn every pattern twice. Here a Black-to-move position is rotated 180 degrees with colours
swapped before the network sees it, and its move logits are mapped back afterwards, so callers
(search, loss, replay) keep using the native absolute encoding unchanged.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime import Net, torch, np


def _logit_permutation():
    perm = np.zeros(2550, np.int64)
    for a in range(2500):
        perm[a] = (49 - a // 50) * 50 + (49 - a % 50)
    for sq in range(50):
        perm[2500 + sq] = 2500 + 49 - sq
    return torch.from_numpy(perm)


class CanonNet(torch.nn.Module):
    def __init__(self, blocks=4, channels=64):
        super().__init__()
        self.net = Net(blocks, channels)
        self.register_buffer('perm', _logit_permutation(), persistent=False)

    def forward(self, x):
        black = x[:, 4, 0, 0] > 0.5
        rotated = torch.cat([x[:, [1, 0, 3, 2]].flip(2, 3), torch.zeros_like(x[:, 4:5]), x[:, 5:]], 1)
        canon = torch.where(black[:, None, None, None], rotated, x)
        logits, value = self.net(canon)
        return torch.where(black[:, None], logits[:, self.perm], logits), value


def new_model(blocks=4, channels=64):
    return CanonNet(blocks, channels).to('mps')


def load_model(path, blocks=4, channels=64):
    model = new_model(blocks, channels)
    model.load_state_dict(torch.load(path, map_location='cpu', weights_only=True))
    model.eval()
    return model
