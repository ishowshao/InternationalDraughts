"""Play a v2 checkpoint against the app's Hard difficulty (AdvancedAI, depth 12, 0.3 s per move).

Builds its own rules library under build/alphazero-v2/hard so the training library is untouched.
Usage: vs_hard.py [--model PATH] [--pairs 5] [--simulations 128]
"""
import argparse, json, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent)); sys.path.insert(0, str(HERE.parent / 'continuation'))
import runtime as rt
import search as cs
from model import load_model

RUN = HERE.parent / 'runs/v2-30k'
HARD = -3


def build():
    cs.BUILD = rt.ROOT / 'build/alphazero-v2/hard'; cs.BUILD.mkdir(parents=True, exist_ok=True)
    cs.build()  # writes Native.swift / Position.swift with the Hard AI stubbed out
    native = cs.BUILD / 'Native.swift'; position = cs.BUILD / 'Position.swift'
    source = cs.replace_once(native.read_text(), 'if depth != -2 {baseline(depth,choices);return}', 'if depth > -2 {baseline(depth,choices);return}')
    source = cs.replace_once(source, 'difficulty:.easy,', 'difficulty:depth == -3 ? .hard:.easy,')
    native.write_text(source)
    text = position.read_text(); position.write_text(text[:text.index('enum AdvancedAI {')])  # the stub is the file's tail
    app = rt.ROOT / 'InternationalDraughts'
    subprocess.run(['swiftc', '-O', '-emit-library', '-module-name', 'AZHard', str(app / 'Engine.swift'), str(app / 'AdvancedAI.swift'),
                    str(position), str(native), '-o', str(cs.BUILD / 'rules.dylib')], check=True)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--model', default=str(RUN / 'models/30000.pt'))
    p.add_argument('--pairs', type=int, default=5); p.add_argument('--simulations', type=int, default=128)
    p.add_argument('--out', default=str(rt.ROOT / 'build/alphazero-v2/vs-hard.json')); a = p.parse_args()
    build(); cs.activate(); cs.install_control()
    assert rt.lib.az_validate(2000) == 2000
    openings = json.loads((RUN / 'suite.json').read_text())['openings'][:a.pairs]
    result = rt.arena_batch(cs.SearchModel(load_model(a.model).eval()), HARD, openings, a.simulations, 0)
    for g in result['games']:
        print(f"pair {g['pair']} candidate={'white' if g['candidate_color'] == 0 else 'black'} score={g['score']} plies={g['plies']} {g['reason']}")
    s = [g['score'] for g in result['games']]
    print(f"W/D/L/unresolved: {s.count(1.0)}/{s.count(0.5)}/{s.count(0.0)}/{s.count(None)}  seconds={result['seconds']:.0f}")
    Path(a.out).write_text(json.dumps({'model': a.model, 'simulations': a.simulations, **result}))


if __name__ == '__main__':
    main()
