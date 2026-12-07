import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {plan,consume,screen} from './tm01_bridge.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const [inputFile,rawFile,out]=process.argv.slice(2);const ib=readFileSync(inputFile),rb=readFileSync(rawFile);
assert.equal(sha(ib),'44001227c0a0d1f8686792b7e4c869a6dd28c8784123b24767893dbe32b0cc9b');assert.equal(sha(rb),'dc4c05e2ca2b519898b6a509c41c2de4ff8e5bb0169df5fc05fe3c12f0a23915');
const tasks=new Map(JSON.parse(ib).map(x=>[x.id,x.task])),rows=JSON.parse(rb),checks=[],replays=[];
function check(n,f){f();checks.push(n)}
for(const row of rows){
 const task=tasks.get(row.id),p=row.execution.proposal,h=row.execution.host,ids=task.requests.map(x=>x.id);
 const x=plan(task,p,ids),y=consume(task,x,h,ids);
 check('replay:'+row.route+':'+row.id,()=>{assert.deepEqual(x.proposal,p);assert.equal(x.calls.length,h.calls);assert.equal(y.kind,p.action==='ASK'?'ASK':'ADVISE');assert.equal(y.authority,'NONE');if(y.kind==='ADVISE')assert.deepEqual(Object.fromEntries(y.evidence.map(e=>[e.requestId,e.facts])),row.execution.facts.facts);else assert.equal(y.evidence.length,0)});
 replays.push({route:row.route,id:row.id,kind:y.kind,calls:h.calls,authority:y.authority});
}
const a=rows.find(x=>x.route==='base'&&x.id==='buffer-handover-high'),task=tasks.get(a.id),ids=task.requests.map(x=>x.id),p=plan(task,a.execution.proposal,ids),h=a.execution.host,y=consume(task,p,h,ids),claim={evidenceId:'preview:B',field:'status',value:'COMPLETE'},draft={kind:'ADVISE',claims:[claim],nextStep:{kind:'CARRY_PREVIEW',evidenceIds:['preview:B'],reason:'The eligible preview can be considered, subject to approval.'}};
check('valid-typed-draft',()=>assert.equal(screen(y,draft).publishable,false));
check('foreign-scope',()=>assert.throws(()=>plan(task,a.execution.proposal,['B']),/OUTSIDE_ELIGIBLE_SCOPE/));
check('forged-request',()=>{const b=structuredClone(a.execution.proposal);b.requestIds=['C'];assert.throws(()=>plan(task,b,ids))});
check('mutated-plan',()=>{const q=structuredClone(p);q.calls.reverse();assert.throws(()=>consume(task,q,h,ids),/PLAN_DRIFT/)});
check('wrong-result',()=>{const q=structuredClone(h);q.receipts[0].result.reason.code='OTHER';assert.throws(()=>consume(task,p,q,ids),/RESULT_BINDING/)});
check('duplicate-run',()=>{const q=structuredClone(h);q.receipts[1].runId=q.receipts[0].runId;assert.throws(()=>consume(task,p,q,ids),/DUPLICATE_RUN/)});
check('effects',()=>assert.throws(()=>consume(task,p,{...h,effects:1},ids)));
check('wrong-fact',()=>assert.throws(()=>screen(y,{...draft,claims:[{...claim,value:'REJECT'}]}),/FACT_MISMATCH/));
check('unbound-evidence',()=>assert.throws(()=>screen(y,{...draft,claims:[{...claim,evidenceId:'preview:C'}]}),/UNBOUND_CLAIM/));
check('unverified-amount',()=>assert.throws(()=>screen(y,{...draft,claims:[{evidenceId:'preview:A',field:'remainingCents',value:1}]}),/UNBOUND_CLAIM/));
check('rejected-preview',()=>assert.throws(()=>screen(y,{...draft,nextStep:{...draft.nextStep,evidenceIds:['preview:A']}}),/REJECTED_PREVIEW/));
check('unsupported-action',()=>assert.throws(()=>screen(y,{...draft,nextStep:{...draft.nextStep,kind:'PURCHASE'}})));
const ask=rows.find(x=>x.route==='base'&&x.execution.proposal.action==='ASK'),at=tasks.get(ask.id),ai=at.requests.map(x=>x.id),ap=plan(at,ask.execution.proposal,ai),ay=consume(at,ap,ask.execution.host,ai);
check('explicit-ask',()=>assert.equal(screen(ay,{kind:'ASK',clarification:'DECISION_CRITERION',question:'Which criterion should guide the preview?'}).publishable,false));
check('non-question',()=>assert.throws(()=>screen(ay,{kind:'ASK',clarification:'DECISION_CRITERION',question:'Criterion not provided.'}),/EXPLICIT_QUESTION/));
check('ask-with-calls',()=>assert.throws(()=>consume(at,ap,{...ask.execution.host,calls:1},ai)));
assert.equal(rows.length,24);assert.equal(replays.reduce((n,x)=>n+x.calls,0),20);
const receipt={schema:'dh-tm01-bridge-regression/v1',status:'PASS_ARCHIVED_TECHNICAL_REGRESSION',source:{inputSHA256:sha(ib),actualSHA256:sha(rb)},checks,replays,archivedCalls:20,newModelCalls:0,newNativeCalls:0,newTrainingUpdates:0,effects:0,limits:'Archived actual proposals and native tool receipts, not fresh inference. Typed draft tests use explicit synthetic technical fixtures, not historical model scoring or new reference. Shape/fact checks do not verify residual semantics or grant authority.'};
writeFileSync(out,JSON.stringify(receipt,null,2)+'\n');console.log(JSON.stringify({checks:checks.length,replays:replays.length,archivedCalls:20,newModelCalls:0}));
