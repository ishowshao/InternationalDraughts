"""Evaluate the frozen 10k network against the actual Engine.chooseAIMove(.easy).
Builds an isolated bridge; does not modify training sources or checkpoints.
"""
import ctypes,hashlib,json,subprocess,time,sys
from pathlib import Path
import runtime as rt
from report import matchup

ROOT=rt.ROOT
BUILD=ROOT/'build/alphazero-app-easy';BUILD.mkdir(parents=True,exist_ok=True)
RUN=ROOT/'Benchmarks/alphazero-learning/runs/pilot-10k'
OUT=RUN/'app-easy-evaluation';OUT.mkdir(exist_ok=True)
engine=ROOT/'InternationalDraughts/Engine.swift'
strong=(ROOT/'InternationalDraughts/StrongAI.swift').read_text()
a=strong.index('    // Numbering is 0...49')
core=strong[a:strong.index('        func evaluation()',a)]+'    }\n'
# Only unreachable hard/master dependencies are stubbed. Engine.swift is compiled verbatim.
stubs='''
    final class Session {}
    static func chooseMove(board: Board, color: PieceColor, session: Session?) -> (move: Move?, unused: Bool) { fatalError("Master must not run in Easy exam") }
}
enum AdvancedAI {
    static func chooseMove(board: Board, color: PieceColor) -> (move: Move?, unused: Bool) { fatalError("Hard must not run in Easy exam") }
}
'''
(BUILD/'Position.swift').write_text('import Foundation\nenum StrongAI {\n'+core+stubs)
native=ROOT/'Benchmarks/alphazero-learning/Native.swift'
(BUILD/'Native.swift').write_text(native.read_text().replace('@_cdecl("az_baseline")','@_cdecl("az_material_baseline")'))
bridge='''
import Foundation
@_cdecl("az_baseline") public func appEasy(_ depth:Int32,_ choices:UnsafeMutablePointer<Int32>) {
    precondition(depth == 2)
    for i in games.indices where enabled[i] {
        let p=games[i].root.pos
        var board=Board(repeating:nil,count:100)
        for sq in 0..<50 {
            let bit:UInt64=1<<sq
            if p.white & bit != 0 {board[StrongAI.index(sq)]=Piece(color:.white,king:p.kings & bit != 0)}
            if p.black & bit != 0 {board[StrongAI.index(sq)]=Piece(color:.black,king:p.kings & bit != 0)}
        }
        guard let move=Engine.chooseAIMove(board:board,difficulty:.easy,color:p.blackTurn ? .black:.white),
              let index=games[i].root.moves.firstIndex(of:StrongAI.CompactMove(move)) else {
            fatalError("App Easy move does not match native legal moves")
        }
        choices[i]=Int32(index)
    }
}
'''
(BUILD/'Easy.swift').write_text(bridge)
subprocess.run(['swiftc','-O','-emit-library','-module-name','AppEasyExam',str(engine),str(BUILD/'Position.swift'),str(BUILD/'Native.swift'),str(BUILD/'Easy.swift'),'-o',str(BUILD/'rules.dylib')],check=True)
lib=ctypes.CDLL(str(BUILD/'rules.dylib'))
for name in dir(rt.lib):
    if name.startswith('az_'):
        old=getattr(rt.lib,name);new=getattr(lib,name);new.argtypes=old.argtypes;new.restype=old.restype
rt.lib=lib
assert lib.az_validate(5000)==5000
rt.torch.set_num_threads(4)
model=rt.load_model(RUN/'models/10000.pt')
suite=json.loads((RUN/'suite.json').read_text())
manifest={'model_hash':rt.model_hash(model),'engine_sha256':hashlib.sha256(engine.read_bytes()).hexdigest(),
          'native_sha256':hashlib.sha256(native.read_bytes()).hexdigest(),'suite_hash':rt.digest(suite),
          'opponent':'Engine.chooseAIMove(difficulty: .easy), compiled verbatim; original random tie-break',
          'simulations':128,'pairs':64,'max_plies':240,'bridge':bridge}
path=OUT/'manifest.json'
if path.exists():assert json.loads(path.read_text())==manifest,'Source/config changed; preserve old exam'
else:rt.atomic_json(path,manifest)
for f in [engine,BUILD/'Position.swift',BUILD/'Native.swift',BUILD/'Easy.swift',Path(__file__)]:
    (OUT/f.name).write_bytes(f.read_bytes())
records=[]
for start in range(0,64,16):
    path=OUT/f'batch-{start:04d}.json'
    if path.exists():batch=json.loads(path.read_text());assert batch['manifest_hash']==rt.digest(manifest)
    else:
        print(json.dumps({'kind':'evaluating_app_easy','pairs_finished':start,'pairs_total':64}),flush=True)
        batch={'manifest_hash':rt.digest(manifest),**rt.arena_batch(model,2,suite['openings'][start:start+16],128,start)}
        rt.atomic_json(path,batch)
    records+=batch['games']
result=matchup(records)
# Replay every record without neural inference and verify terminal score.
for g in records:
    b=rt.Boards(1);b.prefixes([g['prefix']])
    for j,c in enumerate(g['moves']):
        b.roots();assert 0<=c<int(b.meta[0,0]);end=b.step([c])[0]
        assert j==len(g['moves'])-1 or (end[0]==2 and end[2]<240)
    outcome,turn,ply=map(int,end)
    score=None if outcome==2 else (.5 if outcome==0 else float((outcome==1)==(turn==g['candidate_color'])))
    assert score==g['score'] and ply==g['plies'] and (outcome!=2 or ply==240)
result['by_color']={str(c):{k:sum(g['score']==v for g in records if g['candidate_color']==c) for k,v in [('wins',1),('draws',.5),('losses',0),('unresolved',None)]} for c in [0,1]}
result['replay_audit']='PASS: all 128 games';result['manifest_hash']=rt.digest(manifest)
rt.atomic_json(OUT/'summary.json',result)
print(json.dumps({k:v for k,v in result.items() if k not in ['pair_lower','pair_upper']},ensure_ascii=False),flush=True)
