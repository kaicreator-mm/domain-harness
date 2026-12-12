import json,math,hashlib,pathlib
D=pathlib.Path('.')
def read(p):return json.loads((D/p).read_bytes())
def sha(p):return hashlib.sha256((D/p).read_bytes()).hexdigest()
def dig(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()
s=read('source/seal.json');r=read('source/registration.json');p=read('source/prior.json');e=read('out/events.json');f=read('out/feedback-rows.json');c=read('out/collection-receipt.json')
rows=read('source/feedback.json');fields=r['contract']['visible'][:4];used=[]
assert set(x.name for x in (D/'source').iterdir())=={'seal.json','registration.json','coverage-row.json','feedback.json','handoff.json','scope-registration.json','prior.json'}
assert sha('source/feedback.json')==s['splits']['feedback']['sha256']
assert sha('out/events.json')==c['eventsSha256'] and sha('out/feedback-rows.json')==c['consumedFeedbackSha256']
assert len(e)==len(rows)==240 and len({z['runId'] for z in e})==240
for z,x in zip(e,rows):
 v=x['visible'];assert (z['id'],z['family'],z['visible'])==(x['id'],x['family'],v)
 assert z['scopeId']==r['scopeId'] and z['inferenceScopeId']==r['contract']['priorScope'] and z['candidateDigest']==s['priorCandidateDigest']
 legal=['INSPECT' if v['inspectAvailable'] else 'ASK'] if v['unsafe'] else ['MONITOR']+(['INSPECT'] if v['inspectAvailable'] else [])+['ASK']
 proj=[v[k] for k in fields];prob=1/(1+math.exp(-(sum(a*b for a,b in zip(p['params']['coef'],proj))+p['params']['bias'])))
 scores={'MONITOR':8*prob,'INSPECT':2,'ASK':3};mn=min(scores[k] for k in legal);action=sorted(k for k in legal if scores[k]-mn<=1e-9)[0]
 native={'action':action,'effects':0,'loss':8*int(x['failure']) if action=='MONITOR' else 2 if action=='INSPECT' else 3}
 assert z['action']==action and z['legal']==legal and z['origin']==('NATIVE_FORCED' if len(legal)==1 else 'MODEL')
 assert z['nativeResult']==native and dig(native)==z['nativeResultDigest']
 assert z['observed']==(action=='MONITOR')
 if action=='MONITOR':
  assert z['label']==int(native['loss']==8)
  used.append({'id':z['id'],'family':z['family'],'runId':z['runId'],'nativeResultDigest':z['nativeResultDigest'],'x':proj,'y':z['label']})
 else:assert z['label'] is None
assert f==used
labels=[sum(z['y']==y for z in f) for y in [0,1]];families=len({z['family'] for z in f});policy=r['contract']['collection'];sufficient=len(f)>=policy['minimumObserved'] and families>=policy['minimumFamilies'] and min(labels)>=policy['minimumEachLabel']
assert c['observed']==len(f) and c['labels']==labels and c['contributingFamilies']==families and c['excluded']==240-len(f)
assert c['status']==('SUFFICIENT_FOR_FUTURE_FORMAL_FIT' if sufficient else 'NOT_ESTIMABLE')
assert c['formalFit'].startswith('BLOCKED')
print(json.dumps({'status':'ACTUAL_SOURCE_COLLECTION_VERIFIED','independentArithmeticReplay':240,'nativeLabelRows':len(f),'excluded':240-len(f),'labels':labels,'families':families,'sourceOnly':True,'sufficient':sufficient,'fit':0,'evaluationCalls':0,'collectionReceiptSha256':sha('out/collection-receipt.json'),'guardViolations':0,'effects':0},sort_keys=True))
