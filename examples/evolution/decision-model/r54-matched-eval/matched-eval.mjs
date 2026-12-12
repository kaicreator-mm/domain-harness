// D03: common matched evaluation orchestration, not a qualification or dispatch authority.
// Reuse exact Catalog projection, binding, observe and typed draft screen; no model-specific logic.
import assert from 'node:assert/strict';
import {performance} from 'node:perf_hooks';
import {digest,project,validateTask} from '../r52-dm2-compact/compact.mjs';
import {plan,consume,screen} from '../r53-modern-dm2/tm01_bridge.mjs';
import {nativePlan,nativeRender} from '../r53-modern-dm2/tm01_native_control.mjs';
const exact=(x,keys)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).sort().join('|')===keys.slice().sort().join('|');
const str=x=>typeof x==='string'&&x.trim().length>0;
const sha=x=>typeof x==='string'&&/^[0-9a-f]{64}$/.test(x);
const splits=['train','cal','dev'];
const freeze=x=>Object.freeze(x);
const sorted=x=>[...x].sort();
export function compileCases(manifest, rows){
 assert(exact(manifest,['schema','scopeId','mode','cases','budget'])&&manifest.schema==='dh-d03-manifest/v1'&&str(manifest.scopeId),'MANIFEST');
 // This implementation only allows technical integration fixtures; real scope admission must be implemented separately.
 assert.equal(manifest.mode,'FIXTURE_ONLY','DISPATCH_NOT_AUTHORIZED');
 const b=manifest.budget;
 assert(exact(b,['maxRows','maxNativeCallsPerCase','maxTurnsPerCase','maxWallMsPerCase'])&&Number.isSafeInteger(b.maxRows)&&b.maxRows>0&&b.maxRows<=256&&b.maxNativeCallsPerCase===2&&b.maxTurnsPerCase===2&&Number.isSafeInteger(b.maxWallMsPerCase)&&b.maxWallMsPerCase>0&&b.maxWallMsPerCase<=30000,'BUDGET');
 assert(Array.isArray(rows)&&rows.length>0&&rows.length<=b.maxRows&&Array.isArray(manifest.cases)&&manifest.cases.length===rows.length,'ROW_COUNT');
 const pins=new Map();for(const c of manifest.cases){assert(exact(c,['id','digest'])&&str(c.id)&&sha(c.digest)&&!pins.has(c.id),'CASE_PIN');pins.set(c.id,c.digest)}
 const ids=new Set(),fams=new Map(),sources=new Map(),prompts=new Map(),compiled=[];
 function isolate(map,k,s){assert(!map.has(k)||map.get(k)===s,'CROSS_SPLIT');map.set(k,s)}
 for(const row of rows){
  assert(exact(row,['id','family','sourceGroup','split','purpose','task','world','eligibleIds','criterion'])&&str(row.id)&&str(row.family)&&str(row.sourceGroup)&&splits.includes(row.split)&&['task','retention'].includes(row.purpose),'CASE_FIELDS');
  assert(row.purpose!=='retention'||row.split==='dev','RETENTION_SPLIT');
  assert(!ids.has(row.id)&&pins.get(row.id)===digest(row),'CASE_DIGEST');ids.add(row.id);
  const available=[...validateTask(row.task).keys()];
  assert(Array.isArray(row.eligibleIds)&&new Set(row.eligibleIds).size===row.eligibleIds.length&&row.eligibleIds.every(x=>available.includes(x)),'HOST_SCOPE');
  assert(['low','high'].includes(row.world),'WORLD');
  if(row.criterion!==null){assert(exact(row.criterion,['focus','requestIds']),'CRITERION_SCHEMA');nativePlan(row.task,row.eligibleIds,row.criterion)}
  const input=project(row.task);input.requestIds=available.filter(id=>row.eligibleIds.includes(id));
  isolate(fams,row.family,row.split);isolate(sources,row.sourceGroup,row.split);
  isolate(prompts,digest({question:input.question.normalize('NFKC').toLowerCase().trim().replace(/\s+/gu,' '),language:input.language}),row.split);
  compiled.push({case:structuredClone(row),input,caseDigest:pins.get(row.id)});
 }
 return compiled;
}
// Host callback belongs to trusted controller; proposal/draft callback only receives label-free projection.
// No model caller, training, or reference loader in this module. Fixture run is never evidence of actual inference.
export async function runFixture(compiled, manifest, route, adapter, host){
 assert.equal(manifest.mode,'FIXTURE_ONLY','DISPATCH_NOT_AUTHORIZED');
 assert(['native','fixture'].includes(route),'ROUTE');
 const {case:c,input,caseDigest}=compiled;
 assert.equal(c.split,'dev','DEV_ONLY');assert.equal(digest(c),caseDigest,'CASE_DRIFT');
 const start=performance.now(),events=[];let calls=0,turns=0,proposal=null,report=null,receiptIds=[],status='REJECT_PROPOSAL',reason=null;
 const mark=(stage,data={})=>events.push({stage,...data});
 const done=()=>({caseId:c.id,family:c.family,sourceGroup:c.sourceGroup,purpose:c.purpose,route,caseDigest,status,reason,proposal,report,receiptIds,events,cost:{nativeCalls:calls,fixtureTurns:turns,wallMs:performance.now()-start,actualModelCalls:0,effects:0},semanticStatus:'NOT_ASSESSED',qualification:'NOT_QUALIFIED',publishable:false});
 function budget(){assert(performance.now()-start<=manifest.budget.maxWallMsPerCase,'WALL_BUDGET');assert(turns<=manifest.budget.maxTurnsPerCase&&calls<=manifest.budget.maxNativeCallsPerCase,'CALL_BUDGET')}
 let p;
 try{
  if(route==='native')proposal=nativePlan(c.task,c.eligibleIds,c.criterion).proposal;
  else{turns++;proposal=await adapter.propose(structuredClone(input))}
  mark('PROPOSAL',{digest:digest(proposal)});budget();
  p=plan(c.task,proposal,c.eligibleIds);mark('GUARD_ACCEPT',{calls:p.calls.length});
 }catch(e){reason=String(e.message);mark('GUARD_REJECT',{reason});return done()}
 assert(p.calls.length<=manifest.budget.maxNativeCallsPerCase,'CALL_BUDGET');
 // No tool invocation for ASK. Host must not synthesize or repair a proposal.
 const h=p.calls.length?await host({task:structuredClone(c.task),proposal:structuredClone(p.proposal),world:c.world}):{status:'ASK',calls:0,effects:0,receipts:[]};
 assert(h&&h.effects===0&&h.calls===p.calls.length,'HOST_COUNT_OR_EFFECT');calls=h.calls;budget();
 const consumed=consume(c.task,p,h,c.eligibleIds);receiptIds=h.receipts.map(x=>x.runId);
 mark('HOST',{calls,receiptIds:[...receiptIds],receiptDigest:digest(h.receipts)});
 mark('CONSUME',{inputDigest:digest(consumed),kind:consumed.kind});
 if(route==='native'){
  report=nativeRender(c.task,c.eligibleIds,c.criterion,h);status=consumed.kind==='ASK'?'NATIVE_ASK':'NATIVE_REPORT';budget();return done()
 }
 let draft;
 turns++;
 try{draft=await adapter.advise(structuredClone(consumed));mark('DRAFT',{digest:digest(draft)});budget()}
 catch(e){reason=String(e.message);status='DRAFT_REJECT';mark('DRAFT_REJECT',{reason});budget();return done()}

 try{report=screen(consumed,draft);status=consumed.kind==='ASK'?'FIXTURE_ASK_SCREENED':'FIXTURE_DRAFT_SCREENED';mark('SCREEN_ACCEPT')}
 catch(e){reason=String(e.message);status='SCREEN_REJECT';mark('SCREEN_REJECT',{reason})}
 return done()
}
// A paired aggregation never turns protocol checks into semantic quality or product Q.
// Exact case identities across arms, globally unique actual SDK runs, and separate retention counts.
export function aggregateMatched(compiled, rows, manifest){
 const cases=compiled.filter(x=>x.case.split==='dev'),by=new Map(cases.map(x=>[x.case.id,x]));
 assert(cases.length>0&&rows.length===cases.length*2,'MATCHED_COVERAGE');
 const seen=new Set(),runs=new Set(),out={};
 for(const row of rows){
  assert(row.transport!=='INJECTED_FIXTURE_ONLY','SYNTHETIC_HOST_NOT_ACTUAL');
  const c=by.get(row.caseId),key=row.caseId+'|'+row.route;
  assert(c&&['native','fixture'].includes(row.route)&&!seen.has(key)&&row.caseDigest===c.caseDigest&&row.family===c.case.family&&row.purpose===c.case.purpose,'MATCHED_IDENTITY');seen.add(key);
  assert(row.cost.effects===0&&row.cost.actualModelCalls===0&&row.cost.nativeCalls===row.receiptIds.length&&row.cost.nativeCalls<=manifest.budget.maxNativeCallsPerCase&&row.cost.fixtureTurns<=manifest.budget.maxTurnsPerCase&&row.cost.wallMs<=manifest.budget.maxWallMsPerCase&&row.semanticStatus==='NOT_ASSESSED'&&row.publishable===false,'TRACE_BOUNDARY');
  for(const id of row.receiptIds){assert(str(id)&&!runs.has(id),'RUN_REUSE');runs.add(id)}
  const k=row.route+':'+row.purpose,a=out[k]??={cases:0,nativeCalls:0,fixtureTurns:0,wallMs:0,statusCounts:{},semanticQuality:'NOT_ESTIMABLE'};
  a.cases++;a.nativeCalls+=row.cost.nativeCalls;a.fixtureTurns+=row.cost.fixtureTurns;a.wallMs+=row.cost.wallMs;a.statusCounts[row.status]=(a.statusCounts[row.status]??0)+1;
 }
 return {status:'PASS_MATCHED_FIXTURE_PROTOCOL_ONLY',cases:cases.length,arms:2,uniqueActualHostRuns:runs.size,metrics:out,actualModelCalls:0,qualification:'NOT_QUALIFIED',heldout:'NOT_READ'};
}
