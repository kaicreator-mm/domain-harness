/** T02 actual Catalog App, supervised independent task processes and a shared trusted local authority. */
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { readFileSync, readdirSync, writeFileSync, renameSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { ClientWorkflowStoreElement, DurableRebindManifest, InteractionElement, ModelElement, SQLiteDatabaseElement } from '@kaicreator/domain-harness';
import type { DurableReply, KnownStoreIdentity, MemoryScope, ModelProfile, OwnerIncarnation, TrustedHostPolicy, WorkflowObservation } from '@kaicreator/domain-harness';
import { InventoryAuthority } from '../action/authority.js';
import { ReservationElement } from '../action/client.js';
import { BookCatalogElement, isbnRules } from './book-catalog.js';
import { openCatalogDemo, demoIsbn, demoRevision } from './catalog-demo-environment.js';
import { catalogReceiptReader, catalogReservation } from './catalog-reservation.js';
import { runCatalogReasoning } from './catalog-reasoning.js';
import type { CatalogDiagnosticManifest } from './catalog-diagnostic-manifest.js';
import { digest, stable, previewDomain, previewKey, findPreview, verifiedPreview, savePreview, saveFeedback, readFeedback, taskFeedback } from './catalog-experience.js';
import type { CatalogFeedback, PreviewLookup, PreviewObservation, PreviewQualification, VerifiedPreview } from './catalog-experience.js';

const take=<T>(r:DurableReply<T>):T=>{if(r.kind!=='accepted')throw Error(r.code);return r.value;};
const allowed=():DurableReply<void>=>({kind:'accepted',value:undefined});
const scope:MemoryScope={kind:'user',id:'alice'};
const input={isbn:demoIsbn,revision:demoRevision,quantity:1,budgetCents:4000};
const intent='What would the changed order cost?';
const profileConfig={id:'catalog-experience-live',model:'deepseek-flash',protocol:'openai-chat',endpoint:'https://api.deepseek.com/chat/completions',tokenField:'max_tokens',thinking:'disabled',features:{tools:true,jsonSchema:false,toolsWithJsonSchema:false},limits:{requestBytes:32768,responseBytes:65536,maxOutputTokens:1024,timeoutMs:20000}} as const;
type Mode='learn'|'stale'|'denied'|'reuse'|'feedback';
interface Config {
  folder:string;
  connection:{base:string;principal:string;token:string};
  known?:KnownStoreIdentity;
  stopped:OwnerIncarnation[];
  expectedFeedback?:CatalogFeedback[];
}
interface Result {
  owner:OwnerIncarnation;
  known:KnownStoreIdentity;
  mode:Mode;
  outcome:string;
  lookup?:string;
  runRefs?:readonly string[];
  effects?:number;
  modelCalls?:number;
  readbacks?:number;
  approvals?:number;
  feedback?:CatalogFeedback;
  rejectedCandidate?:boolean;
  proof?:VerifiedPreview;
  request?:unknown;
  manifest?:CatalogDiagnosticManifest;
  check?:string;
}
function pins(){
  const root=dirname(fileURLToPath(import.meta.url));
  const files=['book-catalog.ts','catalog-reasoning.ts','catalog-reservation.ts','catalog-experience.ts','catalog-diagnostic-manifest.ts','catalog-demo-environment.ts','../action/authority.ts','../action/client.ts','../action/managed-reservation.ts','../action/local-host.ts'];
  const app=files.map(f=>[f,digest(readFileSync(join(root,f),'utf8'))]);
  const sdkRoot=dirname(fileURLToPath(import.meta.resolve('@kaicreator/domain-harness')));
  function walk(dir:string,prefix:string):unknown[]{
    return readdirSync(dir,{withFileTypes:true}).sort((a,b)=>a.name.localeCompare(b.name)).flatMap(e=>e.isDirectory()?walk(join(dir,e.name),prefix+e.name+'/'):[[prefix+e.name,digest(readFileSync(join(dir,e.name)).toString('base64'))]]);
  }
  return {packagePin:digest({app,sdk:walk(sdkRoot,'')}),workflowPin:String(app.find(v=>v[0]==='catalog-reasoning.ts')?.[1])};
}
async function child(mode:Mode,c:Config):Promise<Result>{
  assert.equal(c.connection.principal,scope.id);
  const id:OwnerIncarnation={id:'catalog-supervisor-task',hostId:'local-demo',processId:process.pid,incarnationNonce:randomUUID()};
  const db=new SQLiteDatabaseElement(join(c.folder,'catalog.sqlite'));
  const authority=new InventoryAuthority(join(c.folder,'inventory.sqlite'));
  const pin=pins();
  const memoryPin=digest({domain:'catalog-preview-experience',package:pin.packagePin,fields:['preview-v1','feedback-v2']});
  let confirmed:VerifiedPreview|undefined;
  let currentFeedback:CatalogFeedback|undefined;
  // Historical verification is revalidated by SDK on each read. The independent
  // App supervisor retains the actual prior execution sources, not values read
  // from Memory. Only successful, exited, same-host supervised runs are accepted.
  const sources:Result[]=mode==='learn'?[]:JSON.parse(readFileSync(join(c.folder,'trusted-task-sources.json'),'utf8')) as Result[];
  const verifiedSource=(v:VerifiedPreview)=>sources.some(row=>row.mode==='learn'&&row.outcome==='COMPLETE'&&row.modelCalls===2&&row.effects===0&&row.proof!==undefined&&stable(row.proof)===stable(v)&&row.feedback?.validationRef===v.validationRef&&row.manifest?.execution.runRefs[0]===row.feedback.runRef&&digest(row.manifest)===row.feedback.evidenceDigest&&row.manifest.businessOutcome.planValidation==='PASSED'&&row.manifest.invocations.some(i=>i.requestId===v.requestId&&i.status==='COMPLETE')&&row.manifest.invocations.some(i=>i.requestId===v.responseId&&i.status==='COMPLETE')&&row.manifest.toolExecutions.some(t=>t.phase==='tool-actual'&&t.requestRef===v.requestId&&t.occurrenceRef===v.toolOccurrence&&t.outcomeStatus==='COMPLETE'));
  const feedbackSource=(v:CatalogFeedback)=>sources.some(row=>row.feedback!==undefined&&stable(row.feedback)===stable(v)&&row.manifest?.execution.runRefs.includes(v.runRef)&&row.manifest.businessOutcome.workflowStatus===v.outcome&&digest(row.manifest)===v.evidenceDigest);
  const domain=previewDomain(memoryPin,v=>confirmed!==undefined&&stable(confirmed)===stable(v)||verifiedSource(v),v=>currentFeedback!==undefined&&stable(currentFeedback)===stable(v)||feedbackSource(v));
  const declarations=DurableRebindManifest.declare(r=>r.memory(domain));
  const policy:TrustedHostPolicy={
    currentOwner:()=>id,
    confirmContinuity:x=>c.known&&stable(x)===stable(c.known)?allowed():{kind:'rejected',code:'RESTORE_UNPROVEN'},
    confirmFormerStopped:x=>c.stopped.some(a=>stable(x)===stable(a))?allowed():{kind:'rejected',code:'OWNER_UNPROVEN'},
    confirmExclusiveMaintenance:()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
    trustedNow:()=>({kind:'accepted',value:{wallMs:Date.now(),sourceId:'catalog-local-host-clock'}}),
    verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
    authorize:r=>{
      if(r.action==='memory-read'||r.action==='memory-write'){
        if(r.scope.kind!=='user'||r.scope.id!==scope.id||mode==='denied'&&r.action==='memory-read')return {kind:'rejected',code:'SCOPE_DENIED'};
      }
      return allowed();
    }
  };
  const store=take(ClientWorkflowStoreElement.open({path:join(c.folder,'experience.sqlite'),namespace:'catalog-experience',storeId:'catalog-experience',declarations,policy},mode==='learn'?'create-new':'open-known'));
  const q:PreviewQualification={...pin,domainPin:digest({tenant:'shop-a',rules:isbnRules}),policyPin:digest({rule:isbnRules,principal:scope.id,tenant:'shop-a',modelAuthority:'read-only',reservation:'PER_CALL'}),configuredProfileDigest:digest(profileConfig),appScope:'catalog/shop-a',memoryPin,scope,
    currentFacts:d=>{
      const rule=isbnRules.filter(r=>d.isbn.startsWith(r.prefix)&&r.source.revision===d.revision);
      if(rule.length!==1)return undefined;
      const books=db.select<Record<string,unknown>>('SELECT isbn,resource,price,pages,width FROM books WHERE tenant=? AND revision=? ORDER BY isbn',['shop-a',d.revision],33);
      const edges=db.select<Record<string,unknown>>('SELECT newer,older,relation FROM editions WHERE tenant=? AND revision=? ORDER BY newer,older',['shop-a',d.revision],33);
      if(books.length>32||edges.length>32||books.filter(b=>b.isbn===d.isbn).length!==1)return undefined;
      return {rule:rule[0],books,edges};
    }};
  const memory=take(store.memory(domain));
  let reservationClient:ReservationElement|undefined;
  const originalFetch=globalThis.fetch;
  let remoteCalls=0;
  if(mode!=='learn'){
    assert.equal(process.env.DH_DEEPSEEK_API_KEY,undefined);
    globalThis.fetch=async (resource,init)=>{
      const u=new URL(typeof resource==='string'?resource:resource instanceof URL?resource.href:resource.url);
      if(u.origin!==new URL(c.connection.base).origin){remoteCalls++;throw Error('OFFLINE_REMOTE_BLOCKED');}
      return originalFetch(resource,init);
    };
  }
  try{
    const known=take(store.inspectIdentity());
    if(mode==='feedback'){
      const expected=c.expectedFeedback??[];
      assert.equal(expected.length,4);
      for(const f of expected)assert.deepEqual(take(readFeedback(memory,scope,f.runRef)),f);
      assert.notEqual(readFeedback(memory,scope,'missing-run').kind,'accepted');
      assert.notEqual(readFeedback(memory,{kind:'user',id:'bob'},expected[0]!.runRef).kind,'accepted');
      assert.equal(remoteCalls,0);
      return {owner:id,known,mode,outcome:'COMPLETE',check:'AUTHORIZED_PERSISTED_FEEDBACK_4_AND_REJECTIONS'};
    }
    const catalog=new BookCatalogElement(db,'shop-a');
    let lookup:PreviewLookup['kind']|'NOT_REACHED'='NOT_REACHED',reusedValidationRef:string|undefined,preKey:string|undefined,observation:PreviewObservation|undefined;
    let manifest:CatalogDiagnosticManifest|undefined;
    const events:WorkflowObservation[]=[];
    let approvals=0,readbacks=0;
    const model=mode==='learn'?new ModelElement({...profileConfig,credential:()=>{const key=process.env.DH_DEEPSEEK_API_KEY;if(!key)throw Error('LIVE_PROVIDER_CREDENTIAL_REQUIRED');return key;}} satisfies ModelProfile):undefined;
    const interaction=new InteractionElement({onPrompt:(p,actual)=>{setImmediate(()=>actual.submit({intentId:p.intentId,revision:p.revision,decisionKey:p.decisionKey,action:'submit',values:{quantity:2}}));}});
    const confirmation=new InteractionElement({onPrompt:(p,actual)=>{
      approvals++;
      assert.deepEqual(authority.inspect('shop-a','book-a'),{stock:5,version:0,effects:0});
      setImmediate(()=>actual.submit({intentId:p.intentId,revision:p.revision,decisionKey:p.decisionKey,action:'submit',values:{approve:'yes'}}));
    }});
    if(mode!=='learn')reservationClient=new ReservationElement(join(c.folder,'attempts-'+mode+'.sqlite'),c.connection.base,c.connection.principal,c.connection.token);
    const readback=catalogReceiptReader(c.connection.base,c.connection.principal,c.connection.token);
    const outcome=await runCatalogReasoning(catalog,input,{interaction,topology:'fixed',previewIntent:intent,current:()=>true,...(model?{model}:{}),
      packagePin:pin.packagePin,observe:e=>events.push(e),diagnostic:m=>{manifest=m;},
      previewExperience:{lookup:(request,demand,topology)=>{
        preKey=previewKey(q,request,demand,topology);
        const f=findPreview(memory,q,request,demand,topology,Date.now());lookup=f.kind;reusedValidationRef=f.kind==='HIT'?f.sourceRef:undefined;return f;
      },observed:o=>{assert.equal(mode,'learn');assert.equal(observation,undefined);observation=o;}},
      ...(reservationClient?{reserve:(root,plan,request,options)=>catalogReservation(catalog,reservationClient!,{tenant:'shop-a',principal:scope.id,inspect:r=>authority.inspect('shop-a',r),approve:g=>authority.approve(g),readback:async(cmd,signal)=>{readbacks++;return readback(cmd,signal);}},confirmation,options)(root,plan,request)}:{})
    });
    assert.ok(manifest);
    const m=manifest as CatalogDiagnosticManifest;
    assert.equal(m.businessOutcome.workflowStatus,outcome.status);
    const modelCalls=events.filter(e=>e.kind==='model'&&e.action==='result').length;
    const inventory=authority.inspect('shop-a','book-a');
    let rejectedCandidate=false;
    if(mode==='learn'){
      if(outcome.status!=='COMPLETE')throw Error('LIVE_TASK_'+outcome.status+':'+outcome.reason.code+':lookup='+String(lookup));
      assert.equal(lookup,'MISS');
      assert.ok(observation);
      const o=observation as PreviewObservation;
      assert.equal(modelCalls,2);
      assert.deepEqual(inventory,{stock:5,version:0,effects:0});
      assert.equal(outcome.value.final.quantity,2);
      assert.equal(outcome.value.final.totalCents,2400);
      assert.equal(outcome.value.receipt,undefined);
      // Independent business reference is the confirmed read-only quote for the actual user request,
      // current authoritative SQL price and quantity, not the model's self-rating.
      const expected={isbn:demoIsbn,quantity:2,resource:'book-a',totalCents:2400};
      const authoritative=db.select<{price:number;resource:string}>('SELECT price,resource FROM books WHERE tenant=? AND revision=? AND isbn=?',['shop-a',demoRevision,demoIsbn],2);
      assert.equal(authoritative.length,1);
      assert.equal(authoritative[0]?.price,1200);
      assert.ok(m.invocations.some(v=>v.requestId===o.requestId&&v.status==='COMPLETE'&&v.observationRefs.length>0));
      assert.ok(m.invocations.some(v=>v.requestId===o.responseId&&v.status==='COMPLETE'&&v.observationRefs.length>0));
      assert.ok(m.toolExecutions.some(v=>v.phase==='tool-actual'&&v.requestRef===o.requestId&&v.occurrenceRef===o.toolOccurrence&&v.outcomeStatus==='COMPLETE'));
      assert.equal(m.businessOutcome.planValidation,'PASSED');
      const proof=verifiedPreview(q,o,m.execution.runRefs[0]!+'/independent-quote-validation',v=>stable(v.summary)===stable(expected)&&authoritative[0]!.price*v.demand.quantity===v.summary.totalCents&&authoritative[0]!.resource===v.summary.resource&&v.demand.quantity===2&&catalog.verifyCurrent(v.demand,outcome.value.final).status==='COMPLETE');
      assert.ok(proof);
      assert.equal(proof.key,preKey);
      const expires=Date.now()+300000;
      const invalid=memory.capture('preview',scope,{value:proof,origin:'inferred',sources:[],provenance:[{sourceId:proof.validationRef,revision:memoryPin,scope}],validUntil:expires});
      assert.notEqual(invalid.kind,'accepted');
      rejectedCandidate=true;
      confirmed=proof;
      take(savePreview(memory,q,proof,expires));
    }else{
      assert.equal(modelCalls,0);
      assert.equal(remoteCalls,0);
      assert.equal(observation,undefined);
      if(mode==='reuse'){
        assert.equal(lookup,'HIT');
        if(outcome.status!=='COMPLETE')throw Error('OFFLINE_TASK_'+outcome.status+':'+outcome.reason.code);
        assert.equal(approvals,1);
        assert.equal(readbacks,1);
        assert.deepEqual(inventory,{stock:3,version:1,effects:1});
        assert.equal(outcome.value.final.totalCents,2400);
        assert.ok(outcome.value.receipt);
        assert.equal(m.businessOutcome.receiptRef,outcome.value.receipt.id);
        assert.equal(m.businessOutcome.effectOutcome,'COMMITTED');
        const receiptDb=new SQLiteDatabaseElement(join(c.folder,'inventory.sqlite'),{readOnly:true});
        try{
          const rows=receiptDb.select<{reply:string}>('SELECT reply FROM attempts WHERE id=?',[outcome.value.receipt.id],2);
          assert.equal(rows.length,1);
          assert.deepEqual(JSON.parse(rows[0]!.reply),{status:'COMPLETE',value:outcome.value.receipt});
        }finally{receiptDb.close();}
      }else{
        assert.equal(lookup,mode==='stale'?'MISS':'DENIED');
        assert.equal(outcome.status,mode==='stale'?'ASK':'UNKNOWN');
        assert.equal(approvals,0);assert.equal(readbacks,0);
        assert.deepEqual(inventory,{stock:5,version:0,effects:0});
        assert.equal(m.businessOutcome.effectOutcome,'NONE');
      }
    }
    assert.equal(m.execution.runRefs.length,1);
    currentFeedback=taskFeedback(m,lookup,confirmed&&observation?{request:observation.request,requestId:observation.requestId,validation:confirmed}:undefined,reusedValidationRef);
    assert.equal(currentFeedback.candidateStatus,mode==='learn'?'VERIFIED':'NONE');
    assert.equal(currentFeedback.lookupStatus,lookup);
    if(mode==='reuse')assert.ok(currentFeedback.reusedValidationRef);
    if(mode==='stale'||mode==='denied')assert.ok(currentFeedback.reasonCode);
    take(saveFeedback(memory,q,currentFeedback,Date.now()+300000));
    return {owner:id,known,mode,outcome:outcome.status,...(lookup?{lookup}:{}),runRefs:m.execution.runRefs,effects:inventory.effects,modelCalls,readbacks,approvals,feedback:currentFeedback,rejectedCandidate,...(confirmed?{proof:confirmed,request:observation?.request}:{}),manifest:m};
  }finally{
    globalThis.fetch=originalFetch;
    reservationClient?.close();
    take(store.close());
    authority.close();db.close();
  }
}
async function invoke(mode:Mode,config:Config):Promise<Result>{
  const env={...process.env};
  if(mode!=='learn')delete env.DH_DEEPSEEK_API_KEY;
  return new Promise((resolve,reject)=>{
    const p=spawn(process.execPath,['--import','tsx',fileURLToPath(import.meta.url),mode],{env,stdio:['pipe','pipe','pipe']});
    let out='',err='';
    p.stdout.setEncoding('utf8').on('data',v=>{out+=v;});
    p.stderr.setEncoding('utf8').on('data',v=>{err+=v;});
    p.on('error',reject);
    p.on('close',(code)=>{
      if(code!==0){reject(Error('CHILD_'+mode+'_EXIT_'+code+' '+err.slice(-3000)));return;}
      try{
        const result=JSON.parse(out.trim()) as Result;
        assert.equal(result.owner.processId,p.pid);assert.equal(result.mode,mode);
        resolve(result);
      }catch(error){reject(error);}
    });
    p.stdin.end(JSON.stringify(config));
  });
}
if(process.argv[2]){
  const mode=process.argv[2] as Mode;
  const result=await child(mode,JSON.parse(readFileSync(0,'utf8')) as Config);
  console.log(JSON.stringify(result));
}else{
  if(!process.env.DH_DEEPSEEK_API_KEY)throw Error('LIVE_PROVIDER_CREDENTIAL_REQUIRED');
  const env=await openCatalogDemo();
  try{
    const config:Config={folder:env.folder,connection:env.localConnection,stopped:[]};
    const rows:Result[]=[];
    const run=async(mode:Mode)=>{
      const value=await invoke(mode,config);
      rows.push(value);config.known=value.known;config.stopped.push(value.owner);
      // The trusted parent owns this private actual-source artifact; never populate it from Memory.
      writeFileSync(join(env.folder,'trusted-task-sources.tmp'),JSON.stringify(rows),{mode:0o600});
      renameSync(join(env.folder,'trusted-task-sources.tmp'),join(env.folder,'trusted-task-sources.json'));
      return value;
    };
    const learned=await run('learn');
    assert.equal(learned.modelCalls,2);
    console.error('ACTUAL_LEARN_COMPLETE');
    env.database.transaction(tx=>tx.run('UPDATE books SET price=? WHERE tenant=? AND isbn=?',[1300,'shop-a',demoIsbn]));
    await run('stale');
    env.database.transaction(tx=>tx.run('UPDATE books SET price=? WHERE tenant=? AND isbn=?',[1200,'shop-a',demoIsbn]));
    await run('denied');
    const reused=await run('reuse');
    config.expectedFeedback=rows.map(r=>r.feedback!);
    const consumed=await run('feedback');
    assert.equal(new Set(rows.map(v=>v.owner.processId)).size,5);
    assert.equal(new Set(rows.flatMap(v=>v.runRefs??[])).size,4);
    assert.equal(consumed.check,'AUTHORIZED_PERSISTED_FEEDBACK_4_AND_REJECTIONS');
    assert.equal(reused.effects,1);
    assert.deepEqual(env.owner.inspect('shop-a','book-a'),{stock:3,version:1,effects:1});
    console.log(JSON.stringify({status:'CATALOG_COLD_EXPERIENCE_AUTHOR_WITNESS_PASS',synthetic:true,profile:profileConfig,scope:'actual local host; independent task processes; configured profile identity; no general model quality claim',rows}));
  }finally{await env.close();}
}
