"""Train-pool representation probe; no prior scored evaluation panel read."""
import pathlib,json,hashlib,collections,sys
import numpy as np
H=pathlib.Path(__file__).resolve().parent
v=H.parent;d=pathlib.Path(sys.argv[1])
def read(p):return json.loads(p.read_bytes())
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
p=read(H/'adapt07-layer-protocol.json');rec=read(d/'receipt.json');start=read(d/'start.json')
assert rec['status']=='CAPTURE_PASS' and rec['final']['usedMiB']==0 and not rec['evaluationLabelsRead']
for n,s in p['pins'].items():assert sha(H/n)==s,n
for n,s in rec['files'].items():assert sha(d/n)==s,n
assert start['protocolSHA256']==sha(H/'adapt07-layer-protocol.json')
assert start['manifestSHA256']==p['manifestSHA256'] and start['renderMetaSHA256']==p['renderMetaSHA256']
assert start['binarySHA256']==sha(H/'capture')
assert sha(d/'capture.bin')==p['priorCaptureSHA256']
rows=read(H/'adapt06-fit-train.json')['rows'];meta=read(H/'render-meta.json')
assert len(rows)==len(meta)==96 and [r['id'] for r in rows]==[r['id'] for r in meta]
assert [r['label'] for r in rows]==[r['label'] for r in meta]
labels='SOIU';y=np.array([labels.index(r['label']) for r in rows]);assert np.bincount(y).tolist()==[24]*4
groups=np.array([r['group'] for r in rows])
def claim(r):
 c=json.loads(r['request']['messages'][1]['content'])['claim'];return c['kind']+(':'+c['id'] if c['kind']=='MANDATORY' else '')
claims=np.array([claim(r) for r in rows]);assert len(set(groups))==12 and len(set(claims))==4
raw=np.memmap(d/'capture.bin',dtype='<f4',mode='r',shape=(96,2048+130560))
X=np.fromfile(d/'internal.bin',dtype='<f4').reshape(96,7,2048);assert np.isfinite(X).all()
def predict(a,train,test,mode):
 # Train-only center, row L2 norm; no learned hyperparameter.
 mu=a[train].mean(0);z=a-mu;z/=np.maximum(np.linalg.norm(z,axis=1,keepdims=True),1e-12)
 centers=np.stack([z[train][y[train]==k].mean(0) for k in range(4)])
 centers/=np.maximum(np.linalg.norm(centers,axis=1,keepdims=True),1e-12)
 return (z[test]@centers.T).argmax(1)
def metric(pred):
 conf=collections.Counter(labels[a]+'->'+labels[b] for a,b in zip(y,pred))
 return {'correct':int((y==pred).sum()),'total':96,'classes':{k:conf[k+'->'+k] for k in labels},'confusion':dict(conf),'exactGroups':sum(bool(np.all(y[groups==g]==pred[groups==g])) for g in sorted(set(groups)))}
def probe(a,folds):
 pred=np.full(96,-1)
 for g in sorted(set(folds)):
  tr=np.flatnonzero(folds!=g);te=np.flatnonzero(folds==g)
  assert len(set(groups[tr])&set(groups[te]))==0 and set(y[tr])==set(range(4))
  pred[te]=predict(a,tr,te,'fixed')
 assert (pred>=0).all()
 return metric(pred)
m={}
for n,a in zip([f'l_out-{i}' for i in p['layers']]+['result_norm'],[X[:,i,:].astype(np.float64) for i in range(7)]+[np.array(raw[:,:2048],dtype=np.float64)]):
 m[n]={'leaveGroupOut':probe(a,groups),'leaveClaimOut':probe(a,claims),'finite':True,'meanL2':float(np.linalg.norm(a,axis=1).mean())}
base=metric(np.array(raw[:,2048:])[:,[72,68,62,74]].argmax(1))
out={'schema':'dh-r55-adapt07-layer-probe-result/v1','status':'TRAIN_POOL_DIAGNOSTIC_ONLY','protocolSHA256':sha(H/'adapt07-layer-protocol.json'),'captureReceiptSHA256':sha(d/'receipt.json'),'originalCaptureBitwiseEqual':True,'rows':96,'groups':12,'claimTypes':4,'baseNativeLabels':base,'layers':m,'newModelFitUpdates':0,'qualification':'NOT_QUALIFIED','limits':'Author-controlled training pool only. Group folds exclude exact causal group; claim folds exclude all groups of one claim identity. Nearest centroid uses train-only fold statistics. Labels and lexical patterns may be correlated; decodability does not establish causal semantic knowledge or independent generalization. No layer selected for production.'}
print(json.dumps(out,indent=2))
