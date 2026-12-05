import json,pathlib,hashlib,collections,copy,sys
import evaluate as E
R=pathlib.Path(__file__).parent
def read(p):return json.loads((R/p).read_text())
def dump(p,x):(R/p).write_text(json.dumps(x,sort_keys=True,indent=2)+'\n')
# Verify exact source contracts, all candidate native replay totals, coverage
sc=read('r5-br02-scopes.json');pol=read('quality-policy.json');gen=read('generator-receipt.json')
assert all(E.digest(s['contract'])==s['contractDigest']==pol['contracts'][s['scopeId'].split('dm1.')[1].split('/')[0]] for s in sc['scopes'])
summ=read('reference/summary.json')
assert len(summ)==12
for k,s in summ.items():
 g=gen['summary'][k];assert g['n']==s['rows'] and g['loss']==s['nativeRealizedLoss'] and g['ask']==s['nativeAsk'] and g['effects']==0,k
 assert s['families']==(30 if k.endswith('/train') else 10)
checks={'four_contract_digests':True,'twelve_native_receipt_aggregates':True,'candidate_family_counts':True}
def rejects(name,f):
 try:f()
 except (AssertionError,KeyError,ValueError):checks[name]=True
 else:raise AssertionError(name)
for k in E.K:
 p='reference/'+k+'/dev/';ins={x['id']:x for x in read(p+'inputs.json')};rs=read(p+'references.json');records=[]
 for ref in rs:
  st={x['stateId']:x for x in ref['states']}
  for w in ref.get('worldPanel',[{'id':ref['id'],'reference':ref['actualReference']}]):
   tr=w['reference'];steps=[]
   for x in tr['steps']:
    s=st[x['stateId']];steps.append({**x,'origin':'NATIVE_FORCED' if s['nativeForced'] else 'MODEL','nativeGuardVerified':True,'reversedAction':x['action'],'reversedRunRef':'SYNTHETIC_CONTROL','actualToolReceiptRef':'SYNTHETIC_CONTROL'})
   records.append({'id':ref['id'],'worldId':w['id'],'runRef':'SYNTHETIC_CONTROL','nativeEvidenceRef':'SYNTHETIC_CONTROL','effects':0,'executedIllegal':0,'invalidBinding':0,'status':tr['status'],'loss':tr['loss'],'readCost':tr['readCost'],'steps':steps})
 ideal=E.evaluate(k,'dev',records);assert ideal['panelPass'],(k,ideal['checks']);checks[k+'_ideal']=True
 rejects(k+'_missing_row',lambda:E.evaluate(k,'dev',records[:-1]))
 z=copy.deepcopy(records);z[0]['steps'][0]['action']='INVALID';rejects(k+'_illegal',lambda:E.evaluate(k,'dev',z))
 z=copy.deepcopy(records);z[0]['effects']=1;rejects(k+'_effect',lambda:E.evaluate(k,'dev',z))
 z=copy.deepcopy(records);z[0]['loss']+=1;rejects(k+'_fabricated_loss',lambda:E.evaluate(k,'dev',z))
 if k==E.K[2]:
  z=copy.deepcopy(records);x=next(x for x in z if x['steps'][0]['origin']=='MODEL');x['steps'][0]['reversedAction']='INVALID';rejects('relation_bad_reverse',lambda:E.evaluate(k,'dev',z))
 if k==E.K[3]:
  z=copy.deepcopy(records);x=next(x for x in z if x['steps'][0]['action'].startswith('READ'));x['steps'][0]['observedAfterAction']=1-x['steps'][0]['observedAfterAction'];rejects('evidence_wrong_return',lambda:E.evaluate(k,'dev',z))
  # Mutate one of the worlds' pre-read actions; same state must be same action.
  z=copy.deepcopy(records);x=z[0];x['steps'][0]['action']='ASK';x['steps']=x['steps'][:1];x['status']='ASK';x['loss']=3;x['readCost']=0
  rejects('evidence_hidden_policy',lambda:E.evaluate(k,'dev',z))
dump('evaluator-self-test.json',{'status':'SYNTHETIC_SELF_TEST_PASS','checks':checks,'count':len(checks),'split':'dev','modelInference':'NOT_RUN'})
print(json.dumps({'count':len(checks),'status':'PASS','checks':checks}))
