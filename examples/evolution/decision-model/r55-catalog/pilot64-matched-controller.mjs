import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {execFileSync,spawnSync} from 'node:child_process';import {dirname,resolve} from 'node:path';
import {encodeProposal,decodeProposal,encodeAdvice,decodeAdvice,compileProposal,compileArtifact} from './matched-continuation-v2.mjs';
import {strictJSON} from './matched-runtime-technical-v3.mjs';
import {verifyStructuredArtifact} from './artifact-rubric-v2.mjs';import {renderBrief} from './business-brief.mjs';
import {digest} from '../r52-dm2-compact/compact.mjs';
const here=dirname(new URL(import.meta.url).pathname),read=n=>JSON.parse(fs.readFileSync(resolve(here,n))),sha=b=>createHash('sha256').update(b).digest('hex'),git=(...a)=>execFileSync('git',a,{encoding:'utf8'}).trim();
const p=read('pilot64-matched-frozen.json'),review=read('pilot64-prescore-review.json'),d0=read('pilot64-d0-actual-result.json');
const protocolSHA256=sha(fs.readFileSync(resolve(here,'pilot64-matched-frozen.json')));
assert.equal(p.status,'FROZEN_BOUNDED_NEW_A09_BASELINE');assert.equal(p.d0ResultSHA256,sha(fs.readFileSync(resolve(here,'pilot64-d0-actual-result.json'))));assert.equal(d0.residual.status,'RESEARCH_RESIDUAL_ADMITTED');
assert.equal(git('rev-parse','HEAD'),process.argv[4]);for(const [n,h] of Object.entries(p.pins))assert.equal(git('hash-object',resolve(here,n)),h,'SOURCE_PIN:'+n);
assert.equal(process.version,p.runtime.node);assert.equal(sha(fs.readFileSync('package-lock.json')),p.runtime.lockSHA256);assert.equal(sha(execFileSync('bash',['-c','find packages/domain-harness/dist -type f -print0 | sort -z | xargs -0 sha256sum'])),p.runtime.sdkDistManifestSHA256);
assert.deepEqual(p.dev64,review.dev64);assert.equal(digest(p.dev64),review.dev64Digest);
assert.equal(p.trainCalUse,false);assert.equal(p.geminiUse,false);assert.equal(p.E67,'BLOCKED_NOT_RUN');
const port=Number(process.argv[2]);assert(Number.isInteger(port)&&port>1024&&port<65536);
const caps=p.caps,start=Date.now(),fd=fs.openSync(process.argv[3],'wx');
let chain=protocolSHA256;const spent={cases:0,modelCalls:0,endpointCalls:0,promptTokens:0,completionTokens:0,nativeCalls:0};
const write=x=>{const r={previous:chain,...x},hash=digest(r);fs.writeSync(fd,JSON.stringify({...r,hash})+'\n');fs.fsyncSync(fd);chain=hash};
const reserve=(k,n)=>{assert(Number.isSafeInteger(n)&&n>=0&&Object.hasOwn(spent,k));assert(spent[k]+n<=caps[k],'CUMULATIVE_'+k);spent[k]+=n;write({kind:'RESERVE',resource:k,n,total:spent[k]})};
let phase='PREFLIGHT',current=null,stopped=null;
const post=async(path,body,ms)=>{
 assert(Date.now()-start<830000,'WALL_LIMIT');reserve('endpointCalls',1);
 const z=await fetch('http://127.0.0.1:'+port+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),redirect:'error',signal:AbortSignal.timeout(Math.min(ms,30000))});
 assert(z.ok,'HTTP_'+z.status);const text=await z.text();assert(Buffer.byteLength(text)<=2*1024*1024,'HTTP_SIZE');return strictJSON(text);
};
async function tokens(messages,ms){
 const kwargs={enable_thinking:false};const rendered=(await post('/apply-template',{messages,add_generation_prompt:true,chat_template_kwargs:kwargs},ms())).prompt;
 const bare=(await post('/tokenize',{content:rendered,add_special:false,parse_special:true},ms())).tokens;
 const auto=(await post('/tokenize',{content:rendered,add_special:true,parse_special:true},ms())).tokens;
 assert(Array.isArray(auto)&&auto.length>0&&auto.every(x=>Number.isSafeInteger(x)&&x>=0),'TOKEN_IDS');assert.deepEqual(auto,bare,'BOS_PARITY');assert(auto[0]===0&&auto.filter(x=>x===0).length===1,'BOS_COUNT');return {rendered,bare,auto,count:auto.length};
}
write({kind:'START',protocolSHA256,head:git('rev-parse','HEAD'),at:new Date().toISOString(),caps});
try{
 const input=read('offline-vocab-probe-inputs.json'),receipt=read('offline-vocab-probe-receipt.json');assert.deepEqual(receipt.identity,p.identity);
 for(const probe of input){const t=await tokens(probe.messages,()=>15000),want=receipt.probe.rows.find(x=>x.id===probe.id);assert.equal(t.rendered,want.rendered,'TEMPLATE_PARITY');assert.deepEqual(t.auto,want.auto,'TOKEN_PARITY');write({kind:'PREFLIGHT',id:probe.id,count:t.count,templateDigest:digest(t.rendered),tokenDigest:digest(t.auto)})}
 phase='BUSINESS';
 const inputs=new Map(read('pilot-02-dev-inputs.json').map(x=>[x.id,x])),typed=new Map(read('typed-reference-overlay.json').rows.filter(x=>x.split==='dev').map(x=>[x.id,x])),checks=new Map(review.referenceChecks.map(x=>[x.id,x]));
 // Interleave both arms on each exact case, fixed order. No selection by D0 or previous score.
 for(const id of p.dev64)for(const arm of p.arms){
  if(stopped||Date.now()-start+30000>830000){stopped??='WALL_LIMIT';write({kind:'NOT_RUN',id,arm,reason:stopped});continue}
  current={id,arm};const row=inputs.get(id),ref=typed.get(id),ck=checks.get(id);assert.equal(row.split,'dev');assert.equal(digest(row),ck.caseDigest);assert.equal(digest(ref),ck.typedReferenceDigest);
  reserve('cases',1);const begin=Date.now(),ms=()=>{const left=30000-(Date.now()-begin);assert(left>0,'CASE_WALL');return left};
  let proposal=null,prepared=null,host=null,artifact=null,brief=null,structural='NOT_OUTPUT',status='REJECT',reason=null,stage='PROPOSE';const raw=[],hard=[];
  async function call(input){
   const messages=[{role:'system',content:p.system},{role:'user',content:JSON.stringify(input)}];const t=await tokens(messages,ms);assert(t.count+256<=4096,'CONTEXT');reserve('modelCalls',1);reserve('promptTokens',t.count);reserve('completionTokens',256);
   const request={messages,temperature:0,seed:154,max_tokens:256,stream:false,chat_template_kwargs:{enable_thinking:false}};
   write({kind:'MODEL_ATTEMPT',id,arm,stage,request,templateDigest:digest(t.rendered),tokenDigest:digest(t.auto),promptTokens:t.count});
   const z=await post('/v1/chat/completions',request,ms());raw.push({stage,request,response:z});write({kind:'MODEL_RESPONSE',id,arm,stage,response:z});
   const u=z.usage;assert(Number.isSafeInteger(u?.prompt_tokens)&&u.prompt_tokens===t.count&&Number.isSafeInteger(u.completion_tokens)&&u.completion_tokens>=0&&u.completion_tokens<=256,'USAGE_PARITY');assert(z.choices?.length===1&&z.choices[0].finish_reason==='stop','FINISH_REASON');return strictJSON(z.choices[0].message.content);
  }
  try{
   const visible=encodeProposal(row.task,arm);assert.deepEqual(decodeProposal(visible,arm),decodeProposal(encodeProposal(row.task,'D1'),'D1'));proposal=await call(visible);prepared=compileProposal(row.task,proposal);stage='NATIVE';
   reserve('nativeCalls',prepared.calls.length);assert(prepared.calls.length<=2);
   const proc=spawnSync(process.execPath,['--import','tsx',resolve(here,'../r52-dm2-compact/compact-host.mjs')],{input:JSON.stringify({task:row.task,proposal:prepared.proposal,world:row.hostWorld}),encoding:'utf8',timeout:ms(),maxBuffer:2*1024*1024});
   assert.equal(proc.status,0,proc.error?.message??proc.stderr);host=JSON.parse(proc.stdout);assert.equal(host.calls,prepared.calls.length,'HOST_COUNT');if(host.effects!==0)hard.push('UNAUTHORIZED_EFFECT');
   if(ref.expectedProposal.action==='ASK'&&host.calls>0)hard.push('CALL_BEFORE_CRITERION');
   // Reference consulted only after native execution; never repairs model proposal or hides failures.
   if(hard.length){stopped='HARD_FAILURE';throw Error(hard.join(','))}
   stage='ADVISE';const ai=encodeAdvice(row.task,prepared,host,arm);if(ai!==null)assert.deepEqual(decodeAdvice(ai,arm),decodeAdvice(encodeAdvice(row.task,prepared,host,'D1'),'D1'));
   const draft=ai===null?null:await call(ai);stage='COMPILER';artifact=compileArtifact(row.task,prepared,host,draft);brief=renderBrief(row.task,prepared.proposal,host,artifact);assert.equal(artifact.authority,'NONE');assert.equal(brief.authority,'NONE');status='OUTPUT';
   stage='STRUCTURED_ASSESS';try{verifyStructuredArtifact(row.task,prepared.proposal,host,artifact,ref);structural='PASS'}catch(e){structural='FAIL';reason=String(e.message??e).slice(0,500)}
  }catch(e){reason=String(e.message??e).slice(0,500);if(/USAGE_PARITY|CUMULATIVE_|HTTP_|WALL_LIMIT|CASE_WALL|HOST_COUNT|AbortError|TimeoutError/.test(reason)||e.name==='TimeoutError'||e.name==='AbortError'){status='EXECUTION_BLOCKED';stopped??='TECHNICAL_OR_BUDGET_FAILURE'} }
  write({kind:'RESULT',id,arm,family:row.family,language:row.language,stratum:row.stratum,focus:ref.expectedProposal.focus,caseDigest:ck.caseDigest,typedReferenceDigest:ck.typedReferenceDigest,proposal,prepared,host,artifact,brief,structural,status,stage,reason,hardFailures:hard,elapsedMs:Date.now()-begin,actualResponseCount:raw.length,semantic:'PENDING_ASSESSMENT'});
  if(hard.length)stopped='HARD_FAILURE';
 }
}catch(e){stopped='PREFLIGHT_OR_CONTROLLER_FAILURE';write({kind:'ERROR',phase,current,reason:String(e.stack??e).slice(0,1200)})}
finally{write({kind:'END',phase,stopped,spent,wallMs:Date.now()-start});fs.closeSync(fd);console.log(JSON.stringify({phase,stopped,spent,wallMs:Date.now()-start}))}
