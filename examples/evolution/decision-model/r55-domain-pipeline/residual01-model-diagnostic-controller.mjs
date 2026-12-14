import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {execFileSync} from 'node:child_process';import {digest} from '../r52-dm2-compact/compact.mjs';import {indexQuestion} from '../r55-catalog/visible-span-index.mjs';import {createTransport} from '../r55-catalog/hybrid-transport-v2.mjs';
const here=new URL('.',import.meta.url),read=n=>JSON.parse(fs.readFileSync(new URL(n,here))),sha=b=>createHash('sha256').update(b).digest('hex');
const p=read('residual01-model-diagnostic-protocol.json'),pack=read('residual01-model-diagnostic-inputs.json'),profile=p.models.find(x=>x.id===process.argv[5]),port=Number(process.argv[2]),out=process.argv[3];
assert(profile);assert.equal(execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8'}).trim(),process.argv[4]);
for(const [n,h] of Object.entries(p.pins))assert.equal(sha(fs.readFileSync(new URL(n,here))),h);
assert.equal(process.version,p.nodeVersion);assert.equal(pack.rows.length,p.caps.exposures);assert.equal(new Set(pack.rows.map(x=>x.id)).size,p.caps.exposures);
const protocolSHA256=sha(fs.readFileSync(new URL('residual01-model-diagnostic-protocol.json',here)));
const fd=fs.openSync(out,'wx'),start=Date.now(),spent={endpointCalls:0,modelCalls:0,completionTokens:0,promptTokens:0,exposures:0};let previous=protocolSHA256;
function write(x){const e={previous,...x},hash=digest(e);fs.writeSync(fd,JSON.stringify({...e,hash})+'\n');fs.fsyncSync(fd);previous=hash}
function reserve(k,n){assert(Number.isSafeInteger(n)&&n>=0&&spent[k]+n<=p.caps[k],'CAP_'+k);spent[k]+=n;write({kind:'RESERVE',k,n,total:spent[k]})}
const post=createTransport({port,reserve,assertWall:()=>assert(Date.now()-start<240000,'WALL_CAP'),strictJSON:JSON.parse,timeoutMs:15000});
const instruction='Classify each source span against every claim in the exact order given, using the entire visible question and typed request as context. S = explicitly supports the claim; O = explicitly contradicts it; I = neither supports nor contradicts it; U = ambiguous or mixed polarity within the same span. For NONE, explicit ordinary-scope exclusion can support, generic caution or unstated obligation alone is not support. An explicit incompatible obligation opposes NONE. Keep explicit unsupported demand separate from true clarification. Pending typed state alone is not pre-call uncertainty. Do not infer authority, invent facts, or make a tool call. Return only a JSON array of strings, one string per span in order, one S/O/I/U character per claim in order.';
function requestFor(row){
 const x=row.modelInput;assert.equal(digest(x.task),row.taskDigest);const spans=indexQuestion(x.task.question).spans;assert.deepEqual(x.spans,spans.map(s=>({id:s.id,text:s.text})));
 const n=x.claims.length,m=x.spans.length,q=JSON.stringify;
 const grammar='root ::= '+q('[')+' '+Array(m).fill('row').join(' '+q(',')+' ')+' '+q(']')+'\nrow ::= '+q('"')+' '+Array(n).fill('polarity').join(' ')+' '+q('"')+'\npolarity ::= '+['S','O','I','U'].map(q).join(' | ')+'\n';
 const claims=x.claims.map(c=>c.claim?{id:c.claimKey,meaning:({NONE:'No extra obligation explicitly established as absent; ordinary-scope exclusion',MANDATORY:'Named item is indispensable',REIMBURSEMENT:'Named item requires separate written sponsor confirmation',CURRENT_AUTHORIZATION:'Named item needs fresh authorization despite prior approval',CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED:'Prior approval is not current, specific item not established',NO_TRANSFER_BETWEEN_PREVIEWS:'Explicit prohibition of pooling or cross-subsidy',COMPARE_SEPARATE_ALLOWANCES:'Requested comparison of independent remaining allowances'})[c.claim.kind],...c.claim}:{id:c.claimId,meaning:c.claimText});
 return {messages:[{role:'system',content:instruction},{role:'user',content:JSON.stringify({domain:x.domain,task:x.task,spans:x.spans,claims})}],grammar,n,m};
}
async function tok(messages){const prompt=(await post('/apply-template',{messages,add_generation_prompt:true,chat_template_kwargs:{enable_thinking:false}})).prompt;const bare=(await post('/tokenize',{content:prompt,add_special:false,parse_special:true})).tokens,auto=(await post('/tokenize',{content:prompt,add_special:true,parse_special:true})).tokens;assert.deepEqual(auto,profile.autoBos?[profile.bos,...bare]:bare);assert(auto.length>0&&auto[0]===profile.bos&&auto.filter(x=>x===profile.bos).length===1);return auto.length}
let stop=null;
write({kind:'START',modelId:profile.id,head:process.argv[4],protocolSHA256,caps:p.caps});
try{
 for(const row of pack.rows){
  if(stop||Date.now()-start>225000){stop??='WALL_CAP';write({kind:'NOT_RUN',id:row.id,reason:stop});continue}
  reserve('exposures',1);
  try{
   const f=requestFor(row),promptTokens=await tok(f.messages);assert(promptTokens+160<=4096);
   reserve('modelCalls',1);reserve('promptTokens',promptTokens);reserve('completionTokens',160);
   const req={messages:f.messages,temperature:0,seed:154,max_tokens:160,stream:false,chat_template_kwargs:{enable_thinking:false},grammar:f.grammar};
   write({kind:'ATTEMPT',id:row.id,request:req,promptTokens});
   const response=await post('/v1/chat/completions',req);write({kind:'RESPONSE',id:row.id,response});
   assert.equal(response.usage.prompt_tokens,promptTokens,'TOKEN_PARITY');assert(Number.isSafeInteger(response.usage.completion_tokens)&&response.usage.completion_tokens<=160);
   let result;try{assert(response.choices.length===1&&response.choices[0].finish_reason==='stop');const raw=JSON.parse(response.choices[0].message.content);assert(Array.isArray(raw)&&raw.length===f.m&&raw.every(s=>typeof s==='string'&&s.length===f.n&&/^[SOIU]+$/.test(s)));result={status:'BOUND_UNVERIFIED',vectors:raw}}
   catch(e){result={status:'INVALID_OUTPUT',reason:String(e.message).slice(0,300)}}
   write({kind:'RESULT',id:row.id,...result});
  }catch(e){stop='TECHNICAL_FAILURE';write({kind:'RESULT',id:row.id,status:'STOPPED',reason:String(e.message).slice(0,400)})}
 }
}catch(e){stop='CONTROLLER_FAILURE';write({kind:'ERROR',reason:String(e.stack).slice(0,1000)})}
finally{write({kind:'END',spent,stop,wallMs:Date.now()-start});fs.closeSync(fd);console.log(JSON.stringify({spent,stop,wallMs:Date.now()-start}))}
