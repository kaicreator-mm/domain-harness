"""Freeze all declared heads on prior train-only pools; never read prospective sources."""
import pathlib,sys,json,hashlib
import numpy as np
h=pathlib.Path(__file__).resolve().parent;old,new,out=map(pathlib.Path,sys.argv[1:])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
pins={'oldFeatures':'2a41c1b942fe9d47c1c6ac9a654e411284d785e6eec3e173e0752d03c2359416','roleFeatures':'8020935f163c67f6da8836392365f8f57b05312a869d69ea264116ca1512792c','oldReference':'05b2ffcded643f7b5f272aba4026d6f9b736faf8b4c9be70c9e9a2cb042d27fb','roleReference':'11fe3863ef5ed65b0d34f60a9727e17ff3bbb656b9ef7b6cce73556c9e836b2a'}
assert sha(old)==pins['oldFeatures'] and sha(new)==pins['roleFeatures']
a=h/'adapt08-shared-reference.json';b=h/'adapt08-role-reference.json'
assert sha(a)==pins['oldReference'] and sha(b)==pins['roleReference']
A=np.fromfile(old,dtype='<f4').reshape(192,2,2048).astype(float);B=np.fromfile(new,dtype='<f4').reshape(96,2,2048).astype(float)
ra=read(a)['rows'];rb=read(b)['rows'];assert len(ra)==192 and len(rb)==96 and np.isfinite(A).all() and np.isfinite(B).all()
def norm(a):return a/np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-12)
def fit(a,rows,f,classes):
 y=np.array([r[f] for r in rows],dtype=object);keep=y!=None;a=a[keep];y=y[keep];assert set(y)==set(classes)
 mu=a.mean(0);z=norm(a-mu);w=norm(np.stack([z[y==k].mean(0) for k in classes]));assert np.isfinite(w).all()
 return {'classes':classes,'center':mu.tolist(),'centroids':w.tolist(),'rows':len(y),'counts':{k:int((y==k).sum()) for k in classes}}
weights={}
for i,n in enumerate(('block29','final')):
 x=A[:,i];y=B[:,i]
 weights[n]={
 'flat':fit(x,ra,'label',list('SOIU')),
 'authority':fit(x,ra,'authority',['CURRENT','INACTIVE','UNKNOWN']),
 'polarity':fit(x,ra,'polarity',['SUPPORT','OPPOSE','UNRESOLVED']),
 'old':fit(x,ra,'relevance',['UNRELATED','RELATED']),
 'role':fit(y,rb,'relevance',['UNRELATED','RELATED']),
 'combined':fit(np.concatenate([x,y]),ra+rb,'relevance',['UNRELATED','RELATED'])}
assert not out.exists()
out.write_text(json.dumps({'schema':'dh-r55-adapt08-frozen-factor-heads/v1','pins':pins,'weights':weights,'recipe':'train-only centered cosine centroid, fixed argmax, no calibration, all heads retained','baseModelFitUpdates':0,'qualification':'NOT_QUALIFIED'},separators=(',',':'))+'\n')
print('HEADS',sha(out),out.stat().st_size)
