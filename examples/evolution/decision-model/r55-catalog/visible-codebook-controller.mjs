import fs from 'node:fs';import assert from 'node:assert/strict';import {execFileSync,spawnSync} from 'node:child_process';import {createHash} from 'node:crypto';import {dirname,resolve} from 'node:path';
import {project,observe,digest} from '../r52-dm2-compact/compact.mjs';import {compileProposal} from './matched-continuation-v2.mjs';import {renderBrief} from './business-brief.mjs';import {createTransport} from './hybrid-transport-v2.mjs';
import {strictJSON} from './matched-runtime-technical-v3.mjs';
const here=dirname(new URL(import.meta.url).pathname),read=n=>JSON.parse(fs.readFileSync(resolve(here,n))),sha=b=>createHash('sha256').update(b).digest('hex'),git=(...a)=>execFileSync('git',a,{encoding:'utf8'}).trim();
const p=read('visible-codebook-protocol.json'),fixtures=read('visible-train-diagnostic-inputs.json'),port=Number(process.argv[2]),protocolSHA256=sha(fs.readFileSync(resolve(here,'visible-codebook-protocol.json')));
const modelId=process.argv[5],profile=p.models.find(m=>m.id===modelId);assert(profile);assert.equal(p.status,'FROZEN_VISIBLE_CODEBOOK_DIAGNOSTIC');assert.equal(git('rev-parse','HEAD'),process.argv[4]);for(const [n,h] of Object.entries(p.pins))assert.equal(git('hash-object',resolve(here,n)),h);assert.equal(process.version,p.runtime.node);assert.equal(sha(fs.readFileSync('package-lock.json')),p.runtime.lockSHA256);assert.equal(sha(execFileSync('bash',['-c','find packages/domain-harness/dist -type f -print0 | sort -z | xargs -0 sha256sum'])),p.runtime.sdkDistManifestSHA256);
assert.equal(fixtures.length,45);assert.equal(new Set(fixtures.map(x=>x.id)).size,45);assert(fixtures.every(x=>x.id.startsWith('TRAIN-ONLY-')));
const fd=fs.openSync(process.argv[3],'wx'),start=Date.now(),spent={endpointCalls:0,modelCalls:0,completionTokens:0,promptTokens:0,nativeCalls:0,exposures:0};let previous=protocolSHA256;
function write(x){const e={previous,...x},hash=digest(e);fs.writeSync(fd,JSON.stringify({...e,hash})+'\n');fs.fsyncSync(fd);previous=hash}
function reserve(k,n){assert(Number.isSafeInteger(n)&&n>=0&&spent[k]+n<=p.caps[k],'CAP_'+k);spent[k]+=n;write({kind:'RESERVE',k,n,total:spent[k]})}
const post=createTransport({port,reserve,assertWall:()=>assert(Date.now()-start<255000,'WALL_CAP'),strictJSON,timeoutMs:15000});
async function tok(messages){const prompt=(await post('/apply-template',{messages,add_generation_prompt:true,chat_template_kwargs:{enable_thinking:false}})).prompt;const bare=(await post('/tokenize',{content:prompt,add_special:false,parse_special:true})).tokens,auto=(await post('/tokenize',{content:prompt,add_special:true,parse_special:true})).tokens;assert.deepEqual(auto,profile.autoBos?[profile.bos,...bare]:bare);assert(auto.length>0&&auto[0]===profile.bos&&auto.filter(x=>x===profile.bos).length===1);return {prompt,auto}}
const literal=s=>JSON.stringify(s),oneOf=xs=>'root ::= '+xs.map(x=>literal(JSON.stringify(x))).join(' | ')+'\n';
function proposals(visible){const ids=visible.requestIds;const sets=ids.length===1?[ids]:[[ids[0]],[ids[1]],ids];return [{action:'ASK',focus:'clarifyCriterion',requestIds:[]},...sets.flatMap(s=>['remaining','increment','largerRemaining','feasibility','budgetBoundary'].filter(f=>f==='remaining'?s.length===1:['increment','largerRemaining'].includes(f)?s.length===2:true).map(f=>({action:'PROPOSE',focus:f,requestIds:s})))]}
function contexts(focus,ids){return [{kind:'NONE'},...(focus==='feasibility'&&ids.length===2?[{kind:'NO_TRANSFER_BETWEEN_PREVIEWS'}]:[]),...ids.flatMap(id=>focus==='feasibility'?[{kind:'MANDATORY',id}]:focus==='budgetBoundary'?[{kind:'REIMBURSEMENT',id},{kind:'CURRENT_AUTHORIZATION',id}]:[])]}
const eq=(a,b)=>digest(a)===digest(b);
const meanings='remaining = unspent allowance for one request; increment = signed spend difference A minus B (both); largerRemaining = compare unspent allowances (both); feasibility = separate eligibility, mandatory item or separate restricted budgets; budgetBoundary = cap relationship, written reimbursement or current authorization; clarifyCriterion = decision criterion not specified, ask before any preview.';
const roles='NONE if no extra obligation; NO_TRANSFER_BETWEEN_PREVIEWS if budgets must not be pooled; MANDATORY identifies indispensable item; REIMBURSEMENT identifies item needing separate written sponsor confirmation; CURRENT_AUTHORIZATION identifies item needing separate current authorization despite prior approval.';
const systems={JOINT:'Choose exactly one JSON object from allowedOutputs. '+meanings+' Select all and only request IDs necessary to answer the question. ASK only when criterion missing; do not ask for facts the workflow obtains. No effects authorized.',FOCUS:'Choose exactly one JSON object from allowedOutputs, identifying the decision criterion. '+meanings+' No facts or authorization.',IDS:'Choose exactly one JSON object from allowedOutputs. Based on the question and selected focus, select all and only necessary request IDs. Comparisons require both; one-request remaining requires one; separate checks require the requested items.',CONTEXT:'Choose exactly one JSON object from allowedOutputs. '+roles+' Use only visible question and selected focus/request IDs, not future observations. No authority.'};
const arms=['CODEBOOK_FORWARD'];
async function call(f,arm,stage,input,choices){
 const allowed=choices.map((proposal,i)=>({choice:'C'+String(i+1).padStart(2,'0'),...proposal}));
 assert.equal(new Set(allowed.map(x=>x.choice)).size,choices.length);
 const messages=[{role:'system',content:systems.JOINT.replace('Choose exactly one JSON object from allowedOutputs.','Choose exactly one choice ID from allowedOutputs. Return only {"choice":"Cxx"}; the choice represents the entire proposal.')},{role:'user',content:JSON.stringify({...input,allowedOutputs:allowed})}],t=await tok(messages);assert(t.auto.length+96<=4096);
 reserve('modelCalls',1);reserve('promptTokens',t.auto.length);reserve('completionTokens',96);
 const request={messages,temperature:0,seed:154,max_tokens:96,stream:false,chat_template_kwargs:{enable_thinking:false},grammar:oneOf(allowed.map(x=>({choice:x.choice})))};
 write({kind:'ATTEMPT',id:f.id,arm,stage,request,promptTokens:t.auto.length});
 const response=await post('/v1/chat/completions',request);write({kind:'RESPONSE',id:f.id,arm,stage,response});
 assert.equal(response.usage.prompt_tokens,t.auto.length,'TOKEN_PARITY');assert(Number.isSafeInteger(response.usage.completion_tokens)&&response.usage.completion_tokens<=96);
 assert(response.choices.length===1&&response.choices[0].finish_reason==='stop','FINISH_REASON');const v=strictJSON(response.choices[0].message.content);assert(Object.keys(v).join()==='choice');const found=allowed.find(x=>x.choice===v.choice);assert(found,'OUTPUT_NOT_ALLOWED');const {choice,...proposal}=found;return proposal

}
let stop=null;
write({kind:'START',modelId,head:git('rev-parse','HEAD'),protocolSHA256,caps:p.caps});
try{
 const probes=read('offline-vocab-probe-inputs.json'),known=read('offline-vocab-probe-receipt.json');
 for(const probe of probes){const t=await tok(probe.messages),want=known.probe.rows.find(x=>x.id===probe.id);assert(t.prompt.length>0&&t.auto.length+96<=4096);write({kind:'PREFLIGHT',id:probe.id,count:t.auto.length,rendered:t.prompt,tokens:t.auto,modelId})}
 for(const f of fixtures)for(const arm of arms){
  if(stop||Date.now()-start>240000){stop??='WALL_CAP';write({kind:'NOT_RUN',id:f.id,arm,reason:stop});continue}
  reserve('exposures',1);let proposal=null,valid=false,reason=null;
  try{const allowed=proposals(f.input);proposal=await call(f,arm,'JOINT',f.input,allowed);valid=true}
  catch(e){reason=String(e.message??e).slice(0,400);stop='TECHNICAL_FAILURE'}
  write({kind:'RESULT',id:f.id,arm,proposal,valid,reason,nativeCalls:0});
 }
}catch(e){stop='CONTROLLER_FAILURE';write({kind:'ERROR',reason:String(e.stack??e).slice(0,1000)})}
finally{write({kind:'END',spent,stop,wallMs:Date.now()-start});fs.closeSync(fd);console.log(JSON.stringify({spent,stop,wallMs:Date.now()-start}))}
