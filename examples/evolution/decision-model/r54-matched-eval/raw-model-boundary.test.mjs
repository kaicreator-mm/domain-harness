import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {strictObject,buildRequest,captureResponse,makeBoundaryAdapter} from './raw-model-boundary.mjs';
const source=JSON.parse(readFileSync(new URL('../model-processing/e62-native-execution-observed.json',import.meta.url)));
const projection={stage:'PROPOSE',language:'en',question:'criterion?',requestIds:['A'],focusOptions:['remaining','clarifyCriterion'],actionOptions:['ASK','PROPOSE']};
const ask={kind:'ASK',proposal:{action:'ASK',focus:'clarifyCriterion',requestIds:[]},question:'criterion?',allowedClarifications:['DECISION_CRITERION'],evidence:[],authority:'NONE',publication:'DRAFT_ONLY'};
const reply=(raw,finish_reason='stop')=>({choices:[{finish_reason,message:{role:'assistant',content:raw}}],usage:{prompt_tokens:20,completion_tokens:5,total_tokens:25}});
test('E62 actual raw historical replay: exact two accepts, one fenced reject',()=>{
 const r=Object.entries(source).map(([id,x])=>[id,captureResponse(x.response,'NEUTRAL_REPLAY',64)]);
 assert.deepEqual(r.map(([id,x])=>[id,x.status]),[['minicpm5-2b','RAW_OBJECT_ACCEPTED'],['gemma-4-12b','RAW_REJECTED'],['minicpm5-15b-a2.5b','RAW_OBJECT_ACCEPTED']]);
 for(const [id,x] of r){assert.equal(x.raw,source[id].response.choices[0].message.content);assert.equal(x.publishable,false);assert.equal(x.qualification,'NOT_QUALIFIED')}
});
test('nested duplicate, escaped duplicate, fenced, trailing, array, overflow rejected',()=>{
 for(const s of ['{"a":{"k":1,"k":2}}','{"a":1,"\\u0061":2}','```json\n{}\n```','{} {}','[]','{"x":1e999}'])assert.throws(()=>strictObject(s));
 assert.deepEqual(strictObject('{"a":[{"x":"} , \\""}],"b":null}'),{a:[{x:'} , "'}],b:null});
});
test('proposal projection contains no additional fields or tool arguments',()=>{
 const r=buildRequest('PROPOSE',projection,64);assert.equal(r.max_tokens,64);assert.equal(r.stream,false);assert.ok(r.messages[0].content.includes(JSON.stringify(projection)));
 assert.throws(()=>buildRequest('PROPOSE',{...projection,reference:'hidden'},64),/PROJECTION/);assert.throws(()=>buildRequest('PROPOSE',projection,513),/TOKEN_BUDGET/);
});
test('draft projection and authority fail closed',()=>{
 assert.ok(buildRequest('DRAFT',ask,64).messages[0].content.includes('explicit question'));
 assert.throws(()=>buildRequest('DRAFT',{...ask,authority:'WRITE'},64));assert.throws(()=>buildRequest('DRAFT',{...ask,reference:'hidden'},64));
});
test('finish and usage guard, raw preserved',()=>{
 const raw='{"action":"ASK"}';const r=captureResponse(reply(raw,'length'),'PROPOSE',64);assert.equal(r.status,'RAW_REJECTED');assert.equal(r.raw,raw);
 assert.equal(captureResponse(reply(raw),'PROPOSE',4).status,'RAW_REJECTED');
 const z=reply(raw);z.choices[0].message.tool_calls=[{}];assert.equal(captureResponse(z,'PROPOSE',64).status,'RAW_REJECTED');
});
test('adapter forwards object unchanged for downstream checks; no fence repair',async()=>{
 let captures=[],calls=0;const a=makeBoundaryAdapter(async(req,stage)=>{calls++;assert.equal(stage,'PROPOSE');return reply('{"action":"ASK","focus":"clarifyCriterion","requestIds":[]}')},64,x=>captures.push(x));
 assert.deepEqual(await a.propose(projection),{action:'ASK',focus:'clarifyCriterion',requestIds:[]});assert.equal(calls,1);assert.equal(captures.length,1);
 const b=makeBoundaryAdapter(async()=>reply('```json\n{}\n```'),64,x=>captures.push(x));await assert.rejects(b.advise(ask));assert.equal(captures.at(-1).status,'RAW_REJECTED');
});

test('exact field names cannot be merged with delimiter',()=>{const {focusOptions,actionOptions,...rest}=projection;assert.throws(()=>buildRequest('PROPOSE',{...rest,'actionOptions|focusOptions':[]},64),/PROJECTION/)});
