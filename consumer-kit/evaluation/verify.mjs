// Run in the independent installed consumer. Domain reference, not an LLM benchmark.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {join,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {solveResourceSchedule} from '@kaicreator/dh-ext-solver';
import {QuoteWorkflow} from '../src/sdk-only.mjs';
import {MaintenanceWorkflow} from '../src/maintenance.mjs';
import {evaluate,verifyReport,validateCases} from './evaluate.mjs';
const dir=dirname(fileURLToPath(import.meta.url)),json=p=>JSON.parse(readFileSync(p,'utf8'));
const suite=json(join(dir,'cases.json')),pins=json(join(dir,'source-pins.json'));
const sha=b=>createHash('sha256').update(b).digest('hex');
for(const [path,name] of [['consumer-kit/templates/shared/sdk-only.mjs','../src/sdk-only.mjs'],['consumer-kit/templates/shared/maintenance.mjs','../src/maintenance.mjs'],['consumer-kit/templates/shared/lookup.mjs','../src/lookup.mjs'],['consumer-kit/templates/shared/maintenance-config.json','../config/maintenance.json']])assert.equal(sha(readFileSync(join(dir,name))),pins[path].sha256);
const sourceRef=sha(readFileSync(join(dir,'source-pins.json')));
const ok=value=>({status:'COMPLETE',value}),stop=(status,code)=>({status,reason:{code,message:code}});
const tasks=[{id:'cut',machine:'a',duration:2,after:[]},{id:'finish',machine:'a',duration:1,after:['cut']},{id:'pack',machine:'b',duration:1,after:['finish']}],schedule={tasks,horizon:8,closed:{a:[0]}};
function legalSchedule(starts){
 const occupied=new Set();
 for(const t of tasks){
  const s=starts[t.id];if(!Number.isSafeInteger(s)||s<0||s+t.duration>8)return false;
  if(t.after.some(id=>starts[id]+tasks.find(x=>x.id===id).duration>s))return false;
  for(let i=s;i<s+t.duration;i++){const k=t.machine+':'+i;if(occupied.has(k)||schedule.closed[t.machine]?.includes(i))return false;occupied.add(k);}
 }
 return true;
}
const makespan=starts=>Math.max(...tasks.map(t=>starts[t.id]+t.duration));
// Independent bounded exhaustive comparator, not the native solver.
function exhaustive(cap){
 let best=null,visited=0;
 for(let cut=0;cut<8;cut++)for(let finish=0;finish<8;finish++)for(let pack=0;pack<8;pack++){
  if(++visited>cap)return stop('UNKNOWN','SCHEDULE_SEARCH_LIMIT');
  const starts={cut,finish,pack};if(!legalSchedule(starts))continue;
  if(!best||makespan(starts)<best.makespan)best={starts,makespan:makespan(starts),solver:'native-bounded-schedule-v1'};
 }
 return best?ok(best):stop('UNKNOWN','NO_SCHEDULE');
}
function domainReference(c){
 if(c.task==='schedule')return exhaustive(c.input.maxNodes);
 let x;try{x=JSON.parse(c.input);}catch{return stop('REJECT','INVALID_JSON');}
 if(c.task==='quote')return Number.isSafeInteger(x?.units)&&x.units>=1&&x.units<=100?ok({units:x.units,totalMinor:x.units*1250}):stop('REJECT','INVALID_UNITS');
 assert.equal(c.task,'maintenance');
 if(typeof x?.query!=='string'||typeof x?.region!=='string')return stop('REJECT','INVALID_INPUT');
 const tokens=x.query.trim().split(/\s+/u),docs=[{id:'repair',tokens:['设备','维修','时间','安排']},{id:'stock',tokens:['图书','库存']}];
 const hits=docs.map(d=>({id:d.id,matchedTerms:tokens.filter(t=>d.tokens.includes(t))})).filter(d=>d.matchedTerms.length);
 const action={local:'PREVIEW_SCHEDULE',external:'REVIEW'}[x.region];
 if(hits.length!==1||!action)return stop('UNKNOWN','MISSING_OR_AMBIGUOUS_FACTS');
 return ok({documentId:hits[0].id,matchedTerms:hits[0].matchedTerms,ruleId:x.region,action,source:'visible-fixture-1'});
}
const q=new QuoteWorkflow(),m=new MaintenanceWorkflow();
const baseline=async c=>({outcome:domainReference(c)});
const candidate=async c=>{
 if(c.task==='quote')return {outcome:await q.run(c.input)};
 if(c.task==='maintenance')return {outcome:await m.run(c.input)};
 const s=new StandardWorkflowSession({maxCalls:4,maxSteps:8,maxDepth:0},{current:()=>true,knowledge:{current:()=>({epoch:1,context:{scope:'root',revisions:new Map()}}),equal:Object.is,maxItems:0},limits:{maxWork:1000000,maxEvents:40,maxActiveScopes:4,maxActiveMs:5000,maxSettlementMs:1000,maxNoProgress:8},executionFlow:{maxRecords:40}});
 let nativeCalls=0;
 return {outcome:await s.run(root=>root.invokeOutcome(()=>{nativeCalls++;return solveResourceSchedule(schedule,{maxNodes:c.input.maxNodes,timeoutMs:1000});}),{goal:'bounded schedule evaluation',requiredKnowledge:[],terminalReads:0,validate:v=>legalSchedule(v.starts)&&makespan(v.starts)===v.makespan&&v.makespan===5?ok(undefined):stop('REJECT','INVALID_SCHEDULE')}),usage:{nativeCalls}};
};
const normalized=x=>x.status==='COMPLETE'?{status:x.status,value:x.value}:{status:x.status,reasonCode:x.reason.code};
const verify=async(c,actual)=>{
 const expected=normalized(domainReference(c));
 try{assert.deepEqual(actual,expected);return true;}catch{return false;}
};
const args={suite,baseline,candidate,verify,sourceRef};
const report=await evaluate(args);assert(verifyReport(report,suite,sourceRef));assert.equal(report.denominator,14);assert.equal(report.baseline.passed,14);assert.equal(report.candidate.passed,14);assert.equal(report.recommendation,'KEEP_BASELINE');assert.deepEqual(report.candidate.reportedUsage.nativeCalls,{reportedCases:2,total:2});
const negatives=[];
const rejectSuite=(name,mutate)=>{const x=structuredClone(suite);mutate(x);assert.throws(()=>validateCases(x));negatives.push(name);};
rejectSuite('duplicate case id',x=>x.cases.push(x.cases[0]));
rejectSuite('missing expected value',x=>delete x.cases[0].expected.value);
rejectSuite('unknown outcome',x=>x.cases[0].expected.status='OK');
const changed=structuredClone(report);changed.rows[0].candidate.actual.value.totalMinor=0;assert.throws(()=>verifyReport(changed,suite,sourceRef));negatives.push('altered result evidence');
const short=structuredClone(report);short.rows.pop();assert.throws(()=>verifyReport(short,suite,sourceRef));negatives.push('omitted denominator row');
const summary=structuredClone(report);summary.candidate.statusCounts.UNKNOWN=0;assert.throws(()=>verifyReport(summary,suite,sourceRef));negatives.push('altered aggregate');
const broken=await evaluate({...args,candidate:async c=>c.id===suite.cases[0].id?{outcome:ok({units:1,totalMinor:0})}:c.id===suite.cases[1].id?{outcome:{status:'INVALID'}}:c.id===suite.cases[2].id?{outcome:ok({units:100,totalMinor:125000}),usage:{modelCalls:-1}}:candidate(c)});
assert.equal(broken.denominator,14);assert.equal(broken.candidate.passed,11);assert.equal(broken.recommendation,'HOLD_CANDIDATE');assert.equal(broken.candidate.statusCounts.ADAPTER_ERROR,2);assert(verifyReport(broken,suite,sourceRef));negatives.push('wrong value retained','malformed outcome retained','invalid usage retained');
console.log(JSON.stringify({status:'DOMAIN_EVALUATION_PASS',report,negativeChecks:negatives,negativeReport:{denominator:broken.denominator,passed:broken.candidate.passed,failed:broken.candidate.failed,recommendation:broken.recommendation},limits:'Visible same-author technical examples; no independent quality or LLM claim.'},null,2));
