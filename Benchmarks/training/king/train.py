import numpy as np, json, hashlib, sys
from pathlib import Path
from scipy.linalg import solve
raw=np.fromfile(sys.argv[1],dtype='<f4').reshape(-1,192)
x=raw[:,:189].astype(np.float64);y=raw[:,189].astype(np.float64);groups=raw[:,190].astype(np.int64)
# Hold out entire sampled games; no neighboring positions from those games in training.
validation=(groups*6364136223846793005+1442695040888963407).astype(np.uint64)%10==0
scale=np.maximum(np.sqrt(np.mean(x[~validation]**2,axis=0)),0.01)
z=x[~validation]/scale
weights=solve(z.T@z+25*np.eye(x.shape[1]),z.T@y[~validation],assume_a='pos')/scale
prediction=x[validation]@weights;error=prediction-y[validation]
out=weights.astype('<f4');Path(sys.argv[2]).write_bytes(out.tobytes())
report={'samples':len(y),'trainingPositions':int(sum(~validation)),'validationPositions':int(sum(validation)),
        'validationSplit':'whole game IDs, deterministic hash','features':189,'bytes':len(out.tobytes()),
        'validationRMSE':float(np.sqrt(np.mean(error**2))),'validationMAE':float(np.mean(abs(error))),
        'oldHandEvaluationRMSE':float(np.sqrt(np.mean((raw[validation,191]-y[validation])**2))),
        'oneManUnits':100,'ridgePenalty':25,'modelSHA256':hashlib.sha256(out.tobytes()).hexdigest(),
        'featureDataSHA256':hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest()}
Path(sys.argv[2]+'.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
