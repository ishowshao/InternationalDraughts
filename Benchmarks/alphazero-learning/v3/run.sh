#!/bin/sh
# Start or resume the v3 from-zero run (root values in the value target). Extra arguments go to train.py.
set -eu
cd "$(dirname "$0")/../../.."
case " $* " in *" --run-dir "*) ;; *) set -- --run-dir Benchmarks/alphazero-learning/runs/v3-50k "$@" ;; esac
exec caffeinate -i build/alphazero-capacity/venv/bin/python -u Benchmarks/alphazero-learning/v3/train.py "$@"
