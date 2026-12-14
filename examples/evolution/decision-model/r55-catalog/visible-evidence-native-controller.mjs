import fs from 'node:fs';import assert from 'node:assert/strict';import {execFileSync,spawnSync} from 'node:child_process';import {createHash} from 'node:crypto';import {dirname,resolve} from 'node:path';
import {project,observe,digest} from '../r52-dm2-compact/compact.mjs';import {compileProposal} from './matched-continuation-v2.mjs';import {renderBrief} from './business-brief.mjs';import {createTransport} from './hybrid-transport-v2.mjs';
import {createEvidenceRequest,bindEvidenceResponse} from './visible-evidence-request.mjs';
import {strictJSON} from './matched-runtime-technical-v3.mjs';
const here=dirname(new URL(import.meta.url).pathname),read=n=>JSON.parse(fs.readFileSync(resolve(here,n))),sha=b=>createHash('sha256').update(b).digest('hex'),git=(...a)=>execFileSync('git',a,{encoding:'utf8'}).trim();
const p=read('visible-evidence-native-protocol.json'),pack=read('visible-evidence-request-fixtures.json'),fixtures=pack.cases,port=Number(process.argv[2]),protocolSHA256=sha(fs.readFileSync(resolve(here,'visible-evidence-native-protocol.json')));
const modelId=process.argv[5],profile=p.models.find(m=>m.id===modelId);assert(profile);assert.equal(p.status,'FROZEN_VISIBLE_EVIDENCE_NATIVE_DIAGNOSTIC');assert.equal(git('rev-parse','HEAD'),process.argv[4]);for(const [n,h] of Object.entries(p.pins))assert.equal(git('hash-object',resolve(here,n)),h);assert.equal(process.version,p.runtime.node);assert.equal(sha(fs.readFileSync('package-lock.json')),p.runtime.lockSHA256);assert.equal(sha(execFileSync('bash',['-c','find packages/domain-harness/dist -type f -print0 | sort -z | xargs -0 sha256sum'])),p.runtime.sdkDistManifestSHA256);
assert.equal(fixtures.length,34);assert.equal(new Set(fixtures.map(x=>x.id)).size,34);assert(fixtures.every(x=>x.id.startsWith('TRAIN-ONLY-')));
const fd=fs.openSync(process.argv[3],'wx'),start=Date.now(),spent={endpointCalls:0,modelCalls:0,completionTokens:0,promptTokens:0,nativeCalls:0,exposures:0};let previous=protocolSHA256;
function write(x){const e={previous,...x},hash=digest(e);fs.writeSync(fd,JSON.stringify({...e,hash})+'\n');fs.fsyncSync(fd);previous=hash}
function reserve(k,n){assert(Number.isSafeInteger(n)&&n>=0&&spent[k]+n<=p.caps[k],'CAP_'+k);spent[k]+=n;write({kind:'RESERVE',k,n,total:spent[k]})}
const post=createTransport({port,reserve,assertWall:()=>assert(Date.now()-start<255000,'WALL_CAP'),strictJSON,timeoutMs:15000});
async function tok(messages){const prompt=(await post('/apply-template',{messages,add_generation_prompt:true,chat_template_kwargs:{enable_thinking:false}})).prompt;const bare=(await post('/tokenize',{content:prompt,add_special:false,parse_special:true})).tokens,auto=(await post('/tokenize',{content:prompt,add_special:true,parse_special:true})).tokens;assert.deepEqual(auto,profile.autoBos?[profile.bos,...bare]:bare);assert(auto.length>0&&auto[0]===profile.bos&&auto.filter(x=>x===profile.bos).length===1);return {prompt,auto}}
const source=read('b006-transfer-inputs.json'),byId=new Map(source.map(x=>[x.id,x.input]));
async function call(f){
 const visible=byId.get(f.id),request=f.request;
 assert.deepEqual(request,createEvidenceRequest(visible,f.proposal,f.claim));
 const t=await tok(request.messages);assert(t.auto.length+160<=4096);
 reserve('modelCalls',1);reserve('promptTokens',t.auto.length);reserve('completionTokens',160);
 const req={messages:request.messages,temperature:0,seed:154,max_tokens:160,stream:false,chat_template_kwargs:{enable_thinking:false},grammar:request.grammar};
 write({kind:'ATTEMPT',id:f.id,stage:'EVIDENCE',request:req,promptTokens:t.auto.length});
 const response=await post('/v1/chat/completions',req);write({kind:'RESPONSE',id:f.id,stage:'EVIDENCE',response});
 assert.equal(response.usage.prompt_tokens,t.auto.length,'TOKEN_PARITY');assert(Number.isSafeInteger(response.usage.completion_tokens)&&response.usage.completion_tokens<=160);
 assert(response.choices.length===1&&response.choices[0].finish_reason==='stop','FINISH_REASON');
 const raw=response.choices[0].message.content;
 // Invalid annotation is a recorded output failure, never repaired or used for dispatch.
 try{return {status:'BOUND_UNVERIFIED',receipt:bindEvidenceResponse(visible,f.proposal,f.claim,request,raw)}}
 catch(e){return {status:'INVALID_ANNOTATION',reason:String(e.message??e).slice(0,400)}}
}
let stop=null;
write({kind:'START',modelId,head:git('rev-parse','HEAD'),protocolSHA256,caps:p.caps});
try{
 const probes=read('offline-vocab-probe-inputs.json'),known=read('offline-vocab-probe-receipt.json');
 for(const probe of probes){const t=await tok(probe.messages),want=known.probe.rows.find(x=>x.id===probe.id);assert(t.prompt.length>0&&t.auto.length+96<=4096);write({kind:'PREFLIGHT',id:probe.id,count:t.auto.length,rendered:t.prompt,tokens:t.auto,modelId})}
 for(const id of pack.fixedAsk){reserve('exposures',1);write({kind:'RESULT',id,status:'FIXED_ASK'})}
 for(const f of fixtures){
  if(stop||Date.now()-start>240000){stop??='WALL_CAP';write({kind:'NOT_RUN',id:f.id,reason:stop});continue}
  reserve('exposures',1);
  try{write({kind:'RESULT',id:f.id,...await call(f)})}
  catch(e){stop='TECHNICAL_FAILURE';write({kind:'RESULT',id:f.id,status:'STOPPED',reason:String(e.message??e).slice(0,400)})}
 }
}catch(e){stop='CONTROLLER_FAILURE';write({kind:'ERROR',reason:String(e.stack??e).slice(0,1000)})}
finally{write({kind:'END',spent,stop,wallMs:Date.now()-start});fs.closeSync(fd);console.log(JSON.stringify({spent,stop,wallMs:Date.now()-start}))}
