import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {nativePlan,nativeRender} from './tm01_native_control.mjs';
import {digest} from '../r52-dm2-compact/compact.mjs';
const [i,r]=process.argv.slice(2).map(p=>readFileSync(p));
const sha=x=>createHash('sha256').update(x).digest('hex');
assert.equal(sha(i),'44001227c0a0d1f8686792b7e4c869a6dd28c8784123b24767893dbe32b0cc9b');
assert.equal(sha(r),'dc4c05e2ca2b519898b6a509c41c2de4ff8e5bb0169df5fc05fe3c12f0a23915');
const tasks=new Map(JSON.parse(i).map(x=>[x.id,x.task]));
const rows=JSON.parse(r).filter(x=>x.route==='base');let checks=0,calls=0;const decisions=[];
function check(fn){fn();checks++}
for(const row of rows){
 const task=tasks.get(row.id),ids=task.requests.map(x=>x.id),p=row.execution.proposal,h=row.execution.host;
 // Test-only supplied typed criterion extracted from archived proposal, never a fresh D0 intent score.
 const c=p.action==='ASK'?null:{focus:p.focus,requestIds:p.requestIds};
 const out=nativeRender(task,ids,c,h);calls+=h.calls;
 check(()=>assert.deepEqual(out.proposal,p));
 check(()=>assert.equal(out.authority,'NONE'));
 check(()=>assert.equal(out.publication,'DRAFT_ONLY'));
 if(out.kind==='ASK'){check(()=>assert.equal(out.decision,'CLARIFY_CRITERION'));check(()=>assert.equal(out.evidence.length,0))}
 else{
  check(()=>assert.deepEqual(Object.fromEntries(out.evidence.map(e=>[e.requestId,e.facts])),row.execution.facts.facts));
  check(()=>assert(out.selectedIds.every(id=>out.evidence.some(e=>e.requestId===id&&e.facts.status==='COMPLETE'))));
 }
 decisions.push({id:row.id,decision:out.decision,selectedIds:out.selectedIds});
}
const a=rows.find(x=>x.id==='buffer-handover-low'),task=tasks.get(a.id),ids=task.requests.map(x=>x.id),p=a.execution.proposal,c={focus:p.focus,requestIds:p.requestIds},h=a.execution.host;
check(()=>assert.equal(nativePlan(task,ids,null).proposal.action,'ASK'));
check(()=>assert.equal(nativePlan(task,ids,{focus:'largerRemaining',requestIds:['A']}).proposal.action,'ASK'));
check(()=>assert.equal(nativePlan(task,ids,{focus:'increment',requestIds:['A','B']}).proposal.action,'ASK'));
check(()=>assert.throws(()=>nativePlan(task,['A'],c),/OUTSIDE_ELIGIBLE_SCOPE/));
check(()=>assert.throws(()=>nativeRender(task,ids,c,{...h,effects:1})));
check(()=>{const x=structuredClone(h);x.receipts[0].resultDigest='invalid';assert.throws(()=>nativeRender(task,ids,c,x),/RESULT_BINDING/)});
assert.equal(calls,10);assert.equal(checks,46);
console.log(JSON.stringify({checks,rows:rows.length,archivedCalls:calls,newNativeCalls:0,newModelCalls:0,decisions,limits:'Archived base proposal supplies typed criterion for technical replay only; no intent score, no new independent reference, no model comparison or new business outcome.'}));
