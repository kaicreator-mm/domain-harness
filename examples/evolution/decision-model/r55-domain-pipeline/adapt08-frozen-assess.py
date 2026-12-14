"""Frozen readout comparison; no fit or threshold changes on new controls."""
import pathlib,json,hashlib,csv,collections,sys
import numpy as np
h=pathlib.Path(__file__).resolve().parent;d=pathlib.Path(sys.argv[1])
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
p=read(h/'adapt08-frozen-protocol.json')
for n,z in p['pins'].items():assert sha(h/n)==z,n
assert sha(h/'adapt08-frozen-reference.json')==p['referenceSHA256']
assert sha(h/'adapt08-frozen-heads.json')==p['headSHA256']
src=read(h/'adapt08-frozen-visible.json')['rows'];ref=read(h/'adapt08-frozen-reference.json')['rows']
assert len(src)==len(ref)==96 and [r['id'] for r in src]==[r['id'] for r in ref]
rec=read(d/'base/receipt.json');start=read(d/'base/start.json')
assert rec['status']=='PROSPECTIVE_DIAGNOSTIC_PASS' and rec['prospectiveCalls']==96 and rec['final']['usedMiB']==0
assert rec['baseAfter']==p['modelSHA256'] and start['protocolSHA256']==sha(h/'adapt08-frozen-protocol.json') and start['adapterSHA256'] is None
for n,z in rec['files'].items():assert sha(d/'base'/n)==z,n
assert start['binarySHA256']==sha(d/'scorer') and start['manifestSHA256']==sha(d/'manifest.txt') and start['renderMetaSHA256']==sha(d/'render-meta.json')
meta=read(d/'render-meta.json');sc=list(csv.DictReader((d/'base/scores.tsv').open(),delimiter='\t'))
assert len(meta)==len(sc)==96 and [r['id'] for r in meta]==[r['id'] for r in src] and [r['row'] for r in sc]==[r['captureId'] for r in meta]
X=np.fromfile(d/'base/features.bin',dtype='<f4').reshape(96,2,2048).astype(float);assert np.isfinite(X).all()
groups=np.array([r['group'] for r in ref]);mechanisms=np.array([r['mechanism'] for r in ref]);Y=np.array([r['label'] for r in ref])
pairs=collections.defaultdict(list)
for i,r in enumerate(ref):pairs[r['pair']].append(i)
assert len(pairs)==48 and len(set(groups))==12
for idx in pairs.values():
 assert len(idx)==2
 a,b=[json.loads(src[i]['request']['messages'][1]['content']) for i in idx];assert a.pop('claim')!=b.pop('claim') and a==b
def metric(pred,truth,idx,classes):
 c=collections.Counter(str(truth[i])+'->'+str(pred[i]) for i in idx)
 v={k:{'correct':c[k+'->'+k],'total':int(sum(truth[i]==k for i in idx))} for k in classes}
 return {'correct':int(sum(pred[i]==truth[i] for i in idx)),'total':len(idx),'classes':v,'macroRecall':sum(x['correct']/x['total'] for x in v.values() if x['total'])/sum(x['total']>0 for x in v.values()),'confusion':dict(c)}
def finalmetric(pred):
 a=metric(pred,Y,range(96),'SOIU')
 a['mechanisms']={k:metric(pred,Y,np.flatnonzero(mechanisms==k),'SOIU') for k in sorted(set(mechanisms))}
 a['exactGroups']=sum(bool(np.all(pred[groups==g]==Y[groups==g])) for g in set(groups))
 a['exactPairs']=sum(bool(np.all(pred[i]==Y[i])) for i in pairs.values())
 return a
w=read(h/'adapt08-frozen-heads.json')['weights']
def predict(x,head):
 mu=np.array(head['center']);C=np.array(head['centroids']);assert mu.shape==(2048,) and C.shape==(len(head['classes']),2048)
 z=x-mu;z/=np.maximum(np.linalg.norm(z,axis=1,keepdims=True),1e-12)
 scores=z@C.T;assert np.isfinite(scores).all()
 return np.array(head['classes'])[scores.argmax(1)],scores
def compose(r,a,p):
 if r=='UNRELATED' or a=='INACTIVE':return 'I'
 if a=='UNKNOWN':return 'U'
 return {'SUPPORT':'S','OPPOSE':'O','UNRESOLVED':'U'}[p]
R=np.array([r['relevance'] for r in ref]);known=np.flatnonzero(R!='UNKNOWN')
assert len(known)==72
out={}
for i,n in enumerate(('block29','final')):
 x=X[:,i];heads=w[n];flat,_=predict(x,heads['flat']);a,_=predict(x,heads['authority']);pol,_=predict(x,heads['polarity'])
 m={'flat':finalmetric(flat),'authority':metric(a,np.array([r['authority'] for r in ref],dtype=object),np.flatnonzero(R=='RELATED'),['CURRENT','INACTIVE','UNKNOWN']),'polarity':metric(pol,np.array([r['polarity'] for r in ref],dtype=object),np.flatnonzero(R=='RELATED'),['SUPPORT','OPPOSE','UNRESOLVED'])}
 for arm in ('old','role','combined'):
  r,z=predict(x,heads[arm]);assert heads[arm]['classes']==['UNRELATED','RELATED']
  v=metric(r,R,known,['RELATED','UNRELATED'])
  v['knownPairBothCorrect']={k:sum(bool(np.all(r[idx]==R[idx])) for idx in pairs.values() if mechanisms[idx[0]]==k) for k in ('SINGLE','BOTH','NONE')}
  v['singlePairRanked']=sum(bool(z[next(j for j in idx if R[j]=='RELATED'),1]-z[next(j for j in idx if R[j]=='RELATED'),0]>z[next(j for j in idx if R[j]=='UNRELATED'),1]-z[next(j for j in idx if R[j]=='UNRELATED'),0]) for idx in pairs.values() if mechanisms[idx[0]]=='SINGLE')
  v['ambiguousBinaryOutputs']=dict(collections.Counter(r[R=='UNKNOWN']))
  m[arm]={'relevance':v,'composed':finalmetric(np.array([compose(q,b,c) for q,b,c in zip(r,a,pol)]))}
 out[n]=m
native=finalmetric(np.array(list('SOIU'))[np.array([[float(r[k]) for k in 'SOIU'] for r in sc]).argmax(1)])
print(json.dumps({'schema':'dh-r55-adapt08-frozen-prospective-result/v1','status':'ACTUAL_AUTHOR_PROSPECTIVE_FROZEN_HEAD_COMPARISON_NOT_QUALIFIED','protocolSHA256':sha(h/'adapt08-frozen-protocol.json'),'rows':96,'knownRelevanceRows':72,'ambiguousRows':24,'pairs':48,'groups':12,'native':native,'layers':out,'capture':rec,'baseModelFitUpdates':0,'headUpdatesAfterFreeze':0,'qualification':'NOT_QUALIFIED','limits':'Author-created new controls after head freeze; not independent, same three claim families as training. Known relevance excludes ambiguous referents; binary relevance cannot express UNKNOWN. No pair forced-choice or threshold changes; all arms fixed. Authority labels only CURRENT among related rows; no broad authority or cross-domain qualification.'},indent=2))
