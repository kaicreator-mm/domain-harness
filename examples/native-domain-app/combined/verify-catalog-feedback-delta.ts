/** A5 delta: reproject immutable historical actual witnesses, then exercise v2 SQLite feedback. No live calls. */
import assert from 'node:assert/strict';
import { createHash, randomUUID } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { ClientWorkflowStoreElement, DurableRebindManifest } from '@kaicreator/domain-harness';
import type { DurableReply, KnownStoreIdentity, MemoryScope, ModelRequest, OwnerIncarnation, TrustedHostPolicy } from '@kaicreator/domain-harness';
import { openCatalogDemo } from './catalog-demo-environment.js';
import { digest, stable, previewDomain, taskFeedback, feedbackCodec, saveFeedback, readFeedback } from './catalog-experience.js';
import type { CatalogFeedback, PreviewQualification, VerifiedPreview } from './catalog-experience.js';
import type { CatalogDiagnosticManifest } from './catalog-diagnostic-manifest.js';
const take=<T>(r:DurableReply<T>):T=>{if(r.kind!=='accepted')throw Error(r.code);return r.value;};
const bytes=readFileSync(process.argv[2]!);
assert.equal(createHash('sha256').update(bytes).digest('hex'),'9f879ae67e89300c8ef7643e360bd8b11fd64dac9b70ee37b0138e43542623af');
type Row={mode:string;lookup:'MISS'|'DENIED'|'HIT';modelCalls:number;effects:number;manifest:CatalogDiagnosticManifest;feedback:{candidateStatus:string;evidenceDigest:string;validationRef?:string};proof?:VerifiedPreview;request?:ModelRequest};
const raw=JSON.parse(bytes.toString()) as {rows:Row[]};
const [learn,stale,denied,reuse]=raw.rows;
assert.ok(learn&&stale&&denied&&reuse&&learn.proof&&learn.request);
assert.deepEqual([learn.mode,stale.mode,denied.mode,reuse.mode],['learn','stale','denied','reuse']);
for(const row of [learn,stale,denied,reuse])assert.equal(digest(row.manifest),row.feedback.evidenceDigest);
const proof=learn.proof, request=learn.request;
assert.equal(learn.modelCalls,2);assert.equal(learn.effects,0);
assert.equal(learn.feedback.validationRef,proof.validationRef);
for(const row of [stale,denied,reuse]){
  assert.equal(row.modelCalls,0);assert.equal(row.manifest.invocations.length,0);assert.equal(row.manifest.toolExecutions.length,0);
}
assert.equal(stale.effects,0);assert.equal(denied.effects,0);assert.equal(reuse.effects,1);
assert.equal(stale.feedback.candidateStatus,'REJECTED');assert.equal(denied.feedback.candidateStatus,'REJECTED');
const candidate={request,requestId:proof.requestId,validation:proof};
const rows=[
  taskFeedback(learn.manifest,learn.lookup,candidate),
  taskFeedback(stale.manifest,stale.lookup),
  taskFeedback(denied.manifest,denied.lookup),
  // Prior accepted exact cold witness had only one verified source. This is a
  // derived linkage for historical re-projection, not a fresh HIT execution.
  taskFeedback(reuse.manifest,reuse.lookup,undefined,proof.validationRef)
];
assert.deepEqual(rows.map(r=>[r.lookupStatus,r.candidateStatus]),[['MISS','VERIFIED'],['MISS','NONE'],['DENIED','NONE'],['HIT','NONE']]);
assert.equal(rows[1]!.reasonCode,'CATALOG_PREVIEW_INTENT_UNRESOLVED');
assert.equal(rows[2]!.reasonCode,'CATALOG_EXPERIENCE_UNAVAILABLE');
assert.equal(rows[3]!.reusedValidationRef,proof.validationRef);
assert.equal(rows[0]!.validationRef,proof.validationRef);
assert.throws(()=>taskFeedback(stale.manifest,'MISS',candidate),/FEEDBACK_CANDIDATE_UNPROVEN/);
assert.throws(()=>taskFeedback(denied.manifest,'DENIED',candidate),/FEEDBACK_CANDIDATE_UNPROVEN/);
assert.throws(()=>taskFeedback(learn.manifest,'MISS',{request,requestId:proof.requestId,validation:{rejected:true,responseId:'fake-response',toolOccurrence:'fake-tool'}}),/FEEDBACK_CANDIDATE_SOURCE_MISSING/);
assert.notEqual(feedbackCodec.decode({...rows[1],candidateStatus:'REJECTED'}).kind,'accepted');
assert.notEqual(feedbackCodec.decode(stale.feedback).kind,'accepted');
const env=await openCatalogDemo();
try{
  const scope:MemoryScope={kind:'user',id:'alice'};
  const pin=digest('feedback-v2-delta');
  const q:PreviewQualification={packagePin:'delta',domainPin:'catalog',workflowPin:'catalog',policyPin:'feedback',configuredProfileDigest:digest('profile'),appScope:'catalog/shop-a',memoryPin:pin,scope,currentFacts:()=>undefined};
  const domain=previewDomain(pin,()=>false,v=>rows.some(row=>stable(row)===stable(v)));
  const declarations=DurableRebindManifest.declare(r=>r.memory(domain));
  const allowed=():DurableReply<void>=>({kind:'accepted',value:undefined});
  let owner:OwnerIncarnation={id:'delta',hostId:'local',processId:process.pid,incarnationNonce:randomUUID()};
  let known:KnownStoreIdentity|undefined, stopped:OwnerIncarnation|undefined;
  const policy:TrustedHostPolicy={currentOwner:()=>owner,confirmContinuity:v=>known&&stable(v)===stable(known)?allowed():{kind:'rejected',code:'RESTORE_UNPROVEN'},confirmFormerStopped:v=>stopped&&stable(v)===stable(stopped)?allowed():{kind:'rejected',code:'OWNER_UNPROVEN'},confirmExclusiveMaintenance:()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),trustedNow:()=>({kind:'accepted',value:{wallMs:Date.now(),sourceId:'delta-clock'}}),verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),authorize:r=>(r.action==='memory-read'||r.action==='memory-write')&&(r.scope.kind!=='user'||r.scope.id!=='alice')?{kind:'rejected',code:'SCOPE_DENIED'}:allowed()};
  const cfg={path:join(env.folder,'delta.sqlite'),namespace:'feedback-delta',storeId:'feedback-delta',declarations,policy};
  const first=take(ClientWorkflowStoreElement.open(cfg,'create-new'));
  try{
    const mem=take(first.memory(domain));
    for(const row of rows)take(saveFeedback(mem,q,row,Date.now()+60000));
    known=take(first.inspectIdentity());
  }finally{take(first.close());}
  stopped=owner;owner={...owner,incarnationNonce:randomUUID()};
  const reopened=take(ClientWorkflowStoreElement.open(cfg,'open-known'));
  try{
    const mem=take(reopened.memory(domain));
    for(const row of rows)assert.deepEqual(take(readFeedback(mem,scope,row.runRef)),row);
    assert.notEqual(readFeedback(mem,scope,'missing-run').kind,'accepted');
    assert.notEqual(readFeedback(mem,{kind:'user',id:'bob'},rows[0]!.runRef).kind,'accepted');
  }finally{take(reopened.close());}
  assert.deepEqual(env.owner.inspect('shop-a','book-a'),{stock:5,version:0,effects:0});
  console.log(JSON.stringify({status:'CATALOG_FEEDBACK_P1_DELTA_PASS',source:'immutable prior actual execution archive',actualSqlite:true,reopen:'same-process closed-owner incarnation control',modelCalls:0,effects:0,rows,legacyFalseLabelRejected:true,missingAndCrossPrincipalRejected:true}));
}finally{await env.close();}
