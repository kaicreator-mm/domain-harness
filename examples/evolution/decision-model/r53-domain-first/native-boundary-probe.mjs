import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {decisionFactsDigest,decideWithStructuredContext} from '../../../native-domain-app/combined/decision-context.ts';
import {RepairQuoteElement} from '../../../native-domain-app/intent/repair-quote.ts';
import {nativeFacts} from '../r52-dm2-compact/research_routes.mjs';
import {digest} from '../r52-dm2-compact/compact.mjs';
const source=JSON.parse(readFileSync(process.argv[2],'utf8'));
const rows=[],budget={maxCalls:4,maxSteps:10,maxDepth:2};
let modelCalls=0;
const rejectModel={decide(){modelCalls++;throw Error('UNEXPECTED_MODEL')}};
const req={decisionId:'preview',revision:'v1',goal:'preview',factsRef:'facts-v1',planRef:'plan-v1',assetRefs:['asset-v1'],context:{stock:3},candidates:[{id:'read',definition:'read only'},{id:'ask',definition:'clarify'}]};
const offer={id:'offer1',revision:'v1',decisionId:req.decisionId,factsRef:req.factsRef,factsDigest:decisionFactsDigest(req),candidates:['read','ask'],state:'active'};
const reply={offerId:offer.id,revision:offer.revision,action:'select',candidateId:'read'};
for(const [id,o,r,current,want] of [
 ['select',offer,reply,true,'COMPLETE'],
 ['single-accept',{...offer,candidates:['read']},{offerId:offer.id,revision:offer.revision,action:'accept'},true,'COMPLETE'],
 ['no-fit',offer,{offerId:offer.id,revision:offer.revision,action:'no-fit'},true,'COMPLETE'],
 ['stale',offer,reply,false,'ASK'],
 ['wrong-candidate',offer,{...reply,candidateId:'unknown'},true,'ASK'],
 ['wrong-facts',{...offer,factsDigest:'invalid'},reply,true,'ASK'],
 ['ambiguous-accept',offer,{offerId:offer.id,revision:offer.revision,action:'accept'},true,'ASK']
]){
 const outcome=await new StandardWorkflowSession(budget).run(root=>decideWithStructuredContext(root,req,()=>true,rejectModel,{offer:o,reply:r,current:()=>current}));
 assert.equal(outcome.status,want,id);if(id==='select'||id==='single-accept')assert.deepEqual(outcome.value,{kind:'choice',candidateId:'read'});if(id==='no-fit')assert.deepEqual(outcome.value,{kind:'abstain'});
 rows.push({kind:'structured-offer',id,outcome,modelCalls});
}
assert.equal(modelCalls,0);
const base={tenant:'shop-a',service:'brake',source:'fixture-catalog',policyRevision:'v1',asOf:10,intents:['quote'],quote:70,inspection:'ready'};
for(const [id,input,want,code] of [
 ['valid',base,'COMPLETE',null],['over-limit',{...base,quote:81},'REJECT','REPAIR_QUOTE_OVER_LIMIT'],
 ['missing',{},'ASK','REPAIR_INPUT_REQUIRED'],['pending',{...base,inspection:'pending'},'WAIT','REPAIR_INSPECTION_PENDING'],
 ['wrong-tenant',{...base,tenant:'shop-b'},'REJECT','REPAIR_SCOPE_OR_INPUT'],['unknown-policy',{...base,policyRevision:'v9'},'UNKNOWN','REPAIR_RULE_UNRESOLVED']
]){
 const shop=new RepairQuoteElement('shop-a');const r=await shop.run(input,{maxCalls:2,maxSteps:5,maxDepth:1});
 assert.equal(r.outcome.status,want,id);if(code)assert.equal(r.outcome.reason.code,code);else assert.equal(r.outcome.value.ruleId,'a-brake');
 rows.push({kind:'repair-typed-native',id,outcome:r.outcome,counters:shop.counters,modelCalls:0});
}
const calls=[];const reqs=[{id:'A',request:{isbn:'9780306406157',revision:'isbn13-2026-11-24',quantity:3,budgetCents:3460}},{id:'B',request:{isbn:'9780131103627',revision:'isbn13-2026-11-24',quantity:3,budgetCents:3500}}];
for(const [f,ids] of [['remaining',['A']],['increment',['A','B']],['largerRemaining',['A','B']],['feasibility',['A','B']],['budgetBoundary',['A']],['clarifyCriterion',[]]]){
 for(const world of ['low','high']){
  // Synthetic explicit structured user selection is the input, never a hidden reference label.
  const selection={action:ids.length?'PROPOSE':'ASK',focus:f,requestIds:ids};
  const task={language:'en',question:'Structured fixture: user explicitly selected a supported operation.',requests:reqs,confirmed:true,current:true,readOnly:true,limits:{maxDistinctTools:2,maxModelTurns:3}};
  const child=spawnSync(process.execPath,['--experimental-transform-types',new URL('../r52-dm2-compact/compact-host.mjs',import.meta.url).pathname],{input:JSON.stringify({task,proposal:selection,world}),encoding:'utf8',timeout:30000});
  assert.equal(child.status,0,child.stderr);const host=JSON.parse(child.stdout);
  assert.equal(host.status,ids.length?'OBSERVED':'ASK');assert.equal(host.calls,ids.length);assert.equal(host.effects,0);
  let artifact=null;
  if(ids.length){artifact=nativeFacts(host.post);assert.deepEqual(artifact.facts,host.post.observedQuoteFacts);}
  for(const x of host.receipts){assert.equal(digest(x.result),x.resultDigest);calls.push(x.runId);}
  rows.push({kind:'catalog-structured-native',id:f+'-'+world,selection,world,host,artifact,modelCalls:0});
 }
}
assert.equal(new Set(calls).size,calls.length);
const report={schema:'dh-r53-m141-native-boundary-probe/v1',status:'ACTUAL_SYNTHETIC_SDK_NATIVE_BOUNDARY_PASS_NOT_DM2_QUALIFICATION',source,node:process.version,modelCalls:0,nativeCatalogCalls:calls.length,effects:0,counts:{structured:7,repair:6,catalog:12,total:rows.length},rows,limits:['Synthetic explicit structured selections are fixture inputs, not real user intent extraction evidence.','Existing SDK install from prior exact technical environment; this is a bounded actual source consumer, not current full build or product qualification.','Native proposals are D0 controls, not actual DM2 model witness.','No dev/heldout data read or model training.']};
writeFileSync(process.argv[3],JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify({...report,rows:undefined}));
