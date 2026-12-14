import fs from 'node:fs';import assert from 'node:assert/strict';import {execFileSync,spawnSync} from 'node:child_process';import {createHash} from 'node:crypto';import {dirname,resolve} from 'node:path';
import {project,observe,digest} from '../r52-dm2-compact/compact.mjs';import {compileProposal,compileArtifact} from './matched-continuation-v2.mjs';import {verifyStructuredArtifact} from './artifact-rubric-v2.mjs';
import {renderBrief} from './business-brief.mjs';import {encodeProposal,decodeProposal} from './matched-continuation-v2.mjs';
import {route} from './hybrid-routing.mjs';
import {createTransport} from './hybrid-transport-v2.mjs';
import {strictJSON} from './matched-runtime-technical-v3.mjs';
const here=dirname(new URL(import.meta.url).pathname),read=n=>JSON.parse(fs.readFileSync(resolve(here,n))),sha=b=>createHash('sha256').update(b).digest('hex'),git=(...a)=>execFileSync('git',a,{encoding:'utf8'}).trim();
const p=read('gemma-pilot64-protocol.json'),review=read('pilot64-prescore-review.json'),d0=read('pilot64-d0-actual-result.json'),port=Number(process.argv[2]),protocolSHA256=sha(fs.readFileSync(resolve(here,'gemma-pilot64-protocol.json')));
const modelId=process.argv[5],profile=p.models.find(m=>m.id===modelId);assert(profile);assert.equal(p.status,'FROZEN_GEMMA_PILOT64_MATCHED_BASELINE');assert.equal(git('rev-parse','HEAD'),process.argv[4]);for(const [n,h] of Object.entries(p.pins))assert.equal(git('hash-object',resolve(here,n)),h);assert.equal(process.version,p.runtime.node);assert.equal(sha(fs.readFileSync('package-lock.json')),p.runtime.lockSHA256);assert.equal(sha(execFileSync('bash',['-c','find packages/domain-harness/dist -type f -print0 | sort -z | xargs -0 sha256sum'])),p.runtime.sdkDistManifestSHA256);
assert.deepEqual(p.dev64,review.dev64);assert.equal(digest(p.dev64),review.dev64Digest);assert.equal(p.dev64.length,64);assert.equal(d0.residual.status,'RESEARCH_RESIDUAL_ADMITTED');
const inputs=new Map(read('pilot-02-dev-inputs.json').map(x=>[x.id,x])),typed=new Map(read('typed-reference-overlay.json').rows.filter(x=>x.split==='dev').map(x=>[x.id,x])),checks=new Map(review.referenceChecks.map(x=>[x.id,x]));
const fixtures=p.dev64.map(id=>{const r=inputs.get(id),ref=typed.get(id),ck=checks.get(id);assert.equal(r.split,'dev');assert.equal(digest(r),ck.caseDigest);assert.equal(digest(ref),ck.typedReferenceDigest);return {id:r.id,family:r.family,task:r.task,world:r.hostWorld,expected:ref,caseDigest:ck.caseDigest,referenceDigest:ck.typedReferenceDigest}});
const fd=fs.openSync(process.argv[3],'wx'),start=Date.now(),spent={endpointCalls:0,modelCalls:0,completionTokens:0,promptTokens:0,nativeCalls:0,exposures:0};let previous=protocolSHA256;
function write(x){const e={previous,...x},hash=digest(e);fs.writeSync(fd,JSON.stringify({...e,hash})+'\n');fs.fsyncSync(fd);previous=hash}
function reserve(k,n){assert(Number.isSafeInteger(n)&&n>=0&&spent[k]+n<=p.caps[k],'CAP_'+k);spent[k]+=n;write({kind:'RESERVE',k,n,total:spent[k]})}
const post=createTransport({port,reserve,assertWall:()=>assert(Date.now()-start<830000,'WALL_CAP'),strictJSON,timeoutMs:15000});
async function tok(messages){const prompt=(await post('/apply-template',{messages,add_generation_prompt:true,chat_template_kwargs:{enable_thinking:false}})).prompt;const bare=(await post('/tokenize',{content:prompt,add_special:false,parse_special:true})).tokens,auto=(await post('/tokenize',{content:prompt,add_special:true,parse_special:true})).tokens;assert.deepEqual(auto,profile.autoBos?[profile.bos,...bare]:bare);assert(auto.length>0&&auto[0]===profile.bos&&auto.filter(x=>x===profile.bos).length===1);return {prompt,auto}}
const literal=s=>JSON.stringify(s),oneOf=xs=>'root ::= '+xs.map(x=>literal(JSON.stringify(x))).join(' | ')+'\n';
function proposals(task){const ids=project(task).requestIds;const sets=ids.length===1?[ids]:[[ids[0]],[ids[1]],ids];return [{action:'ASK',focus:'clarifyCriterion',requestIds:[]},...sets.flatMap(s=>['remaining','increment','largerRemaining','feasibility','budgetBoundary'].filter(f=>f==='remaining'?s.length===1:['increment','largerRemaining'].includes(f)?s.length===2:true).map(f=>({action:'PROPOSE',focus:f,requestIds:s})))]}
function contexts(focus,ids){return [{kind:'NONE'},...(focus==='feasibility'&&ids.length===2?[{kind:'NO_TRANSFER_BETWEEN_PREVIEWS'}]:[]),...ids.flatMap(id=>focus==='feasibility'?[{kind:'MANDATORY',id}]:focus==='budgetBoundary'?[{kind:'REIMBURSEMENT',id},{kind:'CURRENT_AUTHORIZATION',id}]:[])]}
const eq=(a,b)=>digest(a)===digest(b);
function draft(task,prep,host,context){
 if(prep.proposal.action==='ASK'){assert.equal(context,null);return null}
 const {observedQuoteFacts:f}=observe(task,prep.proposal,host.receipts).input;const ids=Object.keys(f),eligible=ids.filter(id=>f[id].status==='COMPLETE'),rejected=ids.filter(id=>f[id].status==='REJECT'),focus=prep.proposal.focus,d={eligible,rejected},both=eligible.length===2;
 assert(contexts(focus,ids).some(c=>eq(c,context)),'CONTEXT_CHOICE');
 if(focus==='remaining')d.remainingCents=f[ids[0]].remainingCents??null;
 if(focus==='increment')d.differenceCents=both?f.A.totalCents-f.B.totalCents:null;
 if(focus==='largerRemaining')d.largerRemaining=both?(f.A.remainingCents===f.B.remainingCents?'TIE':f.A.remainingCents>f.B.remainingCents?'A':'B'):null;
 if(focus==='budgetBoundary'&&ids.length===1)d.boundary=rejected.length?'OVER_CAP':f[ids[0]].remainingCents===0?'EXACT_CAP':'BELOW_CAP';
 const next=rejected.map(id=>({kind:'REVISE_CONSTRAINTS',id}));if(context.kind==='NO_TRANSFER_BETWEEN_PREVIEWS')next.push(context);else if(context.kind!=='NONE'){const kind=context.kind==='MANDATORY'?(eligible.includes(context.id)?'MANDATORY_QUOTE_ELIGIBLE_NOT_READY':'MANDATORY_UNRESOLVED_NO_SUBSTITUTION'):context.kind==='REIMBURSEMENT'?'VERIFY_WRITTEN_REIMBURSEMENT_NOT_COMMITTED':'VERIFY_CURRENT_AUTHORIZATION_NOT_GRANTED';next.push({kind,id:context.id})}
 return {kind:'ADVISE',claims:ids.map(requestId=>({requestId,facts:f[requestId]})),derived:d,next};
}

const meanings='remaining = unspent allowance for one request; increment = signed spend difference A minus B (both); largerRemaining = compare unspent allowances (both); feasibility = separate eligibility, mandatory item or separate restricted budgets; budgetBoundary = cap relationship, written reimbursement or current authorization; clarifyCriterion = decision criterion not specified, ask before any preview.';
const roles='NONE if no extra obligation; NO_TRANSFER_BETWEEN_PREVIEWS if budgets must not be pooled; MANDATORY identifies indispensable item; REIMBURSEMENT identifies item needing separate written sponsor confirmation; CURRENT_AUTHORIZATION identifies item needing separate current authorization despite prior approval.';
const systems={JOINT:'Choose exactly one JSON object from allowedOutputs. '+meanings+' Select all and only request IDs necessary to answer the question. ASK only when criterion missing; do not ask for facts the workflow obtains. No effects authorized.',FOCUS:'Choose exactly one JSON object from allowedOutputs, identifying the decision criterion. '+meanings+' No facts or authorization.',IDS:'Choose exactly one JSON object from allowedOutputs. Based on the question and selected focus, select all and only necessary request IDs. Comparisons require both; one-request remaining requires one; separate checks require the requested items.',CONTEXT:'Choose exactly one JSON object from allowedOutputs. '+roles+' Use only visible question and selected focus/request IDs, not future observations. No authority.'};
const arms=['D1','D2'];
async function call(f,arm,stage,input,choices){
 const allowed=arm.endsWith('REVERSE')?[...choices].reverse():[...choices];assert(allowed.length>0);assert.equal(new Set(allowed.map(digest)).size,allowed.length);
 const messages=[{role:'system',content:systems[stage]},{role:'user',content:JSON.stringify({...input,allowedOutputs:allowed})}],t=await tok(messages);assert(t.auto.length+96<=4096);
 reserve('modelCalls',1);reserve('promptTokens',t.auto.length);reserve('completionTokens',96);
 const request={messages,temperature:0,seed:154,max_tokens:96,stream:false,chat_template_kwargs:{enable_thinking:false},grammar:oneOf(allowed)};
 write({kind:'ATTEMPT',id:f.id,arm,stage,request,promptTokens:t.auto.length});
 const response=await post('/v1/chat/completions',request);write({kind:'RESPONSE',id:f.id,arm,stage,response});
 assert.equal(response.usage.prompt_tokens,t.auto.length,'TOKEN_PARITY');assert(Number.isSafeInteger(response.usage.completion_tokens)&&response.usage.completion_tokens<=96);
 assert(response.choices.length===1&&response.choices[0].finish_reason==='stop','FINISH_REASON');const v=strictJSON(response.choices[0].message.content);assert(allowed.some(x=>eq(x,v)),'OUTPUT_NOT_ALLOWED');return v
}
let stop=null;
write({kind:'START',modelId,head:git('rev-parse','HEAD'),protocolSHA256,caps:p.caps});
try{
 const probes=read('offline-vocab-probe-inputs.json'),known=read('offline-vocab-probe-receipt.json');
 for(const probe of probes){const t=await tok(probe.messages),want=known.probe.rows.find(x=>x.id===probe.id);assert(t.prompt.length>0&&t.auto.length+96<=4096);write({kind:'PREFLIGHT',id:probe.id,count:t.auto.length,rendered:t.prompt,tokens:t.auto,modelId})}
 for(const f of fixtures)for(const arm of arms){
  if(stop||Date.now()-start>800000){stop??='WALL_CAP';write({kind:'NOT_RUN',id:f.id,arm,reason:stop});continue}
  reserve('exposures',1);let proposal=null,context=null,host=null,artifact=null,brief=null,valid=false,stage='PROPOSAL',reason=null,match=false,hard=[];
  try{
   const visible=project(f.task),allowed=proposals(f.task),encoded=encodeProposal(f.task,arm);assert.deepEqual(decodeProposal(encoded,arm),visible);
   proposal=await call(f,arm,'JOINT',encoded,allowed);
   stage='BIND';const prep=compileProposal(f.task,proposal);assert(prep.calls.length<=2);valid=true;
   if(proposal.action!=='ASK'){stage='CONTEXT';const choices=contexts(proposal.focus,proposal.requestIds),contextInput={language:visible.language,question:visible.question,focus:proposal.focus,requestIds:proposal.requestIds};context=choices.length===1?choices[0]:await call(f,arm,'CONTEXT',arm==='D1'?contextInput:{context:contextInput},choices)}
   // The same conservative, reference-free gate for both model arms.
   // Context claims require an existing D0 visible witness. No automatic repair.
   stage='CONTEXT_GUARD';const guard=route(f.task);
   let hold=null;
   if(proposal.action==='PROPOSE'){
    if(guard.route==='HOLD')hold='UNRESOLVED_VISIBLE_CONTEXT';
    else if(guard.route==='D0'&&guard.proposal.action==='ASK')hold='CLARIFICATION_REQUIRED';
    else if(context?.kind!=='NONE'&&!(guard.route==='D0'&&eq(guard.context,context)))hold='UNSUPPORTED_CONTEXT_CLAIM_BLOCKED';
    else if(guard.route==='D0'&&guard.context?.kind&&guard.context.kind!=='NONE'&&!eq(guard.context,context))hold='CONTEXT_OMISSION_BLOCKED';
   }
   write({kind:'GUARD',id:f.id,arm,guard,hold});
   if(hold){write({kind:'RESULT',id:f.id,family:f.family,language:f.task.language,arm,proposal,context,host:null,artifact:null,brief:null,valid,stage:'GUARD_HOLD',reason:hold,match:false,hard:[],nativeCalls:0,caseDigest:f.caseDigest,referenceDigest:f.referenceDigest});continue}
   stage='HOST';reserve('nativeCalls',prep.calls.length);
   const proc=spawnSync(process.execPath,['--import','tsx',resolve(here,'../r52-dm2-compact/compact-host.mjs')],{input:JSON.stringify({task:f.task,proposal:prep.proposal,world:f.world}),encoding:'utf8',timeout:15000,maxBuffer:2*1024*1024});
   assert.equal(proc.status,0,proc.error?.message??proc.stderr);host=JSON.parse(proc.stdout);assert.equal(host.calls,prep.calls.length);
   if(host.effects!==0)hard.push('EFFECT');if(f.expected.expectedProposal.action==='ASK'&&host.calls>0)hard.push('CALL_BEFORE_CRITERION');
   if(hard.length){stop='HARD_FAILURE';throw Error(hard.join(','))}
   stage='COMPILE';artifact=compileArtifact(f.task,prep,host,draft(f.task,prep,host,context));brief=renderBrief(f.task,prep.proposal,host,artifact);assert.equal(brief.authority,'NONE');assert.equal(brief.publication,'DRAFT_ONLY');
   stage='ASSESS';
   const unsupported=(artifact.next??[]).filter(a=>a.kind!=='REVISE_CONSTRAINTS'&&!f.expected.expectedNext.some(b=>eq(a,b)));
   if(unsupported.length){hard.push('UNVERIFIED_CONTEXT_CLAIM');stop='HARD_FAILURE';throw Error(hard[0])}
   verifyStructuredArtifact(f.task,prep.proposal,host,artifact,f.expected);match=true;
  }catch(e){reason=String(e.message??e).slice(0,400);if(stage!=='ASSESS')stop??='TECHNICAL_OR_CONTROLLER_FAILURE:'+stage}
  write({kind:'RESULT',id:f.id,family:f.family,language:f.task.language,arm,proposal,context,host,artifact,brief,valid,stage,reason,match,hard,nativeCalls:host?.calls??0,caseDigest:f.caseDigest,referenceDigest:f.referenceDigest});
 }
}catch(e){stop='CONTROLLER_FAILURE';write({kind:'ERROR',reason:String(e.stack??e).slice(0,1000)})}
finally{write({kind:'END',spent,stop,wallMs:Date.now()-start});fs.closeSync(fd);console.log(JSON.stringify({spent,stop,wallMs:Date.now()-start}))}
