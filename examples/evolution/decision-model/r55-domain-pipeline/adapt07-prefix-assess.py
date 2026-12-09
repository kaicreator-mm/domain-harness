"""Fixed CPU same-backend comparison. Prefix final logits are not a candidate."""
import pathlib,json,hashlib,sys,csv,re
import numpy as np
d=pathlib.Path(sys.argv[1]);old=d.parent/'r55-adapt07-head-cpu-01'
a=np.fromfile(old/'parity/features.bin',dtype='<f4').reshape(8,2,2048)[:,0].astype(float)
b=np.fromfile(d/'actual/features.bin',dtype='<f4').reshape(8,2,2048)[:,0].astype(float)
assert np.isfinite(a).all() and np.isfinite(b).all()
x=list(csv.DictReader((old/'parity/scores.tsv').open(),delimiter='\t'));y=list(csv.DictReader((d/'actual/scores.tsv').open(),delimiter='\t'))
assert [(r['row'],r['promptTokens']) for r in x]==[(r['row'],r['promptTokens']) for r in y] and len(x)==8
w=json.loads((old/'heads.json').read_bytes())['weights']['block29'];mu=np.array(w['center']);C=np.array(w['centroids'])
def predict(a):
 z=a-mu;return ((z/np.maximum(np.linalg.norm(z,axis=1,keepdims=True),1e-12))@C.T).argmax(1)
cos=np.sum(a*b,axis=1)/(np.linalg.norm(a,axis=1)*np.linalg.norm(b,axis=1))
match=int((predict(a)==predict(b)).sum());rms=float(np.linalg.norm(a-b)/np.linalg.norm(a))
log=(d/'actual/native.log').read_text(errors='replace');assert 'SCORE_ROWS=8' in log
def seconds(p):
 s=re.search(r'Elapsed \(wall clock\) time \(h:mm:ss or m:ss\): ([0-9:.]+)',p.read_text())[1];v=0.
 for z in s.split(':'):v=v*60+float(z)
 return v
def rss(p):return int(re.search(r'Maximum resident set size \(kbytes\): (\d+)',p.read_text())[1])
t0=seconds(old/'parity/time.txt');t1=seconds(d/'actual/time.txt')
out={'status':'PREFIX_CPU_TECH_PASS' if match==8 and rms<.01 and cos.min()>.999 else 'PREFIX_CPU_DIFFERENCE','rows':8,'scope':'HISTORICAL_TRAIN_FIRST_GROUP_SAME_CPU_BACKEND','block29PredictionMatch':match,'block29MinCosine':float(cos.min()),'block29RelativeRMS':rms,'block29ByteExact':bool(np.array_equal(a,b)),'full42WallSeconds':t0,'prefix30WallSeconds':t1,'wallReduction':1-t1/t0,'full42MaxRSSKiB':rss(old/'parity/time.txt'),'prefix30MaxRSSKiB':rss(d/'actual/time.txt'),'limits':'Single bounded CPU measurement per variant, not benchmark; still executes original vocabulary projection. No early-exit GPU or fresh evaluation, no qualification. Prefix final logits not evaluated.'}
print(json.dumps(out,indent=2))
