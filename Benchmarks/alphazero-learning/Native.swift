import Foundation
let strideF = 800
let maxMoves = 256
final class Node {
    let pos: StrongAI.Position
    weak var parent: Node?
    let quiet: Int
    let ply: Int
    let drawDeadline: Int
    var moves: [StrongAI.CompactMove] = []
    var children: [Node?] = []
    var visits: [Int] = []
    var sums: [Double] = []
    var priors: [Double] = []
    var expanded = false
    var terminal: Double? = nil
    init(_ p: StrongAI.Position, parent: Node? = nil, move: StrongAI.CompactMove? = nil) {
        pos=p; self.parent=parent; ply=(parent?.ply ?? -1)+1
        if let par=parent, let m=move {
            quiet = m.captured == 0 && (par.pos.kings & (1 << m.from)) != 0 ? par.quiet+1 : 0
        } else { quiet=0 }
        let wc=p.white.nonzeroBitCount,bc=p.black.nonzeroBitCount
        let wk=(p.white & p.kings).nonzeroBitCount,bk=(p.black & p.kings).nonzeroBitCount
        var limit=Int.max
        if (wc==1 && wk==1 && bk>=1 && bc<=3) || (bc==1 && bk==1 && wk>=1 && wc<=3) {
            limit = max(wc,bc)<=2 ? 10:32
        }
        drawDeadline=min(parent?.drawDeadline ?? Int.max,limit==Int.max ? Int.max:ply+limit)
        moves=p.moves()
        if moves.isEmpty {terminal = -1}
        else if quiet >= 50 || ply>=drawDeadline {terminal=0}
        else {
            var count=1; var n=parent
            while let v=n {if v.pos==p {count+=1}; n=v.parent}
            if count>=3 {terminal=0}
        }
    }
    func expand(_ logits: UnsafePointer<Float>) {
        if expanded {return}
        priors=moves.map {m in
            var score=Double(logits[m.from*50+m.to]); var bits=m.captured
            while bits != 0 {let sq=bits.trailingZeroBitCount; bits &= bits-1; score += Double(logits[2500+sq])}
            return score
        }
        let mx=priors.max() ?? 0
        priors=priors.map{exp($0-mx)}; let sum=priors.reduce(0,+)
        if sum>0 {priors=priors.map{$0/sum}}
        children=Array(repeating:nil,count:moves.count)
        visits=Array(repeating:0,count:moves.count); sums=Array(repeating:0,count:moves.count)
        expanded=true
    }
}
final class Game {
    var root=Node(StrongAI.Position(Engine.initialBoard(),.white))
    // Retain past roots so repetition is visible, but release unused search branches after each move.
    var history:[Node]=[]
    var path:[(Node,Int)]=[]
    var leaf:Node?=nil
    var simulations=0
    func backup(_ value:Double) {
        var v=value
        for (n,i) in path.reversed() {v = -v; n.visits[i]+=1; n.sums[i]+=v}
        simulations+=1
    }
    func select() -> Node? {
        path=[]; var n=root
        while n.expanded && n.terminal == nil {
            let scale=sqrt(Double(n.visits.reduce(0,+)+1)); var best=0; var score = -Double.infinity
            for i in n.moves.indices {
                let q=n.visits[i]>0 ? n.sums[i]/Double(n.visits[i]) : 0
                let u=q+1.5*n.priors[i]*scale/Double(1+n.visits[i])
                if u>score {score=u;best=i}
            }
            path.append((n,best))
            if n.children[best] == nil {n.children[best]=Node(n.pos.applying(n.moves[best]),parent:n,move:n.moves[best])}
            n=n.children[best]!
        }
        if let v=n.terminal {backup(v);leaf=nil;return nil}
        leaf=n;return n
    }
}
var games:[Game]=[]
var enabled:[Bool]=[]
@_cdecl("az_init") public func initialize(_ n:Int32) {games=(0..<Int(n)).map{_ in Game()};enabled=Array(repeating:true,count:Int(n))}
func features(_ n:Node,_ p:UnsafeMutablePointer<Float>) {
    p.initialize(repeating:0,count:strideF)
    for sq in 0..<50 {let b:UInt64=1<<sq;let i=StrongAI.index(sq)
        if n.pos.white & b != 0 {p[(n.pos.kings & b != 0 ? 2:0)*100+i]=1}
        if n.pos.black & b != 0 {p[(n.pos.kings & b != 0 ? 3:1)*100+i]=1}
    }
    var repeats=0;var a=n.parent
    while let x=a {if x.pos==n.pos {repeats+=1};a=x.parent}
    for i in 0..<100 {p[400+i]=n.pos.blackTurn ? 1:0;p[500+i]=Float(n.quiet)/50;p[600+i]=Float(repeats)/3;p[700+i]=n.drawDeadline == Int.max ? 1:Float(max(0,n.drawDeadline-n.ply))/32}
}
@_cdecl("az_select") public func selectBatch(_ f:UnsafeMutablePointer<Float>,_ active:UnsafeMutablePointer<Int32>,_ workers:Int32) {
    let run:(Int)->Void = {i in
        if !enabled[i] {active[i]=0;return}
        if let n=games[i].select() {features(n,f+i*strideF);active[i]=1} else {active[i]=0}
    }
    if workers>1 {DispatchQueue.concurrentPerform(iterations:games.count,execute:run)} else {for i in games.indices {run(i)}}
}
@_cdecl("az_expand") public func expandBatch(_ logits:UnsafePointer<Float>,_ values:UnsafePointer<Float>,_ workers:Int32) {
    let run:(Int)->Void = {i in if enabled[i], let n=games[i].leaf {n.expand(logits+i*2550);games[i].backup(Double(values[i]));games[i].leaf=nil}}
    if workers>1 {DispatchQueue.concurrentPerform(iterations:games.count,execute:run)} else {for i in games.indices {run(i)}}
}
@_cdecl("az_noise") public func noise(_ noise:UnsafePointer<Float>) {
    for i in games.indices where enabled[i] {let n=games[i].root;precondition(n.moves.count<=maxMoves,"Increase maxMoves before reading root noise");let vals=(0..<n.moves.count).map{Double(noise[i*maxMoves+$0])};let sum=vals.reduce(0,+)
        if sum>0 && n.expanded {for j in n.moves.indices {n.priors[j]=0.75*n.priors[j]+0.25*vals[j]/sum}}
    }
}
// Root output: features, legal move feature ids (from-to plus captured squares), visit targets, metadata.
@_cdecl("az_roots") public func roots(_ f:UnsafeMutablePointer<Float>,_ ids:UnsafeMutablePointer<Int32>,_ target:UnsafeMutablePointer<Float>,_ meta:UnsafeMutablePointer<Int32>) {
    for g in games.indices {
        let n=games[g].root; features(n,f+g*strideF)
        precondition(n.moves.count<=maxMoves,"Increase maxMoves; never truncate legal actions")
        meta[g*4]=Int32(n.moves.count);meta[g*4+1]=n.pos.blackTurn ? 1:0;meta[g*4+2]=Int32(n.ply);meta[g*4+3]=n.terminal == nil ? 2:Int32(n.terminal!)
        for j in n.moves.indices {
            let m=n.moves[j];let off=(g*maxMoves+j)*21
            ids[off]=Int32(m.from*50+m.to)
            var b=m.captured;var k=1
            while b != 0 {let sq=b.trailingZeroBitCount;b &= b-1;ids[off+k]=Int32(2500+sq);k+=1}
            target[g*maxMoves+j]=n.expanded ? Float(n.visits[j]):0
        }
    }
}
@_cdecl("az_step") public func step(_ choices:UnsafePointer<Int32>,_ results:UnsafeMutablePointer<Int32>) {
    for i in games.indices {
        if !enabled[i] || choices[i]<0 {results[i*3]=3;continue}
        let g=games[i];let n=g.root;let j=Int(choices[i]);precondition(n.moves.indices.contains(j));let m=n.moves[j]
        let child=(n.expanded ? n.children[j]:nil) ?? Node(n.pos.applying(m),parent:n,move:m)
        n.children=[]; n.visits=[];n.sums=[];n.priors=[];n.expanded=false
        g.history.append(n);g.root=child;g.simulations=0
        // Rebuild search at each real move for stable budget accounting, retain history only.
        child.expanded=false;child.children=[];child.visits=[];child.sums=[];child.priors=[]
        results[i*3]=child.terminal == nil ? 2:Int32(child.terminal!)
        results[i*3+1]=child.pos.blackTurn ? 1:0;results[i*3+2]=Int32(child.ply)
        if child.terminal != nil || child.ply>=240 {games[i]=Game()}
    }
}
@_cdecl("az_validate") public func validate(_ count:Int32)->Int32 {
    var board=Engine.initialBoard();var color=PieceColor.white;var checked=0
    for k in 0..<Int(count) {
        let p=StrongAI.Position(board,color);let a=p.moves();let b=Engine.legalMoves(board:board,color:color)
        if Set(a.map{"\($0.from),\($0.to),\($0.captured)"}) != Set(b.map {m in let c=StrongAI.CompactMove(m);return "\(c.from),\(c.to),\(c.captured)"}) {return -1}
        checked+=1
        if a.isEmpty || k%180==179 {board=Engine.initialBoard();color = .white;continue}
        let m=b[(k*7919+17)%b.count]
        if p.applying(StrongAI.CompactMove(m)) != StrongAI.Position(Engine.applyMove(board:board,move:m),color.opponent) {return -2}
        board=Engine.applyMove(board:board,move:m);color=color.opponent
    }
    // Sign invariant: winning child is losing for the parent player.
    let g=Game();[Float](repeating:0,count:2550).withUnsafeBufferPointer {g.root.expand($0.baseAddress!)}
    g.path=[(g.root,0)];g.backup(-1)
    if g.root.sums[0] != 1 {return -3}
    return Int32(checked)
}

@_cdecl("az_enabled") public func setEnabled(_ flags:UnsafePointer<Int32>) {for i in games.indices {enabled[i]=flags[i] != 0}}
@_cdecl("az_boards") public func boards(_ out:UnsafeMutablePointer<UInt64>) {
    for i in games.indices {let p=games[i].root.pos;out[i*4]=p.white;out[i*4+1]=p.black;out[i*4+2]=p.kings;out[i*4+3]=p.blackTurn ? 1:0}
}
func position(_ data:UnsafePointer<UInt64>)->StrongAI.Position {
    var p=StrongAI.Position(Engine.initialBoard(),.white)
    p.white=data[0];p.black=data[1];p.kings=data[2];p.blackTurn=data[3] != 0
    precondition(p.white & p.black == 0 && (p.kings & ~(p.white|p.black)) == 0)
    return p
}
@_cdecl("az_load_boards") public func loadBoards(_ input:UnsafePointer<UInt64>) {
    for i in games.indices {let g=Game();g.root=Node(position(input+i*4));games[i]=g;enabled[i]=true}
}
@_cdecl("az_apply_prefix") public func applyPrefix(_ choices:UnsafePointer<Int32>) {
    for i in games.indices where choices[i]>=0 {
        let g=games[i],n=g.root;let j=Int(choices[i]);precondition(n.moves.indices.contains(j))
        g.history.append(n);g.root=Node(n.pos.applying(n.moves[j]),parent:n,move:n.moves[j])
        precondition(g.root.terminal==nil,"Opening prefix ended game")
    }
}
func material(_ p:StrongAI.Position)->Double {
    let w=p.white.nonzeroBitCount*100+(p.white & p.kings).nonzeroBitCount*200
    let b=p.black.nonzeroBitCount*100+(p.black & p.kings).nonzeroBitCount*200
    return Double(p.blackTurn ? b-w:w-b)
}
func minimax(_ n:Node,_ depth:Int,_ alpha:Double,_ beta:Double)->Double {
    if let v=n.terminal {return v*(100000+Double(depth))}
    if depth==0 {return material(n.pos)}
    var a=alpha
    for m in n.moves {let c=Node(n.pos.applying(m),parent:n,move:m);let v = -minimax(c,depth-1,-beta,-a);if v>a {a=v};if a>=beta {break}}
    return a
}
@_cdecl("az_baseline") public func baseline(_ depth:Int32,_ choices:UnsafeMutablePointer<Int32>) {
    for i in games.indices where enabled[i] {
        let n=games[i].root;var best = -Double.infinity;var index=0
        for j in n.moves.indices {let m=n.moves[j];let child=Node(n.pos.applying(m),parent:n,move:m);let value = -minimax(child,max(0,Int(depth)-1),-Double.infinity,Double.infinity)
            if value>best {best=value;index=j}
        }
        choices[i]=Int32(index)
    }
}
// Three-valued exact bounded terminal proof. 2 means unknown within the horizon.
func proof(_ n:Node,_ depth:Int,_ budget:inout Int)->Int {
    budget-=1;if budget<0 {return 2}
    if let v=n.terminal {return Int(v)}
    if depth==0 {return 2}
    var unknown=false;var draw=false
    for m in n.moves {let c=Node(n.pos.applying(m),parent:n,move:m);let q=proof(c,depth-1,&budget)
        if q == -1 {return 1};if q==2 {unknown=true};if q==0 {draw=true}
    }
    return unknown ? 2:(draw ? 0:-1)
}
func winning(_ n:Node,_ depth:Int,_ budget:inout Int)->[Int] {
    var result:[Int]=[]
    for j in n.moves.indices {let m=n.moves[j];let c=Node(n.pos.applying(m),parent:n,move:m)
        if proof(c,depth-1,&budget) == -1 {result.append(j)}
    }
    return result
}
@_cdecl("az_proof") public func verifyProof(_ board:UnsafePointer<UInt64>,_ depth:Int32,_ flags:UnsafeMutablePointer<Int32>)->Int32 {
    let n=Node(position(board));var budget=200000
    for j in winning(n,Int(depth),&budget) {flags[j]=1}
    return budget<0 ? -1:Int32(n.moves.count)
}
@_cdecl("az_make_puzzles") public func makePuzzles(_ seed:UInt64,_ count:Int32,_ depth:Int32,_ out:UnsafeMutablePointer<UInt64>,_ flags:UnsafeMutablePointer<Int32>)->Int32 {
    var rng=seed;func next(_ n:Int)->Int {rng=rng &* 6364136223846793005 &+ 1442695040888963407;return Int((rng>>32)%UInt64(n))}
    var found=0;var seen=Set<String>()
    for _ in 0..<100000 {
        var p=StrongAI.Position(Engine.initialBoard(),.white);p.white=0;p.black=0;p.kings=0;p.blackTurn=next(2)==1
        for color in 0..<2 {for _ in 0..<(1+next(2)) {
            var sq=next(50);while p.occupied & (1<<sq) != 0 {sq=next(50)}
            if color==0 {p.white |= 1<<sq}else{p.black |= 1<<sq}
            if next(3)==0 || (color==0 && sq<5) || (color==1 && sq>=45) {p.kings |= 1<<sq}
        }}
        let key="\(p.white),\(p.black),\(p.kings),\(p.blackTurn)"
        if seen.contains(key) {continue}
        let n=Node(p);if n.terminal != nil || n.moves.count<2 || n.moves.count>maxMoves {continue}
        var budget=20000
        if !winning(n,max(1,Int(depth)-2),&budget).isEmpty || budget<0 {continue}
        let wins=winning(n,Int(depth),&budget)
        if budget<0 || wins.isEmpty || wins.count==n.moves.count {continue}
        seen.insert(key);out[found*4]=p.white;out[found*4+1]=p.black;out[found*4+2]=p.kings;out[found*4+3]=p.blackTurn ? 1:0
        for j in wins {flags[found*maxMoves+j]=1}
        found+=1;if found==Int(count) {break}
    }
    return Int32(found)
}
