import assert from 'node:assert/strict';
import {randomUUID,createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {isDeepStrictEqual} from 'node:util';
import {ClientWorkflowStoreElement,DurableRebindManifest,StandardWorkflowSession} from '@kaicreator/domain-harness';
import type {DurableReply,KnownStoreIdentity,MemoryScope,OwnerIncarnation,TrustedHostPolicy} from '@kaicreator/domain-harness';
import {openCatalogDemo,demoIsbn,demoRevision} from '../../native-domain-app/combined/catalog-demo-environment.js';
import {decisionFeedback,decisionFeedbackCodec,decisionFeedbackDomain,evidenceDigest,readDecisionFeedback,saveDecisionFeedback} from './decision-feedback.js';
import type {DecisionEvidence,DecisionFeedback} from './decision-feedback.js';

const take=<T>(r:DurableReply<T>):T=>{if(r.kind!=='accepted')throw Error(r.code);return r.value;};
const allow=():DurableReply<void>=>({kind:'accepted',value:undefined});
const deny=():DurableReply<void>=>({kind:'rejected',code:'SCOPE_DENIED'});
const path=process.argv[2],expectedSha=process.argv[3];
assert.ok(path&&expectedSha&&/^[a-f0-9]{64}$/u.test(expectedSha));
const bytes=readFileSync(path);
assert.equal(createHash('sha256').update(bytes).digest('hex'),expectedSha);
const archive=JSON.parse(bytes.toString()) as {status:string;results:{evidence?:DecisionEvidence;feedback?:DecisionFeedback;mode:string;actualCalls:number}[]};
assert.ok(['TYPED_MODEL_ACTUAL_WITNESS','EMBEDDING_ACTUAL_BUSINESS_PASS_SCOPED'].includes(archive.status));
const embedding=archive.status==='EMBEDDING_ACTUAL_BUSINESS_PASS_SCOPED';
assert.equal(archive.results.length,embedding?4:6);
const evidence=archive.results.flatMap(r=>r.evidence?[r.evidence]:[]);
assert.equal(evidence.length,2);
const rows=evidence.map(decisionFeedback);
assert.deepEqual(rows,archive.results.flatMap(r=>r.feedback?[r.feedback]:[]));
assert.ok(rows.every(r=>r.label==='UNLABELED'));
assert.equal(archive.results.filter(r=>['native','missing'].includes(r.mode)&&r.actualCalls===0).length,embedding?2:4);
assert.equal(archive.results.filter(r=>r.actualCalls===1).length,2);
assert.throws(()=>decisionFeedback({...evidence[0]!,runId:'foreign'}),/DECISION_EVIDENCE_UNPROVEN/);
assert.throws(()=>decisionFeedback({...evidence[0]!,projection:{...evidence[0]!.projection,goal:'different'}}),/DECISION_PROJECTION_MISMATCH/);
assert.notEqual(decisionFeedbackCodec.decode({...rows[0],label:'VERIFIED'}).kind,'accepted');

const env=await openCatalogDemo();
try{
  const scope:MemoryScope={kind:'user',id:'alice'};
  const pin=evidenceDigest({domain:'catalog-typed-decision-feedback',sourceHead:evidence[0]!.sourceHead,sourceArchive:expectedSha});
  const domain=decisionFeedbackDomain(pin,v=>rows.some(r=>isDeepStrictEqual(r,v)));
  const declarations=DurableRebindManifest.declare(r=>r.memory(domain));
  let owner:OwnerIncarnation={id:'decision-feedback',hostId:'local',processId:process.pid,incarnationNonce:randomUUID()};
  const stopped=owner;
  let known:KnownStoreIdentity|undefined;
  const policy:TrustedHostPolicy={
    currentOwner:()=>owner,confirmContinuity:x=>known&&isDeepStrictEqual(x,known)?allow():deny(),
    confirmFormerStopped:x=>isDeepStrictEqual(x,stopped)?allow():deny(),confirmExclusiveMaintenance:deny,
    trustedNow:()=>({kind:'accepted',value:{wallMs:Date.now(),sourceId:'local-clock'}}),verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
    authorize:r=>(r.action==='memory-read'||r.action==='memory-write')&&(r.scope.kind!=='user'||r.scope.id!==scope.id)?deny():allow()
  };
  const config={path:join(env.folder,'decision-feedback.sqlite'),namespace:'decision-feedback',storeId:'decision-feedback',declarations,policy};
  const first=take(ClientWorkflowStoreElement.open(config,'create-new'));
  try{
    const memory=take(first.memory(domain));
    for(const row of rows)take(saveDecisionFeedback(memory,scope,pin,row,Date.now()+60000));
    assert.notEqual(saveDecisionFeedback(memory,scope,pin,{...rows[0]!,choice:'fabricated'},Date.now()+60000).kind,'accepted');
    known=take(first.inspectIdentity());
  }finally{take(first.close());}
  owner={...owner,incarnationNonce:randomUUID()};
  const reopened=take(ClientWorkflowStoreElement.open(config,'open-known'));
  const actualFacts=()=>env.database.select('SELECT isbn,resource,price,pages,width FROM books WHERE tenant=? AND revision=? AND isbn=?',['shop-a',demoRevision,demoIsbn],2);
  try{
    const mem=take(reopened.memory(domain));
    const read=(row:DecisionFeedback,who=scope,sourceHead=row.sourceHead,modelRevision=row.modelRevision)=>readDecisionFeedback(mem,who,pin,row.runRef,{sourceHead,modelRevision,factsDigest:evidenceDigest(actualFacts())},Date.now());
    const result=await new StandardWorkflowSession({maxCalls:2,maxSteps:4,maxDepth:0}).run(async root=>{
      const consumed=await root.invoke(()=>rows.map(r=>take(read(r))));
      if(consumed.status!=='COMPLETE')return consumed;
      return root.invoke(()=>consumed.value.map(r=>({runRef:r.runRef,occurrenceRef:r.occurrenceRef,choice:r.choice,validation:r.domainValidation,terminal:r.terminal,label:r.label})));
    });
    assert.equal(result.status,'COMPLETE');if(result.status!=='COMPLETE')throw Error('CONSUMER');
    assert.deepEqual(result.value.map(r=>r.label),['UNLABELED','UNLABELED']);
    assert.notEqual(read(rows[0]!,{kind:'user',id:'bob'}).kind,'accepted');
    assert.notEqual(read(rows[0]!,scope,'other-source').kind,'accepted');
    assert.notEqual(read(rows[0]!,scope,rows[0]!.sourceHead,'other-model').kind,'accepted');
    env.database.transaction(tx=>tx.run('UPDATE books SET price=? WHERE tenant=? AND revision=? AND isbn=?',[1300,'shop-a',demoRevision,demoIsbn]));
    assert.notEqual(read(rows[0]!).kind,'accepted');
    const fresh=await env.catalog.plan({isbn:demoIsbn,revision:demoRevision,quantity:3,budgetCents:5000},{maxCalls:2,maxSteps:5,maxDepth:1});
    assert.equal(fresh.status,'COMPLETE');if(fresh.status==='COMPLETE')assert.equal(fresh.value.totalCents,3900);
    assert.deepEqual(env.owner.inspect('shop-a','book-a'),{stock:5,version:0,effects:0});
    console.log(JSON.stringify({status:'ACTUAL_DECISION_FEEDBACK_MEMORY_PASS_SCOPED',sourceArchive:expectedSha,actualSqlite:true,closeReopen:true,
      independentWorkflow:true,rows:result.value,changedFactsDenied:true,changedModelDenied:true,changedAssetDenied:true,crossPrincipalDenied:true,
      fabricatedSourceDenied:true,trainingLabels:0,newQuote:3900,effects:0}));
  }finally{take(reopened.close());}
}finally{await env.close();}
