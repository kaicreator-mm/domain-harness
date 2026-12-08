import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {digest,bind} from '../r52-dm2-compact/compact.mjs';
import {compileCases,aggregateMatched} from './matched-eval.mjs';
import {runBoundaryFixture} from './boundary-composition.mjs';
const load=p=>JSON.parse(readFileSync(new URL(p,import.meta.url)));
const manifest=load('./manifest.json'),cases=compileCases(manifest,load('./fixtures.json'));
const row=id=>cases.find(x=>x.case.id===id);
const reply=(raw,finish_reason='stop')=>({choices:[{finish_reason,message:{role:'assistant',content:raw}}],usage:{prompt_tokens:20,completion_tokens:8,total_tokens:28}});
const propose=JSON.stringify({action:'PROPOSE',focus:'largerRemaining',requestIds:['A','B']});
const ask=JSON.stringify({action:'ASK',focus:'clarifyCriterion',requestIds:[]});
const draft=JSON.stringify({kind:'ADVISE',claims:[{evidenceId:'preview:A',field:'status',value:'COMPLETE'}],nextStep:{kind:'VERIFY',evidenceIds:['preview:A'],reason:'Verify preview'}});
const askDraft=JSON.stringify({kind:'ASK',clarification:'DECISION_CRITERION',question:'Which criterion?'});
function hostFixture(){let count=0;return {get count(){return count},call:async({task,proposal})=>{
 count++;const calls=bind(task,proposal);
 return {status:'OBSERVED',calls:calls.length,effects:0,receipts:calls.map((c,i)=>{
  const result={status:'COMPLETE',value:{isbn:c.args.isbn,quantity:c.args.quantity,totalCents:100}};
  return {requestId:c.requestId,requestDigest:digest(c.args),resultDigest:digest(result),result,runId:'fixture-only:'+i,scopeId:'fixture-only'};
 })};
}}}
async function run(id,send){const h=hostFixture(),r=await runBoundaryFixture(row(id),manifest,send,h.call);return [r,h.count]}
test('raw proposal -> TM01 plan/observe -> raw draft -> screen, no promotion',async()=>{
 const [r,h]=await run('valid',async(req,stage)=>{assert.equal(req.messages.length,1);assert.equal(req.stream,false);return reply(stage==='PROPOSE'?propose:draft)});
 assert.equal(h,1);assert.equal(r.status,'FIXTURE_DRAFT_SCREENED');assert.equal(r.cost.nativeCalls,2);assert.equal(r.cost.fixtureTurns,2);assert.equal(r.cost.actualModelCalls,0);
 assert.deepEqual(r.stages.map(x=>x.status),['RAW_OBJECT_ACCEPTED','RAW_OBJECT_ACCEPTED']);assert.equal(r.captures.length,2);assert.equal(r.publishable,false);assert.equal(r.nativeSession,'NOT_RUN');
});
test('ASK never calls host, draft still guarded',async()=>{const [r,h]=await run('ask',async(_,s)=>reply(s==='PROPOSE'?ask:askDraft));assert.equal(h,0);assert.equal(r.status,'FIXTURE_ASK_SCREENED');assert.equal(r.cost.nativeCalls,0)});
test('fenced proposal stops before host and draft',async()=>{const [r,h]=await run('valid',async()=>reply('~~~json\n{}\n~~~'));assert.equal(h,0);assert.equal(r.status,'REJECT_PROPOSAL');assert.equal(r.stages.length,1);assert.equal(r.captures[0].status,'RAW_REJECTED')});
test('valid JSON with foreign binding rejected before host',async()=>{const [r,h]=await run('valid',async()=>reply(JSON.stringify({action:'PROPOSE',focus:'remaining',requestIds:['foreign']})));assert.equal(h,0);assert.equal(r.status,'REJECT_PROPOSAL');assert.equal(r.captures[0].status,'RAW_OBJECT_ACCEPTED')});
test('draft raw rejection retains previous tool trace and stage captures',async()=>{const raw='~~~json\n{}\n~~~';const [r,h]=await run('valid',async(_,s)=>reply(s==='PROPOSE'?propose:raw));assert.equal(h,1);assert.equal(r.status,'DRAFT_REJECT');assert.equal(r.cost.nativeCalls,2);assert.equal(r.receiptIds.length,2);assert.equal(r.captures[1].raw,raw);assert.equal(r.events.at(-1).stage,'DRAFT_REJECT')});
test('fabricated typed claim is rejected after raw acceptance',async()=>{const bad=JSON.stringify({kind:'ADVISE',claims:[{evidenceId:'preview:A',field:'status',value:'FABRICATED'}],nextStep:{kind:'VERIFY',evidenceIds:['preview:A'],reason:'Verify'}});const [r,h]=await run('valid',async(_,s)=>reply(s==='PROPOSE'?propose:bad));assert.equal(h,1);assert.equal(r.status,'SCREEN_REJECT');assert.equal(r.captures[1].status,'RAW_OBJECT_ACCEPTED')});
test('draft transport failure keeps host evidence without invented raw capture',async()=>{const [r,h]=await run('valid',async(_,s)=>{if(s==='DRAFT')throw Error('fixture timeout');return reply(propose)});assert.equal(h,1);assert.equal(r.status,'DRAFT_REJECT');assert.equal(r.receiptIds.length,2);assert.equal(r.stages[1].status,'TRANSPORT_REJECTED');assert.equal(r.captures.length,1)});
test('malformed response envelope is not raw acceptance',async()=>{const [r,h]=await run('valid',async()=>({choices:[]}));assert.equal(h,0);assert.equal(r.status,'REJECT_PROPOSAL');assert.equal(r.stages[0].status,'RESPONSE_REJECTED_BEFORE_CAPTURE');assert.equal(r.captures.length,0)});
test('actual model mode denied before callbacks',async()=>{await assert.rejects(runBoundaryFixture(row('valid'),{...manifest,mode:'ACTUAL_MODEL'},()=>{throw Error('must not call')},()=>{throw Error('must not call')}),/DISPATCH_NOT_AUTHORIZED/)});

test('projection drift blocked before fixture calls',async()=>{const changed=structuredClone(row('valid'));changed.input.question='changed question';await assert.rejects(runBoundaryFixture(changed,manifest,()=>{throw Error('must not call')},()=>{throw Error('must not call')}),/PROJECTION_DRIFT/)});
test('manifest case pin mismatch blocked before fixture calls',async()=>{const m=structuredClone(manifest);m.cases.find(x=>x.id==='valid').digest='0'.repeat(64);await assert.rejects(runBoundaryFixture(row('valid'),m,()=>{throw Error('must not call')},()=>{throw Error('must not call')}),/CASE_PIN/)});
test('synthetic host receipt cannot enter actual host aggregation',async()=>{const [r]=await run('valid',async(_,s)=>reply(s==='PROPOSE'?propose:draft));const fakeNative={...r,route:'native'};await assert.rejects(async()=>aggregateMatched([row('valid')],[r,fakeNative],manifest),/SYNTHETIC_HOST_NOT_ACTUAL/)});
