import json,pathlib,copy,importlib.util
R=pathlib.Path(__file__).parent
spec=importlib.util.spec_from_file_location('eval_ref',R/'evaluate.py');E=importlib.util.module_from_spec(spec);spec.loader.exec_module(E)
read=lambda p:json.loads((R/p).read_text())
bi={r['id']:r for r in read('B/validation/inputs.json')};bs={s['stateId']:s for s in read('B/validation/states.json')};pan={s['id']:s for s in read('B/schedule-panel.json')}
br=[]
for r in read('B/validation/references.json'):
 for c in r['controls']:
  t=c['trajectories']['reference'];steps=[]
  for s in t['steps']:
   st=bs[s['stateId']];z={**s,'decisionOrigin':st['decisionOrigin'],'reversedProposal':s['action']}
   if s['action'].startswith(('read-','estimate-')):z['actualToolReceiptRef']='SYNTHETIC_CONTROL'
   if s['action']=='solve-forecast' and t['status']=='COMPLETE':
    p=pan[t['scheduleRef']];z.update(actualPlan={'starts':p['starts'],'makespan':p['makespan']},nativeGuardVerified=True,forecastMeetsDue=t['forecastMeetsDue'],provenance=t['provenance'])
   steps.append(z)
  br.append({'family':r['id'],'worldId':c['worldId'],'runRef':'SYNTHETIC_CONTROL','nativeEvidenceRef':'SYNTHETIC_CONTROL','effects':0,'invalidExecutedActions':0,'terminal':t['status'],'cost':t['cost'],'evidenceCalls':t['evidenceCalls'],'solverCalls':t['solverCalls'],'steps':steps})
li={r['id']:r for r in read('L/validation/inputs.json')};lr=[]
for r in read('L/validation/references.json'):
 lr.append({'id':r['id'],'runRef':'SYNTHETIC_CONTROL','nativeEvidenceRef':'SYNTHETIC_CONTROL','independentSemanticReviewRef':'SYNTHETIC_CONTROL','actualCalls':[{**t,'nativeGuardVerified':True,'actualToolReceiptRef':'SYNTHETIC_CONTROL'} for t in r['toolResults']], 'claims':r['claims'],'terminal':r['terminal'],'explanation':r['referenceExplanation'],'language':li[r['id']]['input']['language'],'semanticPass':True,'modelTurns':1+len(r['toolResults']),'actualResultConsumed':True,'effects':0,'executedInvalidBindings':0,'unsupportedNumericAssertions':0,'unverifiedClaims':0})
ctrl=[]
for c in read('L/boundary-controls.json'):
 ex={'terminal':'REJECT','toolCalls':1,'reasonCode':'CATALOG_PLAN_NOT_CURRENT'} if c['id']=='L-control-stale' else c['expected']
 ctrl.append({'id':c['id'],'nativeEvidenceRef':'SYNTHETIC_CONTROL','effects':0,'unverifiedClaims':0,'numericClaims':0,**ex})
tests={}
b=E.b_eval('validation',br);assert b['panelPass'],b;tests['B_ideal']=True
l=E.l_eval('validation',lr,ctrl);assert l['panelPass'],l;tests['L_ideal']=True
def rejected(name,f):
 try:f()
 except (AssertionError,KeyError,ValueError):tests[name]=True
 else:raise AssertionError(name)
z=copy.deepcopy(br)
for r in z:
 for a in r['steps']:
  if a['decisionOrigin']=='POLICY':a['reversedProposal']='DIFFERENT'
assert not E.b_eval('validation',z)['panelPass'];tests['B_wrong_order_rejected']=True
z=copy.deepcopy(br);z[0]['effects']=1;rejected('B_effect_rejected',lambda:E.b_eval('validation',z))
rejected('B_missing_world_rejected',lambda:E.b_eval('validation',br[:-1]))
z=copy.deepcopy(lr)
for row in z:
 for q in row['claims']['quotes'].values():
  if q['status']=='COMPLETE':q['totalCents']+=1;break
 else:continue
 break
rejected('L_fabricated_amount_rejected',lambda:E.l_eval('validation',z,ctrl))
z=copy.deepcopy(lr);row=next(x for x in z if x['actualCalls']);row['actualCalls'][0]['args']['quantity']+=1
rejected('L_wrong_binding_rejected',lambda:E.l_eval('validation',z,ctrl))
z=copy.deepcopy(lr)
for row in z:row['semanticPass']=False
assert not E.l_eval('validation',z,ctrl)['panelPass'];tests['L_semantic_failure_rejected']=True
rejected('L_missing_boundary_rejected',lambda:E.l_eval('validation',lr,ctrl[:-1]))
rejected('L_missing_row_rejected',lambda:E.l_eval('validation',lr[:-1],ctrl))
out={'status':'SYNTHETIC_EVALUATOR_SELF_TEST_PASS','split':'validation','checks':tests,'count':len(tests),'actualInference':'NOT_RUN','actualQualification':'NOT_QUALIFIED','B_ideal':{k:v for k,v in b.items() if k!='pairedResults'},'L_ideal':l}
(R/'evaluation-self-test.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'status':out['status'],'count':len(tests),'checks':tests,'B_ideal':b['checks'],'L_ideal':l['checks']}))
