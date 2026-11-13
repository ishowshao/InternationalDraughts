"""Search-proven terminal propagation; no tablebase, tactical labels or teacher."""
import sys,ctypes,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import runtime as rt
BUILD=rt.ROOT/'build/alphazero-continuation'
ORIGINAL_SEARCH=rt.Boards.search
class SearchModel:
    def __init__(self,model,solver=True):self.model=model;self.solver=solver
    @property
    def cache_model(self):return self.model
    def eval(self):self.model.eval();return self
    def __call__(self,x):return self.model(x)
def install_control():
    def controlled(self,groups,sims,rng=None):
        flags=rt.np.ones(self.n,rt.np.int32)
        for model,mask in groups:flags[mask]=int(getattr(model,'solver',True))
        rt.lib.az_solver_flags(rt.ip(flags))
        return ORIGINAL_SEARCH(self,groups,sims,rng)
    rt.Boards.search=controlled
def replace_once(s,a,b):
    assert s.count(a)==1,a
    return s.replace(a,b)
def build():
    BUILD.mkdir(parents=True,exist_ok=True)
    source=(rt.ROOT/'Benchmarks/alphazero-learning/Native.swift').read_text()
    source=replace_once(source,'    var terminal: Double? = nil','''    var terminal: Double? = nil
    var solved: Double? = nil
    func updateSolved() {
        if solved != nil {return}
        if let terminal=terminal {solved=terminal;return}
        guard expanded && children.count==moves.count else {return}
        var allKnown=true;var minimum=1.0
        for child in children {
            guard let value=child?.solved else {allKnown=false;continue}
            if value == -1 {solved=1;return}
            minimum=min(minimum,value)
        }
        if allKnown {solved = -minimum}
    }''')
    source=replace_once(source,'final class Game {','final class Game {\n    var useSolver=true')
    source=replace_once(source,'    }\n    func expand(_ logits:', '        solved=terminal\n    }\n    func expand(_ logits:')
    source=replace_once(source,'for (n,i) in path.reversed() {v = -v; n.visits[i]+=1; n.sums[i]+=v}',
        'for (n,i) in path.reversed() {v = -v; n.visits[i]+=1; n.sums[i]+=v; if useSolver {n.updateSolved(); if let known=n.solved {v=known}}}')
    source=replace_once(source,'while n.expanded && n.terminal == nil {','while n.expanded && n.terminal == nil && (!useSolver || n === root || n.solved == nil) {')
    source=replace_once(source,'            for i in n.moves.indices {\n                let q=', '''            let forceWin=useSolver && n.children.contains {$0?.solved == -1}
            let avoidLoss=useSolver && n.children.contains {$0?.solved != 1}
            for i in n.moves.indices {
                if forceWin && n.children[i]?.solved != -1 {continue}
                if !forceWin && avoidLoss && n.children[i]?.solved == 1 {continue}
                let q=''')
    source=replace_once(source,'if let v=n.terminal {backup(v);leaf=nil;return nil}','if let v=(useSolver ? n.solved : n.terminal) {backup(v);leaf=nil;return nil}')
    source=replace_once(source,'child.expanded=false;child.children=[];child.visits=[];child.sums=[];child.priors=[]','child.expanded=false;child.children=[];child.visits=[];child.sums=[];child.priors=[];child.solved=child.terminal')
    source=replace_once(source,'        for j in n.moves.indices {\n            let m=n.moves[j];let off=', '''        let wins=(n.expanded && games[g].useSolver) ? n.moves.indices.filter {n.children[$0]?.solved == -1} : []
        let decisive=wins.max {n.visits[$0] < n.visits[$1]}
        for j in n.moves.indices {
            let m=n.moves[j];let off=''')
    source=replace_once(source,'target[g*maxMoves+j]=n.expanded ? Float(n.visits[j]):0','target[g*maxMoves+j]=n.expanded ? (decisive != nil ? (j == decisive! ? Float(n.visits.reduce(0,+)):0) : Float(n.visits[j])):0')
    source=source.replace('@_cdecl("az_baseline")','@_cdecl("az_material_baseline")')
    source+='''
@_cdecl("az_baseline") public func appOrMaterial(_ depth:Int32,_ choices:UnsafeMutablePointer<Int32>) {
    if depth != -2 {baseline(depth,choices);return}
    for i in games.indices where enabled[i] {
        let p=games[i].root.pos; var board=Board(repeating:nil,count:100)
        for sq in 0..<50 {let b:UInt64=1<<sq
            if p.white & b != 0 {board[StrongAI.index(sq)]=Piece(color:.white,king:p.kings & b != 0)}
            if p.black & b != 0 {board[StrongAI.index(sq)]=Piece(color:.black,king:p.kings & b != 0)}
        }
        let move=Engine.chooseAIMove(board:board,difficulty:.easy,color:p.blackTurn ? .black:.white)!
        choices[i]=Int32(games[i].root.moves.firstIndex(of:StrongAI.CompactMove(move))!)
    }
}
@_cdecl("az_solved") public func solvedRoots(_ out:UnsafeMutablePointer<Int32>) {
    for i in games.indices {out[i]=Int32(games[i].root.solved ?? 2)}
}
@_cdecl("az_solver_flags") public func solverFlags(_ flags:UnsafePointer<Int32>) {
    for i in games.indices {games[i].useSolver = flags[i] != 0}
}
func verifySolvedTree(_ n:Node) -> Bool {
    guard let value=n.solved else {return true}
    if let terminal=n.terminal {return terminal == value}
    guard n.expanded && n.children.count == n.moves.count else {return false}
    if value == 1 {return n.children.contains {child in
        guard let child=child, child.solved == -1 else {return false};return verifySolvedTree(child)
    }}
    return n.children.allSatisfy {child in
        guard let child=child, let v=child.solved, v >= 0 else {return false}
        return verifySolvedTree(child)
    } && n.children.compactMap {$0?.solved}.min() == -value
}
@_cdecl("az_validate_solved") public func validateSolved() -> Int32 {
    return games.allSatisfy {verifySolvedTree($0.root)} ? 1:0
}
// Independent post-search tree walk: ignore cached proof flags, use only terminals.
func treeOutcome(_ n:Node) -> Int {
    if let terminal=n.terminal {return Int(terminal)}
    if !n.expanded {return 2}
    let values=n.children.map {child in child.map {treeOutcome($0)} ?? 2}
    if values.contains(-1) {return 1}
    if values.contains(2) {return 2}
    return -(values.min()!)
}
@_cdecl("az_choice_proof") public func choiceProof(_ out:UnsafeMutablePointer<Int32>) {
    for i in games.indices {
        let n=games[i].root
        guard n.expanded else {out[i]=2;continue}
        let wins=games[i].useSolver ? n.moves.indices.filter {n.children[$0]?.solved == -1} : []
        let eligible=wins.isEmpty ? Array(n.moves.indices):wins
        var best=eligible[0]
        for j in eligible.dropFirst() {if n.visits[j]>n.visits[best] {best=j}}
        out[i]=Int32(n.children[best].map {v in let r=treeOutcome(v);return r == 2 ? 2:-r} ?? 2)
    }
}
'''
    strong=(rt.ROOT/'InternationalDraughts/StrongAI.swift').read_text();a=strong.index('    // Numbering is 0...49')
    core=strong[a:strong.index('        func evaluation()',a)]+'    }\n'
    stubs='''
    final class Session {}
    static func chooseMove(board: Board, color: PieceColor, session: Session?) -> (move: Move?, unused: Bool) { fatalError("Master not enabled") }
}
enum AdvancedAI {
    static func chooseMove(board: Board, color: PieceColor) -> (move: Move?, unused: Bool) { fatalError("Hard not enabled") }
}
'''
    (BUILD/'Position.swift').write_text('import Foundation\nenum StrongAI {\n'+core+stubs)
    (BUILD/'Native.swift').write_text(source)
    subprocess.run(['swiftc','-O','-emit-library','-module-name','AZContinuation',str(rt.ROOT/'InternationalDraughts/Engine.swift'),str(BUILD/'Position.swift'),str(BUILD/'Native.swift'),'-o',str(BUILD/'rules.dylib')],check=True)
def activate():
    old=rt.lib;lib=ctypes.CDLL(str(BUILD/'rules.dylib'))
    for name in dir(old):
        if name.startswith('az_'):
            a=getattr(old,name);b=getattr(lib,name);b.argtypes=a.argtypes;b.restype=a.restype
    lib.az_solved.argtypes=[ctypes.POINTER(ctypes.c_int32)]
    lib.az_solver_flags.argtypes=[ctypes.POINTER(ctypes.c_int32)]
    lib.az_validate_solved.argtypes=[];lib.az_validate_solved.restype=ctypes.c_int32
    lib.az_choice_proof.argtypes=[ctypes.POINTER(ctypes.c_int32)]
    rt.lib=lib;return old,lib
if __name__=='__main__':build()
