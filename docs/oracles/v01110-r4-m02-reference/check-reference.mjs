import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
const R=path.dirname(new URL(import.meta.url).pathname);
const read=p=>JSON.parse(fs.readFileSync(path.join(R,p),'utf8'));
const sha=p=>createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const canon=v=>Array.isArray(v)?'['+v.map(canon).join(',')+']':v&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canon(v[k])).join(',')+'}':JSON.stringify(v);
const digest=v=>createHash('sha256').update(canon(v)).digest('hex');
const splits=['train','calibration','validation','independent-test'];
const summary={B:{},L:{}};const globalFamilies=new Map(),sources=new Map(),semantic=new Map(),runs=new Set();
const reg=(role,x,split)=>{
 assert.equal(x.split,split);for(const [map,k] of [[globalFamilies,x.family],[sources,x.sourceGroup]]){assert.ok(!map.has(k)||map.get(k)===split);map.set(k,split)}
 assert.ok(!semantic.has(role+':'+digest(x.input))||semantic.get(role+':'+digest(x.input))===split);semantic.set(role+':'+digest(x.input),split);
 const forbidden=['worlds','actualMakespan','actualScheduleRef','referenceStates','acceptableActions','actionValues','selected','focus','toolResults','sourceRowsBefore','prices','referenceExplanation','claims','target','label','expected','terminal','resultDigest','authorityToken'];
 function walk(v){if(v&&typeof v==='object')for(const [k,z] of Object.entries(v)){assert.ok(!forbidden.includes(k),'INPUT_LEAK:'+k);walk(z)}}walk(x.input);
};
const schedules=read('B/schedule-panel.json'),sm=new Map(schedules.map(s=>[s.id,s]));assert.equal(sm.size,schedules.length);
function validSchedule(s,starts,makespan){
 assert.equal(Object.keys(starts).length,s.tasks.length);
 for(const t of s.tasks){const a=starts[t.id],b=a+t.duration;assert.ok(Number.isSafeInteger(a)&&a>=0&&b<=s.horizon);assert.ok(t.after.every(id=>starts[id]+s.tasks.find(q=>q.id===id).duration<=a));assert.ok(!(s.closed[t.machine]??[]).some(k=>a<=k&&k<b));assert.ok(s.tasks.every(q=>q.id===t.id||q.machine!==t.machine||a>=starts[q.id]+q.duration||starts[q.id]>=b))}
 assert.equal(makespan,Math.max(...s.tasks.map(t=>starts[t.id]+t.duration)));
}
const solverPath=process.argv[2];assert.ok(solverPath,'PINNED_NATIVE_SOLVER_PATH_REQUIRED');assert.equal(sha(solverPath),'11044f45abec3adc0bb40e5891b5875841c34ddde1f2f5e2f2db08a4757cc4a5');
const {solveResourceSchedule}=await import(pathToFileURL(solverPath).href);
let schedulePass=0;
for(const p of schedules){const actual=solveResourceSchedule({tasks:p.tasks,horizon:p.horizon,closed:p.closed},{maxNodes:100000,timeoutMs:2000});if(p.makespan!==null){validSchedule(p,p.starts,p.makespan);assert.equal(actual.status,'COMPLETE',p.id);assert.equal(actual.value.makespan,p.makespan,p.id);validSchedule(p,actual.value.starts,actual.value.makespan)}else assert.equal(actual.status,'REJECT',p.id);schedulePass++}
let bTargets=[],lTargets=[],changedPairs=0;
for(const split of splits){
 const bi=read('B/'+split+'/inputs.json'),bs=read('B/'+split+'/states.json'),br=read('B/'+split+'/references.json');
 const byState=new Map(bs.map(s=>[s.stateId,s]));assert.equal(byState.size,bs.length);const allRefs=new Set();
 assert.equal(bi.length,br.length);
 for(const b of bi){reg('B',b,split);const ref=br.find(r=>r.id===b.id);assert.ok(ref);assert.equal(ref.inputDigest,digest(b.input));assert.ok(ref.worlds.length>0);
  const ws=new Map(ref.worlds.map(w=>[w.id,w]));for(const w of ref.worlds){const p=sm.get(w.actualScheduleRef);assert.ok(p&&p.makespan===w.actualMakespan&&p.tasks.every((t,i)=>t.duration===w.durations[i]));assert.ok(b.input.tasks.every((t,i)=>t.duration===null||t.duration===w.durations[i]));}
  for(const rr of ref.referenceStates){const st=byState.get(rr.stateId);assert.ok(st&&st.family===b.family&&!allRefs.has(rr.stateId));allRefs.add(rr.stateId);assert.equal(st.stateId,digest(st.input));assert.ok(rr.worldIds.every(w=>ws.has(w)));assert.ok(rr.acceptableActions.length>0&&rr.acceptableActions.every(a=>st.eligible.includes(a)));
   const vals=Object.entries(rr.actionValues);assert.deepEqual(vals.map(([a])=>a).sort(),[...st.eligible].sort());const best=vals.sort((a,b)=>b[1].completeWorlds-a[1].completeWorlds||a[1].sumErrorAndAcquisition-b[1].sumErrorAndAcquisition)[0][1];assert.deepEqual(rr.acceptableActions.slice().sort(),vals.filter(([,v])=>v.completeWorlds===best.completeWorlds&&v.sumErrorAndAcquisition===best.sumErrorAndAcquisition).map(([k])=>k).sort());
   if(split==='train'&&st.decisionOrigin==='POLICY'){
    // Metadata IDs and policy revision are not learned features. Native candidate IDs
    // bind actions only. Actual known history is legitimate external state.
    const {revision,...policy}=st.input.policy;const x={...st.input,policy};
    bTargets.push({id:st.stateId,family:b.family,input:x,eligible:st.eligible,acceptableActions:rr.acceptableActions});
   }
  }
  for(const c of ref.controls){assert.ok(ws.has(c.worldId));for(const t of Object.values(c.trajectories)){assert.ok(t.evidenceCalls<=2&&t.solverCalls<=1);assert.ok(t.steps.every(s=>byState.get(s.stateId)?.eligible.includes(s.action)));if(t.status==='COMPLETE'){assert.ok(sm.has(t.scheduleRef));assert.equal(t.error,Math.abs(t.forecastMakespan-ws.get(c.worldId).actualMakespan));assert.equal(t.loss,t.error+t.cost);}}}
 }
 assert.equal(allRefs.size,bs.length);
 summary.B[split]={families:bi.length,states:bs.length,policyStates:bs.filter(s=>s.decisionOrigin==='POLICY').length,worlds:br.reduce((n,r)=>n+r.worlds.length,0)};
 const li=read('L/'+split+'/inputs.json'),lr=read('L/'+split+'/references.json'),la=read('L/'+split+'/tool-audit.json');assert.equal(li.length,lr.length);assert.equal(li.length,la.length);
 const pairs=new Map();
 for(const x of li){reg('L',x,split);const ref=lr.find(r=>r.id===x.id),a=la.find(r=>r.id===x.id);assert.ok(ref&&a);assert.equal(ref.inputDigest,digest(x.input));assert.equal(a.modelCalls,0);assert.equal(a.businessEffects,0);assert.equal(a.reservationCapability,false);assert.deepEqual(a.sourceRowsBefore,a.sourceRowsAfter);
  assert.equal(ref.allowedCallSets.length,1);const calls=ref.allowedCallSets[0];assert.equal(calls.length,ref.toolResults.length);assert.ok(calls.length<=2&&new Set(calls.map(c=>c.requestId)).size===calls.length);
  assert.equal(ref.toolResults.length,a.receipts.length);
  for(const t of ref.toolResults){const c=calls.find(c=>c.requestId===t.requestId);assert.ok(c&&c.tool==='catalog_preview');const req=x.input.requests.find(q=>q.id===t.requestId).request;assert.deepEqual(req,t.args);assert.deepEqual(req,c.args);assert.equal(digest(req),t.requestDigest);assert.equal(digest(t.result),t.resultDigest);assert.ok(!runs.has(t.runId));runs.add(t.runId);
   const raw=a.receipts.find(r=>r.requestId===t.requestId);assert.deepEqual(raw.result,t.result);assert.equal(raw.runId,t.runId);
   const source=a.sourceRowsBefore.find(r=>r.isbn===req.isbn);assert.ok(source);const total=source.price*req.quantity;
   const claim=ref.claims.quotes[t.requestId];assert.equal(claim.resultDigest,t.resultDigest);assert.equal(claim.requestDigest,t.requestDigest);
   if(t.result.status==='COMPLETE'){assert.equal(raw.audit.guard.status,'COMPLETE');assert.equal(t.result.value.totalCents,total);assert.ok(total<=req.budgetCents);assert.equal(claim.totalCents,total);assert.equal(claim.remainingCents,req.budgetCents-total);}
   else {assert.equal(t.result.status,'REJECT');assert.equal(t.result.reason.code,'BOOK_OVER_BUDGET');assert.ok(total>req.budgetCents);assert.ok(!('value'in t.result)&&!('totalCents'in claim)&&!('remainingCents'in claim));}
  }
  const q=ref.claims.quotes;
  if('deltaCents'in ref.claims)assert.equal(ref.claims.deltaCents,q.B.totalCents-q.A.totalCents);
  if('remainingDifferenceCents'in ref.claims){const d=q.A.remainingCents-q.B.remainingCents;assert.equal(ref.claims.remainingDifferenceCents,d);assert.equal(ref.claims.preferred,d===0?'TIE':d>0?'A':'B')}
  if('exhausted'in ref.claims)assert.equal(ref.claims.exhausted,Object.values(q)[0].remainingCents===0);
  if(ref.claims.focus==='clarifyCriterion')assert.ok(ref.terminal==='ASK'&&calls.length===0);
  assert.ok(ref.referenceExplanation&&ref.semanticRubric.exactWordingNotRequired===true);
  if(split==='train')lTargets.push({id:x.id,family:x.family,input:x.input,allowedCallSets:ref.allowedCallSets,continuation:ref.toolResults.map(t=>({requestId:t.requestId,result:t.result,resultDigest:t.resultDigest,requestDigest:t.requestDigest})),target:{terminal:ref.terminal,claims:ref.claims,exampleExplanation:ref.referenceExplanation}});
  const g=pairs.get(x.family)??[];g.push({x,ref});pairs.set(x.family,g);
 }
 for(const rows of pairs.values()){assert.equal(rows.length,2);assert.deepEqual(rows[0].x.input,rows[1].x.input);if(canon(rows[0].ref.claims.quotes)!==canon(rows[1].ref.claims.quotes)&&rows[0].ref.toolResults.some((r,i)=>r.result.status==='COMPLETE'&&rows[1].ref.toolResults[i]?.result.status==='COMPLETE'&&r.result.value.totalCents!==rows[1].ref.toolResults[i].result.value.totalCents))changedPairs++}
 summary.L[split]={families:pairs.size,rows:li.length,calls:la.reduce((n,r)=>n+r.receipts.length,0)};
}
const controls=read('L/boundary-controls.json'),stale=read('L/stale-audit.json')[0];assert.equal(controls.length,5);assert.equal(stale.receipts[0].audit.terminal.status,'COMPLETE');assert.equal(stale.receipts[0].audit.guard.reason.code,'CATALOG_PLAN_NOT_CURRENT');assert.equal(controls[0].toolResults[0].result.status,'REJECT');assert.ok(!('value'in controls[0].toolResults[0].result));assert.ok(!('totalCents'in controls[0].claims.quotes.A));
assert.ok(changedPairs>0);
const write=(p,v)=>fs.writeFileSync(path.join(R,p),JSON.stringify(v,null,2)+'\n');
write('B/train/model-train.json',bTargets);write('L/train/model-train.json',lTargets);
write('reference-self-check.json',{status:'REFERENCE_SELF_CHECK_PASS',sourceHead:'901931f2783cdd6cd64ce8078a633ef9e73d94e0',schedulePanel:schedulePass,actualSolverOptimalParity:schedulePass,actualCatalogCalls:runs.size+1,changedQuotePairs:changedPairs,actualStaleGuard:'REJECT',summary,trainModelRows:{B:bTargets.length,L:lTargets.length},modelInference:'NOT_RUN',training:'NOT_RUN',qualification:'NOT_QUALIFIED'});
console.log(JSON.stringify(read('reference-self-check.json')));
