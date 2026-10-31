#!/bin/zsh
set -euo pipefail
cd "${0:A:h}/.."
mkdir -p build
swiftc -O InternationalDraughts/Engine.swift InternationalDraughts/AdvancedAI.swift InternationalDraughts/StrongAI.swift InternationalDraughts/PatternEvaluation.swift InternationalDraughts/KingEvaluation.swift Benchmarks/experiments/phase/PhasePatternEvaluation.swift InternationalDraughts/PhaseWidePatternEvaluation.swift Benchmarks/experiments/wide/WidePatternEvaluation.swift \
  Benchmarks/MasterV1.swift Benchmarks/PatternEvaluationV1.swift Benchmarks/LegacyEngine.swift Benchmarks/ScanOpponent.swift Benchmarks/main.swift -o build/ai-benchmark
cp InternationalDraughts/DraughtsPatterns.bin build/DraughtsPatterns.bin
cp InternationalDraughts/KingEvaluation.bin build/KingEvaluation.bin
cp Benchmarks/experiments/wide/WidePatterns.bin build/WidePatterns.bin
cp Benchmarks/experiments/phase/PhasePatterns.bin build/PhasePatterns.bin
cp InternationalDraughts/PhaseWidePatterns.bin build/PhaseWidePatterns.bin
build/ai-benchmark "$@"
