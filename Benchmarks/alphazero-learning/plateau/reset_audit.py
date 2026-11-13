"""Exercise truncation reset using an isolated native test build, no model/GPU.

Only ply mutability and a test setter are added to the generated continuation
source. This is a branch invariant test, not proof of full legal trajectories.
The production dylib and the active experiment sources are never changed.
"""
from diagnostics import *
import ctypes,subprocess
import runtime as rt
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'continuation'))
from search import activate

def main():
    activate();production=ROOT/'build/alphazero-continuation'
    dest=ROOT/'build/alphazero-reset-audit';dest.mkdir(exist_ok=True)
    source=(production/'Native.swift').read_text()
    assert source.count('    let ply: Int')==1
    source=source.replace('    let ply: Int','    var ply: Int')
    source+='''
@_cdecl("az_test_set_ply") public func testSetPly(_ value:Int32) {
    for g in games {g.root.ply=Int(value)}
}
'''
    (dest/'Native.swift').write_text(source)
    subprocess.run(['swiftc','-O','-emit-library','-module-name','AZResetAudit',
        str(ROOT/'InternationalDraughts/Engine.swift'),str(production/'Position.swift'),
        str(dest/'Native.swift'),'-o',str(dest/'rules.dylib')],check=True)
    previous=rt.lib;test=ctypes.CDLL(str(dest/'rules.dylib'))
    for name in dir(previous):
        if name.startswith('az_'):
            old=getattr(previous,name);new=getattr(test,name);new.argtypes=old.argtypes;new.restype=old.restype
    test.az_test_set_ply.argtypes=[ctypes.c_int32];rt.lib=test
    checked=0
    for n,slot in [(1,0),(128,0),(128,127)]:
        b=Boards(n);b.roots();initial=b.x.copy()
        mask=np.zeros(n,bool);mask[slot]=True;b.enable(mask)
        for repeat in range(10):
            test.az_test_set_ply(239)
            choices=np.full(n,-1,np.int32);choices[slot]=0
            end=b.step(choices);assert tuple(end[slot])==(2,1,240),end[slot]
            b.roots();assert tuple(b.meta[slot,1:])==(0,0,2)
            assert np.array_equal(b.x[slot],initial[slot])
            assert b.meta[slot,0]==9
            checked+=1
    result={'audit':'PASS','truncation_resets_checked':checked,
        'coverage':'single board and isolated first/last active slots in 128 boards; 10 consecutive truncation resets each',
        'verified':'all eight feature planes, side, ply, legal move count and status reset exactly',
        'limitation':'test-only ply injection; not an end-to-end 240-ply trajectory test',
        'test_source_sha256':hashlib.sha256(source.encode()).hexdigest(),
        'production_library_sha256':hashlib.sha256((production/'rules.dylib').read_bytes()).hexdigest()}
    atomic_json(OUT/'search-study/reset-audit.json',result);print(json.dumps(result))

if __name__=='__main__':main()
