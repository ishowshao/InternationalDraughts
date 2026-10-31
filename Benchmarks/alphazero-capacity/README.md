# Local AlphaZero capacity pilot

Standalone benchmark; no App engine replacement and no Scan/teacher labels.
Generated native rules library and Python environment live in ignored `build/alphazero-capacity`.

## Run

```sh
python3 Benchmarks/alphazero-capacity/build.py
python3 -m venv build/alphazero-capacity/venv
build/alphazero-capacity/venv/bin/pip install torch numpy
build/alphazero-capacity/venv/bin/python Benchmarks/alphazero-capacity/benchmark.py --tag small --seconds 180
```

Native Swift PUCT selects leaves across concurrent games; a PyTorch MPS residual policy/value
network evaluates a batch. Each simulation backs up values with alternating player perspective.
Roots receive Dirichlet noise; first 30 plies sample visit distributions. Full-game outcomes
supply value targets; root visits supply legal-action policy targets. AdamW updates both heads;
a checkpoint is saved/reloaded and the updated network plays new games.

Each legal full move has a structured policy score: from/to logit plus the sum of logits for
captured squares (2550 network outputs). This distinguishes different captured sets even when
endpoints coincide. Different paths producing the same successor are equivalent actions.
Training softmax is over legal full moves, not over arbitrary board squares.

Eight input planes: white men, black men, white kings, black kings, side to move, quiet-king
counter, current-position repetition count, reduced-material draw countdown. Native search
retains exact history. Network history representation is abbreviated, not a full Markov state.

All games start from the standard initial position. No opening book, pretrained weights,
heuristic evaluation, Scan data, or endgame database is loaded. Captures and applications are
cross-checked on 5000 deterministic positions against the App's array rules implementation.
Search perspective backup also has an assertion. Draws use threefold, 50 king-only quiet plies,
and reduced-material deadlines (32/10 plies). No-legal-move loss takes precedence. A 240-ply
operational cap discards the unfinished game's targets; it does not assign a draw label.

## Measurement boundaries

- Float32; inference evaluation mode; training BatchNorm; 3 optimizer warmup steps excluded.
- GPU inference microbenchmark excludes CPU tree work. Do not use it as self-play capacity.
- End-to-end timing includes tree traversal/generation, CPU/GPU transfers, batch inference,
  sampling and terminal sample creation. Replay compression and checkpoint writes are reported
  separately, as are training and the subsequent updated-model self-play phase.
- Fresh search tree each real move, with history retained; no transposition/inference cache.
- `--workers 1` uses a single CPU selection lane; `--workers 2` enables system-managed Swift
  concurrentPerform across games (2 is a boolean switch, not a two-thread limit).
- No strength claim: short training on few games measures throughput and pipeline correctness.
  Later strong-policy positions, longer games, larger search budgets and OS contention can
  change throughput and effective data quality.
- Raw results, configuration and 30-second throughput windows are in `result-*.json`.

## Reproduce the measured matrix

Use Python 3.14 and the pinned `requirements-lock.txt`. Run the suites sequentially:

```sh
build/alphazero-capacity/venv/bin/pip install -r Benchmarks/alphazero-capacity/requirements-lock.txt
build/alphazero-capacity/venv/bin/python Benchmarks/alphazero-capacity/test_pipeline.py
caffeinate -i build/alphazero-capacity/venv/bin/python Benchmarks/alphazero-capacity/run_suite.py
caffeinate -i build/alphazero-capacity/venv/bin/python Benchmarks/alphazero-capacity/run_tuning.py
python3 Benchmarks/alphazero-capacity/summarize.py
```

`small-serial` is a separate first baseline (90 seconds self-play, 20 training, 45 updated
self-play). Results from the first baselines predate extra per-window timing/thermal counters;
raw JSON records source hashes for each run. The rules library and architecture are unchanged
across all measured cases. Native sources never call the existing evaluation function.

This is a **bounded capacity pilot**, not an unattended long-running trainer. Samples are
accumulated in RAM, checkpoints contain network weights/buffers only, and there is no bounded
replay queue, optimizer/RNG resume, champion evaluation or multi-day crash recovery. Do not
interpret the duration argument as a ready-to-use multi-day training system. Those are further
engineering tasks. Replay writes are timed; training reads the in-memory samples, not disk.
Network inference caches, tree reuse, forced-move shortcuts, FP16 and asynchronous inference
pipelines are not implemented, so measured capacity is an achieved baseline, not a hardware ceiling.

Draw rules reference: [FMJD Annex 1](https://www.fmjd.org/docs/Annex_1.pdf).

Post-measurement safety change: `az_noise` now checks the existing `maxMoves` bound before
reading the noise buffer; previously the same bound was checked by `az_roots` later in the
move. No measured run hit that bound. This added assertion does not change move selection,
network code or data targets; result JSON retains the original measured source hashes.
