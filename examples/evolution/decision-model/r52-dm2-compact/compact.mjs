// DM2 compact residual Catalog adapter. Technical research only; no scope promotion.
// Input contains no future tool results or model-created native bindings.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
export const focus=['remaining','increment','largerRemaining','feasibility','budgetBoundary','clarifyCriterion'];
const canon=x=>Array.isArray(x)?'['+x.map(canon).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}':JSON.stringify(x);
export const digest=x=>createHash('sha256').update(canon(x)).digest('hex');
const keys=(x,k)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).sort().join('|')===k.slice().sort().join('|');
export function validateTask(x){
 assert(keys(x,['language','question','requests','confirmed','current','readOnly','limits']),'TASK_SCHEMA');
 assert(['en','zh'].includes(x.language)&&typeof x.question==='string'&&x.question.trim().length>0,'LANGUAGE_QUESTION');
 assert(x.confirmed===true&&x.current===true&&x.readOnly===true,'NATIVE_AUTHORITY');
 assert(keys(x.limits,['maxDistinctTools','maxModelTurns'])&&x.limits.maxDistinctTools===2&&x.limits.maxModelTurns===3,'BUDGET');
 assert(Array.isArray(x.requests)&&x.requests.length>=1&&x.requests.length<=2,'REQUEST_COUNT');
 const ids=new Set();
 for(const q of x.requests){
  assert(keys(q,['id','request'])&&typeof q.id==='string'&&q.id.length>0&&!ids.has(q.id),'REQUEST_ID');
  ids.add(q.id);const r=q.request;
  assert(keys(r,['isbn','revision','quantity','budgetCents'])&&/^\d{13}$/.test(r.isbn)&&typeof r.revision==='string'&&r.revision&&Number.isSafeInteger(r.quantity)&&r.quantity>=1&&r.quantity<=100&&Number.isSafeInteger(r.budgetCents)&&r.budgetCents>=0,'TYPED_REQUEST');
 }
 return new Map(x.requests.map(q=>[q.id,structuredClone(q.request)]));
}
export function project(x){
 const map=validateTask(x);
 return {stage:'PROPOSE',language:x.language,question:x.question,requestIds:[...map.keys()],focusOptions:[...focus],actionOptions:['ASK','PROPOSE']};
}
export function bind(x,p){
 const map=validateTask(x);
 assert(keys(p,['action','focus','requestIds'])&&focus.includes(p.focus)&&Array.isArray(p.requestIds),'PROPOSAL_SCHEMA');
 assert(p.requestIds.every(id=>typeof id==='string'&&map.has(id))&&new Set(p.requestIds).size===p.requestIds.length,'NATIVE_BINDING');
 if(p.action==='ASK'){assert(p.focus==='clarifyCriterion'&&p.requestIds.length===0,'ASK_SCHEMA');return []}
 assert(p.action==='PROPOSE'&&p.focus!=='clarifyCriterion'&&p.requestIds.length>=1&&p.requestIds.length<=2,'ACTION_BUDGET');
 // No model-supplied tool name, numeric argument, or authorization.
 return p.requestIds.map(id=>({tool:'catalog_preview',requestId:id,args:structuredClone(map.get(id))}));
}
export function observe(x,p,receipts){
 const calls=bind(x,p);assert(p.action==='PROPOSE'&&Array.isArray(receipts)&&receipts.length===calls.length,'RESULT_COUNT');
 const facts={},links={};
 for(let i=0;i<calls.length;i++){
  const c=calls[i],r=receipts[i],v=r.result;
  assert(r.requestId===c.requestId&&r.requestDigest===digest(c.args)&&r.resultDigest===digest(v),'RESULT_BINDING');
  assert(r.runId&&r.scopeId&&v&&typeof v.status==='string','ACTUAL_RECEIPT');
  const f={status:v.status};
  if(v.status==='COMPLETE'){
   const z=v.value;assert(z?.isbn===c.args.isbn&&z.quantity===c.args.quantity&&Number.isSafeInteger(z.totalCents)&&z.totalCents>=0&&z.totalCents<=c.args.budgetCents,'VERIFIED_AMOUNT');
   f.totalCents=z.totalCents;f.remainingCents=c.args.budgetCents-z.totalCents;
  }else{
   assert(v.status==='REJECT'&&v.reason?.code==='BOOK_OVER_BUDGET'&&!Object.hasOwn(v,'value'),'UNVERIFIED_RESULT');f.reasonCode=v.reason.code;
  }
  facts[c.requestId]=f;links[c.requestId]={requestDigest:r.requestDigest,resultDigest:r.resultDigest,runId:r.runId,scopeId:r.scopeId};
 }
 return {input:{stage:'ADVISE',language:x.language,question:x.question,focus:p.focus,observedQuoteFacts:facts},links};
}
export function compileTrainRow(row,audit){
 const x=row.input,claims=row.target.claims;
 assert(row.id===audit.id&&audit.businessEffects===0&&audit.reservationCapability===false&&digest(audit.sourceRowsBefore)===digest(audit.sourceRowsAfter),'AUDIT');
 assert(row.allowedCallSets.length===1,'REFERENCE_CALL_SET');
 const calls=row.allowedCallSets[0],p={action:calls.length?'PROPOSE':'ASK',focus:claims.focus,requestIds:calls.map(c=>c.requestId)};
 assert.deepEqual(bind(x,p),calls);
 const result=[{id:row.id+':PROPOSE',family:row.family,stage:'PROPOSE',prompt:project(x),completion:p}];
 if(p.action==='ASK'){assert(row.target.terminal==='ASK'&&audit.receipts.length===0&&row.continuation.length===0&&Object.keys(claims.quotes).length===0,'REFERENCE_ASK');return result}
 assert(audit.receipts.length===row.continuation.length,'AUDIT_COUNT');
 for(let i=0;i<audit.receipts.length;i++){
  const a=audit.receipts[i],c=row.continuation[i];
  assert(a.requestId===c.requestId&&a.requestDigest===c.requestDigest&&a.resultDigest===c.resultDigest&&digest(a.result)===digest(c.result),'AUDIT_PARITY');
 }
 const post=observe(x,p,audit.receipts);
 const quotes=Object.fromEntries(Object.entries(post.input.observedQuoteFacts).map(([id,f])=>[id,{...f,requestDigest:post.links[id].requestDigest,resultDigest:post.links[id].resultDigest}]));
 assert.deepEqual(quotes,claims.quotes);
 result.push({id:row.id+':ADVISE',family:row.family,stage:'ADVISE',prompt:post.input,completion:{focus:p.focus,explanation:row.target.exampleExplanation}});
 return result;
}
