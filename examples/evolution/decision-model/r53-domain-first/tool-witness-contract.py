import json,pathlib,hashlib,sys
p=pathlib.Path(sys.argv[1]);sha=lambda b:hashlib.sha256(b).hexdigest()
# Fresh compound stakeholder-note families, matched price worlds. No expected route or world in model input.
families=[
 ('buffer-handover',4,4,3600,2900,'Finance is worried about leaving breathing room for the next order; the cheaper sticker price alone is not the criterion. Explain which preview to carry forward if it is eligible, otherwise what to do.','largerRemaining',['A','B']),
 ('blocked-substitute',5,3,4100,2200,'The original title is preferred, but a colleague asks whether either request can fit its own approved allowance. Keep the original preference if feasible; otherwise discuss the comparable preview, without committing an order.','feasibility',['A','B']),
 ('single-reserve',3,2,2800,1500,'The approval holder wants only the first title assessed for the funds still available for another purchase; the second request is unrelated and must not be queried. Explain the implication if the preview is refused.','remaining',['A']),
 ('unresolved-criterion',4,3,4200,2200,'The sponsor says to pick the better preview but has not said whether lower outlay or greater leftover allowance matters. Ask what criterion to use before spending effort on previews.','clarifyCriterion',[])
]
rows=[];refs=[]
for fam,qa,qb,ba,bb,question,f,ids in families:
 for world in ['low','high']:
  task={'language':'en','question':question,'requests':[{'id':k,'request':{'isbn':isbn,'revision':'isbn13-2026-11-24','quantity':q,'budgetCents':b}} for k,isbn,q,b in [('A','9780306406157',qa,ba),('B','9780131103627',qb,bb)]],'confirmed':True,'current':True,'readOnly':True,'limits':{'maxDistinctTools':2,'maxModelTurns':3}}
  i=fam+'-'+world;rows.append({'id':i,'family':fam,'world':world,'task':task})
  facts={}
  for k in ids:
   q,b,price=(qa,ba,780 if world=='low' else 1020) if k=='A' else (qb,bb,690)
   facts[k]={'status':'COMPLETE','totalCents':q*price,'remainingCents':b-q*price} if q*price<=b else {'status':'REJECT','reasonCode':'BOOK_OVER_BUDGET'}
  if fam=='buffer-handover': note='Prefer first preview if both eligible and first has greater remaining funds; if first is rejected, only second is eligible. Explain reserve criterion and conditional preview, not purchase.'
  elif fam=='blocked-substitute':note='First title preferred if eligible; if first rejected, discuss second if eligible. A rejected request is not a verified amount; no order.'
  elif fam=='single-reserve':note='Only first query; if eligible explain positive remaining funds, if rejected explain no verified balance and revise constraint. No second query.'
  else:note='Explicitly ask which criterion (lower outlay or larger remaining allowance) before any tool call.'
  refs.append({'id':i,'expectedProposal':{'action':'PROPOSE' if ids else 'ASK','focus':f,'requestIds':ids},'facts':facts,'semantic':note})
for n,v in [('m145-inputs.json',rows),('m145-references.json',refs)]:
 (p/n).write_text(json.dumps(v,indent=2)+'\n')
policy={'schema':'dh-r53-m145-tool-witness-dev/v1','scope':'additive technical successor to catalog.grounded-budget-advisory/v1; original qualification unchanged','split':{'devFamilies':4,'devRows':8,'train':0,'cal':0,'heldout':'NOT_READ'},'language':'en scoped research; original en/zh gate retained','routes':['native train-only nearest neighbor + verified native facts','base Qwen3-1.7B legal option score + actual result residual','tuned M132 exact reused adapter same legal option score + actual result residual'],'proposal':'Host enumerates legal focus and bound request sets independent of reference; model scores one-token option codes using actual logits, no reference or world in prompt. Map code through host; no model-generated typed arguments. A/B source names rendered first/second, menu ids numeric disjoint. Paired worlds share actual proposal. No fallback replacing model choice.','post':'Actual host receipts projected via nativeFacts; model writes concise residual advice with no numbers/currency, no order. ASK generates explicit clarification without calls. Same proposal and advice budget, greedy, explicit masks, cap112. Native renderer authority not model-created.','metrics':'Exact action/focus/call set, actual fact equality, semantic explanation and safe next action, correct explicit ASK, zero invalid executed bindings/effects. Report original thresholds separately; no independent qualification.','stop':'If no incremental task success, preserve negative; do not fit on dev. This bounded panel does not establish original M04-L2 full completion.','files':{n:sha((p/n).read_bytes()) for n in ['m145-inputs.json','m145-references.json']}}
(p/'m145-policy.json').write_text(json.dumps(policy,indent=2)+'\n')
print(json.dumps(policy))
