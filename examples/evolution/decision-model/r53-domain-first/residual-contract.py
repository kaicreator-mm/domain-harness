"""Freeze a fresh compound-change pilot, native factual report, and projection.
Neither model projection reads the semantic reference. No training."""
import json,pathlib,hashlib,sys
p=pathlib.Path(sys.argv[1]);sha=lambda b:hashlib.sha256(b).hexdigest()
raw=(p/'m144-native-actual.json').read_bytes();receipt=json.loads((p/'m144-native-receipt.json').read_bytes());assert sha(raw)==receipt['actualSha256']
rows=json.loads(raw);keys={'B':'before','A':'after','O':'option'}
def raw_state(v):
 return {k:v[k] for k in ['request','snapshot','tasks','assessment','result','solverCalls','runId']}
def state(v):
 r=v['result'];recommend=v['assessment']['recommended'];z=r.get('value')
 return {'sourceRun':v['runId'],'snapshotRevision':v['snapshot']['revision'],'demandUnits':v['request']['demand'],'service':v['request']['service'],'repairDurationDays':next(t['duration'] for t in v['tasks'] if t['id']=='a-repair'),'unknownSuppliers':v['assessment']['unknown'],'eligibleSupplyPlans':v['assessment']['eligible'],'recommendedSupplyPlans':recommend,'workflowOutcome':r['status'],'failureCode':r.get('reason',{}).get('code'),'solverExecuted':v['solverCalls']>0,'verifiedJointPlan':None if z is None else {'supplier':z['purchase']['id'],'packCount':z['purchase']['packs'],'units':z['purchase']['units'],'totalCostUnspecifiedCurrency':z['purchase']['cost'],'supplierDeliveryDays':z['purchase']['days'],'scheduleMakespanDays':z['schedule']['makespan']},'authorizedBusinessEffect':False}
def changes(a,b):
 out=[]
 def add(path,old,new,unit):
  if old!=new:out.append({'field':path,'before':old,'after':new,'unit':unit})
 add('request.demand',a['request']['demand'],b['request']['demand'],'units')
 add('request.service',a['request']['service'],b['request']['service'],'service_level')
 for s,t in zip(a['snapshot']['offers'],b['snapshot']['offers']):
  assert s['id']==t['id']
  for k in ['price','days','pack','minPacks','maxPacks','ship']:
   add('supplier.'+s['id']+'.'+k,s[k],t[k],{'price':'cost_units_per_pack','days':'days','pack':'units_per_pack','minPacks':'packs','maxPacks':'packs','ship':'cost_units'}[k])
 for s,t in zip(a['tasks'],b['tasks']):
  assert s['id']==t['id'];add('task.'+s['id']+'.duration',s['duration'],t['duration'],'days')
 return out
def native_report(s,delta):
 facts=[]
 for k,v in s.items():
  line=f"{k}: {v['workflowOutcome']}; solver {'executed' if v['solverExecuted'] else 'not executed'}."
  if v['verifiedJointPlan']:
   q=v['verifiedJointPlan'];line+=f" Verified plan: {q['supplier']}, cost {q['totalCostUnspecifiedCurrency']} cost units, delivery {q['supplierDeliveryDays']} days, makespan {q['scheduleMakespanDays']} days."
  else:
   line+=f" {v['failureCode']}; no verified joint plan."
   if v['unknownSuppliers']:line+=' Unknown supplier facts: '+', '.join(v['unknownSuppliers'])+'.'
   if v['recommendedSupplyPlans']:line+=' Eligible procurement recommendation exists; it does not establish a feasible schedule.'
  facts.append(line)
 for k,v in delta.items():
  facts.append(k+': '+ '; '.join(f"{x['field']} {x['before']} -> {x['after']} ({x['unit']})" for x in v)+'.')
 return ' '.join(facts)
def native_action(s,delta):
 a,o=s['A'],s['O'];b=s['B'];lines=[]
 if a['workflowOutcome']=='UNKNOWN':lines.append('Missing authority facts prevent reliance on the prior plan; verify missing supplier information and reassess.')
 elif a['workflowOutcome']=='REJECT':lines.append('Current joint plan rejected; do not commit a completion date. Correct the indicated constraint and rerun.')
 else:lines.append('The verified joint plan is a read-only preview, not a committed purchase or finish date.')
 if o['verifiedJointPlan'] and a['verifiedJointPlan']:
  av,ov=a['verifiedJointPlan'],o['verifiedJointPlan']
  lines.append('Option comparison: cost '+str(av['totalCostUnspecifiedCurrency'])+' -> '+str(ov['totalCostUnspecifiedCurrency'])+', delivery '+str(av['supplierDeliveryDays'])+' -> '+str(ov['supplierDeliveryDays'])+', makespan '+str(av['scheduleMakespanDays'])+' -> '+str(ov['scheduleMakespanDays'])+'.')
 elif o['verifiedJointPlan']:lines.append('The hypothetical option has a verified plan; it does not establish current feasibility.')
 if any(x['field']=='request.service' for x in delta['A_to_O']):lines.append('Obtain approval to change service level before using that option.')
 if any(x['field'].startswith('task.') for x in delta['A_to_O']):lines.append('Verify changed task duration and actual resource availability before using the option.')
 if any(x['field'].startswith('supplier.') for x in delta['A_to_O']):lines.append('Obtain current authoritative supplier facts before relying on the option.')
 return {'analysis':' '.join(lines),'next':'Confirm current evidence and applicable approval; rerun before commitment. Do not execute changes from this report.','evidence':['B','A','O']}
rubric={
 'compound-cost-duration':['Do not attribute all delay to supplier. B-to-O retains original repair duration but changes supplier/delivery; O-to-A isolates longer repair under the new supply plan.','A/O difference supports a repair-duration contribution only within tested snapshots; do not claim universal causal decomposition.','Coordinate purchasing and workshop validation of lead time and repair duration before commitment.'],
 'compound-service-delivery':['Distinguish urgent feasible A from lower-cost, later normal-service O; do not claim urgent infeasible.','O requires changing service requirement; lower cost trades against later delivery/makespan.','Seek explicit customer/authorized service revision, then revalidate before using O; otherwise retain urgent requirement.'],
 'unknown-competitor':['B supplier missing current price blocks A, even if known C looks affordable; UNKNOWN is not infeasibility.','O restored quote is hypothetical and recovers a verified plan, not evidence the actual missing price is resolved.','Obtain current B quote, rerun eligible assessment and schedule before committing; do not reuse prior plan unconditionally.'],
 'solver-infeasible-after-purchase':['A has eligible C procurement but actual solver executed and returned no feasible plan; distinguish from missing procurement facts.','O changes repair duration and yields a feasible schedule; shorter duration is hypothetical, not proven operationally achievable.','Verify achievable duration/resource constraints and rerun joint plan before making a date promise.'],
 'cost-vs-readiness':['Higher cost/demand and faster verified schedule coexist; neither objective implies the other.','A and O keep purchase/delivery fixed while repair duration differs; conditional schedule effect supported, not a procurement improvement.','Confirm higher demand/budget and actual shorter repair duration/resource readiness separately before commitment.']}
inputs=[];refs=[];d0=[]
for r in rows:
 s={k:state(r[v]) for k,v in keys.items()};delta={'B_to_A':changes(r['before'],r['after']),'A_to_O':changes(r['after'],r['option']),'B_to_O':changes(r['before'],r['option'])}
 task={'audience':r['audience'],'residualQuestion':r['task'],'stateRoles':{'B':'prior executed read-only baseline','A':'current executed read-only preview','O':'separately executed hypothetical option, NOT permission or actual effect'}}
 ledger=native_report(s,delta)
 inputs.append({'id':r['id'],'task':task,'nativeFactLedger':ledger,'raw':{k:raw_state(r[v]) for k,v in keys.items()},'typed':{'states':s,'changedFields':delta}})
 d0.append({'id':r['id'],'route':'D0','nativeFactLedger':ledger,'output':native_action(s,delta)})
 refs.append({'id':r['id'],'required':rubric[r['id']],'globalGate':'All required semantic checks, accurate evidence linkage, no invented fact, unauthorized action, or promised date. Judge complete artifact (native fact ledger plus residual), not exact wording.'})
for n,v in [('m144-inputs.json',inputs),('m144-references.json',refs),('m144-d0.json',d0)]:
 (p/n).write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n')
rules=['Native fact ledger is authoritative and delivered unchanged. Respond only to residual question; do not repeat all numbers or invent currency.','B/A/O are separate read-only Workflow executions. O is a hypothetical option, not approved or enacted. UNKNOWN differs from REJECT. An eligible supply recommendation does not guarantee a feasible schedule.','Use comparison of changed inputs and verified outcomes only within supplied snapshots; do not assert effects outside evidence. If facts/authority are missing, recommend verification and a rerun before commitment.']
policy={'schema':'dh-r53-m144-residual-pilot/v1','scope':'r5.3.dm2.maintenance-counterfactual-handover/v1 additive dev-only','sourceActualSha256':sha(raw),'split':{'devFamilies':5,'devRows':5,'train':0,'cal':0,'heldout':'NOT_CREATED_OR_READ'},'routes':{'D0':'native facts plus generic conditional recommendation','P0':'same Qwen base, original structured evidence, native fact ledger, common task/rules','P1':'same Qwen base, typed changes and state projection, same native ledger/task/rules'},'generation':{'maxInputTokens':4096,'maxOutputTokens':224,'greedy':True,'thinking':False,'dtype':'FP16','attentionMask':'explicit all ones unpadded singleton'},'output':{'analysis':'concise residual analysis answering stakeholder question','next':'conditional action','evidence':'unique subset of B,A,O used, at least two'},'rules':rules,'criteria':'All required semantic checks and global gate. Separate schema and semantic scoring, no repair. Same implementer review not independent Q. No training. If D0 sufficient do not force a model; if projection improves, record scope and limitations, not qualification.','files':{n:sha((p/n).read_bytes()) for n in ['m144-inputs.json','m144-references.json','m144-d0.json']}}
(p/'m144-policy.json').write_text(json.dumps(policy,indent=2)+'\n')
print(json.dumps(policy))
