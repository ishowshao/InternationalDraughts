"""Fixed-size fresh-opening replication after the inconclusive first confirmation."""
from evaluate import *
import fcntl
import runtime as rt

DEST = OUT / 'replication'
PAIRS = 512
SEED = 2026110117

def fresh_openings(seed):
    rng = np.random.default_rng(seed)
    for i in range(PAIRS):
        b = Boards(1)
        path = []
        for _ in range([6, 8, 10, 12][i % 4]):
            b.roots()
            choice = int(rng.integers(int(b.meta[0, 0])))
            rt.lib.az_apply_prefix(ip(np.array([choice], np.int32)))
            path.append(choice)
        yield path

def position_key(path):
    b = Boards(1)
    b.prefixes([path])
    x = b.x[0, :5].astype(np.uint8)
    other = x.copy()
    other[:4] = x[[1, 0, 3, 2], ::-1, ::-1]
    other[4] = 1 - x[4]
    return min(x.tobytes(), other.tobytes())

def run():
    DEST.mkdir(exist_ok=True)
    lock = (ROOT / 'build/alphazero-learning/worker.lock').open('a+')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    torch.set_num_threads(4)
    activate()
    install_control()
    models = {
        'candidate': OUT / 'candidate/models/32000.pt',
        'frozen-30000': RUN / 'models/30000.pt',
        'matched-control': OUT / 'control/models/32000.pt',
        'post-warmup-start': OUT / 'candidate/models/30000.pt',
    }
    prior = OUT / 'confirmation/summary.json'
    assert json.loads(prior.read_text())['replay_audit'] == 'PASS: all 640 games'
    sources = [*Path(__file__).parent.glob('*.py'), Path(__file__).parent.parent / 'report.py',
               Path(__file__).parent.parent / 'runtime.py', Path(__file__).parent.parent / 'continuation/search.py']
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    spec = {
        'pairs_per_opponent': PAIRS, 'games_total': PAIRS * 2 * 3, 'seed': SEED,
        'simulations': 128, 'models': {k: sha(p) for k, p in models.items()},
        'sources': {str(p.relative_to(ROOT)): sha(p) for p in sources},
        'prior_confirmation_sha256': sha(prior),
        'reason': 'All three primary first-confirmation estimates were positive but inconclusive.',
        'stopping_rule': 'Run all 512 pairs per opponent regardless of interim scores; no early success stopping or automatic extension.',
        'analysis': 'Report this replication separately; do not pool with the first confirmation to claim success.',
        'success_rule': 'All three comparisons must have conservative ci95 lower > 0.5 and pessimistic score >= 0.55. This is a conjunction claim, not selecting a favorable comparison.',
        'scope': 'Evidence for this frozen recipe and continued 2000-game learning step only; not indefinite scaling or seed robustness.',
    }
    manifest_path = DEST / 'manifest.json'
    if manifest_path.exists():
        assert json.loads(manifest_path.read_text()) == spec, 'Replication conditions changed'
    else:
        atomic_json(manifest_path, spec)
    suite_path = DEST / 'suite.json'
    if suite_path.exists():
        suite = json.loads(suite_path.read_text())
        assert suite['manifest_hash'] == digest(spec)
    else:
        excluded = set()
        suites = list((ROOT / 'Benchmarks/alphazero-learning/runs').glob('**/*suite*.json'))
        for path in suites:
            if path == suite_path:
                continue
            for opening in json.loads(path.read_text()).get('openings', []):
                excluded.add(position_key(opening))
        openings = []
        for offset in range(20):
            for opening in fresh_openings(SEED + offset):
                key = position_key(opening)
                if key not in excluded:
                    excluded.add(key)
                    openings.append(opening)
                if len(openings) == PAIRS:
                    break
            if len(openings) == PAIRS:
                break
        assert len(openings) == PAIRS
        suite = {'manifest_hash': digest(spec), 'openings': openings,
                 'deduplication': 'Board and side to move, including color-rotated equivalents; excludes prior run suites and within this suite'}
        atomic_json(suite_path, suite)
    key = {'manifest_hash': digest(spec), 'suite_hash': digest(suite)}
    candidate = SearchModel(load_model(models['candidate']))
    summaries = {}
    audited = 0
    for name in ['frozen-30000', 'matched-control', 'post-warmup-start']:
        opponent = SearchModel(load_model(models[name]))
        rows = []
        for start in range(0, PAIRS, 32):
            path = DEST / name / f'batch-{start:04d}.json'
            path.parent.mkdir(exist_ok=True)
            if path.exists():
                batch = json.loads(path.read_text())
                assert batch['provenance'] == key
            else:
                batch = {'provenance': key, **arena_batch(candidate, opponent, suite['openings'][start:start+32], 128, start)}
                atomic_json(path, batch)
            for game in batch['games']:
                replay(game)
                audited += 1
            rows.extend(batch['games'])
            status = {'opponent': name, 'pairs_finished': start+32, 'pairs_total': PAIRS, 'games_replayed': audited}
            atomic_json(DEST / 'status.json', status)
            print(json.dumps(status), flush=True)
        summaries[name] = matchup(rows)
        atomic_json(DEST / f'{name}-summary.json', summaries[name])
    success = all(s['ci95'][0] > .5 and s['score_bounds'][0] >= .55 for s in summaries.values())
    result = {'provenance': key, 'opponents': summaries, 'replay_audit_games': audited,
              'criterion_met': success, 'decision': 'review_full_evidence' if success else 'inconclusive_or_failed_do_not_extend_automatically'}
    assert audited == spec['games_total']
    atomic_json(DEST / 'summary.json', result)
    print(json.dumps({'complete': True, 'criterion_met': success, 'games': audited}), flush=True)

if __name__ == '__main__':
    run()
