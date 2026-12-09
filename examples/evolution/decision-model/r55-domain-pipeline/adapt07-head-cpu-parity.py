"""Compare fixed CPU/GPU historical train-only feature pairs; no fresh panel labels."""
import pathlib,json,sys,hashlib,csv
import numpy as np
q=pathlib.Path(sys.argv[1]);v=q.parent;d=v/'r55-adapt07-layer-base-02'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(d/'internal.bin')=='cf5c9f5ed859a10884653c455327320e2c8165c473202bdc8a90999e1007ec91'
assert sha(d/'capture.bin')=='fcf15507f45042fad2429e45bd4d92052e7703823450c9f5d639547a20960dc8'
assert sha(q/'heads.json')=='19acbc803f603755d76bc08c37a1ca31d5e6b10d7be24db471c28cc5cd2cd1cc'
old=np.memmap(d/'capture.bin',dtype='<f4',mode='r',shape=(96,2048+130560))
z=np.fromfile(d/'internal.bin',dtype='<f4').reshape(96,7,2048)
idx=json.loads((q/'parity-indices.json').read_bytes());assert idx==[0,1,2,3,4,5,6,7]
x=np.fromfile(q/'parity/features.bin',dtype='<f4').reshape(8,2,2048)
scores=list(csv.DictReader((q/'parity/scores.tsv').open(),delimiter='\t'));assert len(scores)==8
b=np.array([[float(r[k]) for k in 'SOIU'] for r in scores]);g=np.array(old[idx][:,2048:])[:,[72,68,62,74]]
w=json.loads((q/'heads.json').read_bytes())['weights'];m={}
for i,(n,a) in enumerate([('block29',z[idx,4]),('final',old[idx,:2048])]):
 c=x[:,i].astype(float);a=a.astype(float);cos=np.sum(a*c,axis=1)/(np.linalg.norm(a,axis=1)*np.linalg.norm(c,axis=1))
 def predict(v):
  v=v-np.array(w[n]['center']);v/=np.maximum(np.linalg.norm(v,axis=1,keepdims=True),1e-12)
  return (v@np.array(w[n]['centroids']).T).argmax(1)
 m[n]={'minCosine':float(cos.min()),'relativeRMS':float(np.linalg.norm(c-a)/np.linalg.norm(a)),'predictionMatch':int((predict(c)==predict(a)).sum())}
out={'scope':'HISTORICAL_TRAIN_FIRST_GROUP8','nativePredictionMatch':int((b.argmax(1)==g.argmax(1)).sum()),'nativeLogitMaxAbsDiff':float(np.max(np.abs(b-g))),'heads':m,'rows':8,'gpuEquivalenceClaim':False}
# Explicit limited technical threshold, not global backend equivalence.
out['status']='CPU_PILOT_PASS' if all(a['minCosine']>.99 and a['predictionMatch']>=7 for a in m.values()) and out['nativePredictionMatch']>=7 else 'CPU_PILOT_DIFFERENCE'
print(json.dumps(out,indent=2))
