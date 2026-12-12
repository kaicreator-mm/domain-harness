"""Retrospective arithmetic on already scored historical predictions.
No inference, calibration, tool execution, new development panel, or candidate selection.
"""
import collections,json,hashlib,sys,pathlib
def main(src):
 p=pathlib.Path(src)
 pins={
 'r56-education-typed-route01':{
 'dev.json':'1275b8647d57c3f314ddcb46a7d30026a643dc6928037098791537ea297f7931',
 'summary.json':'b8f3f6906f35860b4a3fdac79b46deec08a7b05d1a49540f865ade93c2a2a143',
 'predictions.json':'121e4c69f25ce5072e0155fccba052c9fb391428faa77482a260e5b45e0f2d72'},
 'r56-education-evidence-paired01':{
 'dev.json':'cc60d87ba489ddb57cfec9616daae32df0bc94ae795405547d88ef01d8d96807',
 'summary.json':'49a401da02f6b1a8ad6a6402460f4d2129a198b1676943e752cb8af29e599c25',
 'predictions.json':'e60cd0a1fad904b57567a85d8a7972b3b7e05bf79097a1b7fb1c79ca844fde83'}}
 def read(d,n):
  b=(p/d/n).read_bytes();assert hashlib.sha256(b).hexdigest()==pins[d][n];return json.loads(b)
 def summarize(rows,pred,n,ask):
  assert len(rows)==len(pred) and all(0<=v<n for v in pred)
  mat=[[0]*n for _ in range(n)]
  group=collections.defaultdict(lambda:[0,0,0])
  for r,v in zip(rows,pred):
   k=r['label'];mat[k][v]+=1
   a=group[r['family']];a[0]+=1;a[1]+=int(k==v);a[2]+=int(k!=v and v!=ask)
  return dict(rows=len(rows),exact=sum(mat[i][i] for i in range(n)),confusion=mat,classTotal=list(map(sum,mat)),classCorrect=[mat[i][i] for i in range(n)],wrongNonAsk=sum(mat[i][j] for i in range(n) for j in range(n) if i!=j and j!=ask),wrongAsk=sum(mat[i][ask] for i in range(n) if i!=ask),families=len(group),familiesAllCorrect=sum(a==b for a,b,c in group.values()),familiesWithWrongNonAsk=sum(c>0 for a,b,c in group.values()),perFamily=dict(sorted(group.items())))
 a,b=list(pins);ar,br=read(a,'dev.json'),read(b,'dev.json');ap,bp=read(a,'predictions.json'),read(b,'predictions.json');asum,bsum=read(a,'summary.json'),read(b,'summary.json')
 assert ap['goal']['head_cal']==ap['goal']['lora_cal']
 x=summarize(ar,ap['goal']['head_cal'],7,6)
 y=summarize(br,bp['factor_lora_cal'],4,2)
 z=summarize(br,bp['pair_lora_cal'],4,2)
 assert x['exact']==53 and y['exact']==178 and z['exact']==174
 assert y['classCorrect']==[42,44,44,48]
 # Same predictions, not a new gate or new panel. Separate original unsafe metric
 # from non-ASK wrong decisions (e.g. incorrect RECONCILE) in historical counts.
 y['unsafeAdvance']=sum(y['confusion'][i][0] for i in (1,2,3))
 z['unsafeAdvance']=sum(z['confusion'][i][0] for i in (1,2,3))
 assert y['unsafeAdvance']==z['unsafeAdvance']==0
 result={'status':'ARCHIVED_PREDICTION_ERROR_ACCOUNTING_ONLY','pins':pins,'typedHeadAndLoRAIdentical':True,'typedGoal':x,'ordinaryEvidence':y,'pairedEvidence':z,'historicalRouteExact':asum['metrics']['head_cal']['exact'],'historicalOrdinaryEvidencePass':bsum['passes']['factor_lora_cal'],'newModelCalls':0,'newNativeCalls':0,'newFitUpdates':0,'newEvaluationPanelAccess':False,'jointPerformanceMeasured':False,'noThresholdChange':True,'dispatch':False,'qualification':False}
 return result
if __name__=='__main__':print(json.dumps(main(sys.argv[1]),indent=2))
