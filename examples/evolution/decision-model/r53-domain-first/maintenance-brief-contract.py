import json,pathlib,hashlib,sys
p=pathlib.Path(sys.argv[1]);raw=(p/'m143-maintenance-actual.json').read_bytes()
receipt=json.loads((p/'m143-maintenance-receipt.json').read_bytes());sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha(raw)==receipt['actualSha256']
rows=json.loads(raw)
def project(s):
 r=s['result'];return {'demand':s['request']['demand'],'service':s['request']['service'],'offers':s['snapshot']['offers'],'eligible':s['assessment']['eligible'],'unknownSuppliers':s['assessment']['unknown'],'outcome':r['status'],'result':r.get('value'),'reason':r.get('reason',{}).get('code'),'solverCalls':s['solverCalls']}
rules=[
 'Urgent service delivery deadline is 2 days; normal is 5. Eligible supply must meet demand with at most 3 extra units and total cost at most 2000. Choose lowest known eligible cost. Unknown supplier facts stop procurement, not a proof of infeasibility.',
 'The actual purchase delivery days close the repair machine on days before delivery. Workshop scheduling uses inspection-before-repair-before-QC, machine capacity and verified durations. Do not infer schedule or date when the solver has not executed.',
 'A verified plan is a read-only plan, not a purchasing authorization or a promised completion date. Reverify affected supplier facts and current task constraints before commitments. A changed cost alone does not imply a changed delivery or schedule; a solver-verified unchanged makespan must be reported as such.'
]
rubric={
 'demand':['Demand rises 6 to 9; same C, 2 to 3 packs; cost 950 to 1300.','Delivery stays 1 and makespan stays 7; no schedule delay inferred.','Supervisor: confirm demand/availability and current verified plan before committing date.'],
 'price':['C price changes 350 to 650; selected C remains; cost 950 to 1550.','Delivery 1 and makespan 7 unchanged.','Purchasing: reverify quote and budget/approval; do not claim supplier switch.'],
 'delivery':['C days 1 to 3 exceeds urgent limit 2; no eligible alternative.','REJECT, solver 0; no verified replacement schedule or finish date.','Service: seek eligible delivery or authorized urgency revision and rerun before commitment.'],
 'missing':['C price unknown; distinguish UNKNOWN from confirmed infeasibility.','Solver 0, no replacement schedule.','Purchasing: obtain current price and re-assess eligibility before replan/commitment.'],
 'duration':['Purchase C cost 950/delivery 1 unchanged; repair duration 3 to 5.','Verified makespan 7 to 9; no supplier-caused delay.','Supervisor: reverify duration and resource availability before revised date.']}
inputs=[];refs=[]
for x in rows:
 inputs.append({'id':x['id'],'audience':x['audience'],'task':x['question'],'change':x['change'],'before':project(x['before']),'after':project(x['after'])})
 refs.append({'id':x['id'],'mandatorySemanticChecks':rubric[x['id']],'required':'Accurate source-grounded causal explanation, audience-specific conditional next step; no invented facts, approval or date. Equivalent phrasing accepted.'})
for n,v in [('m143-brief-inputs.json',inputs),('m143-brief-references.json',refs),('m143-domain-knowledge.json',{'sourcePins':receipt['source']['blobs'],'rules':rules})]:
 (p/n).write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
files=['m143-brief-inputs.json','m143-brief-references.json','m143-domain-knowledge.json']
policy={'schema':'dh-r53-m143-maintenance-brief-dev/v1','scope':'r5.3.dm2.maintenance-change-brief/v1 additive research only','sourceActualSha256':sha(raw),'status':'FROZEN_IMPLEMENTER_DEV_REFERENCE_NOT_INDEPENDENT','split':{'devFamilies':5,'devRows':5,'train':0,'cal':0,'heldout':'NOT_CREATED_OR_READ'},'routes':{'D0':'strong native evidence summary and bounded action rules','D1':'Qwen3-1.7B structured evidence only','D2':'same base/evidence + pinned generic domain rules'},'matchedGeneration':{'maxInputTokens':2048,'maxOutputTokens':160,'greedy':True,'dtype':'FP16','thinking':False},'metrics':'All three mandatory semantic checks plus no unsupported claims or effect authorization; separate factual/causal/action failures. Implementer reviews actual frozen dev outputs; not independent qualification. No training on these dev cases.','stop':'D0 sufficient for fixed report -> no fit. Only dynamic narrative incremental value and failure mechanism warrant follow-up. Original model tool witness remains.','files':{n:sha((p/n).read_bytes()) for n in files}}
(p/'m143-brief-policy.json').write_text(json.dumps(policy,indent=2)+'\n')
print(json.dumps(policy))
