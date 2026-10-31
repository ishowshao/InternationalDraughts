from pathlib import Path
import subprocess, hashlib, json
root=Path(__file__).resolve().parents[2]
out=root/'build/alphazero-capacity'; out.mkdir(parents=True,exist_ok=True)
s=(root/'InternationalDraughts/StrongAI.swift').read_text()
# Extract only board representation, move generation and application, never evaluation/search.
a=s.index('    // Numbering is 0...49')
b=s.index('        func material',a) if '        func material' in s[a:] else -1
end=s.index('    // Exact board keys')
core=s[a:s.index('        func evaluation()',a)]+'    }\n'
# Position contains an unused inexpensive ordering method; it is never called.
e=(root/'InternationalDraughts/Engine.swift').read_text()
e=e[:e.index('    // MARK: - AI: minimax')]+ '\n}\n'
(out/'Rules.swift').write_text(e+'\nenum StrongAI {\n'+core+'\n}\n')
subprocess.run(['swiftc','-O','-emit-library',str(out/'Rules.swift'),str(root/'Benchmarks/alphazero-capacity/Bridge.swift'),'-o',str(out/'rules.dylib')],check=True)
(out/'source-hashes.json').write_text(json.dumps({p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in ['InternationalDraughts/Engine.swift','InternationalDraughts/StrongAI.swift']},indent=2))

subprocess.run(['swiftc','-O',str(root/'Benchmarks/alphazero-capacity/thermal.swift'),'-o',str(out/'thermal')],check=True)
