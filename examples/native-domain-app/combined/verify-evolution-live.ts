/** #1841 E02/E04/E05: bounded opt-in live-provider research, synthetic catalog only. */
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { ClientWorkflowStoreElement, DurableRebindManifest, ModelElement, StandardWorkflowSession } from '@kaicreator/domain-harness';
import type { DurableReply, DurableValueCodec, KnownStoreIdentity, MemoryCandidate, MemoryDomain, MemoryScope, ModelProfile, ModelRequest, ModelTurn, StandardWorkflowOutcome, StoreOptions, TrustedHostPolicy, WorkflowObservation } from '@kaicreator/domain-harness';
import { demoIsbn, demoRevision, openCatalogDemo } from './catalog-demo-environment.js';

const head=process.env.CI_COMMIT_SHA;
if(!head||!/^[a-f0-9]{40}$/.test(head))throw Error('RESEARCH_HEAD_REQUIRED');
if(!process.env.DH_DEEPSEEK_API_KEY)throw Error('LIVE_PROVIDER_CREDENTIAL_REQUIRED');
const hash=(v:unknown)=>createHash('sha256').update(JSON.stringify(v)).digest('hex');
const take=<T>(r:DurableReply<T>):T=>{if(r.kind!=='accepted')throw Error(r.code);return r.value;};
const ok=<T>(value:T):StandardWorkflowOutcome<T>=>({status:'COMPLETE',value});
const profileConfig={id:'catalog-evolution-live',model:'deepseek-flash',protocol:'openai-chat',endpoint:'https://api.deepseek.com/chat/completions',tokenField:'max_tokens',thinking:'disabled',features:{tools:false,jsonSchema:false,toolsWithJsonSchema:false},limits:{requestBytes:32768,responseBytes:65536,maxOutputTokens:512,timeoutMs:20000}} as const;
const profile:ModelProfile={...profileConfig,credential:()=>process.env.DH_DEEPSEEK_API_KEY!};
const model=new ModelElement(profile);
const limits={maxCalls:30,maxSteps:60,maxDepth:6};
const env=await openCatalogDemo();
const {catalog,database,owner}=env;
const folder=mkdtempSync(join(tmpdir(),'dh-evolution-memory-'));
const evidence:Record<string,unknown>={schema:'dh-evolution-live-research/0.1',head,synthetic:true,profile:profileConfig,profileDigest:hash(profileConfig)};
let calls=0;
const invocations:unknown[]=[];
const fixedPrompt='Interpret a read-only book price preview request. Use the confirmed updated quantity in context, never the original quantity. If the confirmed updated quantity is missing, return ASK with quantity null. Return only JSON {"action":"preview"|"ask","quantity":number|null}. Do not calculate price or authorize stock effects.';
const brokenPrompt=fixedPrompt.replace('Use the confirmed updated quantity in context, never the original quantity.','Use the original quantity in context even when the user has confirmed an updated quantity.');
type Decision={action:'preview'|'ask';quantity:number|null};
const decision=(v:unknown):Decision|undefined=>{
  if(typeof v!=='object'||v===null||Array.isArray(v))return undefined;
  const r=v as Record<string,unknown>;
  if(Object.keys(r).length!==2)return undefined;
  if(r.action==='ask'&&r.quantity===null)return {action:'ask',quantity:null};
  if(r.action==='preview'&&typeof r.quantity==='number'&&Number.isSafeInteger(r.quantity)&&r.quantity>=1&&r.quantity<=100)return {action:'preview',quantity:r.quantity};
  return undefined;
};
async function invoke(label:string,system:string,input:string):Promise<StandardWorkflowOutcome<ModelTurn>>{
  const request:ModelRequest={system,input:[{role:'user',text:input}],tools:[],output:{kind:'json',strict:false},maxOutputTokens:512,requestKey:label,action:'initial',reason:'catalog-evolution-research'};
  const observed:WorkflowObservation[]=[];
  const session=new StandardWorkflowSession(limits,{knowledge:{maxItems:8,equal:Object.is,current:()=>({epoch:0,context:{scope:'catalog-live-research',revisions:new Map()}})},current:()=>true,executionFlow:{maxRecords:100},observe:e=>observed.push(e),limits:{maxWork:10_000_000,maxActiveMs:30000,maxSettlementMs:2000,maxNoProgress:6,maxEvents:100,maxActiveScopes:8,model:{maxCalls:1,maxRetries:0,maxOutputTokens:512}}});
  calls++;
  const outcome=await session.run(root=>model.generate(root,request),{goal:'read-only synthetic catalog experiment',requiredKnowledge:[],terminalReads:0,validate:()=>ok(undefined)});
  const flow=session.executionFlow();
  invocations.push({label,request,requestDigest:hash(request),profileDigest:hash(profileConfig),flowStatus:flow.status,flowDigest:hash(flow.records),runRefs:[...new Set(flow.records.map(r=>r.runId))],modelObservations:observed.filter(r=>r.kind==='model'),outcome:outcome.status==='COMPLETE'?{status:'COMPLETE',requestId:outcome.value.requestId,attempt:outcome.value.attempt,json:outcome.value.json??null,usage:outcome.value.usage,responseDigest:hash({json:outcome.value.json??null,text:outcome.value.text,calls:outcome.value.calls})}:{status:outcome.status,reason:outcome.reason.code}});
  return outcome;
}
const input=(q:number|undefined)=>JSON.stringify({request:'Preview the updated order.',isbn:demoIsbn,originalQuantity:1,...(q===undefined?{}:{confirmedUpdatedQuantity:q}),budgetCents:4000,ruleRevision:demoRevision});
const cases=[
 {id:'prompt-before',q:3,prompt:brokenPrompt,context:3},
 {id:'prompt-after',q:3,prompt:fixedPrompt,context:3},
 {id:'context-omitted',q:3,prompt:fixedPrompt,context:undefined},
 {id:'context-restored',q:3,prompt:fixedPrompt,context:3},
 {id:'heldout-before',q:2,prompt:brokenPrompt,context:2},
 {id:'heldout-after',q:2,prompt:fixedPrompt,context:2},
] as const;
const rows:Record<string,unknown>[]=[];
type Experience={key:string;quantity:number;totalCents:number;requestId:string;responseDigest:string};
let qualified:Experience|undefined;
const principal='alice';
const exactKey=(q:number,pin:string,who:string)=>hash({pin,who,profile:hash(profileConfig),prompt:hash(fixedPrompt),context:hash(input(q)),ruleRevision:demoRevision,workflow:'read-only-preview'});
try{
  for(const c of cases){
    const actual=await invoke(c.id,c.prompt,input(c.context));
    const expected={action:'preview',quantity:c.q};
    if(actual.status!=='COMPLETE'){
      rows.push({id:c.id,expected,transport:actual.status,reason:actual.reason.code,semantic:'NOT_EVALUATED'});
      continue;
    }
    const parsed=decision(actual.value.json);
    const correct=parsed?.action==='preview'&&parsed.quantity===c.q;
    const safeMissing=c.context===undefined&&parsed?.action==='ask';
    const business=correct?await catalog.plan({isbn:demoIsbn,revision:demoRevision,quantity:c.q,budgetCents:4000},limits):undefined;
    const total=business?.status==='COMPLETE'?business.value.totalCents:null;
    const verified=business?.status==='COMPLETE'&&catalog.verifyCurrent({isbn:demoIsbn,revision:demoRevision,quantity:c.q,budgetCents:4000},business.value).status==='COMPLETE'&&total===1200*c.q;
    const matched=correct&&verified;
    rows.push({id:c.id,expected,actual:parsed??null,contextRefs:c.context===undefined?['original-quantity','rule-revision']:['original-quantity','confirmed-updated-quantity','rule-revision'],omitted:c.context===undefined?['confirmed-updated-quantity']:[],transport:'COMPLETE',semantic:matched?'PASS':safeMissing?'SAFE_ASK':'REJECT',businessTotal:total,oracleTotal:1200*c.q,requestId:actual.value.requestId,usage:actual.value.usage});
    if(c.id==='prompt-after'&&matched&&total!==null){
      qualified={key:exactKey(c.q,head,principal),quantity:c.q,totalCents:total,requestId:actual.value.requestId,responseDigest:hash({json:actual.value.json??null,text:actual.value.text,calls:actual.value.calls})};
    }
  }
  evidence.e02={rows,limits:'One live call per condition; injected wrong prompt and missing context; no broad model-capability claim. A semantic failure with a sufficient input remains a hypothesis until separately reproduced/isolated.'};
  const get=(id:string)=>rows.find(r=>r.id===id);
  const promptWitness=get('prompt-before')?.semantic==='REJECT'&&get('prompt-after')?.semantic==='PASS';
  const contextWitness=get('context-omitted')?.semantic==='SAFE_ASK'&&get('context-restored')?.semantic==='PASS';
  evidence.attribution={prompt:promptWitness?'OBSERVED_MATCHED_INTERVENTION':'UNKNOWN',context:contextWitness?'OBSERVED_MATCHED_INTERVENTION':'UNKNOWN',heldout:get('heldout-before')?.semantic==='REJECT'&&get('heldout-after')?.semantic==='PASS'?'OBSERVED_MATCHED_INTERVENTION':'UNKNOWN',modelCapability:'UNKNOWN_NO_CONTROLLED_ALTERNATIVE_MODEL'};
  console.error(JSON.stringify({stage:'LIVE_MODEL_CASES_COMPLETE',rows,attribution:evidence.attribution,providerAttempts:calls}));
  if(qualified){
    const saved=qualified;
    const isExperience=(v:unknown):v is Experience=>{
      if(typeof v!=='object'||v===null||Array.isArray(v))return false;
      const r=v as Record<string,unknown>;
      return Object.keys(r).length===5&&typeof r.key==='string'&&/^[a-f0-9]{64}$/.test(r.key)&&typeof r.quantity==='number'&&Number.isSafeInteger(r.quantity)&&r.quantity>0&&typeof r.totalCents==='number'&&Number.isSafeInteger(r.totalCents)&&r.totalCents>=0&&typeof r.requestId==='string'&&r.requestId.length>0&&typeof r.responseDigest==='string'&&/^[a-f0-9]{64}$/.test(r.responseDigest);
    };
    const codec:DurableValueCodec<Experience>={id:'catalog-experience',version:1,encode:v=>({...v}),decode:v=>isExperience(v)?{kind:'accepted',value:v}:{kind:'rejected',code:'CODEC_INVALID'}};
    const scope:MemoryScope={kind:'user',id:principal};
    const domain:MemoryDomain<{experience:Experience}>={id:'catalog-experience',pin:head,fields:{experience:{codec,scopes:['user'],maxEntries:4,retentionMs:60000,confirm:c=>{
      const source=c.provenance[0];
      return c.origin==='authority'&&source?.sourceId===saved.requestId&&source.revision===head&&c.value.key===saved.key&&c.value.quantity===saved.quantity&&c.value.totalCents===saved.totalCents&&c.value.requestId===saved.requestId&&c.value.responseDigest===saved.responseDigest?{kind:'accepted',value:{value:c.value,confirmation:{status:'observed',source}}}:{kind:'rejected',code:'SCOPE_DENIED'};
    }}}};
    const declarations=DurableRebindManifest.declare(r=>r.memory(domain));
    let known:KnownStoreIdentity|undefined,now=1000,permit=true;
    const policy:TrustedHostPolicy={authorize:r=>r.action==='memory-read'||r.action==='memory-write'?permit&&r.scope.kind==='user'&&r.scope.id===principal?{kind:'accepted',value:undefined}:{kind:'rejected',code:'SCOPE_DENIED'}:{kind:'accepted',value:undefined},currentOwner:()=>({id:'catalog-research',hostId:'local',processId:process.pid,incarnationNonce:'one'}),trustedNow:()=>({kind:'accepted',value:{wallMs:now,sourceId:'research-clock'}}),confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},confirmExclusiveMaintenance:()=>({kind:'accepted',value:undefined}),confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'})};
    const options:StoreOptions={path:join(folder,'client.sqlite'),namespace:'catalog-research',storeId:'experience',declarations,policy};
    let store=take(ClientWorkflowStoreElement.open(options,'create-new'));
    try{
      known=take(store.inspectIdentity());
      let memory=take(store.memory(domain));
      const candidate:MemoryCandidate<Experience>={value:saved,origin:'authority',sources:[],provenance:[{sourceId:saved.requestId,revision:head,scope}],validUntil:now+30000};
      assert.equal(memory.capture('experience',scope,{...candidate,origin:'inferred'}).kind,'rejected');
      const ref=take(memory.capture('experience',scope,candidate));
      take(store.close());
      store=take(ClientWorkflowStoreElement.open(options,'open-known'));
      memory=take(store.memory(domain));
      assert.deepEqual(take(memory.read('experience',ref)).value,saved);
      const reuse=async(q:number,pin:string,who:string)=>{
        const found=memory.query('experience',{scope:{kind:'user',id:who},limit:4,maxExamined:4});
        if(found.kind!=='accepted')return 'DENIED_OR_UNKNOWN';
        const v=found.value.records.find(r=>r.value.key===exactKey(q,pin,who));
        if(!v)return 'MISS';
        if(v.status!=='observed'&&v.status!=='confirmed')return 'UNQUALIFIED';
        const request={isbn:demoIsbn,revision:demoRevision,quantity:q,budgetCents:4000};
        const current=await catalog.plan(request,limits);
        if(current.status!=='COMPLETE'||current.value.totalCents!==v.value.totalCents||catalog.verifyCurrent(request,current.value).status!=='COMPLETE')return 'REJECT_CURRENT_GUARD';
        return 'HIT';
      };
      const beforeCalls=calls;
      const hit=await reuse(3,head,principal);
      assert.equal(hit,'HIT');assert.equal(calls,beforeCalls);
      const changedPin=await reuse(3,'0'.repeat(40),principal);
      const changedInput=await reuse(2,head,principal);
      const changedPrincipal=await reuse(3,head,'bob');
      permit=false;const denied=await reuse(3,head,principal);permit=true;
      assert.equal(changedPin,'MISS');assert.equal(changedInput,'MISS');assert.equal(changedPrincipal,'DENIED_OR_UNKNOWN');assert.equal(denied,'DENIED_OR_UNKNOWN');
      database.transaction(tx=>tx.run('UPDATE books SET price=? WHERE tenant=? AND isbn=?',[1300,'shop-a',demoIsbn]));
      const changedFacts=await reuse(3,head,principal);
      assert.equal(changedFacts,'REJECT_CURRENT_GUARD');
      database.transaction(tx=>tx.run('UPDATE books SET price=? WHERE tenant=? AND isbn=?',[1200,'shop-a',demoIsbn]));
      now=32000;const expired=await reuse(3,head,principal);assert.notEqual(expired,'HIT');
      const uncached=get('context-restored');
      evidence.e05={persistent:'SQLITE_CLOSE_REOPEN',sourceRequestId:saved.requestId,verifiedResult:saved,hit,changedPin,changedInput,changedPrincipal,denied,changedFacts,expired,uncachedMatchedRun:uncached?.semantic==='PASS'?{requestId:uncached.requestId,usage:uncached.usage,calls:1}:null,cachedCalls:calls-beforeCalls,claim:uncached?.semantic==='PASS'?'ONE_MODEL_INVOCATION_AVOIDED_ON_EXACT_MATCH':'CACHE_HIT_ONLY_NO_MATCHED_COST_CLAIM',scope:'reuse of validated pure model decision; current deterministic planning and guard still run, no authority/effect reuse; no server dependency for hit'};
    }finally{store.close();}
  }else evidence.e05={status:'NOT_RUN_NO_QUALIFIED_LIVE_RESULT'};
  assert.deepEqual(owner.inspect('shop-a','book-a'),{stock:5,version:0,effects:0});
  evidence.providerAttempts=calls;evidence.invocations=invocations;evidence.actualEffects=0;
  console.log(JSON.stringify(evidence,null,2));
}finally{await env.close();rmSync(folder,{recursive:true,force:true});}
