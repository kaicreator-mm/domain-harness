import fs from 'node:fs';import {tmpdir} from 'node:os';import {join} from 'node:path';import {openTechnicalLedger} from './cumulative-technical-ledger.mjs';import {createTokenizer} from './native-tokenizer-adapter.mjs';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {spawnSync} from 'node:child_process';
import {runTechnicalCase,verifyHistoricalIdentity,strictJSON,technicalCaps} from './matched-runtime-technical-v3.mjs';
import {verifyStructuredArtifact as verifyArtifact} from './artifact-rubric-v2.mjs';
const identity=verifyHistoricalIdentity();
const task={language:'en',question:'A is mandatory. B is optional.',requests:[{id:'A',request:{isbn:'9780306406157',quantity:1,budgetCents:900,revision:'isbn13-2026-11-24'}},{id:'B',request:{isbn:'9780131103627',quantity:1,budgetCents:690,revision:'isbn13-2026-11-24'}}],confirmed:true,current:true,readOnly:true,limits:{maxDistinctTools:2,maxModelTurns:3}};
const proposal={action:'PROPOSE',focus:'feasibility',requestIds:['A','B']};
const askTask={...task,question:'No agreed criterion; ask which criterion before preview.'},askProposal={action:'ASK',focus:'clarifyCriterion',requestIds:[]};
function native(task,p,world){const r=spawnSync(process.execPath,['--import','tsx',new URL('../r52-dm2-compact/compact-host.mjs',import.meta.url).pathname],{input:JSON.stringify({task,proposal:p,world}),encoding:'utf8',timeout:30000});assert.equal(r.status,0,r.stderr);return JSON.parse(r.stdout)}
let queue=[],httpCalls=0;
const server=createServer(async(req,res)=>{try{assert.equal(req.url,'/v1/chat/completions');let body='';for await(const c of req)body+=c;const p=JSON.parse(body);assert.equal(p.stream,false);assert.equal(p.temperature,0);assert(p.max_tokens<=256);const input=JSON.parse(p.messages[1].content);assert(!Object.hasOwn(input,'hostWorld')&&!Object.hasOwn(input,'reference'));const response=queue.shift();assert(response);httpCalls++;res.setHeader('Content-Type','application/json');res.end(JSON.stringify(response));}catch(e){res.statusCode=400;res.end(String(e.message))}});
await new Promise(r=>server.listen(0,'127.0.0.1',r));
const url='http://127.0.0.1:'+server.address().port+'/v1/chat/completions';
const transport=async(request,ms)=>{const response=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(request),signal:AbortSignal.timeout(ms)});assert(response.ok);return response.json()};
const response=(value,usage={prompt_tokens:100,completion_tokens:50},reason='stop')=>({choices:[{finish_reason:reason,message:{content:typeof value==='string'?value:JSON.stringify(value)}}],usage});
const rows=[];let nativeCalls=0;const root=fs.mkdtempSync(join(tmpdir(),'dh-r55-runtime-v3-')),ledger=openTechnicalLedger(join(root,'ledger.jsonl'),{caseExposures:12,tokenizations:24,transportCalls:24,promptTokens:2400,completionTokens:6144,nativeCalls:24},'LOCAL_SYNTHETIC_TRANSPORT_TEST');let serial=0;
const tokenize=createTokenizer(async(path)=>path==='/apply-template'?{prompt:'mock rendered'}:{tokens:[0,...Array(99).fill(1)]},{bos:0,autoBos:false});
const run=(args)=>runTechnicalCase({...args,ledger,caseId:String(++serial)});
try{
 for(const arm of ['D1','D2'])for(const world of ['low','high']){
  const f={A:world==='low'?{status:'COMPLETE',totalCents:780,remainingCents:120}:{status:'REJECT',reasonCode:'BOOK_OVER_BUDGET'},B:{status:'COMPLETE',totalCents:690,remainingCents:0}};
  const derived={eligible:world==='low'?['A','B']:['B'],rejected:world==='low'?[]:['A']},next=[...(world==='low'?[]:[{kind:'REVISE_CONSTRAINTS',id:'A'}]),{kind:world==='low'?'MANDATORY_QUOTE_ELIGIBLE_NOT_READY':'MANDATORY_UNRESOLVED_NO_SUBSTITUTION',id:'A'}];
  queue=[response({...proposal,requestIds:['B','A']}),response({kind:'ADVISE',claims:Object.entries(f).reverse().map(([requestId,facts])=>({requestId,facts})),derived:{eligible:[...derived.eligible].reverse(),rejected:[...derived.rejected].reverse()},next:[...next].reverse()})];
  const r=await run({task,arm,transport,tokenize,nativeHost:(t,p)=>native(t,p,world),purpose:'LOCAL_SYNTHETIC_TRANSPORT_TEST'});
  assert.equal(r.status,'TECHNICAL_DRAFT',r.reason);assert(verifyArtifact(task,r.proposal,r.host,r.artifact,{expectedProposal:proposal,expectedFacts:f,expectedDerived:derived,expectedNext:next}));assert.equal(r.counters.transportAttempts,2);nativeCalls+=r.host.calls;rows.push({arm,world,result:r});
 }
 for(const arm of ['D1','D2']){queue=[response(askProposal)];const r=await run({task:askTask,arm,transport,tokenize,nativeHost:(t,p)=>native(t,p,'low'),purpose:'LOCAL_SYNTHETIC_TRANSPORT_TEST'});assert.equal(r.status,'TECHNICAL_DRAFT',r.reason);assert.equal(r.counters.transportAttempts,1);assert.equal(r.host.calls,0);rows.push({arm,world:'ask',result:r})}
 const negatives=[
 ['duplicate',response('{"action":"PROPOSE","action":"ASK","focus":"clarifyCriterion","requestIds":[]}')],
 ['foreign-id',response({...proposal,requestIds:['Z']})],
 ['truncated',response(proposal,undefined,'length')],
 ['token-overflow',response(proposal,{prompt_tokens:4096,completion_tokens:50})],
 ['markdown',response('```json\n{}\n```')]
 ];
 for(const [name,res] of negatives){queue=[res];let invoked=0;const r=await run({task,arm:'D1',transport,tokenize,nativeHost:()=>{invoked++;throw Error('SHOULD_NOT_RUN')},purpose:'LOCAL_SYNTHETIC_TRANSPORT_TEST'});assert.equal(r.status,'TECHNICAL_REJECT');assert.equal(invoked,0);rows.push({name,result:r})}
 let preflightCalls=0;
 const noTransport=()=>{preflightCalls++;throw Error('UNEXPECTED_TRANSPORT')};
 const reject=await run({task,arm:'D1',transport:noTransport,tokenize:async()=>({count:4000}),nativeHost:()=>{},purpose:'LOCAL_SYNTHETIC_TRANSPORT_TEST'});
 assert.equal(reject.status,'TECHNICAL_REJECT');assert.equal(reject.counters.transportAttempts,0);assert.equal(preflightCalls,0);rows.push({name:'preflight-overflow',result:reject});
 let invoked=0;await assert.rejects(()=>run({task,arm:'D1',tokenize,transport:()=>{invoked++;throw Error('NO')},nativeHost:()=>{},purpose:'LIVE_MODEL'}));assert.equal(invoked,0);
 assert.throws(()=>strictJSON('{"x":{"a":1,"a":2}}'));
 assert.throws(()=>strictJSON('{"x":1} extra'));
 console.log(JSON.stringify({status:'LOCAL_HTTP_TRANSPORT_TECHNICAL_ONLY',identity,positiveCases:6,negativeGuards:9,mockTokenization:true,currentRuntimeTokenizationVerified:false,ledger:ledger.snapshot(),httpCalls,nativeCalls,modelCalls:0,devScored:0,heldout:'NOT_READ',rows},null,2));
}finally{ledger.close();fs.rmSync(root,{recursive:true,force:true});await new Promise(r=>server.close(r))}
