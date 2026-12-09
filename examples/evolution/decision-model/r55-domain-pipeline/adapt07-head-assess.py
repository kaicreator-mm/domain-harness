"""Fixed paired author-control scoring. No model fitting on new panel."""
import pathlib,json,hashlib,sys,csv,collections,math
import numpy as np
H=pathlib.Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
p=read(H/'adapt07-head-protocol.json')
for n,z in p['pins'].items():assert sha(H/n)==z,n
assert sha(H/'adapt07-head-reference.json')==p['referenceSHA256'] and sha(H/'adapt07-head-weights.json')==p['headSHA256']
src=read(H/'adapt07-head-visible.json')['rows'];r=read(H/'adapt07-head-reference.json');ref=r['rows'];heads=read(H/'adapt07-head-weights.json')
assert len(src)==len(ref)==64 and [x['id'] for x in src]==[x['id'] for x in ref]
labels='SOIU';y=np.array([labels.index(x['label']) for x in ref]);assert np.bincount(y).tolist()==[16]*4
assert len(r['groups'])==8 and all(len(g['members'])==8 for g in r['groups'])
g=np.array([x['group'] for x in ref]);f=np.array([x['family'] for x in ref]);lang=np.array([x['language'] for x in ref])
def metric(b,idx):
 a=y[idx];z=b[idx];conf=collections.Counter(labels[i]+'->'+labels[j] for i,j in zip(a,z))
 return {'correct':int((a==z).sum()),'total':len(a),'classes':{k:{'correct':conf[k+'->'+k],'total':int((a==i).sum())} for i,k in enumerate(labels)},'confusion':dict(conf)}
def allmetrics(b):
 assert b.shape==(64,) and ((b>=0)&(b<4)).all()
 pairs=[]
 for group in sorted(set(g)):
  for l in ('en','zh'):
   i=np.flatnonzero((g==group)&(lang==l)&(y==0));j=np.flatnonzero((g==group)&(lang==l)&(y==1));assert len(i)==len(j)==1
   pairs.append((int(i[0]),int(j[0])))
 return {'all':metric(b,np.arange(64)),'families':{k:metric(b,np.flatnonzero(f==k)) for k in sorted(set(f))},'exactGroups':sum(bool(np.all(b[g==k]==y[g==k])) for k in sorted(set(g))),'polarityPairsBothCorrect':sum(bool(b[i]==0 and b[j]==1) for i,j in pairs),'polarityPairsDifferentPredictions':sum(bool(b[i]!=b[j]) for i,j in pairs),'polarityPairsTotal':len(pairs)}
def span(row):return json.loads(row['request']['messages'][1]['content'])['span']['text'].casefold()
# Fixed order-insensitive char-unigram baseline, trained solely on old 96 fit rows.
train=read(H/'adapt06-fit-train.json')['rows'];assert sha(H/'adapt06-fit-train.json')==heads['trainSHA256']
vocab=sorted(set(''.join(span(x) for x in train)))
def encode(rows):
 a=np.array([[collections.Counter(span(row))[c] for c in vocab] for row in rows],dtype=np.float64)
 a/=np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-12);return a
X=encode(train);Y=np.array([labels.index(x['label']) for x in train]);C=np.stack([X[Y==k].mean(0) for k in range(4)]);C/=np.maximum(np.linalg.norm(C,axis=1,keepdims=True),1e-12)
Z=encode(src);b=(Z@C.T).argmax(1)
for k in sorted(set(g)):
 for l in ('en','zh'):
  i=np.flatnonzero((g==k)&(lang==l)&(y==0))[0];j=np.flatnonzero((g==k)&(lang==l)&(y==1))[0]
  assert collections.Counter(span(src[i]))==collections.Counter(span(src[j])) and np.array_equal(Z[i],Z[j]) and b[i]==b[j]
out={'schema':'dh-r55-adapt07-context-head-result/v1','scope':'AUTHOR_CONTROL_NOT_INDEPENDENT','headSHA256':p['headSHA256'],'referenceSHA256':p['referenceSHA256'],'lexicalBaseline':allmetrics(b),'identicalBagPolarityPairs':16,'modelCalls':0,'qualification':'NOT_QUALIFIED'}
if len(sys.argv)==2 and sys.argv[1]=='lexical':
 print(json.dumps(out,indent=2));sys.exit(0)
d=pathlib.Path(sys.argv[1]);rec=read(d/'base/receipt.json');start=read(d/'base/start.json')
assert rec['status']=='PROSPECTIVE_DIAGNOSTIC_PASS' and rec['prospectiveCalls']==64 and rec['final']['usedMiB']==0
assert start['protocolSHA256']==sha(H/'adapt07-head-protocol.json') and start['adapterSHA256'] is None and start['scale']=='0'
for n,z in rec['files'].items():assert sha(d/'base'/n)==z,n
assert start['renderMetaSHA256']==sha(d/'render-meta.json') and start['manifestSHA256']==sha(d/'manifest.txt') and start['binarySHA256']==sha(d/'scorer')
meta=read(d/'render-meta.json');assert [x['id'] for x in meta]==[x['id'] for x in src]
rows=list(csv.DictReader((d/'base/scores.tsv').open(),delimiter='\t'));assert len(rows)==64 and [x['row'] for x in rows]==[x['captureId'] for x in meta]
native=np.array([[float(x[k]) for k in labels] for x in rows]);assert np.isfinite(native).all()
features=np.fromfile(d/'base/features.bin',dtype='<f4').reshape(64,2,2048);assert np.isfinite(features).all()
result={'native':allmetrics(native.argmax(1))}
for i,n in enumerate(('block29','final')):
 w=heads['weights'][n];mu=np.array(w['center']);C=np.array(w['centroids']);assert mu.shape==(2048,) and C.shape==(4,2048)
 a=features[:,i].astype(np.float64)-mu;a/=np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-12)
 result[n]=allmetrics((a@C.T).argmax(1))
out.update(modelCalls=64,metrics=result,capture=rec,limits='Author controlled context pairs, full graph capture, no early exit speed claim, no independent qualification. Lexical baseline ignores order by design.')
print(json.dumps(out,indent=2))
