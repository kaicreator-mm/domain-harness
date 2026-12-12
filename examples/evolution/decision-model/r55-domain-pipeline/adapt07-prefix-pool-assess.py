"""Same CPU backend prefix30 comparison, no new evaluation labels."""
import pathlib,json,sys,csv,re,hashlib
import numpy as np
d=pathlib.Path(sys.argv[1]);old=d.parent/'r55-adapt07-prefix-01';full=d.parent/'r55-adapt07-head-cpu-01'
a=np.fromfile(old/'actual/features.bin',dtype='<f4').reshape(8,2,2048)
b=np.fromfile(d/'actual/features.bin',dtype='<f4').reshape(8,2,2048)
assert np.isfinite(a).all() and np.isfinite(b).all()
x=list(csv.DictReader((old/'actual/scores.tsv').open(),delimiter='\t'));y=list(csv.DictReader((d/'actual/rows.tsv').open(),delimiter='\t'))
assert len(x)==len(y)==8 and [(r['row'],r['promptTokens']) for r in x]==[(r['row'],r['promptTokens']) for r in y]
assert all(r['vocabNodes']=='0' for r in y)
w=json.loads((full/'heads.json').read_bytes())['weights']['block29'];mu=np.array(w['center']);C=np.array(w['centroids'])
def predict(v):
 z=v.astype(float)-mu;return ((z/np.maximum(np.linalg.norm(z,axis=1,keepdims=True),1e-12))@C.T).argmax(1)
match=int((predict(a[:,0])==predict(b[:,0])).sum());rms=float(np.linalg.norm(a[:,0].astype(float)-b[:,0])/np.linalg.norm(a[:,0].astype(float)))
def time(p):
 s=re.search(r'Elapsed \(wall clock\) time \(h:mm:ss or m:ss\): ([0-9:.]+)',p.read_text())[1];v=0.
 for z in s.split(':'):v=v*60+float(z)
 return v,int(next(line.rsplit(':',1)[1].strip() for line in p.read_text().splitlines() if 'Maximum resident set size (kbytes):' in line))
t0,m0=time(full/'parity/time.txt');t1,m1=time(old/'actual/time.txt');t2,m2=time(d/'actual/time.txt')
out={'status':'PREFIX_POOL_CPU_TECH_PASS' if match==8 and rms<.01 else 'PREFIX_POOL_CPU_DIFFERENCE','rows':8,'block29ByteExact':bool(np.array_equal(a[:,0],b[:,0])),'normalizedLastByteExact':bool(np.array_equal(a[:,1],b[:,1])),'block29RelativeRMS':rms,'frozenHeadPredictionMatch':match,'vocabOutputCallbackNodes':0,'nativeLogitsBufferNullEveryRow':True,'full42WallSeconds':t0,'prefix30WallSeconds':t1,'prefix30PoolWallSeconds':t2,'full42RSSKiB':m0,'prefix30RSSKiB':m1,'prefix30PoolRSSKiB':m2,'qualification':'NOT_QUALIFIED','limits':'Same CPU backend, historical8, separate single measurements; original vocabulary weight still stored/loaded, projection omitted in execution, static prefix not adaptive early exit; no prospective or GPU result.'}
print(json.dumps(out,indent=2))
