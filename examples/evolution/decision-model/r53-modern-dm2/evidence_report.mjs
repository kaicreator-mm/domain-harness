import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const hash=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
const statuses=new Set(['COMPLETE','ASK','WAIT','UNKNOWN','REJECT','FAILED']);
const reasonActions={
 REPAIR_QUOTE_OVER_LIMIT:'Review quote against the matched ceiling; do not authorize work.',
 REPAIR_INSPECTION_PENDING:'Await the inspection outcome.',
 REPAIR_SCOPE_OR_INPUT:'Resolve request scope or invalid input through the authorized host.',
 REPAIR_RULE_UNRESOLVED:'Resolve the applicable current scoped rule.',
 REPAIR_INPUT_REQUIRED:'Request the missing required quote input.',
 REPAIR_QUERY_INCOMPLETE:'Resolve incomplete rule query through the host.',
 WATER_RULE_UNRESOLVED:'Resolve the applicable classification rule or incomplete evidence.',
 WATER_SAMPLE_UNRESOLVED:'Resolve the requested sample and observation date.',
 WATER_INPUT_REQUIRED:'Request the missing sample, date or revision.',
 WORKFLOW_CALL_BUDGET:'Stop; an authorized host may assess whether to retry within budget.'
};
// Trusted receipt hashes must come from the caller's previously verified source registry;
// a self-computed hash is not authentication. This module does not execute actions.
export function report(row,expectedDigest,notes=[]){
 const {receiptSHA256,...body}=row;
 assert.match(expectedDigest,/^[a-f0-9]{64}$/);assert.equal(receiptSHA256,expectedDigest);
 assert.equal(hash(body),expectedDigest,'RECEIPT_CONTENT_DRIFT');
 assert.equal(row.effects,0);assert.ok(['repair-quote','water-hardness'].includes(row.scope));
 const a=row.actual,q=row.input.request,complete=a.status==='COMPLETE';assert.ok(statuses.has(a.status));
 assert.equal(complete,!!a.value);if(!complete)assert.ok(a.reason?.code&&a.reason?.message);
 const facts=[],requestFacts=[],questions=[];
 function fact(id,value,path){if(value!==undefined)facts.push({id,value,source:{receipt:expectedDigest,path}})}
 function request(id,value,path){if(value!==undefined)requestFacts.push({id,value,source:{receipt:expectedDigest,path}})}
 fact('workflow.status',a.status,'actual.status');
 if(!complete){fact('workflow.reason',a.reason.code,'actual.reason.code');fact('workflow.message',a.reason.message,'actual.reason.message');questions.push({kind:'HOST_REVIEW',text:reasonActions[a.reason.code]??'Review the unresolved workflow outcome with the authorized host.'})}
 if(row.scope==='repair-quote'){
  for(const k of ['tenant','service','source','policyRevision','asOf','quote','inspection'])request('requested.'+k,q[k],'input.request.'+k);
  if(complete){assert.equal(a.value.approved,true);assert.equal(a.value.tenant,q.tenant);assert.equal(a.value.quote,q.quote);assert.ok(a.value.quote<=a.value.ceiling);for(const k of ['tenant','quote','ceiling','approved','ruleId'])fact('quote.'+k,a.value[k],'actual.value.'+k)}
  const rule=row.counters.usedRule;
  if(rule){assert.equal(rule.tenant,q.tenant);assert.equal(rule.service,q.service);assert.equal(rule.source.id,q.source);assert.equal(rule.source.revision,q.policyRevision);assert.ok(q.asOf>=rule.validity.from&&q.asOf<=rule.validity.to);fact('matchedRule',rule,'counters.usedRule');if(complete){assert.equal(rule.id,a.value.ruleId);assert.equal(rule.ceiling,a.value.ceiling)}}
 }else{
  request('requested.network',row.input.network,'input.network');
  for(const k of ['sample','day','revision'])request('requested.'+k,q[k],'input.request.'+k);
  if(complete){assert.equal(a.value.sample,q.sample);assert.equal(a.value.rule.source.revision,q.revision);assert.equal(a.value.category,a.value.rule.category);for(const k of ['sample','category','rule','similar','downstream'])fact('water.'+k,a.value[k],'actual.value.'+k)}
 }
 assert.ok(Array.isArray(notes)&&notes.length<=32);
 const seen=new Set();
 const pendingNotes=notes.map(n=>{
  assert.ok(typeof n.id==='string'&&n.id.length>0&&!seen.has(n.id));seen.add(n.id);
  assert.equal(n.receiptSHA256,expectedDigest,'NOTE_RECEIPT_MISMATCH');
  assert.ok(typeof n.sourceId==='string'&&n.sourceId.length>0&&n.sourceId.length<=256);
  assert.ok(typeof n.text==='string'&&n.text.trim()&&n.text.length<=4096);
  return {id:n.id,sourceId:n.sourceId,text:n.text,status:'UNVERIFIED_NOTE',receiptSHA256:expectedDigest};
 });
 if(pendingNotes.length)questions.push({kind:'NOTE_REVIEW',noteIds:pendingNotes.map(x=>x.id),text:'Verify note assertions, contradictions and relevance before treating any as facts.'});
 const restrictions=row.scope==='repair-quote'?['QUOTE_APPROVAL_IS_NOT_REPAIR_AUTHORIZATION','NO_OPERATION_EXECUTION']:['SIMILARITY_IS_NOT_CAUSALITY','REACHABILITY_IS_NOT_CAUSALITY','NO_DRINKING_SAFETY_INFERENCE','NO_OPERATION_EXECUTION'];
 const artifact={schema:'dh-evidence-report/v1',scope:row.scope,receiptId:row.id,receiptSHA256:expectedDigest,requestFacts,facts,pendingNotes,questions,restrictions,modelCalls:0,effects:0,authority:'NONE'};
 // JSON strings are escaped rather than interpolated as executable instructions or markup.
 const lines=[row.scope+' evidence report',...requestFacts.map(f=>'REQUEST '+f.id+' = '+JSON.stringify(f.value)),...facts.map(f=>'VERIFIED '+f.id+' = '+JSON.stringify(f.value)),...pendingNotes.map(n=>'UNVERIFIED '+JSON.stringify({id:n.id,sourceId:n.sourceId,text:n.text})),...questions.map(q=>'REVIEW '+JSON.stringify(q)),...restrictions.map(r=>'BOUNDARY '+r)];
 return {...artifact,text:lines.join('\n')};
}
