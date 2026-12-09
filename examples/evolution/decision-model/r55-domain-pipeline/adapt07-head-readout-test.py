import importlib.util,pathlib,json,sys,hashlib,time
import numpy as np
h=pathlib.Path(__file__).resolve().parent;d=pathlib.Path(sys.argv[1])
s=importlib.util.spec_from_file_location('readout',h/'adapt07-head-readout.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
w=h/'adapt07-head-weights.json';expected='19acbc803f603755d76bc08c37a1ca31d5e6b10d7be24db471c28cc5cd2cd1cc'
assert sha(d/'internal.bin')=='cf5c9f5ed859a10884653c455327320e2c8165c473202bdc8a90999e1007ec91' and sha(d/'capture.bin')=='fcf15507f45042fad2429e45bd4d92052e7703823450c9f5d639547a20960dc8'
raw=np.memmap(d/'capture.bin',dtype='<f4',mode='r',shape=(96,2048+130560))
internal=np.fromfile(d/'internal.bin',dtype='<f4').reshape(96,7,2048)
result={}
for n,a in [('block29',internal[:,4]),('final',raw[:,:2048])]:
 q=m.Readout(w,expected,n);z=q.scores(a)
 # Independent scalar cosine computation and per-row replay.
 independent=np.array([[np.dot(x-q.mu,c)/np.linalg.norm(x-q.mu) for c in q.C] for x in a.astype(np.float64)])
 err=float(np.max(np.abs(z-independent)));assert err<1e-12
 assert np.array_equal(q.predict(a),np.array([q.predict(a[i:i+1])[0] for i in range(96)]))
 for bad in [np.ones((1,2047)),np.full((1,2048),np.nan),q.mu.reshape(1,2048),np.empty((0,2048))]:
  try:q.scores(bad)
  except ValueError:pass
  else:raise AssertionError('INVALID_FEATURE_ACCEPTED')
 t=time.perf_counter()
 for i in range(100):q.scores(a)
 elapsed=time.perf_counter()-t
 result[n]={'rows':96,'scalarCosineMaxError':err,'batchSingleParity':True,'invalidFeatureRejects':4,'cpuHeadOnlyMeanBatchMs':elapsed*10,'cpuHeadOnlyMeanPerRowMs':elapsed*10/96}
try:m.Readout(w,'0'*64,'block29')
except ValueError:pass
else:raise AssertionError('BAD_HASH_ACCEPTED')
print(json.dumps({'status':'READOUT_TECH_PASS_TRAIN_REPLAY_ONLY','heads':result,'badWeightHashRejected':True,'qualification':'NOT_QUALIFIED','limits':'CPU timing only for precomputed features, no tokenization/base model/early-exit cost, train replay is not new evaluation.'},indent=2))
