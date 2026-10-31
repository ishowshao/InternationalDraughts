#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
exec python3 Benchmarks/alphazero-learning/continuation/launch.py "$@"
