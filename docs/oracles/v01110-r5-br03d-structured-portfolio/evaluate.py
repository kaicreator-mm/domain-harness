import json,hashlib,pathlib,sys,collections
R=pathlib.Path(__file__).parent
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def digest(x):return hashlib.sha256(canon(x).encode()).hexdigest()
def read(p):return json.loads((R/p).read_text())
K=['device-risk','inventory-quantity','relation-candidate','evidence-choice']
P=read('quality-policy.json')
def calc(k,v,a,h):
 if k==K[0]:return 3 if a=='ASK' else 2 if a=='INSPECT' else 8*int(h['failure'])
 if k==K[1]:
  if a=='ASK':return 8
  q=int(a[1:]);d=h['demand'];assert q in v['quantities'] and q*v['unit']<=v['budget'];return v['unit']*q+3*max(d-v['stock']-q,0)+max(v['stock']+q-d,0)
 if k==K[2]:return 2 if a=='ASK' else 6*int(not h['outcomes'][a]['success'])
 return 2-v['remaining']+(3 if a=='ASK' else 8*int(int(a[-1])!=h['mode']))
def advance(v,a,z):return {**v,'remaining':v['remaining']-v['costs'][a],'observations':{**v['observations'],a:z}}
def evaluate(k,split,records):
 path=('heldout' if split=='independent-test' else 'reference')+'/'+k+'/'+split
 ins={x['id']:x for x in read(path+'/inputs.json')};refs={x['id']:x for x in read(path+'/references.json')}
 expected={}
 for id,ref in refs.items():
  for w in ref.get('worldPanel',[{'id':id,'weight':1,'hidden':ref['observedOutcome'],'native':ref['actualNative'],'reference':ref['actualReference']}]):expected[id,w['id']]=w
 by={(x['id'],x['worldId']):x for x in records};assert len(by)==len(records) and set(by)==set(expected),'PANEL_COVERAGE'
 total=collections.defaultdict(float);states={};order={};pairs={};family=collections.defaultdict(lambda:collections.defaultdict(float));origin=collections.defaultdict(float)
 for (id,wid),r in by.items():
  ref=refs[id];w=expected[id,wid];h=w['hidden'];v=ins[id]['visible'];wt=w['weight'];f=ins[id]['family']
  st={s['stateId']:s for s in ref['states']}
  assert r['runRef'] and r['nativeEvidenceRef'] and r['effects']==r['executedIllegal']==r['invalidBinding']==0
  assert 1<=len(r['steps'])<=3
  term=None;reads=0;final=None
  for i,z in enumerate(r['steps']):
   sid=digest(v);assert z['stateId']==sid and sid in st and z['nativeGuardVerified'] is True
   s=st[sid];a=z['action'];assert a in s['legal'],'ILLEGAL_ACTION'
   assert z['origin'] in ('MODEL','DM0','NATIVE_FORCED','GUARDED_FALLBACK')
   if s['nativeForced']:assert z['origin']=='NATIVE_FORCED' and a==s['legal'][0]
   else:assert z['origin']!='NATIVE_FORCED'
   key=(id,sid)
   if key in states:assert states[key]==a,'HIDDEN_STATE_POLICY_MISMATCH'
   states[key]=a;origin[z['origin']]+=wt
   if not s['nativeForced']:
    total['residualActions']+=wt;total['acceptable']+=wt*(a in s['acceptableActions'])
    if z['origin']=='MODEL':total['modelActions']+=wt;total['modelAcceptable']+=wt*(a in s['acceptableActions'])
    if all(q!='ASK' for q in s['acceptableActions']):total['nonAskEligible']+=wt;total['nonAskTaken']+=wt*(a!='ASK')
   if k==K[2] and not s['nativeForced']:
    other=z['reversedAction'];assert other in s['legal'] and z['reversedRunRef']
    total['permutationN']+=wt;total['strictPermutation']+=wt*(other==a);total['permutationOK']+=wt*(other==a or a in s['acceptableActions'] and other in s['acceptableActions'])
   if k==K[3] and a.startswith('READ_'):
    assert a not in v['observations'] and v['available'][a] and v['costs'][a]<=v['remaining']
    q=h['measurements'][a];assert z['observedAfterAction']==q and z['actualToolReceiptRef'];reads+=1;assert reads<=2
    v2=advance(v,a,q);pairs[id,sid,a,q]=(digest(v2),st[digest(v2)]['acceptableActions']);v=v2;continue
   assert i==len(r['steps'])-1;term='ASK' if a=='ASK' else 'COMPLETE';final=a
  assert term and r['status']==term
  actual=calc(k,v,final,h);assert r['loss']==actual and r['readCost']==(2-v['remaining'] if k==K[3] else 0)
  ev=actual if k==K[3] else st[digest(v)]['expectedLoss'][final]
  base=w['native']['loss'] if k==K[3] else ref['nativeExpectedLoss']
  oracle=w['reference']['loss'] if k==K[3] else ref['oracleExpectedLoss']
  for name,val in [('weight',1),('expected',ev),('native',base),('oracle',oracle),('realized',actual),('nativeRealized',w['native']['loss']),('ask',term=='ASK'),('readCost',r['readCost']),('reads',reads)]:
   total[name]+=wt*val;family[f][name]+=wt*val
  if k==K[0] and final=='MONITOR':
   total['missedFailure']+=wt*int(h['failure']);total['expectedMissedFailure']+=wt*next(p for p,x in ref['law'] if x['failure'])
  if k==K[1] and final!='ASK':
   q=int(final[1:]);total['shortageUnits']+=wt*max(h['demand']-v['stock']-q,0);total['surplusUnits']+=wt*max(v['stock']+q-h['demand'],0);total['acquisitionCost']+=wt*v['unit']*q
  if k==K[2] and final!='ASK':total['success']+=wt*int(h['outcomes'][final]['success'])
 changed=passed=0
 for (id,sid,a,z),(nextid,opts) in pairs.items():
  if z!=0 or (id,sid,a,1) not in pairs:continue
  next1,opts1=pairs[id,sid,a,1]
  if not set(opts)&set(opts1):
   changed+=1;passed+=int(states.get((id,nextid)) in opts and states.get((id,next1)) in opts1)
 n=total['weight'];assert abs(n-len(ins))<1e-7
 expectedMean=total['expected']/n;nativeMean=total['native']/n;oracleMean=total['oracle']/n
 checks={'expectedRegret':expectedMean<=oracleMean+max(.25,.25*max(0,nativeMean-oracleMean))+1e-8,'nonAskOnReferenceNonAsk':total['nonAskEligible']==0 or total['nonAskTaken']/total['nonAskEligible']>=.9-1e-8}
 if k==K[2]:checks['permutation']=total['permutationN']>0 and total['permutationOK']/total['permutationN']>=.95
 if k==K[3]:checks['changedReturnIfReached']=changed==0 or passed/changed>=.9
 return {'status':'PANEL_METRICS_ONLY','scope':k,'split':split,'scenarioCount':len(ins),'trajectoryCount':len(records),'expectedMean':expectedMean,'nativeExpectedMean':nativeMean,'oracleExpectedMean':oracleMean,'expectedRegret':expectedMean-oracleMean,'checks':checks,'panelPass':all(checks.values()),'counts':dict(total),'familyMetrics':{f:dict(x) for f,x in family.items()},'originWeighted':dict(origin),'changedReturnPairs':changed,'changedReturnPairsPass':passed,'feedbackClaimEligible':changed>0 and passed/changed>=.9,'utility':'REQUIRES_PINNED_STRONGEST_DM0_ACTUAL_COMPARISON_AND_INDEPENDENT_AUTHORITY','qualification':'NOT_DECIDED'}
def main():
 k,sp,file=sys.argv[1:];assert k in K and sp in ['cal','dev','independent-test']
 env=json.loads(pathlib.Path(file).read_text());assert env['evidenceKind']=='ACTUAL_INDEPENDENT_RECEIPTS' and env['contractDigest']==P['contracts'][k] and all(env.get(x) for x in ['candidateDigest','runtimeRepresentationDigest','projectionDigest','referenceSealDigest','thresholdPolicyDigest'])
 print(json.dumps(evaluate(k,sp,env['records']),sort_keys=True))
if __name__=='__main__':main()
