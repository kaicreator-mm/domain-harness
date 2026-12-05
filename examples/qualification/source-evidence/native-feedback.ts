import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {isDeepStrictEqual} from 'node:util';
import {join} from 'node:path';
import {ClientWorkflowStoreElement,DurableRebindManifest,StandardWorkflowSession} from '@kaicreator/domain-harness';
import type {DurableReply,DurableValueCodec,MemoryDomain,MemoryScope,KnownStoreIdentity,OwnerIncarnation,TrustedHostPolicy} from '@kaicreator/domain-harness';
import {evidenceDigest} from './decision-feedback.js';
import type {SourceEvidence} from './projection.js';
type Report=ReturnType<SourceEvidence['finish']>;
type Feedback=Readonly<{runRef:string;domain:'catalog'|'workshop';assetRevision:string;sourceDigest:string;terminal:string;validation:string;label:'UNLABELED'}>;
const make=(r:Report):Feedback=>{
  if(!r.runRef)throw Error('SOURCE_RUN_REQUIRED');
  return {runRef:r.runRef,domain:r.domain,assetRevision:r.assetRevision,sourceDigest:evidenceDigest(r),terminal:r.terminal.status,validation:r.validation,label:'UNLABELED'};
};
const valid=(v:unknown):v is Feedback=>{
  if(v===null||typeof v!=='object'||Array.isArray(v))return false;
  const x=v as Record<string,unknown>;
  return Object.keys(x).length===7&&['runRef','assetRevision','terminal'].every(k=>typeof x[k]==='string'&&x[k].length>0)&&
    ['catalog','workshop'].includes(String(x.domain))&&typeof x.sourceDigest==='string'&&/^[a-f0-9]{64}$/u.test(x.sourceDigest)&&
    ['PASSED','FAILED','NOT_REACHED'].includes(String(x.validation))&&x.label==='UNLABELED';
};
const codec:DurableValueCodec<Feedback>={id:'native-business-feedback',version:1,encode:v=>({...v}),decode:v=>valid(v)?{kind:'accepted',value:v}:{kind:'rejected',code:'CODEC_INVALID'}};
const take=<T>(r:DurableReply<T>):T=>{if(r.kind!=='accepted')throw Error(r.code);return r.value;};
const allow=():DurableReply<void>=>({kind:'accepted',value:undefined});
const deny=():DurableReply<void>=>({kind:'rejected',code:'SCOPE_DENIED'});
/** Shared two-domain evidence consumption, not a decision cache or a replacement for current domain validation. */
export async function verifyNativeFeedback(dir:string,reports:readonly Report[]){
  const rows=reports.map(make),pin=evidenceDigest({schema:codec.id,sources:rows.map(r=>r.sourceDigest)});
  const scope:MemoryScope={kind:'user',id:'native-demo-owner'};
  const domain:MemoryDomain<{feedback:Feedback}>={id:'native-business-feedback',pin,fields:{feedback:{codec,scopes:['user'],maxEntries:16,retentionMs:600000,
    confirm:c=>c.origin==='authority'&&c.provenance.length===1&&c.provenance[0]?.sourceId===c.value.runRef&&c.provenance[0]?.revision===pin&&rows.some(r=>isDeepStrictEqual(r,c.value))
      ?{kind:'accepted',value:{value:c.value,confirmation:{status:'observed',source:c.provenance[0]}}}:{kind:'rejected',code:'SCOPE_DENIED'}}}};
  const declarations=DurableRebindManifest.declare(r=>r.memory(domain));
  let owner:OwnerIncarnation={id:'native-feedback',hostId:'local',processId:process.pid,incarnationNonce:randomUUID()};
  const stopped=owner;
  let known:KnownStoreIdentity|undefined;
  const policy:TrustedHostPolicy={currentOwner:()=>owner,confirmContinuity:x=>known&&isDeepStrictEqual(x,known)?allow():deny(),
    confirmFormerStopped:x=>isDeepStrictEqual(x,stopped)?allow():deny(),confirmExclusiveMaintenance:deny,
    trustedNow:()=>({kind:'accepted',value:{wallMs:Date.now(),sourceId:'local-clock'}}),verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
    authorize:r=>(r.action==='memory-read'||r.action==='memory-write')&&(r.scope.kind!==scope.kind||r.scope.id!==scope.id)?deny():allow()};
  const cfg={path:join(dir,'native-feedback.sqlite'),namespace:'native-feedback',storeId:'native-feedback',declarations,policy};
  const first=take(ClientWorkflowStoreElement.open(cfg,'create-new'));
  try{
    const mem=take(first.memory(domain));
    const until=Date.now()+60000;
    for(const value of rows)take(mem.capture('feedback',scope,{value,origin:'authority',sources:[],provenance:[{sourceId:value.runRef,revision:pin,scope,validUntil:until}],validUntil:until}));
    known=take(first.inspectIdentity());
  }finally{take(first.close());}
  owner={...owner,incarnationNonce:randomUUID()};
  const second=take(ClientWorkflowStoreElement.open(cfg,'open-known'));
  try{
    const mem=take(second.memory(domain));
    const out=await new StandardWorkflowSession({maxCalls:2,maxSteps:4,maxDepth:0}).run(async root=>{
      const read=await root.invoke(()=>take(mem.query('feedback',{scope,limit:16,maxExamined:32})));
      if(read.status!=='COMPLETE')return read;
      return root.invoke(()=>{
        assert.ok(read.value.complete&&!read.value.nextCursor);
        assert.equal(read.value.records.length,rows.length);
        return rows.map(row=>{
          const matches=read.value.records.filter(r=>r.value.runRef===row.runRef);
          assert.equal(matches.length,1);
          const r=matches[0]!;
          assert.equal(r.status,'observed');assert.equal(r.ref.domainPin,pin);assert.equal(r.ref.fieldKey,'feedback');
          assert.equal(r.provenance[0]?.sourceId,row.runRef);assert.equal(r.provenance[0]?.revision,pin);
          assert.deepEqual(r.value,row);
          return r.value;
        });
      });
    });
    assert.equal(out.status,'COMPLETE');
    if(out.status!=='COMPLETE')throw Error('NATIVE_FEEDBACK_CONSUMER');
    assert.equal(out.value.filter(r=>r.domain==='catalog').length,2);
    assert.equal(out.value.filter(r=>r.domain==='workshop').length,3);
    assert.equal(out.value.filter(r=>r.validation==='PASSED').length,3);
    assert.equal(out.value.filter(r=>r.terminal==='ASK'&&r.validation==='NOT_REACHED').length,2);
    assert.notEqual(mem.query('feedback',{scope:{kind:'user',id:'foreign'},limit:16,maxExamined:32}).kind,'accepted');
    console.log(JSON.stringify({status:'TWO_DOMAIN_NATIVE_FEEDBACK_PASS_SCOPED',actualSqlite:true,closeReopen:true,independentWorkflow:true,rows:out.value.map(r=>({domain:r.domain,terminal:r.terminal,validation:r.validation,label:r.label})),crossPrincipalDenied:true}));
  }finally{take(second.close());}
}
