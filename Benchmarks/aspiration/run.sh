#!/bin/zsh
set -euo pipefail
cd "${0:A:h}/../.."
mkdir -p build/strict-window
python3 - <<'PY'
from pathlib import Path
s=Path('InternationalDraughts/StrongAI.swift').read_text()
assert s.count('Int(cached.depth) >= depth') == 1
s=s.replace('StrongAI','StrictWindowAI').replace('Int(cached.depth) >= depth','Int(cached.depth) == depth')
Path('build/strict-window/StrictWindowAI.swift').write_text(s)
Path('build/strict-window/main.swift').write_text(Path('Benchmarks/aspiration/main.swift').read_text().replace('StrongAI','StrictWindowAI'))
PY
sources=(InternationalDraughts/Engine.swift InternationalDraughts/AdvancedAI.swift InternationalDraughts/StrongAI.swift InternationalDraughts/PatternEvaluation.swift InternationalDraughts/KingEvaluation.swift InternationalDraughts/PhaseWidePatternEvaluation.swift)
swiftc -O $sources Benchmarks/aspiration/main.swift -o build/aspiration-check
swiftc -O $sources build/strict-window/StrictWindowAI.swift build/strict-window/main.swift -o build/strict-window-check
cp InternationalDraughts/{DraughtsPatterns,KingEvaluation,PhaseWidePatterns}.bin build/
build/strict-window-check build/search-calibration-positions.txt --strict > Benchmarks/aspiration-strict-results.json
build/aspiration-check build/search-calibration-positions.txt > Benchmarks/aspiration-results.json
