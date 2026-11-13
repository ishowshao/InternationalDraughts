#!/usr/bin/env python3
"""Continue a finished v2 run past its last milestone without touching runner.py.

Only the milestone list grows; every other setting and all source fingerprints must still match.
The original manifest is kept next to the new one. Start and resume with the same command:
  extend.py --run-dir Benchmarks/alphazero-learning/runs/v2-30k --milestones 40000 50000
"""
import argparse, json, shutil, sys, time, traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runner


def main():
    p = argparse.ArgumentParser(); p.add_argument('--run-dir', required=True); p.add_argument('--milestones', type=int, nargs='+', required=True)
    a = p.parse_args(); run = Path(a.run_dir).resolve(); base = runner.config(False)
    extra = sorted(a.milestones); assert extra[0] > base['milestones'][-1], 'new milestones must come after the original ones'
    cfg = {**base, 'milestones': base['milestones'] + extra}
    manifest = json.loads((run / 'manifest.json').read_text())
    if manifest['config'] == base:
        shutil.copy2(run / 'manifest.json', run / f"manifest-{base['milestones'][-1]}.json")
        manifest['config'] = cfg; manifest['extended'] = {'from': base['milestones'][-1], 'time': time.strftime('%Y-%m-%dT%H:%M:%S%z')}
        runner.atomic_json(run / 'manifest.json', manifest)       # manifest_hash stays: old exam batches keep their provenance
    elif manifest['config'] != cfg: raise SystemExit('Run was extended with different milestones')
    runner.config = lambda smoke: cfg
    sys.argv = [sys.argv[0], '--run-dir', str(run)]
    try: runner.main()
    except KeyboardInterrupt:
        runner.event(run, 'interrupted', message='Resume with the same command; the uncommitted wave is replayed.'); raise SystemExit(130)
    except Exception:
        runner.atomic_json(run / 'error.json', {'traceback': traceback.format_exc(), 'time': time.strftime('%Y-%m-%dT%H:%M:%S%z')}); raise


if __name__ == '__main__':
    main()
