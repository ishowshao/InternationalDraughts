from pathlib import Path
import subprocess,hashlib,json
root=Path(__file__).resolve().parents[2];out=root/'build/alphazero-learning';out.mkdir(parents=True,exist_ok=True)
s=(root/'InternationalDraughts/StrongAI.swift').read_text();a=s.index('    // Numbering is 0...49');core=s[a:s.index('        func evaluation()',a)]+'    }\n'
e=(root/'InternationalDraughts/Engine.swift').read_text();e=e[:e.index('    // MARK: - AI: minimax')]+'\n}\n'
(out/'Rules.swift').write_text(e+'\nenum StrongAI {\n'+core+'\n}\n')
subprocess.run(['swiftc','-O','-emit-library',str(out/'Rules.swift'),str(root/'Benchmarks/alphazero-learning/Native.swift'),'-o',str(out/'rules.dylib')],check=True)
