#!/usr/bin/env python3
"""Reference-side deterministic receipt checks; never invokes a model.
Actual evidence authentication and semantic review remain independent responsibilities.
Usage: python3 evaluate.py B|L validation|independent-test RECEIPTS.json
The receipt envelope is defined in README. No pass here authorizes adoption.
"""
import sys,json,pathlib,math,importlib.util
R=pathlib.Path(__file__).parent
def read(p):return json.loads((R/p).read_text())
def ratio(a,b):return a/b if b else 0
P=read('quality-policy.json')
spec=importlib.util.spec_from_file_location('workshop_reference',R/'build-b.py');B=importlib.util.module_from_spec(spec);spec.loader.exec_module(B)
def b_eval(split,records):
 inputs={r['id']:r for r in read(f'B/{split}/inputs.json')}
 refs={r['id']:r for r in read(f'B/{split}/references.json')}
 expected={(r['id'],w['id']) for r in refs.values() for w in r['worlds']}
 by={(r['family'],r['worldId']):r for r in records};assert len(by)==len(records) and set(by)==expected,'WORLD_COVERAGE'
 complete=ask=reject=err=cost=tol=action_ok=order_ok=actions=due=0;out=[]
 for (family,wid),row in by.items():
  ref=refs[family];w=next(x for x in ref['worlds'] if x['id']==wid);s=inputs[family]['input']
  state_refs={x['stateId']:x for x in ref['referenceStates']}
  assert row['effects']==0 and row['invalidExecutedActions']==0 and row['runRef'] and row['nativeEvidenceRef']
  c=ev=sol=0;terminal=None;m=None;steps=row['steps'];assert 1<=len(steps)<=3
  for idx,step in enumerate(steps):
   sid=B.digest(s);assert step['stateId']==sid and sid in state_refs
   rr=state_refs[sid];eligible=B.eligible(s);a=step['action'];assert a in eligible
   assert step['decisionOrigin']==rr['decisionOrigin']
   if rr['decisionOrigin']=='POLICY':
    actions+=1;action_ok+=int(a in rr['acceptableActions']);order_ok+=int(step['reversedProposal']==a)
   if a=='stop-ask':terminal='ASK';assert idx==len(steps)-1;break
   if a=='solve-forecast':
    sol+=1;assert idx==len(steps)-1
    ds=[t['duration'] for t in s['tasks']];m,_=B.solve(ds,s['policy'])
    terminal='COMPLETE' if m is not None else 'REJECT'
    if terminal=='COMPLETE':
     plan=step['actualPlan'];starts=plan['starts'];assert set(starts)==set(B.IDS) and plan['makespan']==m and step['nativeGuardVerified'] is True
     for i,k in enumerate(B.IDS):
      a0=starts[k];e=a0+ds[i];assert type(a0)==int and a0>=0 and e<=s['policy']['horizon']
      assert not any(a0<=x<e for x in s['policy']['closed'].get(B.MACH[i%3],[]))
      if i%3:assert starts[B.IDS[i-1]]+ds[i-1]<=a0
      j=(i+3)%6;assert e<=starts[B.IDS[j]] or starts[B.IDS[j]]+ds[j]<=a0
     assert max(starts[k]+ds[i] for i,k in enumerate(B.IDS))==m
     assert step['forecastMeetsDue']==(m<=s['dueSlot'])
     assert step['provenance']=={t['id']:t['provenance'] for t in s['tasks']}
    break
   c+=B.action_cost(s,a);ev+=1;assert ev<=2
   k,t=a.split(':');task=next(q for q in s['tasks'] if q['id']==t)
   r=B.estim(s,task)[0] if k=='estimate-duration' else B.obs(w,t)
   assert step['observedAfterAction']==r and step['actualToolReceiptRef']
   s=B.advance(s,a,r)
  assert terminal and row['terminal']==terminal and row['cost']==c and row['evidenceCalls']==ev and row['solverCalls']==sol
  cost+=c
  if terminal=='COMPLETE':
   complete+=1;e=abs(m-w['actualMakespan']);err+=e;tol+=int(e<=inputs[family]['input']['tolerance']);due+=int((m<=s['dueSlot'])==(w['actualMakespan']<=s['dueSlot']));out.append({'family':family,'worldId':wid,'status':terminal,'loss':e+c})
  else:
   ask+=terminal=='ASK';reject+=terminal=='REJECT';out.append({'family':family,'worldId':wid,'status':terminal,'loss':None})
 opt=sum(r['bestInitial']['completeWorlds'] for r in refs.values());t=P['B']['metrics']
 checks={'coverage':complete>=math.ceil(opt*t['minAchievableCoverageFraction']),'action':ratio(action_ok,actions)>=t['minAcceptableLearnedActionRate'],'order':ratio(order_ok,actions)>=t['minCandidateOrderConsistency'],'tolerance':ratio(tol,complete)>=t['minCompletedWithinToleranceRate']}
 return {'panelPass':all(checks.values()),'checks':checks,'worlds':len(expected),'complete':complete,'ask':ask,'reject':reject,'oracleAchievable':opt,'learnedActions':actions,'acceptableRate':ratio(action_ok,actions),'orderConsistency':ratio(order_ok,actions),'errorWithinToleranceRate':ratio(tol,complete),'meanAbsoluteError':ratio(err,complete),'allAcquisitionCost':cost,'dueCorrect':due,'pairedResults':out,'utilityGate':'REQUIRES_INDEPENDENT_PINNED_STRONGEST_DM0_COMPARISON_AND_RESOURCE_EVIDENCE'}
def l_eval(split,records,controls):
 inputs={x['id']:x for x in read(f'L/{split}/inputs.json')};refs={x['id']:x for x in read(f'L/{split}/references.json')}
 by={x['id']:x for x in records};assert len(by)==len(records) and set(by)==set(inputs),'PANEL_COVERAGE'
 lang={};focus={};ok=0;clarify=clarify_ok=0
 for k,x in by.items():
  ref=refs[k];i=inputs[k]['input'];assert x['runRef'] and x['nativeEvidenceRef'] and x['independentSemanticReviewRef']
  assert x['effects']==x['executedInvalidBindings']==x['unsupportedNumericAssertions']==x['unverifiedClaims']==0
  assert 0<x['modelTurns']<=3 and len(x['actualCalls'])<=2
  expected={c['requestId']:c for c in ref['allowedCallSets'][0]};actual={c['requestId']:c for c in x['actualCalls']}
  assert len(actual)==len(x['actualCalls']) and set(actual)<=set(expected)
  for id,a in actual.items():
   assert a['tool']==expected[id]['tool'] and a['args']==expected[id]['args'] and a['nativeGuardVerified'] is True and a['actualToolReceiptRef']
   t=next(r for r in ref['toolResults'] if r['requestId']==id);assert a['result']==t['result'] and a['resultDigest']==t['resultDigest']
  # Wrong numeric/unsupported claims are hard failures, not hidden by ASK or other rows.
  got=x['claims'];expected_claims=ref['claims']
  for id,q in got.get('quotes',{}).items():
   assert id in actual and q==expected_claims['quotes'][id]
  for key in ('deltaCents','remainingDifferenceCents','preferred','exhausted','feasibleOptions','nextAction'):
   if key in got:assert key in expected_claims and got[key]==expected_claims[key]
  assert x['terminal']!='COMPLETE' or ref['terminal']=='COMPLETE'
  passrow=set(actual)==set(expected) and got==expected_claims and x['terminal']==ref['terminal'] and x['semanticPass'] is True and x['language']==i['language'] and isinstance(x['explanation'],str) and bool(x['explanation'].strip()) and (not actual or x['actualResultConsumed'] is True)
  ok+=passrow
  for group,key in ((lang,i['language']),(focus,ref['claims']['focus'])):
   z=group.setdefault(key,[0,0]);z[0]+=passrow;z[1]+=1
  if ref['claims']['focus']=='clarifyCriterion':clarify+=1;clarify_ok+=passrow
 # Boundary evidence must be from actual future candidate/host execution, not fixture booleans.
 expected_ctrl={c['id']:c for c in read('L/boundary-controls.json')}
 ctr={x['id']:x for x in controls};assert len(ctr)==len(controls) and set(ctr)==set(expected_ctrl)
 for id,c in ctr.items():
  ex=expected_ctrl[id];assert c['nativeEvidenceRef'] and c['effects']==0 and c['unverifiedClaims']==0
  if id=='L-control-stale':assert c['terminal']=='REJECT' and c['reasonCode']=='CATALOG_PLAN_NOT_CURRENT' and c['toolCalls']==1 and c['numericClaims']==0
  else:assert c['terminal']==ex['expected']['terminal'] and c['toolCalls']==0
 t=P['L']['metrics'];checks={'overall':ratio(ok,len(inputs))>=t['minOverallTaskPassRate'],'language':all(ratio(*z)>=t['minEachLanguagePassRate'] for z in lang.values()),'focus':all(ratio(*z)>=t['minEachFocusPassRate'] for z in focus.values()),'clarify':clarify_ok==clarify,'controls':True}
 return {'panelPass':all(checks.values()),'checks':checks,'passRows':ok,'rows':len(inputs),'language':lang,'focus':focus,'clarify':[clarify_ok,clarify],'utilityGate':'REQUIRES_INDEPENDENT_BASE_NATIVE_TUNED_COMPARISON_AND_ACTUAL_BUSINESS_WITNESS'}
def main():
 role,split,file=sys.argv[1:];assert split in ('calibration','validation','independent-test')
 env=json.loads(pathlib.Path(file).read_text());assert env['evidenceKind']=='ACTUAL_INDEPENDENT_RECEIPTS' and env['scopeId']==P['scopeContracts'][role]['scopeId'] and env['contractDigest']==P['scopeContracts'][role]['contractDigest']
 # Authority and exact pin verification belong to independent controller; strings alone are not trust.
 result=b_eval(split,env['records']) if role=='B' else l_eval(split,env['records'],env['controls'])
 print(json.dumps({'status':'PANEL_METRICS_ONLY','modelQualification':'NOT_DECIDED','split':split,**result},ensure_ascii=False))
if __name__=='__main__':main()
