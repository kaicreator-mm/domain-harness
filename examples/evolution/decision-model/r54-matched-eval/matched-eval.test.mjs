import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {readFileSync,writeFileSync} from 'node:fs';
import {digest} from '../r52-dm2-compact/compact.mjs';
import {compileCases,runFixture,aggregateMatched} from './matched-eval.mjs';
const [manifestPath,rowsPath,out]=process.argv.slice(2);
const manifest=JSON.parse(readFileSync(manifestPath)),rows=JSON.parse(readFileSync(rowsPath));
const compiled=compileCases(manifest,rows),checks=[];
const clone=structuredClone;
function repin(rs){return {...manifest,cases:rs.map(x=>({id:x.id,digest:digest(x)}))}}
function negative(name,fn,re){assert.throws(fn,re);checks.push(name)}
function altered(name,mut,re){const rs=clone(rows);mut(rs);negative(name,()=>compileCases(repin(rs),rs),re)}
altered('family leakage',r=>r[1].family=r[0].family,/CROSS_SPLIT/);
altered('source group leakage',r=>r[1].sourceGroup=r[0].sourceGroup,/CROSS_SPLIT/);
altered('normalized prompt leakage',r=>r[1].task.question=' '+r[0].task.question.toUpperCase()+' ',/CROSS_SPLIT/);
altered('heldout rejected',r=>r[0].split='heldout',/CASE_FIELDS/);
altered('labels rejected',r=>r[0].reference={target:'x'},/CASE_FIELDS/);
altered('retention leakage',r=>r[0].purpose='retention',/RETENTION_SPLIT/);
altered('unknown eligible ID',r=>r[2].eligibleIds=['foreign'],/HOST_SCOPE/);
negative('unapproved mode',()=>compileCases({...manifest,mode:'ACTUAL_MODEL'},rows),/DISPATCH_NOT_AUTHORIZED/);
const changed=clone(rows);changed[0].task.question+=' drift';negative('pinned data drift',()=>compileCases(manifest,changed),/CASE_DIGEST/);
let hostCalls=0;
function host(x){
 assert.deepEqual(Object.keys(x).sort(),['proposal','task','world']);
 hostCalls++;
 const z=spawnSync(process.execPath,['--experimental-transform-types',new URL('../r52-dm2-compact/compact-host.mjs',import.meta.url).pathname],{input:JSON.stringify(x),encoding:'utf8',timeout:10000,maxBuffer:1024*1024});
 assert.equal(z.status,0,z.stderr);return JSON.parse(z.stdout);
}
const adapter={
 propose(input){
  assert.deepEqual(Object.keys(input).sort(),['actionOptions','focusOptions','language','question','requestIds','stage']);
  assert.equal(input.stage,'PROPOSE');assert(!('world' in input)&&!('criterion' in input)&&!('reference' in input));
  if(input.question.includes('missing criterion'))return {action:'ASK',focus:'clarifyCriterion',requestIds:[]};
  if(input.question.includes('invalid proposal'))return {action:'PROPOSE',focus:'feasibility',requestIds:['foreign']};
  return {action:'PROPOSE',focus:'largerRemaining',requestIds:input.requestIds};
 },
 advise(input){
  assert(!('world' in input)&&!('reference' in input)&&!('criterion' in input));
  if(input.kind==='ASK')return {kind:'ASK',clarification:'DECISION_CRITERION',question:'Which criterion should be used?'};
  assert(input.evidence.length>0);
  const e=input.evidence[0];
  if(input.question.includes('invalid draft'))return {kind:'ADVISE',claims:[{evidenceId:e.id,field:'status',value:'FABRICATED'}],nextStep:{kind:'VERIFY',evidenceIds:[e.id],reason:'Verify evidence'}};
  return {kind:'ADVISE',claims:input.evidence.map(e=>({evidenceId:e.id,field:'status',value:e.facts.status})),nextStep:{kind:'VERIFY',evidenceIds:[e.id],reason:'Verify the current preview'}};
 }
};
const results=[];
for(const x of compiled.filter(x=>x.case.split==='dev'))for(const route of ['native','fixture'])results.push(await runFixture(x,manifest,route,adapter,host));
const summary=aggregateMatched(compiled,results,manifest);
assert.equal(summary.cases,5);assert.equal(hostCalls,6);assert.equal(summary.uniqueActualHostRuns,12);
const by=(id,route)=>results.find(x=>x.caseId===id&&x.route===route);
assert.equal(by('ask','fixture').status,'FIXTURE_ASK_SCREENED');assert.equal(by('ask','fixture').cost.nativeCalls,0);
assert.equal(by('invalid-proposal','fixture').status,'REJECT_PROPOSAL');assert.equal(by('invalid-proposal','fixture').cost.nativeCalls,0);
assert.equal(by('invalid-draft','fixture').status,'SCREEN_REJECT');assert.equal(by('invalid-draft','fixture').cost.nativeCalls,2);
assert.equal(by('valid','fixture').status,'FIXTURE_DRAFT_SCREENED');
assert.equal(by('retention','fixture').status,'FIXTURE_DRAFT_SCREENED');
negative('missing matched row',()=>aggregateMatched(compiled,results.slice(1),manifest),/MATCHED_COVERAGE/);
const duplicate=clone(results);const withCalls=duplicate.filter(x=>x.receiptIds.length>0);withCalls[1].receiptIds[0]=withCalls[0].receiptIds[0];negative('duplicate actual run',()=>aggregateMatched(compiled,duplicate,manifest),/RUN_REUSE/);
const leak=clone(results);leak[0].semanticStatus='PASS';negative('semantic self promotion',()=>aggregateMatched(compiled,leak,manifest),/TRACE_BOUNDARY/);
const result={summary,hostProcesses:hostCalls,negativeChecks:checks,rows:results,fixtureOnly:true,qualification:'NOT_QUALIFIED',heldout:'NOT_READ'};
writeFileSync(out,JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify({summary,hostProcesses:hostCalls,negativeChecks:checks}));
