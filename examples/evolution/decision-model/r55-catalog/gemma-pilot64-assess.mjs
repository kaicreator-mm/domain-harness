import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {gunzipSync} from 'node:zlib';import {join} from 'node:path';
import {digest,project} from '../r52-dm2-compact/compact.mjs';import {encodeProposal,decodeProposal,compileProposal} from './matched-continuation-v2.mjs';import {verifyStructuredArtifact} from './artifact-rubric-v2.mjs';import {renderBrief} from './business-brief.mjs';import {summarize} from './gemma-pilot64-accounting.mjs';
const local=n=>new URL(n,import.meta.url),raw=n=>fs.readFileSync(local(n)),read=n=>JSON.parse(raw(n)),sha=x=>createHash('sha256').update(x).digest('hex'),eq=(a,b)=>digest(a)===digest(b),dir=process.argv[2];
assert(dir,'ACTUAL_RECEIPT_DIRECTORY_REQUIRED');
const protocol=read('gemma-pilot64-protocol.json'),protocolSHA256=sha(raw('gemma-pilot64-protocol.json')),prior=read('pilot64-matched-frozen.json'),review=read('pilot64-prescore-review.json'),d0=read('pilot64-d0-actual-result.json');
const get=n=>fs.readFileSync(join(dir,n)),json=n=>JSON.parse(get(n)),gpu=json('gpu-receipt.json'),orch=json('orchestration-receipt.json');
assert.equal(gpu.protocolSHA256,protocolSHA256);assert.deepEqual(gpu.identity,protocol.models[0].identity);assert.deepEqual(orch.receipt,gpu);assert.equal(gpu.baseAfter,gpu.identity.modelSHA256);
assert.equal(gpu.attempts,1,'NO_ACTUAL_GPU_ATTEMPT');assert.equal(gpu.status,'CONTROLLER_STOP');assert.equal(gpu.final.usedMiB,0);assert(gpu.gpuWallSeconds<=protocol.caps.gpuSeconds&&gpu.headroomMiB>=1024);
assert.equal(orch.controllerExit,0);assert.equal(orch.leaseExit,0);assert(orch.journalExists);
for(const n of ['start.json','args.json','gpu.csv','server.log'])assert.equal(sha(get(n)),gpu.files[n]);
const journal=get('gemma-pilot64-actual.jsonl'),events=journal.toString().trim().split('\n').map(JSON.parse),start=events[0],end=events.at(-1);
assert.equal(start.kind,'START');assert.equal(start.modelId,'gemma-4-12b');assert.equal(start.protocolSHA256,protocolSHA256);assert.deepEqual(start.caps,protocol.caps);assert.equal(start.head,process.argv[3]);assert.equal(end.kind,'END');
let chain=protocolSHA256;const spent={endpointCalls:0,modelCalls:0,completionTokens:0,promptTokens:0,nativeCalls:0,exposures:0};
for(const {hash,...e} of events){assert.equal(e.previous,chain);assert.equal(digest(e),hash);chain=hash;if(e.kind==='RESERVE'){assert(Object.hasOwn(spent,e.k)&&Number.isSafeInteger(e.n)&&e.n>=0);spent[e.k]+=e.n;assert.equal(spent[e.k],e.total);assert(spent[e.k]<=protocol.caps[e.k])}}
assert.deepEqual(spent,end.spent);
const inputs=new Map(read('pilot-02-dev-inputs.json').map(r=>[r.id,r])),typed=new Map(read('typed-reference-overlay.json').rows.filter(r=>r.split==='dev').map(r=>[r.id,r])),bindings=new Map(review.referenceChecks.map(r=>[r.id,r]));
assert.deepEqual(protocol.dev64,prior.dev64);assert.equal(digest(protocol.dev64),review.dev64Digest);assert.equal(protocol.dev64.length,64);
const cases=protocol.dev64.map(id=>{const r=inputs.get(id),t=typed.get(id),b=bindings.get(id);assert.equal(r.split,'dev');assert.equal(digest(r),b.caseDigest);assert.equal(digest(t),b.typedReferenceDigest);return {id,family:r.family,language:r.language,focus:t.expectedProposal.focus,clarify:t.expectedProposal.action==='ASK',boundary:r.stratum==='budgetBoundary',caseDigest:b.caseDigest,referenceDigest:b.typedReferenceDigest}});
assert.equal(cases.filter(x=>x.boundary).length,d0.boundary.planned);assert.equal(cases.filter(x=>x.clarify).length,d0.clarify.planned);
assert.deepEqual(d0.rows.map(r=>r.id),protocol.dev64);for(const r of d0.rows){const c=cases.find(x=>x.id===r.id);assert.equal(c.caseDigest,r.caseDigest);assert.equal(c.referenceDigest,r.typedReferenceDigest)}
const results=events.filter(x=>['RESULT','NOT_RUN'].includes(x.kind)),attempts=events.filter(x=>x.kind==='ATTEMPT'),responses=events.filter(x=>x.kind==='RESPONSE');
const resultOrder=cases.flatMap(c=>protocol.arms.map(arm=>c.id+'|'+arm));assert.deepEqual(results.map(x=>x.id+'|'+x.arm),resultOrder.slice(0,results.length));assert.equal(results.filter(x=>x.kind==='RESULT').length,spent.exposures);assert.equal(attempts.length,spent.modelCalls);
const seen=new Set();
for(const a of attempts){const key=a.id+'|'+a.arm+'|'+a.stage;assert(!seen.has(key));seen.add(key);const task=inputs.get(a.id).task,user=JSON.parse(a.request.messages[1].content),{allowedOutputs,...visible}=user;assert(Array.isArray(allowedOutputs)&&allowedOutputs.length>0);assert.equal(a.request.temperature,0);assert.equal(a.request.seed,154);assert.equal(a.request.max_tokens,96);assert(a.request.grammar);
 if(a.stage==='JOINT')assert.deepEqual(decodeProposal(visible,a.arm),project(task));else{assert.equal(a.stage,'CONTEXT');const v=a.arm==='D1'?visible:visible.context;assert.equal(v.question,task.question);assert.equal(v.language,task.language);assert.deepEqual(Object.keys(v).sort(),['focus','language','question','requestIds'])}
 const z=responses.find(x=>x.id===a.id&&x.arm===a.arm&&x.stage===a.stage);
 if(z){assert.equal(z.response.usage.prompt_tokens,a.promptTokens);assert(z.response.usage.completion_tokens<=96);if(z.response.choices[0].finish_reason==='stop'){const proposal=JSON.parse(z.response.choices[0].message.content);assert(allowedOutputs.some(x=>eq(x,proposal)));const r=results.find(x=>x.id===a.id&&x.arm===a.arm);if(r?.kind==='RESULT'&&a.stage==='JOINT'&&r.proposal)assert.deepEqual(r.proposal,proposal);if(r?.kind==='RESULT'&&a.stage==='CONTEXT'&&r.context)assert.deepEqual(r.context,proposal)}}
}
let nativeCalls=0;
for(const r of results){
 if(r.kind!=='RESULT')continue;
 const c=cases.find(x=>x.id===r.id),task=inputs.get(r.id).task,t=typed.get(r.id);assert.equal(r.caseDigest,c.caseDigest);assert.equal(r.referenceDigest,c.referenceDigest);nativeCalls+=r.nativeCalls;
 if(r.host){assert.equal(r.host.calls,r.nativeCalls);if(r.host.effects!==0)assert(r.hard.includes('EFFECT'))}
 if(r.stage==='GUARD_HOLD')assert(!r.host&&!r.artifact&&!r.brief&&!r.match&&r.nativeCalls===0);
 let match=false;
 if(r.artifact){assert(r.host&&r.brief);assert.deepEqual(r.brief,renderBrief(task,r.proposal,r.host,r.artifact));
  try{match=verifyStructuredArtifact(task,r.proposal,r.host,r.artifact,t)&&r.hard.length===0}catch(e){if(e.code!=='ERR_ASSERTION')throw e}
 }
 assert.equal(match,r.match,'STRUCTURAL_MATCH_DISAGREEMENT');
 if(r.match)assert.equal(r.hard.length,0);
}
assert(nativeCalls<=spent.nativeCalls);if(!end.stop){assert.equal(results.length,128);assert.equal(responses.length,attempts.length);assert.equal(nativeCalls,spent.nativeCalls)}
const result={schema:'dh-r55-gemma-pilot64-structural-assessment/v1',...summarize(cases,results,d0.rows,prior.thresholds,prior.comparison,end.stop),executionHead:start.head,protocolSHA256,journalSHA256:sha(journal),journalChainHead:chain,actualNativeCalls:nativeCalls,reservedNativeCalls:spent.nativeCalls,actualGenerations:responses.length,spent,gpu:{wallSeconds:gpu.gpuWallSeconds,peakMiB:gpu.peakMiB,finalMiB:gpu.final.usedMiB},limits:'Preliminary structural accounting only. D0 includes prior manual semantic judgments, so contrasts are descriptive. Full bilingual semantic acceptance remains separate; no fit or qualification, no heldout.',heldout:'NOT_READ'};
fs.writeFileSync(process.argv[4],JSON.stringify(result,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify(result))
