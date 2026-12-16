// Domain-owned evaluation helper. No authorization, execution policy or SDK runtime replacement.
import assert from 'node:assert/strict';
import {performance} from 'node:perf_hooks';
import {routeWorkflowOutcome} from '@kaicreator/domain-harness';
import {contentFingerprint} from '@kaicreator/dh-ext-data';
import {classificationMetrics} from '@kaicreator/dh-ext-evaluation';
const statuses=['COMPLETE','REJECT','ASK','WAIT','UNKNOWN','FAILED'];
const hash=x=>contentFingerprint(x,1048576);
const validText=x=>typeof x==='string'&&x.length>0&&x.length<=256;
const count=x=>Number.isSafeInteger(x)&&x>=0;
const isObject=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const fields=(x,required,optional=[])=>isObject(x)&&required.every(k=>Object.hasOwn(x,k))&&Object.keys(x).every(k=>required.includes(k)||optional.includes(k));
const clone=x=>structuredClone(x);
export function validateCases(c){
 assert(fields(c,['schema','scope','revision','tier','cases']),'CASE_FIELDS');
 assert.equal(c.schema,'dh-domain-evaluation/v1');assert(validText(c.scope)&&validText(c.revision));
 assert(['VISIBLE_TECHNICAL','DOMAIN_REFERENCE'].includes(c.tier));
 assert(Array.isArray(c.cases)&&c.cases.length>0&&c.cases.length<=1000);
 const seen=new Set();
 for(const r of c.cases){
  assert(fields(r,['id','family','task','input','expected','category']),'CASE_ROW_FIELDS');
  assert([r.id,r.family,r.task,r.category].every(validText)&&!seen.has(r.id),'CASE_ID');
  seen.add(r.id);assert(fields(r.expected,['status'],['value','reasonCode']));assert(statuses.includes(r.expected.status));
  assert(r.expected.status==='COMPLETE'?Object.hasOwn(r.expected,'value')&&!Object.hasOwn(r.expected,'reasonCode'):!Object.hasOwn(r.expected,'value')&&validText(r.expected.reasonCode),'REFERENCE_CONTRACT');
 }
 return hash(c);
}
function normalize(outcome){
 assert(isObject(outcome)&&statuses.includes(outcome.status),'INVALID_OUTCOME');
 if(outcome.status==='COMPLETE'){assert(Object.hasOwn(outcome,'value'),'MISSING_VALUE');return {status:outcome.status,value:clone(outcome.value)};}
 assert(validText(outcome.reason?.code),'MISSING_REASON');
 return {status:outcome.status,reasonCode:outcome.reason.code};
}
function summarize(rows,arm){
  const a=rows.map(r=>r[arm]),passed=a.filter(x=>x.passed).length;
  const counts=Object.fromEntries([...statuses,'ADAPTER_ERROR'].map(s=>[s,a.filter(x=>x.status===s).length]));
  const metric=classificationMetrics(rows.map(r=>({expected:r.expectedStatus,predicted:r[arm].status})),[...statuses,'ADAPTER_ERROR']);
  return {total:rows.length,passed,failed:rows.length-passed,verified:a.filter(x=>x.verified).length,complete:counts.COMPLETE,coverage:counts.COMPLETE/rows.length,accuracy:passed/rows.length,statusCounts:counts,statusAccuracy:metric.accuracy,elapsedMs:a.reduce((n,x)=>n+x.elapsedMs,0),reportedUsage:Object.fromEntries(['nativeCalls','declaredWorkUnits','modelCalls'].map(k=>[k,{reportedCases:a.filter(x=>x.usage?.[k]!==undefined).length,total:a.reduce((n,x)=>n+(x.usage?.[k]??0),0)}])),diagnoses:Object.fromEntries([...new Set(a.map(x=>x.diagnosis))].map(k=>[k,a.filter(x=>x.diagnosis===k).length]))};
 }
export async function evaluate({suite,baseline,candidate,verify,sourceRef}){
 const suiteRef=validateCases(suite);assert([baseline,candidate,verify].every(x=>typeof x==='function')&&validText(sourceRef));
 const frozen=clone(suite),rows=[];
 for(const c of frozen.cases){
  const record={id:c.id,family:c.family,task:c.task,category:c.category,inputRef:hash(c.input),referenceRef:hash(c.expected),expectedStatus:c.expected.status};
  for(const [name,run] of [['baseline',baseline],['candidate',candidate]]){
   const started=performance.now();let actual,verified,error=null,usage=null;
   try{
    const returned=await run(clone(c));assert(fields(returned,['outcome'],['usage']),'ADAPTER_CONTRACT');
    actual=normalize(await routeWorkflowOutcome(returned.outcome,Object.fromEntries(statuses.map(s=>[s,x=>x]))));
    if(returned.usage!==undefined){
     assert(fields(returned.usage,[],['nativeCalls','declaredWorkUnits','modelCalls'])&&Object.values(returned.usage).every(count),'INVALID_USAGE');usage=clone(returned.usage);
    }
    verified=await verify(clone(c),clone(actual))===true;
   }catch(e){error=e?.message?.slice(0,256)??'ADAPTER_ERROR';actual=null;verified=false;}
   const elapsedMs=performance.now()-started;
   const matched=actual!==null&&hash(actual)===record.referenceRef;
   const passed=matched&&verified;
   const diagnosis=error?'ADAPTER_ERROR':!verified?'RESULT_NOT_VERIFIED':!matched?'REFERENCE_MISMATCH':actual.status==='COMPLETE'?'VERIFIED_COMPLETE':c.category;
   const body={status:actual?.status??'ADAPTER_ERROR',actual,verified,matched,passed,diagnosis,error,elapsedMs,usage};
   record[name]={...body,evidenceRef:hash({suiteRef,sourceRef,caseId:c.id,inputRef:record.inputRef,referenceRef:record.referenceRef,arm:name,...body})};
  }
  rows.push(record);
 }
 assert.equal(validateCases(suite),suiteRef,'SUITE_CHANGED_DURING_EVALUATION');
 const b=summarize(rows,'baseline'),m=summarize(rows,'candidate');
 return {schema:'dh-domain-evaluation-report/v1',scope:frozen.scope,revision:frozen.revision,tier:frozen.tier,suiteRef,sourceRef,denominator:rows.length,baseline:b,candidate:m,delta:{passed:m.passed-b.passed,accuracy:m.accuracy-b.accuracy},recommendation:b.failed>0?'HOLD_BASELINE':m.failed>0?'HOLD_CANDIDATE':m.passed===b.passed?'KEEP_BASELINE':'REVIEW_GAIN',rows};
}
export function verifyReport(report,suite,sourceRef){
 assert.equal(report.suiteRef,validateCases(suite));assert.equal(report.sourceRef,sourceRef);
 assert.equal(report.denominator,suite.cases.length);assert.equal(report.rows.length,suite.cases.length);
 for(const [i,r] of report.rows.entries()){
  const c=suite.cases[i];assert.equal(r.id,c.id);assert.equal(r.inputRef,hash(c.input));assert.equal(r.referenceRef,hash(c.expected));
  for(const name of ['baseline','candidate']){
   const {evidenceRef,...body}=r[name];
   assert.equal(evidenceRef,hash({suiteRef:report.suiteRef,sourceRef,caseId:c.id,inputRef:r.inputRef,referenceRef:r.referenceRef,arm:name,...body}));
   assert.equal(body.matched,body.actual!==null&&hash(body.actual)===r.referenceRef);
   assert.equal(body.passed,body.matched&&body.verified);
  }
 }
 for(const arm of ['baseline','candidate']){
  assert.deepEqual(report[arm],summarize(report.rows,arm),'SUMMARY_MISMATCH');
 }
 assert.deepEqual(report.delta,{passed:report.candidate.passed-report.baseline.passed,accuracy:report.candidate.accuracy-report.baseline.accuracy});
 assert.equal(report.recommendation,report.baseline.failed>0?'HOLD_BASELINE':report.candidate.failed>0?'HOLD_CANDIDATE':report.candidate.passed===report.baseline.passed?'KEEP_BASELINE':'REVIEW_GAIN');
 return true;
}
