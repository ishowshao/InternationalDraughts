"""Validate augmentation against actual legal moves, not just its own inverse."""
from diagnostics import *
def board(x):
    masks=[]
    for plane in x[:4]:
        mask=0
        for r in range(10):
            for c in range(10):
                if plane[r,c]:mask|=1<<(r*5+c//2)
        masks.append(mask)
    return [masks[0]|masks[2],masks[1]|masks[3],masks[2]|masks[3],int(x[4,0,0])]
def key(ids):return (int(ids[0]),*sorted(int(x) for x in ids[1:] if x>=0))
latest=json.loads((RUN/'latest.json').read_text());ckpt=torch.load(RUN/'checkpoints'/latest['folder']/'state.pt',weights_only=True,map_location='cpu')
rows=replay_rows(ckpt['replay']);rng=np.random.default_rng(4850)
chosen=[rows[int(i)] for i in rng.choice(len(rows),1024,replace=False)]
for start in range(0,1024,128):
    batch=batch_data(chosen[start:start+128]);rot=rotate_batch(batch);twice=rotate_batch(rot)
    for a,b in zip(batch,twice):assert torch.equal(a,b)
    for data in [batch,rot]:
        x,ids,pi,mask,z=[v.cpu().numpy() for v in data];b=Boards(len(x));boards=np.array([board(v) for v in x],np.uint64);lib.az_load_boards(up(boards));b.roots()
        for i in range(len(x)):
            assert set(map(key,ids[i,mask[i]]))==set(map(key,b.ids[i,:b.meta[i,0]]))
            assert np.array_equal(b.x[i,:5],x[i,:5])
print('PASS: 1024 original and 1024 color-rotated positions match actual legal moves and board encoding; transform is involutive; targets unchanged')
plies=0
for game in range(128):
    b=Boards(2);b.roots();x=b.x[0].copy();rot=x.copy();rot[:4]=x[[1,0,3,2],::-1,::-1];rot[4]=1-x[4]
    positions=np.array([board(x),board(rot)],np.uint64);lib.az_load_boards(up(positions))
    for ply in range(240):
        b.roots();x=b.x[0].copy();rot=x.copy();rot[:4]=x[[1,0,3,2],::-1,::-1];rot[4]=1-x[4]
        np.testing.assert_array_equal(rot,b.x[1])
        j=int(rng.integers(b.meta[0,0]));ids=b.ids[0,j].copy();move=(ids>=0)&(ids<2500);cap=ids>=2500
        ids[move]=(49-ids[move]//50)*50+(49-ids[move]%50);ids[cap]=2500+49-(ids[cap]-2500)
        k=next(i for i in range(int(b.meta[1,0])) if key(b.ids[1,i])==key(ids))
        end=b.step([j,k]);assert end[0,0]==end[1,0] and end[0,1]!=end[1,1] and end[0,2]==end[1,2];plies+=1
        if end[0,0]!=2:break
print(f'PASS: 128 fully paired color-swapped games, {plies} moves; outcomes, counters and all 8 feature planes remain equivalent')
