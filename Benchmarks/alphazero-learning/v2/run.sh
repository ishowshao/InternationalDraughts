#!/bin/sh
# Start or resume the v2 from-zero run (1k/5k/10k/20k/30k). Extra arguments go to runner.py.
set -eu
cd "$(dirname "$0")/../../.."
case " $* " in *" --run-dir "*) ;; *) set -- --run-dir Benchmarks/alphazero-learning/runs/v2-30k "$@" ;; esac
exec caffeinate -i build/alphazero-capacity/venv/bin/python -u Benchmarks/alphazero-learning/v2/runner.py "$@"
